#!/usr/bin/env python3
"""Re-read the reference corpus's sources against the live documents.

    python scripts/verify_corpus.py                   # every source
    python scripts/verify_corpus.py wc-zenodo xu-2006
    python scripts/verify_corpus.py --json

A note is only as good as the document it cites, and documents move. For each source the notes cite, this checks that
the address still answers and still says what the notes rely on:

  page      the page text still contains each phrase a claim rests on
  pdf       the file is still the one that was read (a PDF, with the same size and ETag)
  crossref  the DOI's record still has the journal, volume, issue, pages and year the citation gives
  ntrs      NASA's record still has the title and the author

It reports and never edits. When a check fails, a person reads the source again, corrects the note, and re-dates the
source in ``app/services/optical/corpus_data.py``. A source with an address and no check here is reported as a failure,
so a source cannot be added unchecked (the tests enforce this too). First-party sources are checked by the tests,
which tie each number in a note to the code.

Exit status: 0 every check passed; 1 a check failed; 2 a source could not be reached (the network, not the source,
may be at fault). Standard library only. It sends plain GET requests, with a generic client name, to the addresses the
corpus lists and to api.crossref.org and ntrs.nasa.gov.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/, so ``app`` imports when this is run as a script

from app.services.optical.citation_data import REFERENCES  # noqa: E402
from app.services.optical.corpus import Source  # noqa: E402
from app.services.optical.corpus_data import SOURCES  # noqa: E402

USER_AGENT = "raikou-corpus-check/1.0"
TIMEOUT_SECONDS = 40
PASS, FAIL, UNREACHABLE, SKIPPED = "pass", "fail", "unreachable", "skipped"

def _as_listed(ref) -> list[str]:
    """Authors as Zenodo lists a record's creators: 'Family, Given'."""
    return [f"{family}, {given}" for family, given in ref.authors]


def _as_named(ref) -> list[str]:
    """Authors as an arXiv page lists them: 'Given Family'."""
    return [f"{given} {family}" for family, given in ref.authors]


def _journal(ref) -> dict:
    """What Crossref must say about an article: the citation's own journal, volume, pages, year and authors."""
    return {
        "kind": "crossref", "journal": ref.container, "volume": ref.volume, "issue": ref.issue, "pages": ref.pages,
        "year": str(ref.year), "authors": [family for family, _ in ref.authors],
    }


# What each source was read to say on VERIFIED (corpus_data.py), as phrases the live page must still contain.
# The names in a citation are read from the same records (citation_data.py) that the formatter writes the citation from.
CHECKS: dict[str, dict] = {
    "wc-zenodo": {
        "kind": "page",
        "phrases": ["ESA WorldCover 10 m 2021 v200", "Version v200", "Published October 28, 2022", "10.5281/zenodo.7254221",
                    "Creative Commons Attribution 4.0", *_as_listed(REFERENCES["zanaga2022"])],
    },
    "cc-by-4": {
        "kind": "page",
        "phrases": ["Attribution 4.0 International", "for any purpose, even commercially", "appropriate credit",
                    "link to the license", "indicate if changes were made"],
    },
    "wc-pum": {"kind": "pdf", "bytes": "4102952", "etag": "71ca55602b949188917b77c6eab00cb7"},
    "wc-pvr": {"kind": "pdf", "bytes": "2671365", "etag": "ff619e1d197cc3c825b2dc6156ca2c15"},
    "s2-mission": {
        "kind": "page",
        "phrases": ["5 days", "290 km", "13 spectral bands", "10 m", "20 m", "60 m", "443 nm", "560 nm", "665 nm", "1610"],
    },
    "s2-processing": {
        "kind": "page",
        "phrases": ["Level-2A", "SATURATED_OR_DEFECTIVE", "CLOUD_MEDIUM_PROBABILITY", "CLOUD_HIGH_PROBABILITY", "THIN_CIRRUS",
                    "SNOW or ICE", "a dilation of clouds, cloud shadows and snow", "80 m cloud mask"],
    },
    "nasa-ndvi": {
        "kind": "page",
        "phrases": ["minus one (-1) to plus one (+1)", "0.1 and below", "barren areas of rock, sand, or snow",
                    "shrub and grassland (0.2 to 0.3)", "rainforests (0.6 to 0.8)"],
    },
    "xu-2006": {"kind": "crossref", "journal": "International Journal of Remote Sensing", "volume": "27", "issue": "14", "pages": "3025-3033", "year": "2006"},
    "zha-2003": {"kind": "crossref", "journal": "International Journal of Remote Sensing", "volume": "24", "issue": "3", "pages": "583-594", "year": "2003"},
    "olofsson-2014": {"kind": "crossref", "journal": "Remote Sensing of Environment", "volume": "148", "issue": None, "pages": "42-57", "year": "2014"},
    "olofsson-2025": {"kind": "ntrs", "title": "Accuracy and Area Estimation", "author": "Olofsson"},
    # Behind "Cite this map".
    "sentinel-notice": {"kind": "pdf", "bytes": "115881", "last_modified": "Thu, 28 Apr 2016 14:32:37 GMT"},
    "olmoearth-licence": {
        "kind": "page",
        "phrases": ["OlmoEarth Artifact License", "You will cite Ai2 as the source of the Artifacts in any distribution of Artifacts or Derivatives",
                    "military and defense-related applications", "intelligence gathering, or human surveillance and policing activities",
                    "extractive activities", "drilling, mining, and deforestation",
                    "include and require the use restrictions in Section 2 in all downstream distribution"],
    },
    "olmoearth-v12": {"kind": "page", "phrases": [REFERENCES["tseng2026"].title, *_as_named(REFERENCES["tseng2026"])]},
    "olmoearth-v1": {"kind": "page", "phrases": [REFERENCES["herzog2025"].title, *_as_named(REFERENCES["herzog2025"])]},
    "drusch-2012": _journal(REFERENCES["drusch2012"]),
}


def _get(url: str, limit: int | None = None):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.status, response.headers, (response.read(limit) if limit else response.read())


def _page_text(raw: bytes) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw.decode("utf-8", "replace"))
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def _same(a: object, b: object) -> bool:
    return (None if a is None else " ".join(str(a).split()).casefold()) == (None if b is None else " ".join(str(b).split()).casefold())


def check_page(source: Source, spec: dict) -> tuple[str, str]:
    _, _, body = _get(source.url)
    text = _page_text(body).casefold()
    missing = [phrase for phrase in spec["phrases"] if " ".join(phrase.split()).casefold() not in text]
    if missing:
        return FAIL, "the page no longer says: " + "; ".join(f"“{phrase}”" for phrase in missing)
    return PASS, f"all {len(spec['phrases'])} phrases are on the page"


def check_pdf(source: Source, spec: dict) -> tuple[str, str]:
    _, headers, head = _get(source.url, 8)
    problems = []
    if not head.startswith(b"%PDF-"):
        problems.append("it is not a PDF")
    if headers.get("Content-Length") != spec["bytes"]:
        problems.append(f"size is {headers.get('Content-Length')}, was {spec['bytes']}")
    if "etag" in spec and (headers.get("ETag") or "").strip('"') != spec["etag"]:
        problems.append("ETag changed, so the file was replaced")
    if "last_modified" in spec and headers.get("Last-Modified") != spec["last_modified"]:
        problems.append(f"last modified {headers.get('Last-Modified')}, was {spec['last_modified']}")
    return (FAIL, "; ".join(problems) + ": read it again") if problems else (PASS, "a PDF, same size and date or ETag as the one read")


def check_crossref(source: Source, spec: dict) -> tuple[str, str]:
    doi = source.url.removeprefix("https://doi.org/")
    _, _, body = _get("https://api.crossref.org/works/" + doi)
    work = json.loads(body)["message"]
    got = {
        "title": (work.get("title") or [""])[0],
        "journal": (work.get("container-title") or [""])[0],
        "volume": work.get("volume"),
        "issue": work.get("issue"),
        "pages": work.get("page"),
        "year": ((work.get("issued") or {}).get("date-parts") or [[None]])[0][0],
    }
    want = {"title": source.title, **{key: spec[key] for key in ("journal", "volume", "issue", "pages", "year")}}
    problems = [f"{key}: the record says {got[key]!r}, the note says {value!r}" for key, value in want.items() if not _same(got[key], value)]
    if "authors" in spec:  # the family names, in order
        families = [author.get("family") for author in work.get("author") or []]
        if families != spec["authors"]:
            problems.append(f"authors: the record says {families!r}, the citation says {spec['authors']!r}")
    return (FAIL, "; ".join(problems)) if problems else (PASS, "the DOI's record matches the citation")


def check_ntrs(source: Source, spec: dict) -> tuple[str, str]:
    _, _, body = _get("https://ntrs.nasa.gov/api/citations/" + source.url.rstrip("/").rsplit("/", 1)[-1])
    record = json.loads(body)
    problems = []
    if spec["title"].casefold() not in str(record.get("title", "")).casefold():
        problems.append(f"the title is now {record.get('title')!r}")
    if spec["author"].casefold() not in json.dumps(record.get("authorAffiliations", [])).casefold():
        problems.append("the author is no longer listed")
    return (FAIL, "; ".join(problems)) if problems else (PASS, "NASA's record still has the title and the author")


CHECKERS = {"page": check_page, "pdf": check_pdf, "crossref": check_crossref, "ntrs": check_ntrs}


def verify(source_id: str) -> tuple[str, str]:
    source = SOURCES[source_id]
    if source.url is None:
        return SKIPPED, "first-party: the tests tie its numbers to the code"
    spec = CHECKS.get(source_id)
    if spec is None or spec["kind"] not in CHECKERS:
        return FAIL, "no check is defined for this source: add one to CHECKS"
    try:
        return CHECKERS[spec["kind"]](source, spec)
    except urllib.error.HTTPError as error:
        if error.code in (404, 410):
            return FAIL, f"the address now answers {error.code}: the document has moved or gone"
        return UNREACHABLE, f"the address answered {error.code}: try again, or read it by hand"
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return UNREACHABLE, f"could not connect: {error}"
    except (ValueError, KeyError, IndexError) as error:
        return FAIL, f"the response was not what the check expects ({type(error).__name__}): read the source by hand"


def exit_code(results: list[tuple[str, str, str]]) -> int:
    statuses = {status for _, status, _ in results}
    return 1 if FAIL in statuses else 2 if UNREACHABLE in statuses else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-check the reference corpus's sources against the live documents.")
    parser.add_argument("sources", nargs="*", help="source ids to check (default: all)")
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    args = parser.parse_args(argv)
    unknown = [name for name in args.sources if name not in SOURCES]
    if unknown:
        parser.error("unknown source: " + ", ".join(unknown) + " (known: " + ", ".join(SOURCES) + ")")
    results = [(source_id, *verify(source_id)) for source_id in (args.sources or list(SOURCES))]
    if args.json:
        print(json.dumps([{"source": s, "status": status, "detail": detail} for s, status, detail in results], indent=2, ensure_ascii=False))
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        for source_id, status, detail in results:
            print(f"{status.upper():12} {source_id:18} {detail}")
        counts = {name: sum(1 for _, status, _ in results if status == name) for name in (PASS, FAIL, UNREACHABLE, SKIPPED)}
        print("\n" + ", ".join(f"{count} {name}" for name, count in counts.items() if count))
    return exit_code(results)


if __name__ == "__main__":
    raise SystemExit(main())
