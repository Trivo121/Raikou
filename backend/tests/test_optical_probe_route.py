"""POST /api/v1/optical/runs/{id}/probe through the real app, with Supabase and storage faked."""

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
from app.services.optical.artifacts import RECORD_KEY, file_key
from app.services.optical.grid import OpticalGrid, _transform
from app.services.optical.record import build_optical_record

OWNER = str(uuid4())
SCENE_ID = str(uuid4())
GRID = OpticalGrid(epsg=32644, x0=735120.0, y_top=1962000.0, width=64, height=64)
CLASS_NAMES = ["Built-up", "Agriculture", "Forest & natural vegetation", "Barren / wasteland", "Water bodies & wetlands"]
CLEAR_SPOT = (6, 9)  # forest, 87% score, WorldCover agrees, a clear date
CLOUDY_SPOT = (10, 10)  # the map says Built-up, WorldCover says Barren/wasteland, the date is cloudy


def _centre_of(row: float, col: float) -> tuple[float, float]:
    lons, lats = _transform(GRID.epsg, 4326, [GRID.x0 + col * GRID.res], [GRID.y_top - row * GRID.res])
    return lons[0], lats[0]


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
        "grid": GRID.as_dict(),
        "corners_lonlat": GRID.corners_lonlat(),
        "timesteps": [{"index": 0, "sensing_start": "2026-04-13T04:52:41+00:00", "valid_fraction": 1.0}],
        "timesteps_used": [0],
        "run": {"valid_fraction": 0.999},
        "stats": stats,
        "agreement": {"classes": CLASS_NAMES, "matrix_km2": [[1.0] * 5 for _ in range(5)]},
        "spectral_indices": [], "embeddings": {}, "windows": {},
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
        path, "w", driver="GTiff", width=GRID.width, height=GRID.height, count=data.shape[0], dtype=dtype,
        crs=f"EPSG:{GRID.epsg}", transform=Affine(*GRID.transform),
    ) as dst:
        dst.write(data.astype(dtype))


class _Query:
    def __init__(self, rows: list[dict], calls: list[tuple]) -> None:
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
    def __init__(self, tables: dict[str, list[dict]], calls: dict[str, list[tuple]]) -> None:
        self.tables, self.calls = tables, calls

    def table(self, name: str) -> _Query:
        return _Query(self.tables.get(name, []), self.calls.setdefault(name, []))


class _Storage:
    """Signed URLs are local paths here; GDAL opens them the same way."""

    def __init__(self, files: dict[str, Path], blobs: dict[str, bytes]) -> None:
        self.files, self.blobs = files, blobs

    def presign_download(self, key, expires_in_seconds, **_):
        return str(self.files[key])

    def download_file(self, key, destination):
        shutil.copyfile(self.files[key], destination)

    def read_range(self, key, start, end=None):
        return self.blobs[key][start:end]


@pytest.fixture
def api(tmp_path, monkeypatch):
    h, w = GRID.height, GRID.width
    planes = {
        "landcover": np.full((1, h, w), 2, np.uint8),
        "confidence": np.full((1, h, w), 50, np.uint8),
        "worldcover": np.full((1, h, w), 2, np.uint8),
        "probabilities": np.full((5, h, w), 20, np.uint8),
    }
    (r1, c1), (r2, c2) = CLEAR_SPOT, CLOUDY_SPOT
    planes["landcover"][0, r1, c1], planes["landcover"][0, r2, c2] = 3, 1
    planes["confidence"][0, r1, c1], planes["confidence"][0, r2, c2] = 87, 61
    planes["worldcover"][0, r1, c1], planes["worldcover"][0, r2, c2] = 3, 4
    planes["probabilities"][:, r1, c1] = [2, 3, 87, 4, 4]
    planes["probabilities"][:, r2, c2] = [10, 5, 80, 3, 2]
    source = np.zeros((13, h, w), np.uint16)
    source[0], source[1], source[2], source[3], source[8], source[12] = 500, 900, 600, 3000, 1800, 4
    source[12, r2, c2] = 9  # SCL: cloud, high probability

    names = {
        "landcover": "Run_landcover.tif", "confidence": "Run_confidence.tif",
        "worldcover": "Run_worldcover2021.tif", "probabilities": "Run_class_probabilities.tif",
    }
    files: dict[str, Path] = {}
    rows: list[dict] = []
    for key, name in names.items():
        path = tmp_path / name
        _write(path, planes[key], "uint8")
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
        tables={"scene_artifacts": rows},
        calls={},
        deny=False,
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


def _post(api, spot=CLEAR_SPOT, **body):
    lon, lat = _centre_of(spot[0] + 0.5, spot[1] + 0.5)
    return api.client.post(f"/api/v1/optical/runs/{SCENE_ID}/probe", json={"lon": lon, "lat": lat, **body})


def test_a_click_returns_what_the_stored_rasters_say_at_that_pixel(api):
    response = _post(api)

    assert response.status_code == 200
    body = response.json()
    assert (body["pixel"]["row"], body["pixel"]["col"]) == CLEAR_SPOT
    lon, lat = _centre_of(CLEAR_SPOT[0] + 0.5, CLEAR_SPOT[1] + 0.5)
    assert body["pixel"]["lon"] == pytest.approx(lon, abs=1e-6) and body["pixel"]["lat"] == pytest.approx(lat, abs=1e-6)
    assert body["map_class"] == {"class_id": 3, "class_name": "Forest & natural vegetation"}
    assert body["score_pct"] == 87 and body["sieved"] is False
    assert [p["pct"] for p in body["probabilities"]][:2] == [87, 4]
    assert body["worldcover"]["agrees"] is True
    obs = body["observations"][0]
    assert (obs["date"], obs["clear"], obs["ndvi"], obs["mndwi"], obs["ndbi"]) == ("2026-04-13", True, 0.6667, -0.3333, -0.25)
    assert any("not field-verified accuracy" in c for c in body["caveats"])
    assert "Land-cover map" in body["sources"] and body["notes"] == []


def test_a_spot_where_the_map_and_worldcover_differ_and_the_date_is_cloudy(api):
    body = _post(api, CLOUDY_SPOT).json()

    assert body["map_class"]["class_name"] == "Built-up" and body["model_top_class"]["class_name"] == "Forest & natural vegetation"
    assert body["sieved"] is True
    assert body["worldcover"] == {"class_id": 4, "class_name": "Barren / wasteland", "agrees": False}
    obs = body["observations"][0]
    assert obs["clear"] is False and obs["scl_label"] == "cloud, high probability" and obs["ndvi"] is None
    assert any("No clear observation on 2026-04-13" in c for c in body["caveats"])


def test_a_click_outside_the_run_is_a_422_near_or_far(api):
    near_lon, near_lat = _centre_of(GRID.height + 40.5, 9.5)  # a few hundred metres below the run
    for lon, lat in ((near_lon, near_lat), (near_lon + 5.0, near_lat), (near_lon - 20.0, near_lat)):
        response = api.client.post(f"/api/v1/optical/runs/{SCENE_ID}/probe", json={"lon": lon, "lat": lat})

        assert response.status_code == 422 and "outside this run's area" in response.json()["detail"]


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


def test_a_run_without_scores_still_answers_and_says_what_is_missing(api):
    api.tables["scene_artifacts"] = [
        r for r in api.tables["scene_artifacts"] if not r["logical_key"].endswith(("Run_confidence.tif:v1", "Run_class_probabilities.tif:v1"))
    ]

    body = _post(api).json()

    assert body["map_class"]["class_id"] == 3 and body["score_pct"] is None and body["probabilities"] == []
    assert any("Reprocess it to add one" in n for n in body["notes"]) and any("Reprocess it to add them" in n for n in body["notes"])


def test_only_the_callers_artifacts_are_read(api):
    _post(api)

    assert ("owner_id", OWNER) in api.calls["scene_artifacts"] and ("scene_id", SCENE_ID) in api.calls["scene_artifacts"]


def test_the_request_is_strict(api):
    assert _post(api, depth=1).status_code == 422
    assert api.client.post(f"/api/v1/optical/runs/{SCENE_ID}/probe", json={"lon": 83.2, "lat": 95.0}).status_code == 422


def test_the_answer_never_exposes_storage_keys_or_urls(api):
    text = json.dumps(_post(api).json())

    assert "k/" not in text and "http" not in text and "storage" not in text and ".tif" not in text
