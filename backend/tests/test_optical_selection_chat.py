"""Chat about a selection on an optical map: routing, wording, numbered evidence and failures."""

from __future__ import annotations

import json
from pathlib import Path
import re

from pydantic import ValidationError
import pytest

from app.schemas.evidence import ChatStreamRequest, EvidenceCitation
from app.services.optical import probe
from app.services.processing import optical_chat as chat
from app.services.processing import optical_selection_chat as sel
import optical_selection_fixtures as fx

GOLDEN = json.loads((Path(__file__).parent / "data" / "optical_chat_golden.json").read_text(encoding="utf-8"))
REFUSALS = [case["q"] for case in GOLDEN["cases"] if case["intent"].startswith("refuse_")]


# --------------------------------------------------------------------------
# Routing: the golden table is the contract
# --------------------------------------------------------------------------


@pytest.mark.parametrize("case", GOLDEN["cases"], ids=lambda c: f"{c['selection']}:{c['q']}")
def test_questions_are_answered_from_where_the_golden_table_says(case):
    route = sel.route_question(case["q"], case["selection"])

    assert (route.scope, route.intent) == (case["scope"], case["intent"])
    if case["scope"] == "selection":
        assert route.focus == case["focus"]
    assert route.benchmark is case.get("benchmark", False)
    assert route.hint_area is case.get("hint_area", False)
    assert route.why is case.get("why", False)


@pytest.mark.parametrize("kind", ["point", "area", "run"])
def test_every_suggested_question_is_answered_without_the_language_model(kind):
    for question in GOLDEN["suggestions"][kind]:
        route = sel.route_question(question, None if kind == "run" else kind)
        if kind == "run":
            assert route.intent != "general", question  # a record answer, not the fallback
        else:
            assert route.scope == "selection", question  # composed from what the rasters say at the selection


@pytest.mark.parametrize("question", REFUSALS)
def test_a_refusal_never_depends_on_what_is_selected(question):
    routes = {sel.route_question(question, selection) for selection in (None, "point", "area")}

    assert len(routes) == 1
    assert next(iter(routes)).scope == "run" and next(iter(routes)).intent.startswith("refuse_")


def test_modes_name_the_path_and_the_database_knows_them():
    assert sel.route_mode(sel.Route("selection", "area"), "point") == "optical_selection_point"
    assert sel.route_mode(sel.Route("selection", "trust"), "area") == "optical_selection_area"
    assert sel.route_mode(sel.Route("run", "area"), "point") == "optical_record_area"
    assert sel.route_mode(sel.Route("run", "general"), "area") == "optical_grounded"
    assert {"optical_selection_point", "optical_selection_area", "optical_selection_unavailable"} <= set(chat.MESSAGE_MODES)


# --------------------------------------------------------------------------
# The request carries the selection, checked like the page's own tools check theirs
# --------------------------------------------------------------------------


def test_the_request_takes_a_spot_or_an_outline_or_neither():
    point = ChatStreamRequest(query="What is here?", selection={"kind": "point", "lon": 83.2, "lat": 17.7})
    area = ChatStreamRequest(query="What is here?", selection={"kind": "area", "polygon": [[83.2, 17.7], [83.3, 17.7], [83.3, 17.8]]})

    assert (point.selection.kind, point.selection.lon, point.selection.lat) == ("point", 83.2, 17.7)
    assert area.selection.kind == "area" and area.selection.polygon[1] == (83.3, 17.7)
    assert ChatStreamRequest(query="What is here?").selection is None


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "point", "lon": 83.2, "lat": 95},
        {"kind": "point", "lon": 83.2},
        {"kind": "point", "lon": 83.2, "lat": 17.7, "depth": 1},
        {"kind": "area", "polygon": [[1, 2], [3, 4]]},
        {"kind": "area", "polygon": [[1, 2], [3, 4], [5, 99]]},
        {"kind": "area", "polygon": [[float("nan"), 2], [3, 4], [5, 6]]},
        {"kind": "line", "lon": 1, "lat": 2},
        {"lon": 83.2, "lat": 17.7},
    ],
)
def test_a_selection_that_the_tools_would_refuse_is_refused(bad):
    with pytest.raises(ValidationError):
        ChatStreamRequest(query="What is here?", selection=bad)


# --------------------------------------------------------------------------
# A spot
# --------------------------------------------------------------------------


def _reply(question: str, kind: str, facts: dict | None = None, rec: dict | None = None):
    rec = rec or fx.record()
    if facts is None:
        facts = fx.point_facts(rec) if kind == "point" else fx.zone_facts(rec)
    route = sel.route_question(question, kind)
    assert route.scope == "selection", question
    selection = fx.POINT_SELECTION if kind == "point" else fx.AREA_SELECTION
    return sel.compose_selection_answer(
        route, rec, facts, selection=selection, scene_id=fx.SCENE_ID, record_artifact_id=fx.RECORD_ARTIFACT
    )


def test_a_spot_answer_says_what_it_is_about_and_what_the_map_says_there():
    reply = _reply("What is at this spot?", "point")
    lines = reply.text.splitlines()

    assert reply.mode == "optical_selection_point"
    assert lines[0] == "At the spot you selected (17.7000° N, 83.2000° E), the map says Forest & natural vegetation. [1]"
    assert lines[1] == (
        "The model's score for it is 87%: calibrated agreement with WorldCover-2021-derived labels, not field-verified accuracy. [1]"
    )
    assert lines[2] == "Class probabilities there: Forest & natural vegetation 87%, Barren / wasteland 4%, Water bodies & wetlands 4%. [1]"
    assert lines[3] == "ESA WorldCover 2021 also says Forest & natural vegetation here, so the two maps agree at this spot. [1][2]"
    assert lines[4] == "On 2026-04-13 (used by the model) the pixel was clear: NDVI 0.67, MNDWI -0.33, NDBI -0.25. [3]"
    assert lines[5] == (
        "On 2026-02-01 (not used by the model: too cloudy) the pixel was not clear (cloud, high probability), "
        "so there are no spectral indices for it. [4]"
    )
    # The score sentence already says "not field-verified accuracy", so the record's caveat is not repeated.
    assert lines[6:] == ["", "Keep in mind:", "- Index values describe the image on that date at this pixel; they are not field measurements."]
    assert [c["provenance"]["label"] for c in reply.citations] == [
        "Map, score and class probabilities at your spot",
        "WorldCover 2021 at your spot",
        "Sentinel-2 L2A, 2026-04-13, at your spot",
        "Sentinel-2 L2A, 2026-02-01, at your spot",
    ]


def test_the_scope_line_comes_first_whatever_the_question_leads_with():
    for question, second in (
        ("Does WorldCover agree here?", "ESA WorldCover 2021 also says"),
        ("What are the NDVI, MNDWI and NDBI here?", "On 2026-04-13"),
    ):
        lines = _reply(question, "point").text.splitlines()
        assert lines[0].startswith("At the spot you selected"), question
        assert lines[1].startswith(second), question


def test_a_spot_where_the_map_was_sieved_and_worldcover_differs_in_water():
    facts = fx.point_facts(landcover=1, probabilities=[10, 5, 80, 3, 2], worldcover=5)
    text = _reply("Does WorldCover agree here?", "point", facts).text

    assert "The model's own top class there is Forest & natural vegetation, with a score of 87%" in text
    assert "The map shows Built-up instead because regions smaller than about 400 m² are merged into their neighbours." in text
    assert "ESA WorldCover 2021 says Water bodies & wetlands here, while this map says Built-up: the two maps differ at this spot." in text
    assert "A difference mixes real change with errors in both maps" in text
    assert "floods seasonally" in text  # the water caveat travels with a water class


def test_a_pixel_with_no_clear_observation_has_no_class_and_no_score():
    facts = fx.point_facts(
        landcover=0, confidence=None, probabilities=[255] * 5, worldcover=0, dates={0: probe.DateValues(scl=0, clear=False)}
    )
    text = _reply("What is at this spot?", "point", facts).text

    assert text.splitlines()[0].startswith("At the spot you selected (17.7000° N, 83.2000° E), the map has no class")
    assert "score" not in text and "WorldCover 2021 says" not in text


def test_what_could_not_be_read_is_said_in_plain_words():
    facts = fx.point_facts(
        confidence=None, probabilities=None, dates={}, read=["landcover"],
        unread={"confidence": "missing", "probabilities": "missing", "source:0": "missing", "worldcover": "unreadable"}, worldcover=None,
    )
    reply = _reply("What is at this spot?", "point", facts)

    assert "score" not in reply.text.split("Keep in mind")[0]
    assert "This run has no per-pixel confidence map. Reprocess it" in reply.text
    assert "WorldCover 2021 reference could not be read just now." in reply.text
    assert [c["provenance"]["rasters"] for c in reply.citations if c["source_type"] == "raster_query"] == [["Land-cover map"]]


def test_a_trust_question_adds_the_benchmark_and_says_it_is_not_about_this_spot():
    text = _reply("Is this reliable?", "point").text

    assert (
        "On held-out Indian tiles the model agrees with WorldCover-2021-derived labels on 85.9% of pixels "
        "(single-date benchmark; mean IoU 0.64), not field-verified accuracy. That is a benchmark over many tiles, not a measure of this spot."
    ) in text
    assert "Run record" in [c["provenance"]["label"] for c in _reply("Is this reliable?", "point").citations]


def test_an_area_question_asked_of_one_pixel_points_to_the_area_tool():
    text = _reply("How much forest is here?", "point").text

    assert "A single 10 m pixel has no area. To measure how much of each class there is, use “Measure an area” on the map and ask again." in text


def test_a_why_question_says_the_data_cannot_say_why_the_model_decided():
    assert "I can show what the stored data says here, not why the model decided." in _reply("How was this spot classified?", "point").text


def test_a_change_question_is_answered_as_agreement_not_change_detection():
    text = _reply("How much forest was lost since 2021?", "point").text

    assert "a reference map: it shows where the two agree or differ, not change detection." in text
    assert "lost" not in text.lower()


# --------------------------------------------------------------------------
# An outlined area
# --------------------------------------------------------------------------


def test_an_area_answer_says_what_it_is_about_and_lists_the_classes_by_share():
    reply = _reply("What covers this area?", "area")
    lines = reply.text.splitlines()

    assert reply.mode == "optical_selection_area"
    assert lines[0] == "In the area you outlined (4 corners; 2.31 km² inside this run), 99% has a clear observation and is mapped. [1]"
    assert lines[1] == "- Forest & natural vegetation: 54.8% of the mapped area (1.25 km²; mean score 88%) [1]"
    assert lines[2] == "- Built-up: 37.5% of the mapped area (85.4 ha; mean score 88%) [1]"
    assert "The largest class is Forest & natural vegetation. [1]" in lines
    assert "The two maps agree on 85.9% of the 2.20 km² they both cover. [1][2]" in lines
    assert "Ask about NDVI, MNDWI or NDBI to see the index values for this area." in lines
    # Mapped area, as the tool says, and the record's agreement caveat (the record is cited for it).
    keep = lines[lines.index("Keep in mind:") + 1:]
    assert keep[0].startswith("- Areas count 10 m map pixels") and "Olofsson et al., 2014" in keep[0]
    assert keep[1].endswith("not field-verified accuracy. [3]")


def test_an_agreement_question_about_an_area_lists_the_largest_differences():
    lines = _reply("How much of it agrees with WorldCover 2021?", "area").text.splitlines()

    assert lines[1] == "The two maps agree on 85.9% of the 2.20 km² they both cover. [1][2]"
    assert "- WorldCover 2021 says Agriculture, this map says Built-up: 21.0 ha [1][2]" in lines
    assert "- WorldCover 2021 says Forest & natural vegetation, this map says Agriculture: 5.0 ha [1][2]" in lines
    assert any("not change detection" in line for line in lines)


def test_an_index_question_about_an_area_gives_class_medians_per_date():
    lines = _reply("What are the typical NDVI, MNDWI and NDBI here?", "area").text.splitlines()

    assert lines[0].startswith("In the area you outlined") and lines[0].endswith("[1]")
    assert lines[1] == "On 2026-04-13 (used by the model), median index values over the clear pixels of each class: [2]"
    assert lines[2] == "- Forest & natural vegetation: NDVI 0.61, MNDWI -0.40, NDBI -0.10 (1.20 km² clear) [2]"
    assert lines[3] == "- Built-up: NDVI 0.18, MNDWI -0.12, NDBI 0.04 (80.0 ha clear) [2]"


def test_an_outline_with_nothing_mapped_has_no_classes_to_report():
    text = _reply("What covers this area?", "area", fx.zone_facts(mapped=False)).text

    assert "no pixel has a clear observation, so there is no map class to report." in text
    assert "- " not in text.split("Keep in mind")[0]


def test_an_area_without_the_reference_says_so_and_skips_the_agreement():
    text = _reply("How much of it agrees with WorldCover 2021?", "area", fx.zone_facts(reference=False)).text

    assert "The two maps agree" not in text
    assert "The WorldCover 2021 reference is not stored for this run." in text


# --------------------------------------------------------------------------
# Evidence: every sentence names what it came from, and the answer stays inside the facts
# --------------------------------------------------------------------------


def _every_answer():
    """Replies over spots and areas, over the ways a pixel or an outline can come out, and over the questions."""
    rec = fx.record()
    spots = {
        "clear": fx.point_facts(rec),
        "sieved water": fx.point_facts(rec, landcover=1, probabilities=[10, 5, 80, 3, 2], worldcover=5),
        "no data": fx.point_facts(rec, landcover=0, confidence=None, probabilities=[255] * 5, worldcover=0, dates={0: probe.DateValues(scl=0, clear=False)}),
        "unreadable": fx.point_facts(rec, confidence=None, probabilities=None, dates={}, read=["landcover"], unread={"confidence": "unreadable", "source:0": "missing"}, worldcover=None),
    }
    areas = {"full": fx.zone_facts(rec), "no reference": fx.zone_facts(rec, reference=False), "nothing mapped": fx.zone_facts(rec, mapped=False)}
    questions = {
        "point": ["What is at this spot?", "Does WorldCover agree here?", "What are the NDVI, MNDWI and NDBI here?", "Is this reliable?",
                  "How much forest is here?", "How was this spot classified?", "How much forest was lost since 2021?", "Was this spot cloudy?"],
        "area": ["What covers this area?", "How much of it agrees with WorldCover 2021?", "What are the typical NDVI, MNDWI and NDBI here?",
                 "How accurate is this?", "Describe the area I drew", "How much forest was lost since 2021?"],
    }
    for label, facts in spots.items():
        for question in questions["point"]:
            yield f"point/{label}/{question}", _reply(question, "point", facts, rec), facts, rec, fx.POINT_SELECTION
    for label, facts in areas.items():
        for question in questions["area"]:
            yield f"area/{label}/{question}", _reply(question, "area", facts, rec), facts, rec, fx.AREA_SELECTION


EVERY = list(_every_answer())


@pytest.mark.parametrize(("label", "reply", "facts", "rec", "selection"), EVERY, ids=[e[0] for e in EVERY])
def test_markers_number_the_citations_in_order_of_first_use(label, reply, facts, rec, selection):
    marks = [int(n) for n in re.findall(r"\[(\d+)\]", reply.text)]
    first_seen = list(dict.fromkeys(marks))

    assert first_seen == list(range(1, len(reply.citations) + 1)), label  # every citation is cited, none is skipped
    assert 1 <= len(reply.citations) <= 8, label  # the page shows the first eight
    assert reply.text.splitlines()[0].startswith(("At the spot you selected", "In the area you outlined")), label


@pytest.mark.parametrize(("label", "reply", "facts", "rec", "selection"), EVERY, ids=[e[0] for e in EVERY])
def test_citations_are_valid_measurements_and_can_replay_the_selection(label, reply, facts, rec, selection):
    parsed = [EvidenceCitation.model_validate(c) for c in reply.citations]

    assert {c.source_type for c in parsed} <= {"raster_query", "metadata"}, label
    queries = [c for c in parsed if c.source_type == "raster_query"]
    assert queries and all(c.provenance["is_detector_evidence"] is False for c in queries), label
    assert all(c.provenance["kind"] in ("probe", "zonal") and c.provenance["label"] for c in queries), label
    assert any(c.provenance.get("selection") == selection for c in queries), label
    assert all(1 <= len(c.why_provided) <= 500 for c in parsed), label
    assert all(c.artifact_id is None for c in queries), label
    for c in parsed:
        if c.source_type == "metadata":
            assert str(c.artifact_id) == fx.RECORD_ARTIFACT and c.provenance["label"] == "Run record", label


@pytest.mark.parametrize(("label", "reply", "facts", "rec", "selection"), EVERY, ids=[e[0] for e in EVERY])
def test_wording_never_claims_accuracy_or_change_or_objects(label, reply, facts, rec, selection):
    cleaned = reply.text.lower().replace("not field-verified accuracy", "")

    assert "accuracy" not in cleaned and "accurate" not in cleaned, label
    assert "change detected" not in cleaned and "has changed" not in cleaned and "have changed" not in cleaned, label
    assert not re.search(r"\b(?:ships?|vessels?|vehicles?|buildings?|houses?)\b", cleaned), label
    assert "http" not in cleaned and "s3://" not in cleaned and "storage_key" not in cleaned, label


_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    return {m.group(0).replace(",", "") for m in _NUMBER.finditer(re.sub(r"\[\d+\]", " ", text))}


def _allowed_numbers(facts: dict, rec: dict, selection: dict) -> set[str]:
    # What the product copy states everywhere: the 10 m pixel, the 400 m2 sieve, the reference year, the citation year.
    allowed = {"10", "400", "2021", "2014"}

    def walk(value) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float)):
            for scaled in (abs(value), abs(value) * 100):  # areas are also given in hectares, ratios as percentages
                for digits in range(5):
                    allowed.add(f"{scaled:.{digits}f}")
        elif isinstance(value, str):
            allowed.update(_numbers(value))
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)

    for source in (facts, rec.get("limitations"), (rec.get("lulc") or {}).get("evaluation"), selection):
        walk(source)
    return allowed


@pytest.mark.parametrize(("label", "reply", "facts", "rec", "selection"), EVERY, ids=[e[0] for e in EVERY])
def test_every_number_in_an_answer_comes_from_the_facts(label, reply, facts, rec, selection):
    unsupported = _numbers(reply.text) - _allowed_numbers(facts, rec, selection)

    assert not unsupported, (label, sorted(unsupported))


def test_a_sentence_cannot_cite_evidence_nobody_registered():
    draft = sel._Draft({"a": {"id": "x", "label": "A", "why": "w", "provenance": {}}})

    draft.add("fine", "a")
    with pytest.raises(KeyError):
        draft.add("not fine", "b")


# --------------------------------------------------------------------------
# When the selection cannot be read
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "detail", "expected"),
    [
        (422, "That spot is outside this run's area.", "That spot is outside this run's area. Choose a spot or outline inside the run, or ask about the whole run."),
        (409, "This run's land-cover map is not stored, so there is nothing to inspect.", "This run's land-cover map is not stored, so there is nothing to inspect. Questions about the whole run still work."),
        (503, "A stored raster could not be read.", None),
        (None, None, None),
    ],
)
def test_a_selection_that_cannot_be_read_gets_a_plain_account(status, detail, expected):
    reply = sel.compose_selection_failure(status, detail)

    assert reply.mode == "optical_selection_unavailable" and reply.citations == []
    if expected:
        assert reply.text == expected
    else:
        assert reply.text.startswith("I couldn't read this run's stored rasters just now") and "Questions about the whole run still work." in reply.text
