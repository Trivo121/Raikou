"""Inspecting one spot of an optical run: finding the rasters, reading a pixel, composing the answer."""

from __future__ import annotations

from pathlib import Path
import shutil

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from app.services.optical import probe
from app.services.optical.artifacts import file_key
from app.services.optical.grid import OpticalGrid
from app.services.optical.indices import class_index_medians, pixel_indices
from app.services.optical.process_api import SCL_INVALID
from app.services.optical.record import build_optical_record

GRID = OpticalGrid(epsg=32644, x0=735120.0, y_top=1962000.0, width=16, height=16)
CLASS_NAMES = ["Built-up", "Agriculture", "Forest & natural vegetation", "Barren / wasteland", "Water bodies & wetlands"]
INDIA = GRID.corners_lonlat()
TURKEY = [[29.0, 37.6], [29.1, 37.6], [29.1, 37.5], [29.0, 37.5]]


def _record(*, corners=None, dates=("2026-04-13",)) -> dict:
    shares = [37.4, 2.1, 54.8, 2.6, 3.1]
    stats = [
        {
            "class_id": str(i), "class_name": name, "area_sqkm": "1.0", "area_hectares": "100.0", "share_of_mapped_%": str(share),
            "mean_score_%": "88.0", "worldcover_2021_area_sqkm": "1.0", "same_class_in_worldcover_2021_%": "80.0",
        }
        for i, (name, share) in enumerate(zip(CLASS_NAMES, shares), start=1)
    ]
    steps = [{"index": i, "sensing_start": f"{day}T04:52:41+00:00", "valid_fraction": 1.0} for i, day in enumerate(dates)]
    summary = {
        "grid": GRID.as_dict(),
        "corners_lonlat": corners or INDIA,
        "timesteps": steps,
        "timesteps_used": list(range(len(steps))),
        "run": {"valid_fraction": 0.999},
        "stats": stats,
        "agreement": {"classes": CLASS_NAMES, "matrix_km2": [[1.0] * 5 for _ in range(5)]},
        "spectral_indices": [],
        "embeddings": {},
        "windows": {},
        "model": {
            "name": "Raikou OlmoEarth India LULC (5 classes)", "version": "0.1.0", "base_model": "allenai/OlmoEarth-v1_2-Base",
            "licence": "OlmoEarth Artifact License",
            "single_date": {"agreement_overall": 0.8592, "mean_iou": 0.6385, "macro_f1": 0.7384, "per_class_iou": {}},
            "seasonal_stack": {"agreement_overall": 0.872, "mean_iou": 0.6555, "macro_f1": 0.752, "per_class_iou": {}},
            "temperature": 2.1, "calibration_meaning": "calibrated agreement with WorldCover-2021-derived labels",
        },
        "artifacts": {},
    }
    return build_optical_record(scene={"id": "run-1", "name": "Run"}, acquisition=None, summary=summary)


def _values(**overrides) -> probe.PixelValues:
    fields = {
        "landcover": 3, "confidence": 87.0, "probabilities": [2, 3, 87, 4, 4], "worldcover": 3,
        "dates": {0: probe.DateValues(scl=4, clear=True, indices={"ndvi": 0.6667, "mndwi": -0.3333, "ndbi": -0.25})},
        "read": ["landcover", "confidence", "probabilities", "worldcover"], "unread": {},
    }
    fields.update(overrides)
    return probe.PixelValues(**fields)


def _compose(values: probe.PixelValues | None = None, record: dict | None = None) -> dict:
    return probe.compose_probe(record or _record(), row=6, col=9, centre_lonlat=(83.2, 17.7), values=values or _values())


# --------------------------------------------------------------------------- composing the answer


def test_a_clear_pixel_reports_class_score_reference_and_indices():
    out = _compose()

    assert out["pixel"] == {"row": 6, "col": 9, "lon": 83.2, "lat": 17.7}
    assert out["map_class"] == {"class_id": 3, "class_name": "Forest & natural vegetation"}
    assert out["model_top_class"] == {"class_id": 3, "class_name": "Forest & natural vegetation"}
    assert out["sieved"] is False
    assert out["score_pct"] == 87
    assert [(p["class_id"], p["pct"]) for p in out["probabilities"]] == [(3, 87), (4, 4), (5, 4), (2, 3), (1, 2)]
    assert out["worldcover"] == {"class_id": 3, "class_name": "Forest & natural vegetation", "agrees": True}
    obs = out["observations"][0]
    assert (obs["date"], obs["used_by_model"], obs["stored"], obs["clear"], obs["scl_label"]) == ("2026-04-13", True, True, True, None)
    assert (obs["ndvi"], obs["mndwi"], obs["ndbi"]) == (0.6667, -0.3333, -0.25)
    assert probe.INDEX_NOTE in out["caveats"]
    assert any("not field-verified accuracy" in c for c in out["caveats"])
    assert not any("floods seasonally" in c for c in out["caveats"])
    assert "Land-cover map" in out["sources"] and "Sentinel-2 L2A, 2026-04-13" in out["sources"]
    assert out["notes"] == []


def test_a_pixel_the_sieve_changed_is_flagged_and_explained():
    out = _compose(_values(landcover=1, probabilities=[10, 5, 80, 3, 2], worldcover=3))

    assert out["map_class"]["class_id"] == 1 and out["model_top_class"]["class_id"] == 3
    assert out["sieved"] is True and probe.SIEVE_NOTE in out["caveats"]
    assert out["worldcover"]["agrees"] is False


def test_equal_percentages_are_a_rounding_tie_not_a_sieve_decision():
    out = _compose(_values(landcover=2, probabilities=[40, 40, 10, 5, 5], worldcover=2))

    assert out["sieved"] is False and probe.SIEVE_NOTE not in out["caveats"]


def test_water_on_either_side_adds_the_records_seasonal_flooding_sentence():
    record = _record()
    flood = [x for x in record["limitations"] if "floods seasonally" in x]
    assert flood, "the record has water, so it carries the seasonal-flooding note"

    mapped_water = _compose(_values(landcover=5, probabilities=[1, 1, 3, 5, 90], worldcover=4), record)
    reference_water = _compose(_values(landcover=4, probabilities=[1, 1, 3, 90, 5], worldcover=5), record)

    assert flood[0] in mapped_water["caveats"] and flood[0] in reference_water["caveats"]


def test_cropland_and_barren_pixels_carry_the_single_date_caveat_only_for_single_date_runs():
    crop = _values(landcover=2, probabilities=[5, 80, 5, 5, 5], worldcover=2)
    stack = _record(dates=("2026-04-13", "2026-01-20", "2025-11-02"))

    assert any("single date cannot see the crop calendar" in c for c in _compose(crop)["caveats"])
    assert not any("crop calendar" in c for c in _compose(crop, stack)["caveats"])
    assert not any("crop calendar" in c for c in _compose()["caveats"])  # a forest pixel needs no such note


def test_a_date_that_is_not_clear_gets_a_reason_and_no_indices():
    out = _compose(_values(dates={0: probe.DateValues(scl=9, clear=False, indices={})}))

    obs = out["observations"][0]
    assert obs["clear"] is False and obs["scl_value"] == 9 and obs["scl_label"] == "cloud, high probability"
    assert obs["ndvi"] is None and obs["mndwi"] is None and obs["ndbi"] is None
    assert any("No clear observation on 2026-04-13 (cloud, high probability)" in c for c in out["caveats"])
    assert probe.INDEX_NOTE not in out["caveats"]


def test_a_no_data_pixel_has_no_class_and_says_why():
    out = _compose(_values(landcover=0, confidence=None, probabilities=[255] * 5, worldcover=0, dates={0: probe.DateValues(scl=0, clear=False)}))

    assert out["map_class"] is None and out["worldcover"] is None and out["probabilities"] == []
    assert out["model_top_class"] is None and out["sieved"] is None and out["score_pct"] is None
    assert any("no map class" in n for n in out["notes"])


def test_missing_rasters_become_notes_not_errors():
    out = _compose(
        _values(
            confidence=None, probabilities=None, dates={},
            unread={"confidence": "missing", "probabilities": "missing", "source:0": "missing", "worldcover": "unreadable"},
        )
    )

    assert out["score_pct"] is None and out["probabilities"] == []
    # An unstored date carries no pixel values at all; the API schema reports them as null.
    assert out["observations"][0]["stored"] is False and out["observations"][0].get("clear") is None
    text = " ".join(out["notes"])
    assert "Reprocess it to add one" in text and "Reprocess it to add them" in text
    assert "for 2026-04-13 is not stored" in text
    assert "WorldCover 2021 reference could not be read just now" in text


def test_a_run_outside_the_training_domain_says_so():
    record = _record(corners=TURKEY)

    assert record["scene"]["in_training_domain"] is False
    assert any("outside India" in c for c in _compose(record=record)["caveats"])
    assert not any("outside India" in c for c in _compose()["caveats"])


@pytest.mark.parametrize(
    "values",
    [
        _values(),
        _values(landcover=1, probabilities=[10, 5, 80, 3, 2]),
        _values(landcover=5, probabilities=[1, 1, 3, 5, 90], worldcover=4),
        _values(dates={0: probe.DateValues(scl=10, clear=False)}),
        _values(landcover=0, confidence=None, probabilities=[255] * 5, worldcover=0),
    ],
)
def test_nothing_the_probe_says_calls_agreement_accuracy_or_a_difference_change(values):
    out = _compose(values)
    text = " ".join([*out["caveats"], *out["notes"], *out["sources"], *(str(o.get("scl_label") or "") for o in out["observations"])])
    lowered = text.lower().replace("not field-verified accuracy", "")

    assert "accuracy" not in lowered
    assert "change detect" not in lowered and "detected" not in lowered


def test_the_fallback_agreement_note_is_the_records_own_sentence():
    assert probe.AGREEMENT_NOTE in _record()["limitations"]


# --------------------------------------------------------------------------- finding the rasters


def _row(key: str) -> dict:
    return {"id": key, "logical_key": key, "storage_key": f"k/{key}", "size_bytes": 10}


def test_find_rasters_names_the_current_bundle_layout_and_each_dates_source():
    rows = [_row(file_key(f"Run_{suffix}")) for suffix in (
        "landcover.tif", "landcover.qml", "landcover.clr", "confidence.tif", "worldcover2021.tif", "worldcover2021.qml", "class_probabilities.tif",
    )]
    rows += [_row(k) for k in ("derived:optical:lulc:v1", "derived:optical:score:v1", "source:s2-subset-t0:v1", "source:s2-subset-t2:v1", "derived:scene-record:v1")]

    found = probe.find_rasters(rows)

    assert set(found) == {"landcover", "confidence", "worldcover", "probabilities", "source:0", "source:2"}
    assert found["landcover"]["logical_key"] == file_key("Run_landcover.tif")
    assert found["source:2"]["logical_key"] == "source:s2-subset-t2:v1"


def test_find_rasters_also_reads_runs_made_before_the_bundle_was_simplified():
    rows = [_row(file_key(f"Run_{suffix}")) for suffix in (
        "lulc_10m.tif", "score_10m.tif", "worldcover2021_10m.tif", "class_probabilities_10m.tif", "agreement_matrix.csv", "lulc_polygons.gpkg",
    )]

    assert set(probe.find_rasters(rows)) == {"landcover", "confidence", "worldcover", "probabilities"}


def test_the_not_clear_reasons_cover_exactly_the_pipelines_invalid_values():
    assert set(probe.NOT_CLEAR_REASONS) == set(SCL_INVALID)


# --------------------------------------------------------------------------- reading a pixel

ROW, COL = 2, 3


class _Storage:
    """Signed URLs are local paths here; GDAL opens them the same way."""

    def __init__(self, files: dict[str, Path]) -> None:
        self.files = files
        self.downloads: list[str] = []

    def presign_download(self, key, expires_in_seconds, **_):
        return str(self.files[key])

    def download_file(self, key, destination):
        self.downloads.append(key)
        shutil.copyfile(self.files[key], destination)


def _write(path: Path, data: np.ndarray, dtype: str, nodata=None) -> None:
    with rasterio.open(
        path, "w", driver="GTiff", width=GRID.width, height=GRID.height, count=data.shape[0], dtype=dtype,
        crs=f"EPSG:{GRID.epsg}", transform=Affine(*GRID.transform), nodata=nodata,
    ) as dst:
        dst.write(data.astype(dtype))


@pytest.fixture
def stored(tmp_path):
    h, w = GRID.height, GRID.width
    landcover = np.full((1, h, w), 2, np.uint8)
    landcover[0, ROW, COL] = 3
    confidence = np.full((1, h, w), 50, np.uint8)
    confidence[0, ROW, COL] = 87
    reference = np.full((1, h, w), 2, np.uint8)
    reference[0, ROW, COL] = 3
    probabilities = np.full((5, h, w), 20, np.uint8)
    probabilities[:, ROW, COL] = [2, 3, 87, 4, 4]
    # 12 bands in process_api.S2_BANDS order, then SCL: B02, B03, B04, B08 ... B11 ... SCL.
    source = np.zeros((13, h, w), np.uint16)
    source[0], source[1], source[2], source[3], source[8], source[12] = 500, 900, 600, 3000, 1800, 4
    for col, scl in enumerate(sorted(SCL_INVALID)):  # row 0: one pixel per invalid SCL value
        source[12, 0, col] = scl
    source[0, 1, 0] = 0  # row 1: SCL says clear but B02 is zero, which the pipeline treats as no data
    for col, scl in enumerate((2, 4, 5, 6, 7)):  # row 3: SCL values that are valid
        source[12, 3, col] = scl

    paths = {"lc": "landcover", "conf": "confidence", "wc": "worldcover", "prob": "probabilities", "src": "source"}
    arrays = {
        "lc": (landcover, "uint8"), "conf": (confidence, "uint8"), "wc": (reference, "uint8"),
        "prob": (probabilities, "uint8"), "src": (source, "uint16"),
    }
    files = {}
    for key in paths:
        files[key] = tmp_path / f"{paths[key]}.tif"
        _write(files[key], arrays[key][0], arrays[key][1])
    storage = _Storage(files)
    rasters = {
        "landcover": {"logical_key": "lc", "storage_key": "lc", "size_bytes": files["lc"].stat().st_size},
        "confidence": {"logical_key": "conf", "storage_key": "conf", "size_bytes": files["conf"].stat().st_size},
        "worldcover": {"logical_key": "wc", "storage_key": "wc", "size_bytes": files["wc"].stat().st_size},
        "probabilities": {"logical_key": "prob", "storage_key": "prob", "size_bytes": files["prob"].stat().st_size},
        "source:0": {"logical_key": "src", "storage_key": "src", "size_bytes": files["src"].stat().st_size},
    }
    return storage, rasters


def test_reading_a_pixel_returns_each_stored_value(stored):
    storage, rasters = stored

    got = probe.read_pixel_values(storage, rasters, row=ROW, col=COL, n_dates=1)

    assert (got.landcover, got.confidence, got.worldcover) == (3, 87, 3)
    assert got.probabilities == [2, 3, 87, 4, 4]
    assert sorted(got.read) == ["confidence", "landcover", "probabilities", "source:0", "worldcover"] and got.unread == {}
    date = got.dates[0]
    assert date.clear is True and date.scl == 4
    assert date.indices == {"ndvi": 0.6667, "mndwi": -0.3333, "ndbi": -0.25}
    assert storage.downloads == []  # a windowed read; nothing was fetched whole


def test_pixel_indices_equal_the_table_medians_of_a_one_pixel_class():
    dn = np.zeros((1, 12, 4, 4), np.uint16)
    dn[0, 0], dn[0, 1], dn[0, 2], dn[0, 3], dn[0, 8] = 500, 900, 600, 3000, 1800
    valid = np.ones((1, 4, 4), bool)
    class_map = np.zeros((4, 4), np.uint8)
    class_map[1, 2] = 1

    row = class_index_medians(dn, valid, class_map, ["Only"], ["2026-04-13"], [0])[0]

    one = pixel_indices({"B02": 500, "B03": 900, "B04": 600, "B08": 3000, "B11": 1800})
    assert (row["ndvi_median"], row["mndwi_median"], row["ndbi_median"]) == (one["ndvi"], one["mndwi"], one["ndbi"])


def test_a_zero_denominator_gives_no_index_rather_than_a_number():
    assert pixel_indices({"B02": 0, "B03": 0, "B04": 0, "B08": 0, "B11": 0}) == {"ndvi": None, "mndwi": None, "ndbi": None}


def test_the_clear_rule_is_the_pipelines(stored):
    storage, rasters = stored
    invalid = sorted(SCL_INVALID)

    for col, scl in enumerate(invalid):
        date = probe.read_pixel_values(storage, rasters, row=0, col=col, n_dates=1).dates[0]
        assert (date.scl, date.clear, date.indices) == (scl, False, {})
    zero_b02 = probe.read_pixel_values(storage, rasters, row=1, col=0, n_dates=1).dates[0]
    assert zero_b02.clear is False and zero_b02.indices == {}
    for col, scl in enumerate((2, 4, 5, 6, 7)):
        date = probe.read_pixel_values(storage, rasters, row=3, col=col, n_dates=1).dates[0]
        assert (date.scl, date.clear) == (scl, True) and set(date.indices) == {"ndvi", "mndwi", "ndbi"}


def test_a_failed_windowed_read_falls_back_to_downloading_a_small_raster(stored):
    storage, rasters = stored

    class Broken(_Storage):
        def presign_download(self, key, expires_in_seconds, **_):
            return str(Path(self.files[key]).with_name("nothing-here.tif"))

    broken = Broken(storage.files)
    got = probe.read_pixel_values(broken, rasters, row=ROW, col=COL, n_dates=1)

    assert got.landcover == 3 and got.dates[0].clear is True
    assert sorted(broken.downloads) == ["conf", "lc", "prob", "src", "wc"]


def test_a_large_raster_that_cannot_be_windowed_is_unreadable_not_downloaded(stored):
    storage, rasters = stored

    class Broken(_Storage):
        def presign_download(self, key, expires_in_seconds, **_):
            return str(Path(self.files[key]).with_name("nothing-here.tif"))

    rasters["source:0"]["size_bytes"] = probe.MAX_DOWNLOAD_BYTES + 1
    broken = Broken(storage.files)
    got = probe.read_pixel_values(broken, rasters, row=ROW, col=COL, n_dates=1)

    assert got.landcover == 3 and got.unread == {"source:0": "unreadable"} and "src" not in broken.downloads


def test_a_run_without_its_class_map_cannot_be_inspected(stored):
    storage, rasters = stored
    rasters.pop("landcover")

    with pytest.raises(probe.ProbeError) as error:
        probe.read_pixel_values(storage, rasters, row=ROW, col=COL, n_dates=1)

    assert error.value.status == 409


def test_missing_optional_rasters_are_reported_and_the_rest_still_answers(stored):
    storage, rasters = stored
    for name in ("confidence", "probabilities", "worldcover", "source:0"):
        rasters.pop(name)

    got = probe.read_pixel_values(storage, rasters, row=ROW, col=COL, n_dates=1)

    assert got.landcover == 3 and got.confidence is None and got.probabilities is None and got.worldcover is None
    assert got.dates == {}
    assert got.unread == {"confidence": "missing", "worldcover": "missing", "probabilities": "missing", "source:0": "missing"}


def test_a_nan_confidence_is_no_confidence(tmp_path, stored):
    storage, rasters = stored
    scores = np.full((1, GRID.height, GRID.width), np.nan, np.float32)
    path = tmp_path / "scores.tif"
    _write(path, scores, "float32")
    storage.files["conf"] = path

    got = probe.read_pixel_values(storage, rasters, row=ROW, col=COL, n_dates=1)

    assert got.confidence is None
