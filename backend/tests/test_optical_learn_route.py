"""A knowledge question on the optical chat route: answered from the reference notes, never from a model or a raster."""

from __future__ import annotations

import asyncio
import json
import re
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.api.deps import CurrentUser
from app.api.routes import evidence
from app.schemas.evidence import ChatStreamRequest, EvidenceCitation
import optical_selection_fixtures as fx

OWNER = "9d3d658e-47e0-429c-8463-c256c9e49f9b"
PROJECT = UUID("ca58d2fe-234e-4813-9d77-160bb0d190c6")
CONVERSATION = UUID("1f3a8c2e-5b7d-4e9f-8a1b-2c3d4e5f6a7b")
USER = CurrentUser(id=OWNER, role="authenticated")
OPTICAL_SCENE = {"id": fx.SCENE_ID, "name": "Land cover 2026-04-13", "status": "ready", "metadata": {"pipeline": "optical"}}
POINT = {"kind": "point", "lon": 83.2, "lat": 17.7}


@pytest.fixture
def io(monkeypatch):
    state = SimpleNamespace(record=fx.record(), reads=[], inserts=[], llm_calls=[])

    async def fake_execute(operation, detail):
        return SimpleNamespace(data=[{"id": "ev-1", "scene_id": fx.SCENE_ID, "metadata": {"record_artifact_id": fx.RECORD_ARTIFACT}}])

    async def fake_records(*, evidence_by_scene, project_id, current_user):
        return {fx.SCENE_ID: state.record} if state.record is not None else {}

    async def fake_insert(**kwargs):
        state.inserts.append(kwargs)
        return {"id": f"m{len(state.inserts)}"}

    async def fake_read(selection, *, scene_id, record, current_user):
        state.reads.append(selection)
        raise AssertionError("a knowledge question must not read the run's rasters")

    async def fake_stream(*, system, history, text_part, images):
        state.llm_calls.append(text_part["text"])
        raise AssertionError("a knowledge question must not reach the language model")

    async def fake_history(conversation_id, current_user):
        return []

    monkeypatch.setattr(evidence, "_execute", fake_execute)
    monkeypatch.setattr(evidence, "_load_scene_records", fake_records)
    monkeypatch.setattr(evidence, "_insert_message", fake_insert)
    monkeypatch.setattr(evidence, "_read_selection", fake_read)
    monkeypatch.setattr(evidence, "_conversation_history", fake_history)
    monkeypatch.setattr(evidence, "_open_grounded_stream", fake_stream)
    return state


def _ask(query: str, selection: dict | None = None) -> list[dict]:
    async def go():
        response = await evidence._stream_optical_chat(
            conversation_id=CONVERSATION, project_id=PROJECT, scene=OPTICAL_SCENE,
            request=ChatStreamRequest(query=query, selection=selection), current_user=USER,
        )
        return [json.loads(chunk) async for chunk in response.body_iterator]

    return asyncio.run(go())


def _types(events: list[dict]) -> list[str]:
    return [e["type"] for e in events]


def test_a_knowledge_question_is_answered_from_the_reference_notes(io):
    events = _ask("How accurate is WorldCover 2021?")

    assert _types(events) == ["conversation", "status", "citations", "text", "done"]
    assert events[1]["data"]["state"] == "optical_learn"
    text = events[3]["data"]
    assert text.startswith("WorldCover's own validation report gives the 2021 map a global overall accuracy of 76.7 ± 0.5%, measured against reference samples. [1]")
    assert [i["mode"] for i in io.inserts] == ["grounded", "optical_learn"]
    assert io.inserts[-1]["status_value"] == "complete" and io.inserts[-1]["content"] == text
    assert events[4]["data"] == {"status": "complete", "message_id": "m2"}
    assert io.reads == [] and io.llm_calls == []


def test_the_sources_streamed_are_the_ones_saved_and_each_can_be_opened(io):
    events = _ask("What licence is WorldCover under?")

    streamed = events[2]["data"]
    assert streamed == io.inserts[-1]["citations"]
    parsed = [EvidenceCitation.model_validate(c) for c in streamed]
    assert [c.source_type for c in parsed] == ["reference_doc"] * len(parsed) and len(parsed) == 3
    assert all(c.scene_id == UUID(fx.SCENE_ID) and str(c.source_id).startswith("corpus:") for c in parsed)
    assert all(c.provenance["is_detector_evidence"] is False and c.provenance["verified_on"] for c in parsed)
    assert all(c.provenance["url"].startswith("https://") for c in parsed)
    assert [c.provenance["license"] for c in parsed][0] == "CC BY 4.0"


@pytest.mark.parametrize("question", ["What does NDVI mean?", "How accurate is WorldCover 2021?", "What licence is WorldCover under?", "How do I read the weak spots layer?"])
def test_every_marker_in_the_text_points_at_a_source_that_was_sent(io, question):
    events = _ask(question)

    markers = {int(n) for n in re.findall(r"\[(\d+)\]", events[3]["data"])}
    assert markers and markers == set(range(1, len(events[2]["data"]) + 1))


def test_a_knowledge_question_needs_no_record_of_the_run(io):
    io.record = None

    events = _ask("What does NDVI mean?")

    assert events[1]["data"]["state"] == "optical_learn" and io.inserts[-1]["mode"] == "optical_learn"
    assert events[3]["data"].startswith("NDVI, the normalised difference vegetation index")


def test_a_selection_on_the_map_does_not_turn_a_knowledge_question_into_a_question_about_the_spot(io):
    events = _ask("What does NDVI mean?", POINT)

    assert io.inserts[-1]["mode"] == "optical_learn" and io.reads == []
    assert "At the spot you selected" not in events[3]["data"]


@pytest.mark.parametrize(
    ("question", "mode"),
    [
        ("How accurate is this map?", "optical_record_trust"),
        ("How much of each class is there?", "optical_record_area"),
        ("How does the map compare with WorldCover 2021?", "optical_record_change"),  # the intent that reports differences from WorldCover
    ],
)
def test_a_question_about_this_run_is_still_answered_from_its_record(io, question, mode):
    events = _ask(question)

    assert io.inserts[-1]["mode"] == mode and events[1]["data"]["state"] == "optical_record"
    assert [c["source_type"] for c in events[2]["data"]][0] == "metadata"


def test_a_refusal_still_wins_over_a_question_that_is_shaped_like_a_knowledge_question(io):
    events = _ask("What is the military base near here?")

    assert io.inserts[-1]["mode"] == "optical_refusal"
    assert "reference_doc" not in json.dumps(events)


# --------------------------------------------------------------------------
# How to credit and cite the map: the same sources, numbered, from the run's record
# --------------------------------------------------------------------------


def test_a_question_about_citing_the_map_is_answered_from_the_citation_block_with_numbered_sources(io):
    events = _ask("How do I cite this map?")

    assert _types(events) == ["conversation", "status", "citations", "text", "done"]
    assert events[1]["data"]["state"] == "optical_record"
    text, streamed = events[3]["data"], events[2]["data"]
    assert text.startswith("Put these lines on a figure or map made from this run:\n- Contains modified Copernicus Sentinel data 2026 [1]")
    assert streamed == io.inserts[-1]["citations"] and io.inserts[-1]["mode"] == "optical_record_cite" and io.inserts[-1]["content"] == text
    parsed = [EvidenceCitation.model_validate(c) for c in streamed]
    assert {c.source_type for c in parsed} == {"reference_doc"} and len(parsed) == 7
    assert {int(n) for n in re.findall(r"\[(\d+)\]", text)} == set(range(1, len(parsed) + 1))
    assert io.reads == [] and io.llm_calls == []


def test_a_citation_question_is_about_the_run_whatever_is_selected(io):
    events = _ask("How do I cite this map?", POINT)

    assert io.inserts[-1]["mode"] == "optical_record_cite" and io.reads == []
    assert "At the spot you selected" not in events[3]["data"]


def test_a_citation_question_needs_the_record_for_the_years_and_says_so_without_it(io):
    io.record = None

    events = _ask("How do I cite this map?")

    assert events[1]["data"]["state"] == "empty" and io.inserts[-1]["mode"] == "optical_insufficient"
    assert "reference_doc" not in json.dumps(events) and io.llm_calls == []
