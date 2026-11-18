"""Statistics for an area drawn inside an optical run: geometry, parity with the release's own tables, composition."""

from __future__ import annotations

import importlib
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from app.services.optical import zonal
from app.services.optical.grid import OpticalGrid, _transform
from app.services.optical.indices import BAND_INDEX, class_index_medians, zone_index_rows
from app.services.optical.probe import ProbeError
from app.services.optical.process_api import SCL_INVALID
from app.services.optical.record import build_optical_record

PHASE0 = Path(__file__).resolve().parents[2] / "training" / "optical_phase0"
GRID = OpticalGrid(epsg=32644, x0=735120.0, y_top=1962000.0, width=16, height=16)
CLASS_NAMES = ["Built-up", "Agriculture", "Forest & natural vegetation", "Barren / wasteland", "Water bodies & wetlands"]
NAMES = {i: n for i, n in enumerate(CLASS_NAMES, start=1)}
PX_KM2 = 1e-4


@pytest.fixture(scope="module")
def gis_export():
    sys.path.insert(0, str(PHASE0))
    try:
        yield importlib.import_module("raikou_phase0.gis_export")
    finally:
        sys.path.remove(str(PHASE0))
        for name in [n for n in sys.modules if n == "raikou_phase0" or n.startswith("raikou_phase0.")]:
            del sys.modules[name]


def _record(*, dates=("2026-04-13",), corners=None) -> dict:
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
        "grid": GRID.as_dict(), "corners_lonlat": corners or GRID.corners_lonlat(),
        "timesteps": steps, "timesteps_used": list(range(len(steps))), "run": {"valid_fraction": 0.999}, "stats": stats,
        "agreement": {"classes": CLASS_NAMES, "matrix_km2": [[1.0] * 5 for _ in range(5)]},
        # One row, as a real run has, so the record carries its sentence about index medians.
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
    return build_optical_record(scene={"id": "run-1", "name": "Run"}, acquisition=None, summary=summary)


# --------------------------------------------------------------------------- geometry

SQUARE = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]


def test_a_ring_loses_repeats_and_its_closing_corner():
    assert zonal.normalise_ring([(0, 0), (0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]) == [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]


@pytest.mark.parametrize("points", [[(0, 0), (1, 1), (1, 1)], [(5, 5), (5, 5), (5, 5)], [(0, 0), (1, 0), (0, 0)]])
def test_fewer_than_three_different_corners_is_a_422(points):
    with pytest.raises(ProbeError) as error:
        zonal.normalise_ring(points)

    assert error.value.status == 422 and "three different corners" in error.value.detail


def test_ring_area_is_the_shoelace_area_whichever_way_the_ring_runs():
    assert zonal.ring_area(SQUARE) == 100.0
    assert zonal.ring_area(SQUARE[::-1]) == 100.0
    assert zonal.ring_area([(0, 0), (4, 0), (0, 3)]) == 6.0


def test_a_simple_ring_is_simple_and_a_bow_tie_is_not():
    l_shape = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]

    assert zonal.is_simple(SQUARE) and zonal.is_simple(l_shape) and zonal.is_simple([(0, 0), (5, 0), (0, 5)])
    assert not zonal.is_simple([(0, 0), (10, 10), (10, 0), (0, 10)])
    assert not zonal.is_simple([(0, 0), (10, 0), (10, 10), (4, -3), (0, 10)])  # an edge slices back across another


def test_clipping_keeps_what_lies_inside_the_rectangle():
    shifted = [(x - 5, y - 5) for x, y in SQUARE]  # a quarter of it is inside [0, 20]^2

    assert zonal.ring_area(zonal.clip_ring(SQUARE, 0, 0, 20, 20)) == 100.0
    assert zonal.ring_area(zonal.clip_ring(shifted, 0, 0, 20, 20)) == pytest.approx(25.0)
    assert len(zonal.clip_ring([(x - 50, y) for x, y in SQUARE], 0, 0, 20, 20)) < 3  # entirely to the left: nothing is left
    big = [(-100, -100), (100, -100), (100, 100), (-100, 100)]
    assert zonal.ring_area(zonal.clip_ring(big, 0, 0, 20, 20)) == pytest.approx(400.0)


def test_clipping_a_concave_ring_keeps_its_area():
    l_shape = [(-10, 0), (10, 0), (10, 4), (-6, 4), (-6, 10), (-10, 10)]  # the L is 20 x 4 plus 4 x 6, partly left of x = 0

    clipped = zonal.clip_ring(l_shape, 0, 0, 100, 100)

    assert zonal.ring_area(clipped) == pytest.approx(10 * 4)  # only the part right of x = 0: 10 wide, 4 high


def test_the_pixel_window_is_the_grid_pixels_a_ring_touches():
    grid = SimpleNamespace(res=10.0, x0=0.0, y_top=100.0, width=10, height=10)

    assert zonal.pixel_window(grid, [(15, 62), (45, 62), (45, 88), (15, 88)]) == (1, 4, 1, 5)
    assert zonal.pixel_window(grid, [(-50, -50), (500, -50), (500, 500), (-50, 500)]) == (0, 10, 0, 10)


# --------------------------------------------------------------------------- parity with the release's own tables


def _maps(gis_export, *, drop_class: int | None = None):
    """A model map that agrees with its reference on about 80% of pixels (the CSV-parser test's maps)."""
    ignore = gis_export.C.IGNORE
    rng = np.random.default_rng(7)
    model = rng.integers(0, gis_export.C.NUM_CLASSES, size=(64, 64)).astype(np.uint8)
    if drop_class is not None:
        model[model == drop_class] = (drop_class + 1) % gis_export.C.NUM_CLASSES
    reference = model.copy()
    flip = rng.random(model.shape) < 0.2
    reference[flip] = (reference[flip] + 1) % gis_export.C.NUM_CLASSES
    model[:4] = ignore
    reference[:, :3] = ignore
    return model, reference


def _exported(gis_export, cls):
    """The release's 0..4 classes (255 = no data) as stored in the GeoTIFFs: 1..5 and 0."""
    return np.where(cls == gis_export.C.IGNORE, 0, cls.astype(np.int16) + gis_export.C.EXPORT_OFFSET).astype(np.uint8)


def _same(got, expected) -> bool:
    return got is None if expected is None else got == pytest.approx(expected)


@pytest.mark.parametrize("drop_class", [None, 3])
def test_an_area_covering_everything_reproduces_the_releases_class_table(gis_export, drop_class):
    model, reference = _maps(gis_export, drop_class=drop_class)
    score = np.where(model != gis_export.C.IGNORE, 80.0, np.nan)
    lc, wc = _exported(gis_export, model), _exported(gis_export, reference)
    conf = np.where(lc > 0, 80.0, np.nan).astype(np.float32)
    names = {i + 1: n for i, n in enumerate(gis_export.C.CLASS_NAMES)}

    got = zonal.class_rows(names, lc, conf, wc, np.ones(lc.shape, bool), gis_export.PX_KM2)

    expected = gis_export.class_stats(model, reference, score)
    assert [r["class_name"] for r in got] == gis_export.C.CLASS_NAMES
    for row, release in zip(got, expected):
        assert row["class_id"] == release["class_id"]
        assert _same(row["area_sqkm"], release["area_sqkm"])
        assert _same(row["area_hectares"], release["area_hectares"])
        assert _same(row["share_pct"], release["share_of_mapped_%"])
        assert _same(row["mean_score_pct"], release["mean_score_%"])
        assert _same(row["worldcover_2021_area_sqkm"], release["worldcover_2021_area_sqkm"])
        assert _same(row["same_class_in_worldcover_2021_pct"], release["same_class_in_worldcover_2021_%"])
    if drop_class is not None:
        assert got[drop_class]["pixels"] == 0 and got[drop_class]["mean_score_pct"] is None


def test_an_area_covering_everything_reproduces_the_releases_agreement_matrix(gis_export):
    model, reference = _maps(gis_export)
    lc, wc = _exported(gis_export, model), _exported(gis_export, reference)
    names = {i + 1: n for i, n in enumerate(gis_export.C.CLASS_NAMES)}

    got = zonal.agreement_block(names, lc, wc, np.ones(lc.shape, bool), gis_export.PX_KM2)

    counts = gis_export.agreement_matrix(model, reference)
    assert got["classes"] == gis_export.C.CLASS_NAMES
    assert np.allclose(got["matrix_km2"], counts * gis_export.PX_KM2, atol=5e-5)
    assert got["compared_sqkm"] == pytest.approx(counts.sum() * gis_export.PX_KM2, abs=5e-5)
    assert got["overall_pct"] == pytest.approx(100 * np.trace(counts) / counts.sum(), abs=0.05)


def test_a_smaller_area_equals_the_release_tables_of_just_those_pixels(gis_export):
    model, reference = _maps(gis_export)
    window = (slice(10, 30), slice(5, 40))
    score = np.where(model != gis_export.C.IGNORE, 80.0, np.nan)
    lc, wc = _exported(gis_export, model), _exported(gis_export, reference)
    conf = np.where(lc > 0, 80.0, np.nan).astype(np.float32)
    inside = np.zeros(lc.shape, bool)
    inside[window] = True
    names = {i + 1: n for i, n in enumerate(gis_export.C.CLASS_NAMES)}

    got = zonal.class_rows(names, lc, conf, wc, inside, gis_export.PX_KM2)

    for row, release in zip(got, gis_export.class_stats(model[window], reference[window], score[window])):
        assert _same(row["area_sqkm"], release["area_sqkm"])
        assert _same(row["share_pct"], release["share_of_mapped_%"])
        assert _same(row["worldcover_2021_area_sqkm"], release["worldcover_2021_area_sqkm"])
        assert _same(row["same_class_in_worldcover_2021_pct"], release["same_class_in_worldcover_2021_%"])
    counts = gis_export.agreement_matrix(model[window], reference[window])
    assert np.allclose(zonal.agreement_block(names, lc, wc, inside, gis_export.PX_KM2)["matrix_km2"], counts * gis_export.PX_KM2, atol=5e-5)


def test_scores_outside_zero_to_one_hundred_are_no_data_not_part_of_the_mean():
    lc = np.array([[1, 1, 1, 1]], np.uint8)
    conf = np.array([[60.0, 80.0, 255.0, np.nan]], np.float32)

    row = zonal.class_rows({1: "Built-up"}, lc, conf, None, np.ones(lc.shape, bool), PX_KM2)[0]

    assert row["mean_score_pct"] == 70.0 and row["pixels"] == 4
    assert row["worldcover_2021_area_sqkm"] is None and row["same_class_in_worldcover_2021_pct"] is None


def _stack(rng, h=16, w=16):
    dn = rng.integers(200, 4000, size=(2, 12, h, w)).astype(np.uint16)
    scl = rng.choice([4, 5, 6, 8, 9, 3], size=(2, h, w)).astype(np.uint16)
    valid = ~np.isin(scl, SCL_INVALID) & (dn[:, 0] > 0)
    lc = rng.integers(0, 6, size=(h, w)).astype(np.uint8)
    return dn, valid, lc


def _bands(dn, t):
    return {b: dn[t, BAND_INDEX[b]] for b in ("B02", "B03", "B04", "B08", "B11")}


def test_zone_index_rows_equal_the_full_tables_rows_when_the_zone_is_everything():
    dn, valid, lc = _stack(np.random.default_rng(5))
    dates = ["2026-01-20", "2026-04-13"]

    full = class_index_medians(dn, valid, lc, CLASS_NAMES, dates, [1])
    got = []
    for t, day in enumerate(dates):
        got += zone_index_rows(_bands(dn, t), valid[t], lc, np.ones(lc.shape, bool), CLASS_NAMES, day, t == 1)

    assert got == full


def test_zone_index_rows_for_a_smaller_zone_equal_the_full_tables_rows_of_just_those_pixels():
    dn, valid, lc = _stack(np.random.default_rng(6))
    window = (slice(3, 11), slice(2, 13))
    inside = np.zeros(lc.shape, bool)
    inside[window] = True

    full = class_index_medians(dn[:, :, window[0], window[1]], valid[:, window[0], window[1]], lc[window], CLASS_NAMES, ["a", "b"], [0, 1])
    got = []
    for t, day in enumerate(["a", "b"]):
        got += zone_index_rows(_bands(dn, t), valid[t], lc, inside, CLASS_NAMES, day, True)

    assert got == full


# --------------------------------------------------------------------------- composing the answer


def _area(**overrides) -> dict:
    area = {
        "vertices": 4, "drawn_area_sqkm": 0.0256, "area_sqkm": 0.0256, "pixels": 256, "mapped_pixels": 256,
        "mapped_fraction": 1.0, "inside_run_fraction": 1.0,
    }
    area.update(overrides)
    return area


def _row(class_id: int, pixels: int, **extra) -> dict:
    row = {
        "class_id": class_id, "class_name": NAMES[class_id], "pixels": pixels, "area_sqkm": pixels * PX_KM2, "area_hectares": pixels * PX_KM2 * 100,
        "share_pct": 0.0, "mean_score_pct": 80.0, "worldcover_2021_area_sqkm": 0.0, "same_class_in_worldcover_2021_pct": 90.0,
    }
    row.update(extra)
    return row


def _compose(record=None, *, classes=None, area=None, spectral=(), read=("landcover", "confidence", "worldcover", "source:0"), unread=None):
    return zonal.compose_zonal(
        record or _record(), area=area or _area(), classes=classes or [_row(3, 256)], agreement=None, spectral=list(spectral),
        read=list(read), unread=unread or {}, pixel_ha=0.01,
    )


def test_every_answer_leads_with_the_mapped_area_caveat_and_the_records_agreement_sentence():
    out = _compose()

    assert out["caveats"][0] == zonal.AREA_NOTE and "Olofsson et al., 2014" in zonal.AREA_NOTE
    assert any("not field-verified accuracy" in c for c in out["caveats"])
    assert out["notes"] == []
    assert out["sources"] == ["Land-cover map", "Confidence map", "WorldCover 2021 reference", "Sentinel-2 L2A, 2026-04-13"]


def test_water_on_either_side_adds_the_records_flooding_sentence():
    flood = [x for x in _record()["limitations"] if "floods seasonally" in x][0]

    mapped = _compose(classes=[_row(5, 40), _row(3, 216)])
    reference_only = _compose(classes=[_row(3, 256), _row(5, 0, worldcover_2021_area_sqkm=0.002)])
    neither = _compose(classes=[_row(3, 256), _row(5, 0)])

    assert flood in mapped["caveats"] and flood in reference_only["caveats"] and flood not in neither["caveats"]


def test_cropland_or_barren_adds_the_single_date_sentence_only_for_single_date_runs():
    crop = [_row(2, 100), _row(3, 156)]
    stack = _record(dates=("2026-04-13", "2026-01-20", "2025-11-02"))

    assert any("crop calendar" in c for c in _compose(classes=crop)["caveats"])
    assert not any("crop calendar" in c for c in _compose(stack, classes=crop)["caveats"])
    assert not any("crop calendar" in c for c in _compose()["caveats"])


def test_a_run_outside_the_training_domain_says_so():
    turkey = _record(corners=[[29.0, 37.6], [29.1, 37.6], [29.1, 37.5], [29.0, 37.5]])

    assert any("outside India" in c for c in _compose(turkey)["caveats"])
    assert not any("outside India" in c for c in _compose()["caveats"])


def test_unmapped_and_tiny_areas_are_called_out():
    unmapped = _compose(area=_area(mapped_pixels=192, mapped_fraction=0.75))
    tiny = _compose(area=_area(pixels=40, mapped_pixels=40, area_sqkm=0.004), classes=[_row(3, 40)])

    assert any("25% of the pixels inside the outline had no clear observation" in c for c in unmapped["caveats"])
    assert any("only 40 mapped pixels (about 0.40 ha)" in c for c in tiny["caveats"])
    assert not any("only" in c and "mapped pixels" in c for c in _compose()["caveats"])


def test_an_outline_partly_outside_the_run_is_noted_and_missing_data_become_notes():
    out = _compose(
        area=_area(inside_run_fraction=0.5),
        read=("landcover",),
        unread={"confidence": "missing", "worldcover": "unreadable", "source:0": "missing"},
    )

    text = " ".join(out["notes"])
    assert "50% of the outline you drew lies outside this run" in text
    assert "Reprocess it to add one" in text and "WorldCover 2021 reference could not be read just now" in text
    assert "for 2026-04-13 is not stored" in text
    assert out["sources"] == ["Land-cover map"]


def test_the_spectral_sentence_is_added_only_when_there_are_medians():
    rows = [{"clear_pixels": 12}]

    assert any("not field measurements" in c for c in _compose(spectral=rows)["caveats"])
    assert not any("not field measurements" in c for c in _compose()["caveats"])


def test_nothing_the_answer_says_calls_agreement_accuracy_or_a_difference_change():
    scenes = [
        _compose(),
        _compose(classes=[_row(5, 40), _row(2, 216)], spectral=[{"clear_pixels": 3}]),
        _compose(area=_area(mapped_pixels=100, inside_run_fraction=0.4), unread={"confidence": "missing"}),
    ]
    for out in scenes:
        text = " ".join([*out["caveats"], *out["notes"], *out["sources"]]).lower().replace("not field-verified accuracy", "")

        assert "accuracy" not in text and "change detect" not in text and "detected" not in text


# --------------------------------------------------------------------------- measuring an outline on stored rasters


class _Storage:
    """Signed URLs are local paths here; GDAL opens them the same way."""

    def __init__(self, files):
        self.files = files
        self.downloads = []

    def presign_download(self, key, expires_in_seconds, **_):
        return str(self.files[key])

    def download_file(self, key, destination):
        self.downloads.append(key)
        shutil.copyfile(self.files[key], destination)


def _write(path: Path, data: np.ndarray, dtype: str) -> None:
    with rasterio.open(
        path, "w", driver="GTiff", width=GRID.width, height=GRID.height, count=data.shape[0], dtype=dtype,
        crs=f"EPSG:{GRID.epsg}", transform=Affine(*GRID.transform),
    ) as dst:
        dst.write(data.astype(dtype))


def _planted():
    rng = np.random.default_rng(11)
    lc = rng.integers(0, 6, size=(16, 16)).astype(np.uint8)
    wc = rng.integers(0, 6, size=(16, 16)).astype(np.uint8)
    conf = rng.integers(0, 101, size=(16, 16)).astype(np.uint8)
    conf[lc == 0] = 255
    source = rng.integers(200, 4000, size=(13, 16, 16)).astype(np.uint16)
    source[12] = rng.choice([4, 5, 6, 8, 9, 3], size=(16, 16))
    return lc, wc, conf, source


@pytest.fixture
def stored(tmp_path):
    lc, wc, conf, source = _planted()
    arrays = {"lc": (lc[None], "uint8"), "conf": (conf[None], "uint8"), "wc": (wc[None], "uint8"), "src": (source, "uint16")}
    files = {}
    for key, (data, dtype) in arrays.items():
        files[key] = tmp_path / f"{key}.tif"
        _write(files[key], data, dtype)
    rasters = {
        name: {"logical_key": key, "storage_key": key, "size_bytes": files[key].stat().st_size}
        for name, key in (("landcover", "lc"), ("confidence", "conf"), ("worldcover", "wc"), ("source:0", "src"))
    }
    return _Storage(files), rasters, (lc, wc, conf, source)


def _utm_ring(rect):
    """A [lon, lat] ring for a rectangle given in the grid's UTM metres (xmin, ymin, xmax, ymax)."""
    xs = [rect[0], rect[2], rect[2], rect[0]]
    ys = [rect[3], rect[3], rect[1], rect[1]]
    lons, lats = _transform(GRID.epsg, 4326, xs, ys)
    return [list(p) for p in zip(lons, lats)]


def _pixels_rect(row0, row1, col0, col1):
    return (GRID.x0 + col0 * 10, GRID.y_top - row1 * 10, GRID.x0 + col1 * 10, GRID.y_top - row0 * 10)


def _expected(planted, inside):
    lc, wc, conf, source = planted
    conf_f = conf.astype(np.float32)
    valid = ~np.isin(source[12], SCL_INVALID) & (source[0] > 0)
    bands = {b: source[BAND_INDEX[b]] for b in ("B02", "B03", "B04", "B08", "B11")}
    return (
        zonal.class_rows(NAMES, lc, conf_f, wc, inside, PX_KM2),
        zonal.agreement_block(NAMES, lc, wc, inside, PX_KM2),
        zone_index_rows(bands, valid, lc, inside, CLASS_NAMES, "2026-04-13", True),
    )


def test_an_outline_around_the_whole_run_reproduces_the_whole_run_numbers(stored):
    storage, rasters, planted = stored
    classes, agreement, spectral = _expected(planted, np.ones((16, 16), bool))

    out = zonal.measure(storage, rasters, _record(), GRID, _utm_ring(GRID.bounds))

    assert out["classes"] == classes and out["agreement"] == agreement and out["spectral"] == spectral
    assert out["area"]["pixels"] == 256 and out["area"]["mapped_pixels"] == int((planted[0] > 0).sum())
    assert out["area"]["inside_run_fraction"] == 1.0 and out["area"]["vertices"] == 4
    assert out["area"]["area_sqkm"] == pytest.approx(256 * PX_KM2)
    assert out["area"]["drawn_area_sqkm"] == pytest.approx(0.0256, abs=1e-4)
    assert out["notes"] == [] and storage.downloads == []  # windowed reads only


def test_an_outline_on_pixel_edges_equals_the_tables_of_just_those_pixels(stored):
    storage, rasters, planted = stored
    inside = np.zeros((16, 16), bool)
    inside[4:12, 3:11] = True
    classes, agreement, spectral = _expected(planted, inside)

    out = zonal.measure(storage, rasters, _record(), GRID, _utm_ring(_pixels_rect(4, 12, 3, 11)))

    assert out["area"]["pixels"] == 64
    assert out["classes"] == classes and out["agreement"] == agreement and out["spectral"] == spectral


def test_an_outline_is_closed_for_you_and_a_closing_corner_changes_nothing(stored):
    storage, rasters, _ = stored
    ring = _utm_ring(_pixels_rect(4, 12, 3, 11))

    open_ring = zonal.measure(storage, rasters, _record(), GRID, ring)
    closed_ring = zonal.measure(storage, rasters, _record(), GRID, [*ring, ring[0]])

    assert open_ring == closed_ring and open_ring["area"]["vertices"] == 4


def test_an_outline_half_outside_the_run_measures_the_half_inside_and_says_so(stored):
    storage, rasters, _ = stored
    x0, ybottom, _, ytop = GRID.bounds

    out = zonal.measure(storage, rasters, _record(), GRID, _utm_ring((x0 - 80, ybottom, x0 + 80, ytop)))

    assert out["area"]["pixels"] == 128 and out["area"]["inside_run_fraction"] == pytest.approx(0.5, abs=1e-3)
    assert any("50% of the outline you drew lies outside this run" in n for n in out["notes"])


@pytest.mark.parametrize(
    ("ring", "detail"),
    [
        ("far", "does not overlap"),
        ("bowtie", "crosses itself"),
        ("line", "straight line"),
        ("speck", "too small"),
    ],
)
def test_outlines_that_cannot_be_measured_are_a_422(stored, ring, detail):
    storage, rasters, _ = stored
    x0, ybottom, xright, ytop = GRID.bounds
    straight = _transform(GRID.epsg, 4326, [x0 + 20] * 3, [ytop - 20, ytop - 60, ytop - 100])  # three corners in one line
    rings = {
        "far": _utm_ring((x0 + 5000, ybottom, x0 + 5100, ytop)),
        "bowtie": _utm_ring((x0, ybottom, xright, ytop)),
        "line": [list(p) for p in zip(*straight)],
        "speck": _utm_ring((x0 + 21, ytop - 29, x0 + 24, ytop - 26)),  # 3 m square, no 10 m pixel centre inside it
    }
    outline = rings[ring]
    if ring == "bowtie":
        outline = [outline[0], outline[2], outline[1], outline[3]]  # the rectangle's corners in a crossing order

    with pytest.raises(ProbeError) as error:
        zonal.measure(storage, rasters, _record(), GRID, outline)

    assert error.value.status == 422 and detail in error.value.detail


def test_without_the_optional_rasters_the_class_table_still_answers_and_says_what_is_missing(stored):
    storage, rasters, planted = stored
    for name in ("confidence", "worldcover", "source:0"):
        rasters.pop(name)

    out = zonal.measure(storage, rasters, _record(), GRID, _utm_ring(GRID.bounds))

    assert out["agreement"] is None and out["spectral"] == []
    assert all(c["mean_score_pct"] is None and c["worldcover_2021_area_sqkm"] is None for c in out["classes"])
    assert [c["pixels"] for c in out["classes"]] == [int((planted[0] == i).sum()) for i in range(1, 6)]
    assert len(out["notes"]) == 3 and out["sources"] == ["Land-cover map"]


def test_a_run_without_its_class_map_cannot_be_measured(stored):
    storage, rasters, _ = stored
    rasters.pop("landcover")

    with pytest.raises(ProbeError) as error:
        zonal.measure(storage, rasters, _record(), GRID, _utm_ring(GRID.bounds))

    assert error.value.status == 409
