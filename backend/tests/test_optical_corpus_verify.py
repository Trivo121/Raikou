"""The script that re-reads the corpus's sources against the live documents: its decisions, with the network replaced."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import urllib.error

import pytest

from app.services.optical.citation_data import REFERENCES
from app.services.optical.corpus_data import SOURCES

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify_corpus.py"
PASS, FAIL, UNREACHABLE, SKIPPED = "pass", "fail", "unreachable", "skipped"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("verify_corpus", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def serve(monkeypatch, script):
    """Replace the network: {url: (status, headers, body) or an exception to raise}."""

    def install(answers: dict):
        def fake_get(url, limit=None):
            answer = answers[url]  # a KeyError means the script asked for an address the test did not expect
            if isinstance(answer, Exception):
                raise answer
            status, headers, body = answer
            return status, headers, (body[:limit] if limit else body)

        monkeypatch.setattr(script, "_get", fake_get)

    return install


def _page(*phrases: str) -> bytes:
    return ("<html><head><script>var hidden = 1;</script></head><body>" + "".join(f"<p>{p}</p>" for p in phrases) + "</body></html>").encode()


def _work(script, source_id: str, **changes) -> bytes:
    spec = script.CHECKS[source_id]
    work = {
        "title": [SOURCES[source_id].title],
        "container-title": [spec["journal"]],
        "volume": spec["volume"],
        "page": spec["pages"],
        "issued": {"date-parts": [[int(spec["year"]), 5]]},
    }
    if spec["issue"]:
        work["issue"] = spec["issue"]
    if spec.get("authors"):
        work["author"] = [{"family": family, "given": "X."} for family in spec["authors"]]
    work.update(changes)
    return json.dumps({"message": work}).encode()


# --------------------------------------------------------------------------
# The checks stay in step with the sources
# --------------------------------------------------------------------------


def test_every_source_with_an_address_has_a_check_and_only_those_do(script):
    assert {sid for sid, source in SOURCES.items() if source.url} == set(script.CHECKS)
    assert {spec["kind"] for spec in script.CHECKS.values()} <= set(script.CHECKERS)


def test_the_crossref_checks_expect_what_the_citation_says(script):
    for sid, spec in script.CHECKS.items():
        if spec["kind"] != "crossref":
            continue
        citation = SOURCES[sid].citation
        place = f"{spec['volume']}({spec['issue']}), {spec['pages']}" if spec["issue"] else f"{spec['volume']}, {spec['pages']}"
        assert spec["journal"] in citation and place in citation and f"({spec['year']})" in citation, sid
        assert SOURCES[sid].url.startswith("https://doi.org/10."), sid  # the check asks Crossref about the DOI in the address


def test_each_page_check_expects_a_handful_of_phrases_and_a_pdf_check_pins_one_file(script):
    for sid, spec in script.CHECKS.items():
        if spec["kind"] == "page":
            assert len(spec["phrases"]) >= 5 and len(set(spec["phrases"])) == len(spec["phrases"]), sid
        if spec["kind"] == "pdf":
            assert spec["bytes"].isdigit() and SOURCES[sid].kind == "report (PDF)", sid
            assert len(spec.get("etag", "x" * 32)) == 32 and (spec.get("etag") or spec.get("last_modified")), sid  # a size alone pins nothing


def test_the_checks_read_every_authors_name_from_the_records_the_citations_are_written_from(script):
    zanaga, tseng, herzog, drusch = (REFERENCES[i] for i in ("zanaga2022", "tseng2026", "herzog2025", "drusch2012"))

    # Zenodo lists creators as 'Family, Given'; arXiv lists authors as 'Given Family'; Crossref keeps the family names in order.
    assert script.CHECKS["wc-zenodo"]["phrases"][-len(zanaga.authors):] == [f"{f}, {g}" for f, g in zanaga.authors] and len(zanaga.authors) == 16
    for ref, source_id in ((tseng, "olmoearth-v12"), (herzog, "olmoearth-v1")):
        phrases = script.CHECKS[source_id]["phrases"]
        assert phrases[0] == ref.title and phrases[1:] == [f"{g} {f}" for f, g in ref.authors]
    assert script.CHECKS["drusch-2012"]["authors"] == [family for family, _ in drusch.authors] and len(drusch.authors) == 15
    assert SOURCES["drusch-2012"].citation.startswith(f"{drusch.authors[0][0]}, ")


# --------------------------------------------------------------------------
# What each kind of check decides
# --------------------------------------------------------------------------


def test_a_page_passes_when_every_phrase_is_on_it_whatever_the_case_and_spacing(script, serve):
    phrases = script.CHECKS["wc-zenodo"]["phrases"]
    serve({SOURCES["wc-zenodo"].url: (200, {}, _page(*[p.upper().replace(" ", "  ") for p in phrases]))})

    assert script.verify("wc-zenodo")[0] == PASS


def test_a_page_that_lost_a_phrase_fails_and_names_it(script, serve):
    phrases = script.CHECKS["cc-by-4"]["phrases"]
    serve({SOURCES["cc-by-4"].url: (200, {}, _page(*phrases[:-1]))})

    status, detail = script.verify("cc-by-4")

    assert status == FAIL and phrases[-1] in detail and phrases[0] not in detail


def test_words_hidden_in_a_script_do_not_count_as_words_on_the_page(script, serve):
    phrases = script.CHECKS["cc-by-4"]["phrases"]
    body = f"<html><script>{' '.join(phrases)}</script><p>nothing here</p></html>".encode()
    serve({SOURCES["cc-by-4"].url: (200, {}, body)})

    assert script.verify("cc-by-4")[0] == FAIL


def test_a_pdf_must_still_be_the_file_that_was_read(script, serve):
    spec = script.CHECKS["wc-pvr"]
    url = SOURCES["wc-pvr"].url
    same = {"Content-Length": spec["bytes"], "ETag": f'"{spec["etag"]}"'}

    serve({url: (200, same, b"%PDF-1.7 ...")})
    assert script.verify("wc-pvr")[0] == PASS

    serve({url: (200, {**same, "ETag": '"0123456789abcdef0123456789abcdef"'}, b"%PDF-1.7")})
    status, detail = script.verify("wc-pvr")
    assert status == FAIL and "ETag" in detail

    serve({url: (200, {**same, "Content-Length": "10"}, b"%PDF-1.7")})
    assert script.verify("wc-pvr")[0] == FAIL

    serve({url: (200, same, b"<!doctype html>")})
    status, detail = script.verify("wc-pvr")
    assert status == FAIL and "not a PDF" in detail


def test_a_pdf_without_an_etag_is_pinned_by_its_size_and_its_date(script, serve):
    spec = script.CHECKS["sentinel-notice"]
    url = SOURCES["sentinel-notice"].url
    same = {"Content-Length": spec["bytes"], "Last-Modified": spec["last_modified"]}

    serve({url: (200, same, b"%PDF-1.3 ...")})
    assert script.verify("sentinel-notice")[0] == PASS

    serve({url: (200, {**same, "Last-Modified": "Mon, 01 Jan 2029 00:00:00 GMT"}, b"%PDF-1.3")})
    status, detail = script.verify("sentinel-notice")
    assert status == FAIL and "last modified" in detail


@pytest.mark.parametrize("source_id", ["xu-2006", "zha-2003", "olofsson-2014", "drusch-2012"])
def test_a_dois_record_must_still_say_what_the_citation_says(script, serve, source_id):
    url = "https://api.crossref.org/works/" + SOURCES[source_id].url.removeprefix("https://doi.org/")

    serve({url: (200, {}, _work(script, source_id))})
    assert script.verify(source_id)[0] == PASS

    serve({url: (200, {}, _work(script, source_id, volume="999"))})
    status, detail = script.verify(source_id)
    assert status == FAIL and "volume" in detail and "999" in detail

    serve({url: (200, {}, _work(script, source_id, title=["A different title"]))})
    assert script.verify(source_id)[0] == FAIL


def test_a_reordered_or_missing_author_is_caught_where_the_citation_lists_them(script, serve):
    url = "https://api.crossref.org/works/" + SOURCES["drusch-2012"].url.removeprefix("https://doi.org/")
    families = script.CHECKS["drusch-2012"]["authors"]

    serve({url: (200, {}, _work(script, "drusch-2012", author=[{"family": f} for f in reversed(families)]))})
    status, detail = script.verify("drusch-2012")
    assert status == FAIL and "authors" in detail

    serve({url: (200, {}, _work(script, "drusch-2012", author=[{"family": f} for f in families[:-1]]))})
    assert script.verify("drusch-2012")[0] == FAIL


def test_an_author_missing_from_an_arxiv_page_is_named(script, serve):
    ref = REFERENCES["tseng2026"]
    page = lambda names: _page(ref.title, *names)  # noqa: E731
    url = SOURCES["olmoearth-v12"].url
    names = [f"{g} {f}" for f, g in ref.authors]

    serve({url: (200, {}, page(names))})
    assert script.verify("olmoearth-v12")[0] == PASS

    serve({url: (200, {}, page(names[:-1]))})
    status, detail = script.verify("olmoearth-v12")
    assert status == FAIL and "Patrick Beukema" in detail


def test_nasas_record_must_still_have_the_title_and_the_author(script, serve):
    url = "https://ntrs.nasa.gov/api/citations/20250004331"
    record = {"title": "Comprehensive Remote Sensing. Article title: 092 Accuracy and Area Estimation", "authorAffiliations": [{"meta": {"author": {"name": "Pontus Olofsson"}}}]}

    serve({url: (200, {}, json.dumps(record).encode())})
    assert script.verify("olofsson-2025")[0] == PASS

    serve({url: (200, {}, json.dumps({**record, "title": "Something else"}).encode())})
    assert script.verify("olofsson-2025")[0] == FAIL

    serve({url: (200, {}, json.dumps({**record, "authorAffiliations": []}).encode())})
    assert script.verify("olofsson-2025")[0] == FAIL


# --------------------------------------------------------------------------
# What happens when the network or the source misbehaves
# --------------------------------------------------------------------------


def _http(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://example.org", code, "x", {}, None)


@pytest.mark.parametrize(("error", "expected"), [
    (_http(404), FAIL), (_http(410), FAIL),
    (_http(403), UNREACHABLE), (_http(429), UNREACHABLE), (_http(503), UNREACHABLE),
    (urllib.error.URLError("no route to host"), UNREACHABLE), (TimeoutError("timed out"), UNREACHABLE),
])
def test_a_gone_address_is_a_failure_and_a_blocked_one_is_only_unreachable(script, serve, error, expected):
    serve({SOURCES["s2-mission"].url: error})

    assert script.verify("s2-mission")[0] == expected


def test_a_response_the_check_cannot_read_is_a_failure_to_look_into(script, serve):
    serve({"https://api.crossref.org/works/10.1080/01431160600589179": (200, {}, b"not json")})

    status, detail = script.verify("xu-2006")

    assert status == FAIL and "by hand" in detail


def test_a_source_with_an_address_and_no_check_is_a_failure(script, monkeypatch):
    monkeypatch.setattr(script, "CHECKS", {})

    status, detail = script.verify("wc-zenodo")

    assert status == FAIL and "no check is defined" in detail


def test_a_first_party_source_is_skipped_without_going_to_the_network(script, serve):
    serve({})  # any request raises KeyError

    assert script.verify("raikou")[0] == SKIPPED


# --------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------


def test_the_exit_status_says_what_happened(script):
    assert script.exit_code([("a", PASS, ""), ("b", SKIPPED, "")]) == 0
    assert script.exit_code([("a", PASS, ""), ("b", UNREACHABLE, "")]) == 2
    assert script.exit_code([("a", FAIL, ""), ("b", UNREACHABLE, "")]) == 1


def test_main_prints_the_results_as_json_and_returns_the_status(script, monkeypatch, capsys):
    monkeypatch.setattr(script, "verify", lambda source_id: (PASS, "fine"))

    code = script.main(["--json", "wc-zenodo", "cc-by-4"])

    assert code == 0
    assert json.loads(capsys.readouterr().out) == [
        {"source": "wc-zenodo", "status": PASS, "detail": "fine"},
        {"source": "cc-by-4", "status": PASS, "detail": "fine"},
    ]


def test_main_checks_every_source_when_none_is_named_and_refuses_an_unknown_one(script, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(script, "verify", lambda source_id: seen.append(source_id) or (PASS, ""))

    assert script.main([]) == 0 and seen == list(SOURCES)
    with pytest.raises(SystemExit) as raised:
        script.main(["no-such-source"])
    assert raised.value.code == 2 and "unknown source: no-such-source" in capsys.readouterr().err
