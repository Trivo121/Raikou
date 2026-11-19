"""The "Cite this map" block: credit lines, a methods sentence and references, composed from a run's record."""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
import re

import pytest

from app.schemas.optical import OpticalCitationRead
from app.services.optical import citation
from app.services.optical.citation_data import OLMOEARTH_REPORTS, REFERENCES, SENTINEL_CREDIT, WORLDCOVER_CREDIT
from app.services.optical.corpus import numbers_in
from app.services.optical.corpus_data import SOURCES
from app.services.processing import optical_chat as chat
import optical_selection_fixtures as fx

ROOT = Path(__file__).resolve().parents[2]
RELEASE_CONFIG = ROOT / "training" / "optical_phase0" / "raikou_phase0" / "config.py"

# What a person reading the sources would write: the contract for the formatter (APA 7, authors as each source lists them).
APA = {
    "zanaga2022": (
        "Zanaga, D., Van De Kerchove, R., Daems, D., De Keersmaecker, W., Brockmann, C., Kirches, G., Wevers, J., Cartus, O., "
        "Santoro, M., Fritz, S., Lesiv, M., Herold, M., Tsendbazar, N.-E., Xu, P., Ramoino, F., & Arino, O. (2022). "
        "ESA WorldCover 10 m 2021 v200 [Data set]. Zenodo. https://doi.org/10.5281/zenodo.7254221"
    ),
    "tseng2026": (
        "Tseng, G., Zhang, Y., Bastani, F., Herzog, H., Redmon, J., Sablon, H., Wolters, P., Shah, A., Johnson, P. A., Wilhelm, C., "
        "& Beukema, P. (2026). OlmoEarth v1.2: A more efficient family of OlmoEarth models. arXiv. https://doi.org/10.48550/arXiv.2605.20804"
    ),
    "herzog2025": (
        "Herzog, H., Bastani, F., Zhang, Y., Tseng, G., Redmon, J., Sablon, H., Park, R., Morrison, J., Buraczynski, A., Farley, K., "
        "Hansen, J., Howe, A., Johnson, P. A., Otterlee, M., Schmitt, T., Pitelka, H., Daspit, S., Ratner, R., Wilhelm, C., . . . "
        "Beukema, P. (2025). OlmoEarth: Stable latent image modeling for multimodal Earth observation. arXiv. https://doi.org/10.48550/arXiv.2511.13655"
    ),
    "drusch2012": (
        "Drusch, M., Del Bello, U., Carlier, S., Colin, O., Fernandez, V., Gascon, F., Hoersch, B., Isola, C., Laberinti, P., "
        "Martimort, P., Meygret, A., Spoto, F., Sy, O., Marchese, F., & Bargellini, P. (2012). Sentinel-2: ESA's optical "
        "high-resolution mission for GMES operational services. Remote Sensing of Environment, 120, 25–36. https://doi.org/10.1016/j.rse.2011.11.026"
    ),
}

METHODS = (
    "Land cover was mapped at 10 m resolution from a Sentinel-2 L2A image of 13 April 2026 (Contains modified Copernicus Sentinel data 2026; "
    "Drusch et al., 2012). The classifier is Raikou OlmoEarth India LULC (5 classes), version 0.1.0, built on OlmoEarth v1.2 Base "
    "(Herzog et al., 2025; Tseng et al., 2026). It was fine-tuned on Indian Sentinel-2 imagery with labels derived from ESA WorldCover 2021 (Zanaga et al., 2022), "
    "remapped to five classes: Built-up, Agriculture, Forest & natural vegetation, Barren / wasteland and Water bodies & wetlands. "
    "Over the 91.6 km² compared, the map and WorldCover 2021 give the same class on 98.3% of the area; this is agreement between two maps, "
    "not accuracy against ground truth."
)


def _block(**changes):
    record = fx.record()
    for dotted, value in changes.items():
        target = record
        *path, last = dotted.split("__")
        for key in path:
            target = target[key]
        target[last] = value
    return citation.compose(record), record


# --------------------------------------------------------------------------
# References: formatted from one record each, in APA 7 and BibTeX
# --------------------------------------------------------------------------


@pytest.mark.parametrize(("given", "initials"), [
    ("Daniele", "D."), ("Nandin-Erdene", "N.-E."), ("Patrick Alan", "P. A."), ("M.", "M."), ("Ando", "A."), ("jean-luc", "J.-L."),
])
def test_initials_follow_apa(given, initials):
    assert citation._initials(given) == initials


@pytest.mark.parametrize("ref_id", list(APA))
def test_each_reference_is_written_in_apa_7_as_a_reader_of_its_source_would(ref_id):
    assert citation.apa_plain(REFERENCES[ref_id]) == APA[ref_id]


def test_the_italic_runs_are_the_titles_journals_and_volumes_apa_sets_in_italics():
    def italics(ref_id):
        return [part["text"] for part in citation.apa_parts(REFERENCES[ref_id]) if part["italic"]]

    assert italics("zanaga2022") == ["ESA WorldCover 10 m 2021 v200"]
    assert italics("tseng2026") == ["OlmoEarth v1.2: A more efficient family of OlmoEarth models"]
    assert italics("drusch2012") == ["Remote Sensing of Environment", "120"]
    for ref_id in APA:
        parts = citation.apa_parts(REFERENCES[ref_id])
        assert "".join(p["text"] for p in parts) == citation.apa_plain(REFERENCES[ref_id]) and all(p["text"] for p in parts)


def test_apa_lists_up_to_twenty_authors_and_from_twenty_one_the_first_nineteen_an_ellipsis_and_the_last():
    def people(n):
        return tuple((f"Family{i}", f"Given{i}") for i in range(1, n + 1))

    assert citation._apa_authors(people(1)) == "Family1, G."
    assert citation._apa_authors(people(2)) == "Family1, G., & Family2, G."
    twenty = citation._apa_authors(people(20))
    assert twenty.count("Family") == 20 and ", & Family20, G." in twenty and ". . ." not in twenty
    twenty_one = citation._apa_authors(people(21))
    assert twenty_one.count("Family") == 20 and ", . . . Family21, G." in twenty_one and "Family20" not in twenty_one and "&" not in twenty_one
    assert REFERENCES["herzog2025"].authors.__len__() == 26 and REFERENCES["zanaga2022"].authors.__len__() == 16


def test_in_text_citations_follow_the_number_of_authors():
    assert citation.in_text(REFERENCES["tseng2026"]) == "Tseng et al., 2026"
    assert citation.in_text(REFERENCES["zanaga2022"]) == "Zanaga et al., 2022"
    one = REFERENCES["tseng2026"].__class__(**{**REFERENCES["tseng2026"].__dict__, "authors": (("Tseng", "Gabriel"),)})
    two = REFERENCES["tseng2026"].__class__(**{**REFERENCES["tseng2026"].__dict__, "authors": (("Tseng", "Gabriel"), ("Zhang", "Yawen"))})
    assert citation.in_text(one) == "Tseng, 2026" and citation.in_text(two) == "Tseng & Zhang, 2026"


def _bibtex_fields(entry: str) -> tuple[str, str, dict[str, str]]:
    head, _, rest = entry.partition("\n")
    match = re.fullmatch(r"@(\w+)\{(\w+),", head)
    assert match and rest.endswith("\n}"), entry
    fields = {}
    for line in rest[:-2].split(",\n"):
        name, _, value = line.strip().partition(" = ")
        assert value.startswith("{") and value.endswith("}") and value.count("{") == value.count("}"), line
        fields[name] = value[1:-1]
    return match.group(1), match.group(2), fields


@pytest.mark.parametrize("ref_id", list(APA))
def test_bibtex_is_well_formed_and_carries_what_the_reference_does(ref_id):
    ref = REFERENCES[ref_id]
    kind, key, fields = _bibtex_fields(citation.bibtex(ref))

    assert key == ref.id and kind == ("article" if ref.kind == "article" else "misc")
    assert len(fields["author"].split(" and ")) == len(ref.authors) and fields["author"].startswith(f"{ref.authors[0][0]}, ")
    assert fields["title"] == "{" + ref.title + "}" and fields["year"] == str(ref.year)
    assert fields["doi"] == ref.doi and fields["url"] == ref.url
    if ref.kind == "article":
        assert fields["journal"] == ref.container and fields["volume"] == ref.volume and fields["pages"] == "25--36"
    elif ref.kind == "preprint":
        assert (fields["eprint"], fields["archivePrefix"], fields["primaryClass"]) == (ref.eprint, "arXiv", "cs.CV")
    else:
        assert fields["publisher"] == "Zenodo" and fields["note"] == "Data set"


def test_bibtex_escapes_what_latex_would_choke_on():
    ref = REFERENCES["drusch2012"].__class__(**{**REFERENCES["drusch2012"].__dict__, "title": "R&D at 50% of cost_per_unit #1"})
    assert r"{R\&D at 50\% of cost\_per\_unit \#1}" in citation.bibtex(ref)


def test_every_reference_agrees_with_the_source_it_is_read_from():
    for ref in REFERENCES.values():
        source = SOURCES[ref.source_id]
        assert ref.apa_title.casefold() == ref.title.casefold(), ref.id  # sentence case changes no word
        assert source.url, ref.id
        if ref.kind != "dataset":
            assert source.title == ref.title, ref.id
        assert ref.doi.startswith("10.") and len(ref.authors) <= 26, ref.id
    assert set(sum(OLMOEARTH_REPORTS.values(), ())) <= set(REFERENCES)


# --------------------------------------------------------------------------
# The block for a run
# --------------------------------------------------------------------------


def test_the_credit_lines_are_the_sources_own_words_with_the_year_of_the_image():
    block, _ = _block()

    lines = {line["id"]: line for line in block["credit_lines"]}
    assert lines["sentinel"]["text"] == "Contains modified Copernicus Sentinel data 2026" and lines["sentinel"]["when"] == "Always"
    assert lines["model"]["text"] == "Land cover from Raikou, built on OlmoEarth v1.2 Base by Ai2" and lines["model"]["when"] == "Always"
    assert lines["worldcover"]["text"] == (
        "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium"
    )
    assert lines["worldcover"]["when"].startswith("Also, if your figure shows the WorldCover")
    assert lines["sentinel"]["text"] == SENTINEL_CREDIT.format(years="2026") and lines["worldcover"]["text"] == WORLDCOVER_CREDIT


def test_the_year_is_that_of_each_image_the_model_used_and_a_placeholder_when_there_is_none():
    record = fx.record()
    record["imagery"]["timesteps"] = [
        {"index": 0, "sensing_start": "2025-12-30T04:52:41+00:00"}, {"index": 1, "sensing_start": "2026-01-04T04:52:41+00:00"},
        {"index": 2, "sensing_start": "2026-02-09T04:52:41+00:00"},
    ]
    record["imagery"]["timesteps_used"] = [0, 1]
    block = citation.compose(record)
    assert block["credit_lines"][0]["text"] == "Contains modified Copernicus Sentinel data 2025, 2026"
    assert "images of 30 December 2025 and 4 January 2026 (Contains modified Copernicus Sentinel data 2025, 2026;" in block["methods"]

    record["imagery"]["timesteps"], record["imagery"]["timesteps_used"] = [], []
    block = citation.compose(record)
    assert block["credit_lines"][0]["text"] == "Contains modified Copernicus Sentinel data [year of the image]"
    assert block["methods"].startswith("Land cover was mapped at 10 m resolution from Sentinel-2 L2A imagery (Contains modified Copernicus Sentinel data [year]; ")


def test_the_methods_sentence_is_written_from_the_record():
    block, _ = _block()

    assert block["methods"] == METHODS


def test_every_number_in_the_methods_sentence_is_accounted_for():
    methods = _block()[0]["methods"]

    accounted = {
        "10": "the grid's resolution", "13": "the day of the image", "2026": "its year, and the year of the OlmoEarth v1.2 report",
        "2": "the satellite's name, Sentinel-2", "2012": "Drusch et al.", "2022": "Zanaga et al.", "2025": "Herzog et al.",
        "2021": "the WorldCover year", "5": "the model's name, '(5 classes)'", "0.1": "the model's version, 0.1.0",
        "91.6": "the km2 compared, from the agreement table", "98.3": "the share of it that agrees",
    }
    assert numbers_in(methods) == set(accounted)


def test_agreement_is_the_pages_own_sum_over_the_agreement_table():
    record = fx.record()
    matrix = record["reference"]["agreement_matrix_km2"]
    total = sum(sum(row) for row in matrix)
    same = sum(matrix[i][i] for i in range(5))

    assert citation.agreement(record) == (100 * same / total, total)
    assert citation.agreement({"reference": {"agreement_matrix_km2": [[0, 0], [0, 0]]}}) is None
    assert citation.agreement({"reference": {"agreement_matrix_km2": None}}) is None
    assert citation.agreement({"reference": {"agreement_matrix_km2": [[1, "x"], [0, 1]]}}) is None
    record["reference"]["agreement_matrix_km2"] = None
    assert "compared" not in citation.compose(record)["methods"]


def test_the_references_are_listed_alphabetically_and_cite_what_the_methods_sentence_cites():
    block, _ = _block()

    ids = [ref["id"] for ref in block["references"]]
    assert ids == ["drusch2012", "herzog2025", "tseng2026", "zanaga2022"]
    # Every reference is cited in the sentence, and the sentence cites nothing that is not listed.
    assert set(re.findall(r"[A-Z][A-Za-z]+ et al\., \d{4}", block["methods"])) == {citation.in_text(REFERENCES[i]) for i in ids}
    assert [ref["apa"] for ref in block["references"]] == [APA[i] for i in ids]


def test_the_base_model_decides_which_report_is_cited_and_an_unlisted_one_is_left_to_the_person():
    block, _ = _block(lulc__model__base_model="allenai/OlmoEarth-v1-Base")
    assert [r["id"] for r in block["references"]] == ["drusch2012", "herzog2025", "zanaga2022"]
    assert "built on OlmoEarth v1 Base (Herzog et al., 2025)." in block["methods"] and block["credit_lines"][1]["text"].endswith("OlmoEarth v1 Base by Ai2")

    block, _ = _block(lulc__model__base_model="allenai/OlmoEarth-v1_3-Base")
    assert [r["id"] for r in block["references"]] == ["drusch2012", "zanaga2022"]
    assert "built on OlmoEarth v1.3 Base." in block["methods"] and "Tseng" not in block["methods"] and "Herzog" not in block["methods"]
    assert block["notes"][0].startswith("This run's record names OlmoEarth v1.3 Base as its base model, and the report for that model is not in this list")

    block, _ = _block(lulc__model__base_model=None)
    assert [r["id"] for r in block["references"]] == ["drusch2012", "zanaga2022"]
    assert block["credit_lines"][1]["text"] == "Land cover from Raikou, built on an OlmoEarth foundation model by Ai2"
    assert "built on" not in block["methods"] and block["notes"][0].startswith("This run's record does not name its OlmoEarth base model")


def test_a_run_outside_india_carries_the_records_own_sentence():
    record = fx.record()
    sentence = "This area lies outside India, the model's training domain; treat the map as unvalidated here."
    record["scene"]["in_training_domain"] = False
    record["limitations"].append(sentence)

    assert citation.compose(record)["methods"].endswith(sentence)
    assert sentence not in citation.compose(fx.record())["methods"]


def test_a_record_that_is_not_a_land_cover_record_has_no_block_and_a_sparse_one_still_composes():
    assert citation.compose(None) is None and citation.compose({}) is None and citation.compose({"lulc": "x"}) is None
    block = citation.compose({"lulc": {}})
    assert block is not None and "The classifier is the Raikou land-cover model." in block["methods"]
    assert block["credit_lines"][0]["text"].endswith("[year of the image]")


def test_the_block_fits_its_schema_and_survives_json():
    block, _ = _block()

    parsed = OpticalCitationRead.model_validate(block)
    assert json.loads(json.dumps(block, ensure_ascii=False)) == block
    assert [ref.id for ref in parsed.references] == ["drusch2012", "herzog2025", "tseng2026", "zanaga2022"]
    assert parsed.verified_on == max(source.verified_on for source in SOURCES.values())


def test_every_source_the_block_points_at_is_listed_with_an_address():
    block, _ = _block()

    listed = {source["id"]: source for source in block["sources"]}
    wanted = {sid for line in block["credit_lines"] for sid in line["source_ids"]} | {sid for c in block["conditions"] for sid in c["source_ids"]} | {r["source_id"] for r in block["references"]}
    assert wanted == set(listed) and len(listed) == len(block["sources"])
    assert all(source["url"] and source["url"].startswith("https://") for source in listed.values())
    assert listed["olmoearth-licence"]["license"] == "OlmoEarth Artifact License"


def test_the_wording_rules_hold_agreement_never_accuracy_and_no_change_detection():
    block, _ = _block()
    text = " ".join([block["methods"], *[c["text"] for c in block["conditions"]], *block["notes"]])

    for match in re.finditer(r"accura", text, flags=re.I):
        assert text[max(0, match.start() - 4): match.start()].lower() == "not ", text[match.start() - 30: match.start() + 30]
    assert not re.search(r"change detection|has changed|detected change", text, flags=re.I)
    assert "agreement" in block["methods"]


# --------------------------------------------------------------------------
# Tied to the rest of the code, so a change in one place is caught in the other
# --------------------------------------------------------------------------


def _release_attribution() -> dict[str, str]:
    for node in ast.parse(RELEASE_CONFIG.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ATTRIBUTION" for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError("ATTRIBUTION")


def _release_constant(name: str) -> str:
    for node in ast.parse(RELEASE_CONFIG.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(name)


def test_the_credit_strings_the_model_release_writes_agree_with_the_verified_references():
    attribution = _release_attribution()
    zanaga, tseng, herzog = (REFERENCES[i] for i in ("zanaga2022", "tseng2026", "herzog2025"))

    assert attribution["sentinel2"] == SENTINEL_CREDIT + "."
    assert attribution["worldcover"] == f"{zanaga.title} ({citation.in_text(zanaga)}), CC BY 4.0, {zanaga.url}"
    assert f"Built on OlmoEarth v1.2 Base by Ai2 ({citation.in_text(herzog)}; {citation.in_text(tseng)})" in attribution["olmoearth"]
    assert "OlmoEarth Artifact License" in attribution["olmoearth"] and "no military or defence use" in attribution["olmoearth"]


def test_the_base_model_the_release_is_built_on_is_one_whose_report_is_listed():
    repo = _release_constant("BASE_REPO")

    version, label = citation._base_model({"lulc": {"model": {"base_model": repo}}})

    assert (version, label) == ("v1.2", "OlmoEarth v1.2 Base") and version in OLMOEARTH_REPORTS
    assert repo.split("/")[1] in SOURCES["olmoearth-licence"].url  # the licence read is the one shipped with this base model


def test_the_records_own_limitation_says_what_the_methods_sentence_says_about_the_labels():
    limitation = fx.record()["limitations"][0]

    assert "Indian Sentinel-2 imagery labelled with ESA WorldCover 2021" in limitation and "five classes" in limitation


def test_the_days_used_are_read_the_way_the_chat_reads_them():
    for two_dates in (True, False):
        record = fx.record(two_dates=two_dates)
        assert citation._dates_used(record) == chat._dates_used(record) == ["2026-04-13"]


def test_the_block_never_changes_the_record_it_reads():
    record = fx.record()
    before = copy.deepcopy(record)

    citation.compose(record)

    assert record == before
