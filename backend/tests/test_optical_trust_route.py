"""GET /optical/runs/{id}/trust, called directly with the run's storage and database replaced by fakes.

The run lookup (owner, pipeline, ready, record, grid) is shared with the probe and zonal routes and
is tested with them; here it is replaced, and what the route does with the result is what is tested.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import UUID

from fastapi import HTTPException
import numpy as np
import pytest

from app.api.deps import CurrentUser
from app.api.routes import optical as optical_routes
from app.schemas.optical import OpticalTrustResponse
from app.services.optical import probe, trust
import optical_selection_fixtures as fx

SCENE = UUID(fx.SCENE_ID)
USER = CurrentUser(id="9d3d658e-47e0-429c-8463-c256c9e49f9b", role="authenticated")
CORNERS = [[83.19, 17.77], [83.29, 17.77], [83.29, 17.67], [83.19, 17.67]]


def _result(**overrides) -> dict:
    lc = np.full((6, 6), 3, np.uint8)
    conf = np.full((6, 6), 40, np.uint8)
    wc = np.full((6, 6), 5, np.uint8)
    args = dict(lc=lc, conf=conf, wc=wc, corners=CORNERS, res=10.0, read=["landcover", "confidence", "worldcover"], unread={})
    args.update(overrides)
    return trust.compose_trust(fx.record(), **args)


@pytest.fixture
def api(monkeypatch):
    state = SimpleNamespace(loaded=[], measured=[], error=None, result=_result())
    grid = SimpleNamespace(width=6, height=6)

    async def fake_load(scene_id, current_user):
        state.loaded.append((scene_id, current_user))
        return [{"logical_key": "rows"}], fx.record(), grid

    def fake_measure(storage, rasters, record, the_grid):
        state.measured.append((storage, rasters, the_grid))
        if state.error is not None:
            raise state.error
        return state.result

    monkeypatch.setattr(optical_routes, "_load_stored_run", fake_load)
    monkeypatch.setattr(optical_routes, "get_object_storage", lambda: "storage")
    monkeypatch.setattr(probe, "find_rasters", lambda rows: {"landcover": {"name": "landcover"}})
    monkeypatch.setattr(trust, "measure", fake_measure)
    state.grid = grid
    return state


def _get():
    return asyncio.run(optical_routes.trust_layers(SCENE, USER))


def test_the_route_loads_the_callers_run_and_returns_both_layers(api):
    response = _get()

    assert isinstance(response, OpticalTrustResponse)
    assert api.loaded == [(SCENE, USER)]
    assert api.measured == [("storage", {"landcover": {"name": "landcover"}}, api.grid)]
    assert [layer.id for layer in response.layers] == ["weak_spots", "differs"]
    assert response.layers[0].image.data_url.startswith("data:image/png;base64,")
    assert response.layers[1].legend[1].label == "Differ where water is involved"
    assert response.sources == ["Land-cover map", "Confidence map", "WorldCover 2021 reference"]


def test_a_layer_that_cannot_be_drawn_is_still_a_200_that_says_why(api):
    api.result = _result(conf=None, read=["landcover", "worldcover"], unread={"confidence": "missing"})

    weak, differs = _get().layers

    assert weak.image is None and weak.unavailable == probe.MISSING_NOTES[probe.CONFIDENCE]
    assert differs.image is not None and differs.unavailable is None


@pytest.mark.parametrize("status", [409, 503])
def test_a_run_whose_class_map_cannot_be_used_is_the_status_the_reader_gave(api, status):
    api.error = probe.ProbeError(status, "This run's land-cover map is not stored, so there is nothing to check.")

    with pytest.raises(HTTPException) as raised:
        _get()

    assert (raised.value.status_code, raised.value.detail) == (status, "This run's land-cover map is not stored, so there is nothing to check.")


def test_an_unexpected_failure_is_a_503_that_leaks_nothing(api):
    api.error = RuntimeError("s3://private-bucket/key: AccessDenied")

    with pytest.raises(HTTPException) as raised:
        _get()

    assert raised.value.status_code == 503
    assert raised.value.detail == "Checking this map is temporarily unavailable."
    assert "private-bucket" not in str(raised.value.detail)


def test_the_response_models_accept_what_the_service_returns_in_every_case():
    for result in (
        _result(),
        _result(conf=None, read=["landcover"], unread={"confidence": "unreadable"}),
        _result(wc=None, read=["landcover"], unread={"worldcover": "missing"}),
        _result(conf=None, wc=None, read=["landcover"], unread={"confidence": "missing", "worldcover": "missing"}),
        _result(lc=np.zeros((6, 6), np.uint8)),
    ):
        parsed = OpticalTrustResponse(**result)
        assert parsed.model_dump()["layers"] == result["layers"]
