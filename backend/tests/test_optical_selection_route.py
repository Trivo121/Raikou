"""The selection branch of POST /conversations/{id}/stream for an optical run, with its I/O replaced by fakes."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.api.deps import CurrentUser
from app.api.routes import evidence
from app.schemas.evidence import ChatStreamRequest, EvidenceCitation
from app.services.optical import probe
import optical_selection_fixtures as fx

OWNER = "9d3d658e-47e0-429c-8463-c256c9e49f9b"
PROJECT = UUID("ca58d2fe-234e-4813-9d77-160bb0d190c6")
CONVERSATION = UUID("1f3a8c2e-5b7d-4e9f-8a1b-2c3d4e5f6a7b")
USER = CurrentUser(id=OWNER, role="authenticated")
OPTICAL_SCENE = {"id": fx.SCENE_ID, "name": "Land cover 2026-04-13", "status": "ready", "metadata": {"pipeline": "optical"}}
POINT = {"kind": "point", "lon": 83.2, "lat": 17.7}
AREA = {"kind": "area", "polygon": [[83.2, 17.7], [83.22, 17.7], [83.22, 17.72], [83.2, 17.72]]}


@pytest.fixture
def io(monkeypatch):
    state = SimpleNamespace(
        record=fx.record(), point=fx.point_facts(), area=fx.zone_facts(), reads=[], read_error=None, inserts=[], llm_calls=[]
    )

    async def fake_execute(operation, detail):
        return SimpleNamespace(data=[{"id": "ev-1", "scene_id": fx.SCENE_ID, "metadata": {"record_artifact_id": fx.RECORD_ARTIFACT}}])

    async def fake_records(*, evidence_by_scene, project_id, current_user):
        return {fx.SCENE_ID: state.record} if state.record is not None else {}

    async def fake_insert(**kwargs):
        state.inserts.append(kwargs)
        return {"id": f"m{len(state.inserts)}"}

    async def fake_read(selection, *, scene_id, record, current_user):
        state.reads.append(selection)
        if state.read_error is not None:
            raise state.read_error
        return state.point if selection.kind == "point" else state.area

    async def fake_stream(*, system, history, text_part, images):
        state.llm_calls.append(text_part["text"])
        raise AssertionError("a question about a selection must not reach the language model")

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


def test_a_question_about_a_spot_is_answered_from_what_the_rasters_say_there(io):
    events = _ask("What is at this spot?", POINT)

    assert _types(events) == ["conversation", "status", "status", "citations", "text", "done"]
    assert events[2]["data"]["state"] == "optical_selection"
    assert [selection.kind for selection in io.reads] == ["point"]
    assert (io.reads[0].lon, io.reads[0].lat) == (83.2, 17.7)
    text = events[4]["data"]
    assert text.startswith("At the spot you selected (17.7000° N, 83.2000° E), the map says Forest & natural vegetation. [1]")
    assert [i["mode"] for i in io.inserts] == ["grounded", "optical_selection_point"]
    assert io.inserts[-1]["status_value"] == "complete" and io.inserts[-1]["content"] == text
    assert io.llm_calls == []


def test_the_citations_streamed_are_the_ones_saved_and_name_the_selection(io):
    events = _ask("What is at this spot?", POINT)

    streamed = events[3]["data"]
    assert streamed == io.inserts[-1]["citations"]
    assert [c["source_type"] for c in streamed] == ["raster_query"] * 4
    parsed = [EvidenceCitation.model_validate(c) for c in streamed]
    assert parsed[0].provenance["selection"] == POINT and parsed[0].provenance["kind"] == "probe"
    assert all(c.provenance["is_detector_evidence"] is False for c in parsed)


def test_a_question_about_an_outlined_area_is_answered_from_the_area_tool(io):
    events = _ask("What covers this area?", AREA)

    assert [selection.kind for selection in io.reads] == ["area"]
    assert io.reads[0].polygon[0] == (83.2, 17.7)
    assert events[4]["data"].startswith("In the area you outlined (4 corners; 2.31 km² inside this run)")
    assert io.inserts[-1]["mode"] == "optical_selection_area"
    assert io.llm_calls == []


@pytest.mark.parametrize(
    ("question", "mode"),
    [
        ("How was this map made?", "optical_record_method"),
        ("Find areas similar to this spot", "optical_record_similarity"),
        ("How much water is in the whole map?", "optical_record_area"),
    ],
)
def test_a_run_level_question_is_answered_from_the_record_even_with_a_selection(io, question, mode):
    events = _ask(question, POINT)

    assert io.reads == []
    assert io.inserts[-1]["mode"] == mode
    assert _types(events) == ["conversation", "status", "citations", "text", "done"]
    assert [c["source_type"] for c in events[2]["data"]][0] == "metadata"


def test_a_refusal_is_a_refusal_with_a_selection_too_and_reads_nothing(io):
    events = _ask("Is there a military base here?", POINT)

    assert io.reads == []
    assert io.inserts[-1]["mode"] == "optical_refusal"
    assert [c["source_type"] for c in events[2]["data"]] == ["metadata"]


@pytest.mark.parametrize("selection", [POINT, AREA])
def test_a_selection_that_cannot_be_read_gets_a_plain_account_and_is_saved(io, selection):
    io.read_error = probe.ProbeError(422, "That spot is outside this run's area.")

    events = _ask("What is here?", selection)

    assert _types(events)[-3:] == ["citations", "text", "done"]
    assert events[-3]["data"] == []
    assert events[-2]["data"].startswith("That spot is outside this run's area. Choose a spot or outline inside the run")
    assert io.inserts[-1]["mode"] == "optical_selection_unavailable" and io.inserts[-1]["status_value"] == "complete"
    assert events[-1]["data"]["status"] == "complete"


def test_an_unexpected_failure_reading_the_selection_never_leaks_its_detail(io):
    io.read_error = RuntimeError("s3://private-bucket/key: AccessDenied")

    events = _ask("What is here?", POINT)

    text = events[-2]["data"]
    assert text.startswith("I couldn't read this run's stored rasters just now")
    assert "private-bucket" not in text and "AccessDenied" not in json.dumps(io.inserts[-1], default=str)
    assert io.inserts[-1]["mode"] == "optical_selection_unavailable"


def test_a_run_without_a_record_has_nothing_to_read_a_selection_against(io):
    io.record = None

    events = _ask("What is at this spot?", POINT)

    assert io.reads == [] and events[1]["data"]["state"] == "empty"
    assert io.inserts[-1]["mode"] == "optical_insufficient"


def test_the_stream_route_hands_the_selection_to_the_optical_branch(monkeypatch):
    calls = []

    async def scope(*, conversation_id, requested_scene_id, current_user):
        return {}, PROJECT, UUID(fx.SCENE_ID)

    async def scenes(*, project_id, selected_scene_id, filters, current_user):
        return [OPTICAL_SCENE]

    async def optical_branch(**kwargs):
        calls.append(kwargs)
        return "optical-response"

    monkeypatch.setattr(evidence, "_authorized_conversation_scope", scope)
    monkeypatch.setattr(evidence, "_owned_search_scenes", scenes)
    monkeypatch.setattr(evidence, "_stream_optical_chat", optical_branch)

    result = asyncio.run(
        evidence.stream_grounded_chat(CONVERSATION, ChatStreamRequest(query="What is here?", selection=POINT), USER)
    )

    assert result == "optical-response"
    assert calls[0]["request"].selection.kind == "point"


# --------------------------------------------------------------------------
# _read_selection: the readers it calls, and nothing but the caller's own artifacts
# --------------------------------------------------------------------------


@pytest.fixture
def reader(monkeypatch):
    record = fx.record()
    record["scene"]["grid"] = {"epsg": 32644, "x0": 500000.0, "y_top": 1960000.0, "width": 100, "height": 100, "res": 10.0}
    rows = [
        {"id": "a1", "logical_key": "k", "storage_key": "s/k", "size_bytes": 5},
        {"id": "a2", "logical_key": "source:s2-subset-t0:v1", "storage_key": "s/t0", "size_bytes": 5},
    ]
    state = SimpleNamespace(record=record, rows=rows, calls=[], filters=[])

    class _Query:
        def __init__(self) -> None:
            self.chain = []

        def __getattr__(self, name):
            def call(*args):
                self.chain.append((name, args))
                return self

            return call

    class _Supabase:
        def table(self, name):
            query = _Query()
            state.filters.append((name, query))
            return query

    def fake_probe(storage, rows, record, grid, lon, lat):
        state.calls.append(("probe", storage, rows, grid.width, lon, lat))
        return {"fake": "probe"}

    def fake_measure(storage, rasters, record, grid, polygon):
        state.calls.append(("measure", storage, sorted(rasters), grid.width, polygon))
        return {"fake": "zonal"}

    async def run_execute(operation, detail):
        operation()  # builds the owner-filtered query so its filters can be inspected
        return SimpleNamespace(data=state.rows)

    monkeypatch.setattr(evidence, "_execute", run_execute)
    monkeypatch.setattr(evidence, "get_supabase", lambda: _Supabase())
    monkeypatch.setattr(evidence, "get_object_storage", lambda: "storage")
    monkeypatch.setattr(evidence.probe_service, "probe_point", fake_probe)
    monkeypatch.setattr(evidence.zonal_service, "measure", fake_measure)
    return state


def _read(selection: dict, record: dict) -> dict:
    request = ChatStreamRequest(query="What is here?", selection=selection)
    return asyncio.run(
        evidence._read_selection(request.selection, scene_id=UUID(fx.SCENE_ID), record=record, current_user=USER)
    )


def test_a_spot_is_read_by_the_inspectors_reader(reader):
    assert _read(POINT, reader.record) == {"fake": "probe"}

    (call,) = reader.calls
    assert call[0] == "probe" and call[1] == "storage" and call[3] == 100 and call[4:] == (83.2, 17.7)


def test_an_outline_is_measured_by_the_area_tools_reader(reader):
    assert _read(AREA, reader.record) == {"fake": "zonal"}

    (call,) = reader.calls
    assert call[0] == "measure" and call[1] == "storage" and call[2] == ["source:0"] and call[4][0] == (83.2, 17.7)


def test_only_the_callers_available_artifacts_of_this_run_are_listed(reader):
    _read(POINT, reader.record)

    (name, query), = reader.filters
    assert name == "scene_artifacts"
    chain = {(method, args) for method, args in query.chain if method == "eq"}
    assert ("eq", ("owner_id", OWNER)) in chain
    assert ("eq", ("scene_id", fx.SCENE_ID)) in chain
    assert ("eq", ("status", "available")) in chain


def test_a_record_without_a_usable_grid_is_a_409_not_a_crash(reader):
    reader.record["scene"]["grid"] = {"epsg": 32644}

    with pytest.raises(probe.ProbeError) as raised:
        _read(POINT, reader.record)

    assert raised.value.status == 409 and reader.calls == []
