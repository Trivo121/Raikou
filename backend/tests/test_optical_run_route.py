"""GET /optical/runs/{id}, called directly with the database and storage replaced by fakes: the run, and the citation block built from its record."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from uuid import UUID

from fastapi import HTTPException
import pytest

from app.api.deps import CurrentUser
from app.api.routes import optical as optical_routes
from app.schemas.optical import OpticalCitationRead, OpticalRunRead
from app.services.optical import citation as citation_service
from app.services.optical.artifacts import RECORD_KEY
import optical_selection_fixtures as fx

SCENE = UUID(fx.SCENE_ID)
PROJECT = UUID("ca58d2fe-234e-4813-9d77-160bb0d190c6")
USER = CurrentUser(id="9d3d658e-47e0-429c-8463-c256c9e49f9b", role="authenticated")


@pytest.fixture
def api(monkeypatch):
    state = SimpleNamespace(
        scene={"id": fx.SCENE_ID, "name": "Land cover 2026-04-13", "status": "ready", "metadata": {"pipeline": "optical"}},
        record=fx.record(),
        rows=[{"id": "a-record", "logical_key": RECORD_KEY, "storage_key": "s/record.json", "size_bytes": 4096}],
        reads=[],
    )

    async def fake_resolve(scene_id, current_user):
        return state.scene

    async def fake_run_read(scene, owner_id):
        return OpticalRunRead(scene_id=SCENE, project_id=PROJECT, name="Land cover 2026-04-13", status="ready")

    async def fake_execute(operation, detail):
        return SimpleNamespace(data=state.rows)

    class Storage:
        def read_range(self, key, start, end):
            state.reads.append(key)
            return json.dumps(state.record).encode("utf-8")

    monkeypatch.setattr(optical_routes, "resolve_owned_scene", fake_resolve)
    monkeypatch.setattr(optical_routes, "_run_read", fake_run_read)
    monkeypatch.setattr(optical_routes, "_execute", fake_execute)
    monkeypatch.setattr(optical_routes, "get_supabase", lambda: None)
    monkeypatch.setattr(optical_routes, "get_object_storage", lambda: Storage())
    return state


def _get():
    return asyncio.run(optical_routes.read_run(SCENE, USER))


def test_a_ready_run_comes_with_its_record_and_the_citation_block_built_from_it(api):
    run = _get()

    assert api.reads == ["s/record.json"] and run.record["scene"]["scene_id"] == fx.SCENE_ID
    assert isinstance(run.citation, OpticalCitationRead)
    assert [line.id for line in run.citation.credit_lines] == ["sentinel", "model", "worldcover"]
    assert run.citation.credit_lines[0].text == "Contains modified Copernicus Sentinel data 2026"
    assert run.citation.methods.startswith("Land cover was mapped at 10 m resolution from a Sentinel-2 L2A image of 13 April 2026")
    assert [ref.id for ref in run.citation.references] == ["drusch2012", "herzog2025", "tseng2026", "zanaga2022"]
    assert run.model_dump(mode="json")["citation"]["references"][0]["apa_parts"][0]["italic"] is False


def test_the_block_is_the_one_the_chat_and_the_tests_compose_from_the_same_record(api):
    assert _get().citation.model_dump() == OpticalCitationRead.model_validate(citation_service.compose(fx.record())).model_dump()


def test_a_run_whose_record_is_not_there_yet_has_no_block(api):
    api.rows = []

    run = _get()

    assert run.record is None and run.citation is None and api.reads == []


def test_a_block_that_cannot_be_composed_never_hides_the_run(api, monkeypatch):
    def broken(record):
        raise RuntimeError("a field was not what it should be")

    monkeypatch.setattr(citation_service, "compose", broken)

    run = _get()

    assert run.citation is None and run.record is not None and run.status == "ready"


def test_a_record_that_is_not_a_land_cover_record_has_no_block(api):
    api.record = {"record_type": "something else"}

    assert _get().citation is None


def test_a_scene_that_is_not_an_optical_run_is_not_found(api):
    api.scene = {**api.scene, "metadata": {"pipeline": "sar"}}

    with pytest.raises(HTTPException) as raised:
        _get()

    assert raised.value.status_code == 404
