"""The reference corpus: the notes themselves, the lookup that finds them, and the answers built from them."""

from __future__ import annotations

import ast
from datetime import date
import json
from pathlib import Path
import re

import pytest

from app.schemas.evidence import EvidenceCitation
from app.services.optical import indices, trust
from app.services.optical.corpus import content_tokens, corpus, numbers_in
from app.services.optical.corpus_data import ENTRIES, SOURCES
from app.services.processing import optical_chat as chat
from app.services.processing.optical_learn import compose_learn_answer, learn_question
import optical_selection_fixtures as fx

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = json.loads((Path(__file__).parent / "data" / "optical_corpus_golden.json").read_text(encoding="utf-8"))
BY_ID = {entry.id: entry for entry in ENTRIES}


# --------------------------------------------------------------------------
# Reading constants out of the code the notes describe, without importing it
# --------------------------------------------------------------------------


def _tree(relative: str) -> ast.Module:
    return ast.parse((ROOT / relative).read_text(encoding="utf-8"))


def _constant(relative: str, name: str, env: dict | None = None):
    for node in _tree(relative).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            return eval(compile(ast.Expression(node.value), name, "eval"), {"__builtins__": {}}, env or {})  # arithmetic on literals only
    raise KeyError(name)


def _default(relative: str, argument: str):
    for node in ast.walk(_tree(relative)):
        if isinstance(node, ast.arguments):
            names = [a.arg for a in node.args]
            if argument in names:
                defaults = [None] * (len(names) - len(node.defaults)) + list(node.defaults)
                return ast.literal_eval(defaults[names.index(argument)])
    raise KeyError(argument)


def _text(entry_id: str) -> str:
    return " ".join(claim.text for claim in BY_ID[entry_id].claims)


# --------------------------------------------------------------------------
# The notes are built the same way, and every figure in them is accounted for
# --------------------------------------------------------------------------


def test_ids_are_unique_and_every_note_has_a_title_names_and_sentences():
    assert len({e.id for e in ENTRIES}) == len(ENTRIES)
    for entry in ENTRIES:
        assert entry.title and entry.aliases and entry.claims, entry.id
        assert all(claim.text.endswith((".", ")", ".”")) for claim in entry.claims), entry.id


def test_every_source_was_checked_on_a_date_and_says_what_was_checked():
    for source in SOURCES.values():
        assert date.fromisoformat(source.verified_on) <= date.today(), source.id
        assert source.title and source.checked, source.id
        if source.id != "raikou":
            assert source.url and source.url.startswith("https://"), source.id


def test_every_claim_names_known_sources_and_where_in_them():
    for entry in ENTRIES:
        for claim in entry.claims:
            assert claim.cites, (entry.id, claim.text)
            for source_id, where in claim.cites:
                assert source_id in SOURCES and where.strip(), (entry.id, source_id)


def test_a_place_in_a_source_names_one_place():
    # The answer lists the places with "; " between them, so a place that contains one would read as two.
    for entry in ENTRIES:
        for claim in entry.claims:
            for source_id, where in claim.cites:
                assert "; " not in where and where == where.strip(), (entry.id, source_id, where)


def test_an_answer_never_rests_on_more_sources_than_the_page_shows():
    # The page draws the first eight source cards; a marker beyond them would point at nothing.
    for entry in ENTRIES:
        assert len({source_id for claim in entry.claims for source_id, _ in claim.cites}) <= 8, entry.id


def test_the_numbers_a_claim_declares_are_exactly_the_numbers_it_writes():
    for entry in ENTRIES:
        for claim in entry.claims:
            assert numbers_in(claim.text) == set(claim.numbers), (entry.id, claim.text)


def test_a_claim_that_says_accuracy_says_whose():
    for entry in ENTRIES:
        for claim in entry.claims:
            if "accura" in claim.text.lower():
                # Either the sentence names whose accuracy it is, or it cites the validation report or the area papers.
                attributed = re.search(r"WorldCover|report|agreement|not accuracy|Zha", claim.text) or any(
                    source_id in ("wc-pvr", "olofsson-2014", "olofsson-2025") for source_id, _ in claim.cites
                )
                assert attributed, (entry.id, claim.text)
                assert "Raikou's map is accurate" not in claim.text


def test_a_note_never_claims_change_or_objects():
    for entry in ENTRIES:
        text = (_text(entry.id) + " " + (entry.note or "")).lower()
        assert "change detected" not in text and "has changed" not in text, entry.id


def test_a_note_that_is_not_about_raikou_cites_a_source_you_can_open():
    for entry in ENTRIES:
        for claim in entry.claims:
            if all(source_id == "raikou" for source_id, _ in claim.cites):
                continue
            assert any(SOURCES[source_id].url for source_id, _ in claim.cites), (entry.id, claim.text)


def test_no_two_notes_share_a_name():
    owners: dict[frozenset[str], str] = {}
    for entry in ENTRIES:
        for name in [entry.title, *entry.aliases]:
            words = frozenset(content_tokens(name))
            if words:
                assert owners.setdefault(words, entry.id) == entry.id, (name, owners[words], entry.id)


def test_every_name_written_as_a_question_finds_its_own_note():
    for entry in ENTRIES:
        for alias in entry.aliases:
            if alias.endswith("?"):
                hit = learn_question(alias)
                assert hit is not None and hit.entry.id == entry.id, (entry.id, alias)


def test_every_follow_up_is_a_question_a_note_answers():
    for entry in ENTRIES:
        for question in entry.follow_ups:
            assert learn_question(question) is not None, (entry.id, question)


# --------------------------------------------------------------------------
# What the notes say about Raikou is what the code does
# --------------------------------------------------------------------------


def test_the_class_regrouping_note_matches_the_remap_in_the_training_code():
    remap = _constant("training/optical_phase0/raikou_phase0/config.py", "WORLDCOVER_REMAP", {"IGNORE": 255})
    names = _constant("training/optical_phase0/raikou_phase0/config.py", "CLASS_NAMES")
    worldcover = {
        10: "tree cover", 20: "shrubland", 30: "grassland", 40: "cropland", 50: "built-up", 60: "bare or sparse vegetation",
        70: "snow and ice", 80: "permanent water bodies", 90: "herbaceous wetland", 95: "mangroves", 100: "moss and lichen",
    }
    sentence = BY_ID["worldcover-classes"].claims[1].text
    clauses = sentence.split(";")
    for class_id, class_name in enumerate(names):
        (clause,) = [c for c in clauses if class_name in c]
        before = clause.split(class_name)[0]  # "<the WorldCover classes> become <the Raikou class>"
        for code, name in worldcover.items():
            assert (name in before) is (remap[code] == class_id), (class_name, name)
    assert remap[70] == 255 and "Snow and ice is not one of Raikou's classes" in _text("worldcover-classes")
    assert "WorldCover has 11 classes" in _text("worldcover-classes") and len(worldcover) == 11


def test_the_weak_spots_note_uses_the_layers_own_thresholds_and_colours():
    names = {"#ef4444": "red", "#f59e0b": "amber", "#a1a1aa": "grey", "#d946ef": "magenta", "#22d3ee": "cyan"}
    weak = BY_ID["weak-spots"].claims[0].text
    assert f"red for a score below {trust.WEAK}%, amber for {trust.WEAK} to {trust.UNSURE - 1}%, and grey" in weak
    assert names[trust.WEAK_SPOTS_COLORS[trust.WEAK_SPOT][0]] == "red" and names[trust.WEAK_SPOTS_COLORS[trust.UNSURE_SPOT][0]] == "amber"
    assert names[trust.WEAK_SPOTS_COLORS[trust.NOT_MAPPED][0]] == "grey"
    differs = BY_ID["differs-layer"].claims[0].text
    assert names[trust.DIFFERS_COLORS[trust.DIFFERS][0]] in differs and names[trust.DIFFERS_COLORS[trust.DIFFERS_WATER][0]] in differs


def test_the_pixel_note_matches_the_grid_the_pixel_area_and_the_sieve():
    resolution = _constant("backend/app/services/optical/grid.py", "RES_M")
    assert resolution == 10.0 and indices.PIXEL_KM2 == pytest.approx(1e-4)
    text = _text("pixel-10m")
    assert f"{resolution:.0f} m by {resolution:.0f} m" in text and "100 m² or 0.0001 km²" in text and "100 pixels make one hectare" in text
    sieve_px = _default("training/optical_phase0/raikou_phase0/bundle.py", "sieve_px")
    assert sieve_px * resolution * resolution == 400 and "regions smaller than about 400 m²" in text
    assert "regions smaller than about 400 m2" in " ".join(fx.record()["limitations"])  # the record says the same


def test_the_clear_pixel_note_lists_the_scl_values_the_pipeline_excludes():
    invalid = _constant("backend/app/services/optical/process_api.py", "SCL_INVALID")
    listed = ", ".join(str(v) for v in invalid[:-1]) + f" or {invalid[-1]}"
    claim = BY_ID["l2a-scl"].claims[3].text
    assert f"SCL value is {listed}" in claim
    kept_but_suspect = {2, 7}
    assert kept_but_suspect.isdisjoint(invalid) and f"it does not exclude 2 (cast shadows) or 7 (unclassified)" in claim
    bands = _constant("backend/app/services/optical/process_api.py", "S2_BANDS")
    assert bands[0] == "B02" and "blue band (B02)" in claim  # the pipeline's second condition is "the first band is above zero"


def test_the_index_notes_use_the_formulas_the_tables_compute():
    for key, entry_id in (("ndvi", "ndvi"), ("mndwi", "mndwi"), ("ndbi", "ndbi")):
        a, b = indices.INDICES[key]
        assert f"({a} − {b}) / ({a} + {b})" in _text(entry_id), key


def test_the_mapped_area_note_says_what_the_area_tool_says():
    from app.services.optical import zonal

    assert "not error-adjusted" in zonal.AREA_NOTE and "Olofsson et al., 2014" in zonal.AREA_NOTE
    assert "not error-adjusted estimates" in _text("mapped-area")


# --------------------------------------------------------------------------
# Lookup: the golden table is the contract
# --------------------------------------------------------------------------


@pytest.mark.parametrize("case", GOLDEN["answers"], ids=lambda c: c["q"])
def test_a_knowledge_question_gets_its_note_first(case):
    hit = learn_question(case["q"])

    assert hit is not None and hit.entry.id == case["entry"], [h.entry.id for h in corpus().ranked(case["q"])]
    assert chat.classify_optical_query(case["q"]) == "learn"


@pytest.mark.parametrize("case", GOLDEN["leave_alone"], ids=lambda c: c["q"])
def test_a_question_that_is_not_for_a_note_is_left_to_the_intents_that_exist(case):
    assert learn_question(case["q"]) is None, case["why"]
    got = chat.classify_optical_query(case["q"])
    assert got != "learn" and got == (case["intent"] or "general"), case["why"]


def test_every_existing_routing_question_still_goes_where_it_went():
    # The 24-question table of test_optical_chat and the golden table of the chat both stay as they were,
    # except for the questions that are knowledge questions and are now answered from a note.
    moved = {"What is WorldCover?"}
    chat_golden = json.loads((Path(__file__).parent / "data" / "optical_chat_golden.json").read_text(encoding="utf-8"))
    for case in chat_golden["cases"]:
        if case["q"] in moved or case["intent"].startswith("refuse_"):
            continue
        assert (chat.classify_optical_query(case["q"]) == "learn") is (case["intent"] == "learn"), case["q"]


def test_generic_words_alone_name_no_note():
    for question in ("What is the map?", "What is a class?", "What is an area?", "What is the run?", "What is this?"):
        assert learn_question(question) is None, question
    assert content_tokens("What does the score mean?") == ["score"]


# --------------------------------------------------------------------------
# Answers
# --------------------------------------------------------------------------


def _answer(question: str):
    return compose_learn_answer(question, scene_id=fx.SCENE_ID)


def test_an_answer_gives_the_notes_sentences_numbers_its_source_and_says_whose_accuracy_it_is():
    reply = _answer("How accurate is WorldCover 2021?")
    lines = reply.text.splitlines()

    assert reply.mode == "optical_learn"
    assert lines[0] == (
        "WorldCover's own validation report gives the 2021 map a global overall accuracy of 76.7 ± 0.5%, measured against reference samples. [1]"
    )
    assert "- " not in reply.text.split("That is WorldCover's accuracy")[0]
    assert "That is WorldCover's accuracy against independent reference samples. It is not the accuracy of Raikou's map, whose scores are agreement with WorldCover-derived labels." in lines
    assert lines[-1] == (
        "You could also ask: “How accurate is WorldCover for each class?” “Is agreement the same as accuracy?” “How was WorldCover validated?”"
    )
    (citation,) = reply.citations
    assert citation["source_type"] == "reference_doc" and citation["source_id"] == "corpus:wc-pvr"
    assert citation["provenance"]["url"].endswith("WorldCover_PVR_V2.0.pdf") and citation["provenance"]["verified_on"] == "2026-11-19"
    assert "Table 3 (p. 16)" in citation["provenance"]["locators"] and "Section 3.1 (p. 15)" in citation["provenance"]["locators"]


def test_an_answer_that_rests_on_several_sources_numbers_them_in_order_of_first_use():
    reply = _answer("What is WorldCover?")
    lines = reply.text.splitlines()

    assert [c["provenance"]["label"] for c in reply.citations] == [
        "ESA WorldCover 10 m 2021 v200 (Zenodo record)",
        "ESA WorldCover Product User Manual, version 2.0",
        "Raikou's own code and release record",
    ]
    assert lines[0].endswith("[1][2]") and lines[1].endswith("[1][2]") and lines[2].endswith("[3]")
    assert reply.citations[0]["provenance"]["license"] == "CC BY 4.0" and reply.citations[2]["provenance"]["url"] is None


def test_the_per_class_figures_are_a_list_and_each_line_cites_the_table():
    lines = _answer("How accurate is WorldCover for each class?").text.splitlines()
    bullets = [line for line in lines if line.startswith("- ")]

    assert len(bullets) == 8
    assert bullets[3] == "- Cropland: user's 80.6%, producer's 79.3%. [1]"
    assert bullets[4] == "- Built-up: user's 65.9%, producer's 73.2%. [1]"
    assert bullets[7] == "- Herbaceous wetland: user's 30.5%, producer's 44.6%. [1]"


ALL_QUESTIONS = [(entry.id, alias) for entry in ENTRIES for alias in entry.aliases if alias.endswith("?")]


@pytest.mark.parametrize(("entry_id", "question"), ALL_QUESTIONS, ids=[f"{e}: {q}" for e, q in ALL_QUESTIONS])
def test_every_answer_is_numbered_cited_and_inside_its_notes(entry_id, question):
    entry = BY_ID[entry_id]
    reply = _answer(question)
    marks = [int(n) for n in re.findall(r"\[(\d+)\]", reply.text)]

    assert list(dict.fromkeys(marks)) == list(range(1, len(reply.citations) + 1))  # every source cited, none skipped
    assert 1 <= len(reply.citations) <= 8  # the page shows the first eight
    for claim in entry.claims:
        assert claim.text in reply.text
    allowed = {n for claim in entry.claims for n in claim.numbers} | {n for q in entry.follow_ups for n in numbers_in(q)}
    allowed |= numbers_in(entry.note or "")
    assert numbers_in(re.sub(r"\[\d+\]", " ", reply.text)) <= allowed
    assert "http" not in reply.text
    parsed = [EvidenceCitation.model_validate(c) for c in reply.citations]
    assert {c.source_type for c in parsed} == {"reference_doc"}
    assert all(1 <= len(c.why_provided) <= 500 and c.artifact_id is None for c in parsed)
    assert all(c.provenance["is_detector_evidence"] is False and c.provenance["label"] for c in parsed)
    assert all(bool(c.provenance["url"]) == (c.source_id != "corpus:raikou") for c in parsed)


def test_a_note_that_does_not_apply_says_so_rather_than_guessing():
    reply = compose_learn_answer("What is the capital of France?", scene_id=fx.SCENE_ID)

    assert reply.text == "I don't have a verified note on that." and reply.citations == []
