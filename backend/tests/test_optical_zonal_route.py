"""POST /api/v1/optical/runs/{id}/zonal through the real app, with Supabase and storage faked."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

import main
from app.api.deps import CurrentUser, get_current_user
from app.api.routes import optical as optical_routes
from app.core import middleware
from app.services.optical import zonal
from app.services.optical.artifacts import RECORD_KEY, file_key
from app.services.optical.grid import OpticalGrid, _transform
from app.services.optical.indices import BAND_INDEX, zone_index_rows
from app.services.optical.process_api import SCL_INVALID
from app.services.optical.record import build_optical_record

OWNER = str(uuid4())
SCENE_ID = str(uuid4())
SIDE = 64
GRID = OpticalGrid(epsg=32644, x0=735120.0, y_top=1962000.0, width=SIDE, height=SIDE)
CLASS_NAMES = ["Built-up", "Agriculture", "Forest & natural vegetation", "Barren / wasteland", "Water bodies & wetlands"]
NAMES = {i: n for i, n in enumerate(CLASS_NAMES, start=1)}
PX_KM2 = 1e-4


def _utm_ring(rect):
    """A [lon, lat] ring for a rectangle in the grid's UTM metres (xmin, ymin, xmax, ymax)."""
    xs = [rect[0], rect[2], rect[2], rect[0]]
    ys = [rect[3], rect[3], rect[1], rect[1]]
    lons, lats = _transform(GRID.epsg, 4326, xs, ys)
    return [list(p) for p in zip(lons, lats)]


def _pixels_rect(row0, row1, col0, col1):
    return (GRID.x0 + col0 * 10, GRID.y_top - row1 * 10, GRID.x0 + col1 * 10, GRID.y_top - row0 * 10)


def _record() -> dict:
    shares = [37.4, 2.1, 54.8, 2.6, 3.1]
    stats = [
        {
            "class_id": str(i), "class_name": name, "area_sqkm": "1.0", "area_hectares": "100.0", "share_of_mapped_%": str(share),
            "mean_score_%": "88.0", "worldcover_2021_area_sqkm": "1.0", "same_class_in_worldcover_2021_%": "80.0",
        }
        for i, (name, share) in enumerate(zip(CLASS_NAMES, shares), start=1)
    ]
    summary = {
        "grid": GRID.as_dict(), "corners_lonlat": GRID.corners_lonlat(),
        "timesteps": [{"index": 0, "sensing_start": "2026-04-13T04:52:41+00:00", "valid_fraction": 1.0}],
        "timesteps_used": [0], "run": {"valid_fraction": 0.999}, "stats": stats,
        "agreement": {"classes": CLASS_NAMES, "matrix_km2": [[1.0] * 5 for _ in range(5)]},
        "spectral_indices": [
            {"date": "2026-04-13", "used_by_model": True, "class_id": 1, "class_name": "Built-up", "clear_pixels": 10,
             "clear_area_sqkm": 0.001, "ndvi_median": 0.1, "mndwi_median": -0.1, "ndbi_median": 0.0},
        ],
        "embeddings": {}, "windows": {},
        "model": {
            "name": "Raikou OlmoEarth India LULC (5 classes)", "version": "0.1.0", "base_model": "allenai/OlmoEarth-v1_2-Base",
            "licence": "OlmoEarth Artifact License",
            "single_date": {"agreement_overall": 0.8592, "mean_iou": 0.6385, "macro_f1": 0.7384, "per_class_iou": {}},
            "seasonal_stack": {"agreement_overall": 0.872, "mean_iou": 0.6555, "macro_f1": 0.752, "per_class_iou": {}},
            "temperature": 2.1, "calibration_meaning": "calibrated agreement with WorldCover-2021-derived labels",
        },
        "artifacts": {},
    }
    return build_optical_record(scene={"id": SCENE_ID, "name": "Land cover 2026-04-13"}, acquisition=None, summary=summary)


def _write(path: Path, data: np.ndarray, dtype: str) -> None:
    with rasterio.open(
        path, "w", driver="GTiff", width=SIDE, height=SIDE, count=data.shape[0], dtype=dtype,
        crs=f"EPSG:{GRID.epsg}", transform=Affine(*GRID.transform),
    ) as dst:
        dst.write(data.astype(dtype))


class _Query:
    def __init__(self, rows, calls):
        self.rows, self.calls = rows, calls

    def select(self, *_a, **_k):
        return self

    def eq(self, column, value):
        self.calls.append((column, value))
        return self

    def in_(self, *_a, **_k):
        return self

    def execute(self):
        return SimpleNamespace(data=self.rows)


class _Supabase:
    def __init__(self, tables, calls):
        self.tables, self.calls = tables, calls

    def table(self, name):
        return _Query(self.tables.get(name, []), self.calls.setdefault(name, []))


class _Storage:
    """Signed URLs are local paths here; GDAL opens them the same way."""

    def __init__(self, files, blobs):
        self.files, self.blobs = files, blobs

    def presign_download(self, key, expires_in_seconds, **_):
        return str(self.files[key])

    def download_file(self, key, destination):
        shutil.copyfile(self.files[key], destination)

    def read_range(self, key, start, end=None):
        return self.blobs[key][start:end]


@pytest.fixture
def api(tmp_path, monkeypatch):
    rng = np.random.default_rng(21)
    lc = rng.integers(0, 6, size=(SIDE, SIDE)).astype(np.uint8)
    wc = rng.integers(0, 6, size=(SIDE, SIDE)).astype(np.uint8)
    conf = rng.integers(0, 101, size=(SIDE, SIDE)).astype(np.uint8)
    conf[lc == 0] = 255
    source = rng.integers(200, 4000, size=(13, SIDE, SIDE)).astype(np.uint16)
    source[12] = rng.choice([4, 5, 6, 8, 9, 3], size=(SIDE, SIDE))

    names = {"landcover": ("Run_landcover.tif", lc[None]), "confidence": ("Run_confidence.tif", conf[None]),
             "worldcover": ("Run_worldcover2021.tif", wc[None])}
    files, rows = {}, []
    for _, (name, data) in names.items():
        path = tmp_path / name
        _write(path, data, "uint8")
        files[f"k/{name}"] = path
        rows.append({"id": name, "logical_key": file_key(name), "storage_key": f"k/{name}", "size_bytes": path.stat().st_size})
    source_path = tmp_path / "s2_t0.tif"
    _write(source_path, source, "uint16")
    files["k/s2_t0"] = source_path
    rows.append({"id": "src0", "logical_key": "source:s2-subset-t0:v1", "storage_key": "k/s2_t0", "size_bytes": source_path.stat().st_size})
    record = json.dumps(_record(), default=str).encode("utf-8")
    rows.append({"id": "rec", "logical_key": RECORD_KEY, "storage_key": "k/record", "size_bytes": len(record)})

    state = SimpleNamespace(
        scene={"id": SCENE_ID, "owner_id": OWNER, "name": "Land cover 2026-04-13", "status": "ready", "metadata": {"pipeline": "optical"}},
        tables={"scene_artifacts": rows}, calls={}, deny=False, planted=(lc, wc, conf, source),
    )

    async def resolve_owned_scene(scene_id, current_user, **_):
        if state.deny:
            raise HTTPException(status_code=404, detail="Scene not found")
        return state.scene

    monkeypatch.setattr(optical_routes, "resolve_owned_scene", resolve_owned_scene)
    monkeypatch.setattr(optical_routes, "get_supabase", lambda: _Supabase(state.tables, state.calls))
    monkeypatch.setattr(optical_routes, "get_object_storage", lambda: _Storage(files, {"k/record": record}))
    monkeypatch.setattr(middleware.ReleaseHardeningMiddleware, "_allow_request", lambda self, request: True)
    main.app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=OWNER, role="authenticated")
    state.client = TestClient(main.app)
    yield state
    main.app.dependency_overrides.pop(get_current_user, None)


def _post(api, polygon=None, **body):
    polygon = polygon if polygon is not None else _utm_ring(GRID.bounds)
    return api.client.post(f"/api/v1/optical/runs/{SCENE_ID}/zonal", json={"polygon": polygon, **body})


def _expected(api, inside):
    lc, wc, conf, source = api.planted
    valid = ~np.isin(source[12], SCL_INVALID) & (source[0] > 0)
    bands = {b: source[BAND_INDEX[b]] for b in ("B02", "B03", "B04", "B08", "B11")}
    return (
        zonal.class_rows(NAMES, lc, conf.astype(np.float32), wc, inside, PX_KM2),
        zonal.agreement_block(NAMES, lc, wc, inside, PX_KM2),
        zone_index_rows(bands, valid, lc, inside, CLASS_NAMES, "2026-04-13", True),
    )


def test_an_outline_around_the_whole_run_returns_the_whole_run_tables(api):
    response = _post(api)

    assert response.status_code == 200
    body = response.json()
    classes, agreement, spectral = _expected(api, np.ones((SIDE, SIDE), bool))
    assert body["classes"] == classes and body["agreement"] == agreement and body["spectral"] == spectral
    assert body["area"]["pixels"] == SIDE * SIDE and body["area"]["vertices"] == 4
    assert body["area"]["mapped_pixels"] == int((api.planted[0] > 0).sum())
    assert body["area"]["inside_run_fraction"] == 1.0
    assert body["caveats"][0] == zonal.AREA_NOTE and any("not field-verified accuracy" in c for c in body["caveats"])
    assert body["sources"] == ["Land-cover map", "Confidence map", "WorldCover 2021 reference", "Sentinel-2 L2A, 2026-04-13"]
    assert body["notes"] == []


def test_a_smaller_outline_returns_the_tables_of_just_those_pixels(api):
    inside = np.zeros((SIDE, SIDE), bool)
    inside[10:30, 5:40] = True

    body = _post(api, _utm_ring(_pixels_rect(10, 30, 5, 40))).json()

    classes, agreement, spectral = _expected(api, inside)
    assert body["area"]["pixels"] == 20 * 35
    assert body["classes"] == classes and body["agreement"] == agreement and body["spectral"] == spectral


def test_an_outline_half_outside_the_run_measures_the_inside_half_and_says_so(api):
    x0, ybottom, _, ytop = GRID.bounds

    body = _post(api, _utm_ring((x0 - 320, ybottom, x0 + 320, ytop))).json()

    assert body["area"]["pixels"] == (SIDE // 2) * SIDE
    assert body["area"]["inside_run_fraction"] == pytest.approx(0.5, abs=1e-3)
    assert any("50% of the outline you drew lies outside this run" in n for n in body["notes"])


@pytest.mark.parametrize("which", ["far", "bowtie", "two corners"])
def test_outlines_that_cannot_be_measured_are_a_422(api, which):
    x0, ybottom, xright, ytop = GRID.bounds
    far = _utm_ring((x0 + 9000, ybottom, x0 + 9100, ytop))
    rect = _utm_ring(GRID.bounds)
    outlines = {"far": far, "bowtie": [rect[0], rect[2], rect[1], rect[3]], "two corners": [rect[0], rect[0], rect[1]]}
    details = {"far": "does not overlap", "bowtie": "crosses itself", "two corners": "three different corners"}

    response = _post(api, outlines[which])

    assert response.status_code == 422 and details[which] in response.json()["detail"]


def test_someone_elses_run_is_a_404(api):
    api.deny = True

    assert _post(api).status_code == 404


def test_a_run_of_another_pipeline_is_a_404(api):
    api.scene["metadata"] = {"pipeline": "sar"}

    assert _post(api).status_code == 404


def test_a_run_still_processing_is_a_409(api):
    api.scene["status"] = "processing"

    response = _post(api)

    assert response.status_code == 409 and "still processing" in response.json()["detail"]


def test_a_run_whose_record_is_missing_is_a_409(api):
    api.tables["scene_artifacts"] = [r for r in api.tables["scene_artifacts"] if r["logical_key"] != RECORD_KEY]

    response = _post(api)

    assert response.status_code == 409 and "record is not readable" in response.json()["detail"]


def test_a_run_whose_class_map_is_missing_is_a_409(api):
    api.tables["scene_artifacts"] = [r for r in api.tables["scene_artifacts"] if not r["logical_key"].endswith("Run_landcover.tif:v1")]

    response = _post(api)

    assert response.status_code == 409 and "land-cover map is not stored" in response.json()["detail"]


def test_a_run_without_scores_or_reference_still_answers_and_says_what_is_missing(api):
    api.tables["scene_artifacts"] = [
        r for r in api.tables["scene_artifacts"] if not r["logical_key"].endswith(("Run_confidence.tif:v1", "Run_worldcover2021.tif:v1"))
    ]

    body = _post(api).json()

    assert body["agreement"] is None
    assert all(c["mean_score_pct"] is None and c["worldcover_2021_area_sqkm"] is None for c in body["classes"])
    assert len(body["spectral"]) == 5 and len(body["notes"]) == 2


def test_the_request_is_strict(api):
    rect = _utm_ring(GRID.bounds)
    url = f"/api/v1/optical/runs/{SCENE_ID}/zonal"

    assert _post(api, depth=1).status_code == 422
    assert api.client.post(url, json={"polygon": rect[:2]}).status_code == 422  # fewer than three corners
    assert api.client.post(url, json={"polygon": [[83.2, 95.0], [83.3, 17.0], [83.4, 17.1]]}).status_code == 422  # off the Earth
    assert api.client.post(url, json={"polygon": [[83.2 + i * 1e-6, 17.7] for i in range(501)]}).status_code == 422  # too many corners
    assert api.client.post(url, json={"polygon": [["a", "b"], [1, 2], [3, 4]]}).status_code == 422
    assert api.client.post(url, json={}).status_code == 422


def test_only_the_callers_artifacts_are_read(api):
    _post(api)

    assert ("owner_id", OWNER) in api.calls["scene_artifacts"] and ("scene_id", SCENE_ID) in api.calls["scene_artifacts"]


def test_the_answer_never_exposes_storage_keys_or_urls(api):
    text = json.dumps(_post(api).json())

    assert "k/" not in text and "http" not in text and "storage" not in text and ".tif" not in text
