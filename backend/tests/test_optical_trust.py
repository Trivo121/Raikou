"""The trust layers of an optical run: weak spots and differences from WorldCover, drawn from stored rasters."""

from __future__ import annotations

import base64
from io import BytesIO
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

from app.services.optical import probe, trust
import optical_selection_fixtures as fx

CORNERS = [[83.19, 17.77], [83.29, 17.77], [83.29, 17.67], [83.19, 17.67]]
WATER = 5


def _decode(data_url: str) -> np.ndarray:
    assert data_url.startswith("data:image/png;base64,")
    return np.array(Image.open(BytesIO(base64.b64decode(data_url.split(",", 1)[1]))).convert("RGBA"))


# --------------------------------------------------------------------------
# Which pixels are flagged
# --------------------------------------------------------------------------


def test_weak_spots_are_tiered_by_score_and_unmapped_pixels_are_their_own_class():
    lc = np.array([[1, 1, 1, 0], [2, 2, 3, 3]], np.uint8)
    conf = np.array([[90, 60, 40, 255], [69, 70, 49, 50]], np.uint8)

    index = trust.weak_spot_index(lc, conf)

    assert index.tolist() == [
        [0, trust.UNSURE_SPOT, trust.WEAK_SPOT, trust.NOT_MAPPED],
        [trust.UNSURE_SPOT, 0, trust.WEAK_SPOT, trust.UNSURE_SPOT],  # 70 is not below 70, and 50 is not below 50
    ]
    assert index.dtype == np.uint8


def test_a_mapped_pixel_without_a_score_is_not_flagged_and_nan_is_no_data():
    lc = np.array([[1, 1]], np.uint8)

    assert trust.weak_spot_index(lc, np.array([[255, 255]], np.uint8)).tolist() == [[0, 0]]
    assert trust.weak_spot_index(lc, np.array([[np.nan, 30.0]], np.float32)).tolist() == [[0, trust.WEAK_SPOT]]


def test_pixels_that_differ_from_worldcover_are_flagged_and_those_with_water_are_apart():
    lc = np.array([[1, 2, 0, 5], [3, 3, 5, 1]], np.uint8)
    wc = np.array([[1, 1, 3, 5], [3, 0, 1, 2]], np.uint8)

    index = trust.differs_index(lc, wc, WATER)

    assert index.tolist() == [[0, trust.DIFFERS, 0, 0], [0, 0, trust.DIFFERS_WATER, trust.DIFFERS]]
    # With no water class at all, every difference is the plain kind.
    assert trust.differs_index(lc, wc, None).tolist() == [[0, 1, 0, 0], [0, 0, 1, 1]]


def test_the_png_is_a_palette_image_transparent_where_nothing_is_flagged():
    index = np.array([[0, trust.WEAK_SPOT], [trust.UNSURE_SPOT, trust.NOT_MAPPED]], np.uint8)

    pixels = _decode(trust.png_data_url(index, trust.WEAK_SPOTS_COLORS))

    assert pixels.shape == (2, 2, 4)
    assert pixels[0, 0, 3] == 0  # transparent
    assert tuple(pixels[0, 1]) == (0xEF, 0x44, 0x44, 217)
    assert tuple(pixels[1, 0]) == (0xF5, 0x9E, 0x0B, 204)
    assert tuple(pixels[1, 1]) == (0xA1, 0xA1, 0xAA, 140)


# --------------------------------------------------------------------------
# The response
# --------------------------------------------------------------------------


def _arrays():
    """A 10 x 10 run: 100 pixels of 10 m, 100 m2 each."""
    lc = np.full((10, 10), 3, np.uint8)
    lc[0, :] = 0  # 10 unmapped
    conf = np.full((10, 10), 95, np.uint8)
    conf[1, :5] = 30  # 5 below 50
    conf[2, :8] = 60  # 8 from 50 to 69
    conf[0, :] = 255
    wc = np.full((10, 10), 3, np.uint8)
    wc[3, :4] = 1  # 4 differ, none with water
    wc[4, :2] = WATER  # 2 differ with water
    return lc, conf, wc


def _compose(**overrides):
    lc, conf, wc = _arrays()
    args = dict(lc=lc, conf=conf, wc=wc, corners=CORNERS, res=10.0, read=["landcover", "confidence", "worldcover"], unread={})
    args.update(overrides)
    return trust.compose_trust(fx.record(), **args)


def test_the_weak_spots_layer_counts_each_tier_in_the_mapped_area():
    layer = _compose()["layers"][0]

    assert (layer["id"], layer["label"]) == ("weak_spots", "Weak spots")
    assert layer["unavailable"] is None and layer["basis"] == "Shares are of the mapped area."
    # 90 mapped pixels of 100 m2 each: 5 + 8 = 13 flagged, 10 unmapped.
    assert layer["summary"] == "14.4% of the mapped area (1,300 m²) has a score below 70%: 500 m² below 50% and 800 m² from 50 to 69%."
    assert [(e["label"], e["area_sqkm"], e["share_pct"], e["color"]) for e in layer["legend"]] == [
        ("Score below 50%", 0.0005, 5.6, "#ef4444"),
        ("Score 50 to 69%", 0.0008, 8.9, "#f59e0b"),
        ("No clear observation", 0.001, None, "#a1a1aa"),
    ]
    image = layer["image"]
    assert (image["width"], image["height"], image["corners_lonlat"]) == (10, 10, CORNERS)
    pixels = _decode(image["data_url"])
    assert pixels[0, 0, 3] == 140 and tuple(pixels[1, 0, :3]) == (0xEF, 0x44, 0x44) and pixels[1, 9, 3] == 0


def test_the_differs_layer_counts_differences_apart_from_those_involving_water():
    layer = _compose()["layers"][1]

    assert (layer["id"], layer["label"]) == ("differs", "Differs from WorldCover")
    assert layer["basis"] == "Shares are of the area both maps cover."
    # 90 pixels are in both maps; 4 + 2 differ.
    assert layer["summary"] == (
        "The map and WorldCover 2021 differ on 6.7% of the 9,000 m² they both cover (600 m²). "
        "33% of that involves water, where agreement varies with the flood date."
    )
    assert [(e["label"], e["area_sqkm"], e["share_pct"]) for e in layer["legend"]] == [
        ("Differ", 0.0004, 4.4),
        ("Differ where water is involved", 0.0002, 2.2),
    ]


def test_the_caveats_are_the_records_own_words_and_the_water_one_comes_only_with_water():
    weak, differs = _compose()["layers"]
    limits = fx.record()["limitations"]

    assert weak["caveats"][0] in limits and "not field-verified accuracy" in weak["caveats"][0]
    assert weak["caveats"][-1] == "A low score marks where to look first, not where the map is wrong."
    assert differs["caveats"][0] in limits and "mix real change with errors" in differs["caveats"][0]
    assert any("floods seasonally" in c for c in differs["caveats"])

    lc, conf, wc = _arrays()
    wc[4, :2] = 3  # no difference involves water now
    plain = _compose(wc=wc)["layers"][1]
    assert not any("floods seasonally" in c for c in plain["caveats"]) and "involves water" not in plain["summary"]


def test_wording_never_claims_accuracy_or_change_detected():
    for layer in _compose()["layers"]:
        text = " ".join([layer["summary"], layer["basis"], *layer["caveats"], *(e["label"] for e in layer["legend"])]).lower()
        cleaned = text.replace("not field-verified accuracy", "")
        assert "accuracy" not in cleaned and "accurate" not in cleaned
        assert "change detected" not in cleaned and "has changed" not in cleaned


def test_a_run_that_agrees_everywhere_or_has_nothing_mapped_says_so():
    lc, conf, wc = _arrays()
    agree = _compose(wc=lc.copy())["layers"][1]
    nothing = _compose(lc=np.zeros_like(lc))["layers"]

    assert agree["summary"] == "The map and WorldCover 2021 agree on every pixel they both cover (9,000 m²)."
    assert trust._area(2.5) == "2.50 km²" and trust._area(0.25) == "25.0 ha" and trust._area(0.0013) == "1,300 m²"
    assert [e["area_sqkm"] for e in agree["legend"]] == [0.0, 0.0]
    assert nothing[0]["summary"] == "No pixel in this run has a clear observation, so there is nothing to score."
    assert nothing[1]["summary"] == "The map and WorldCover 2021 have no pixels in common to compare."
    assert all(e["share_pct"] is None for e in nothing[0]["legend"])


def test_a_layer_whose_raster_is_missing_or_unreadable_says_why_and_the_other_is_still_drawn():
    result = _compose(conf=None, read=["landcover", "worldcover"], unread={"confidence": "missing"})
    weak, differs = result["layers"]

    assert weak["image"] is None and weak["legend"] == [] and weak["unavailable"] == probe.MISSING_NOTES[probe.CONFIDENCE]
    assert differs["image"] is not None and differs["unavailable"] is None
    assert result["sources"] == ["Land-cover map", "WorldCover 2021 reference"]

    result = _compose(wc=None, read=["landcover", "confidence"], unread={"worldcover": "unreadable"})
    assert result["layers"][1]["unavailable"] == "WorldCover 2021 reference could not be read just now."
    assert result["layers"][0]["image"] is not None


# --------------------------------------------------------------------------
# Reading the rasters
# --------------------------------------------------------------------------


class _Grid:
    width, height, res = 10, 10, 10.0

    def corners_lonlat(self):
        return CORNERS


def _fake_reader(monkeypatch, *, missing=(), broken=()):
    lc, conf, wc = _arrays()
    by_key = {"landcover": lc, "confidence": conf, "worldcover": wc}
    seen = []

    def read_window(storage, info, window, indexes):
        seen.append((info["name"], window.width, window.height, indexes))
        if info["name"] in broken:
            raise OSError("storage is down")
        return by_key[info["name"]][np.newaxis]

    monkeypatch.setattr(trust, "read_window", read_window)
    rasters = {name: {"name": name, "storage_key": f"k/{name}"} for name in by_key if name not in missing}
    return rasters, seen


def test_measure_reads_each_whole_raster_once_and_draws_both_layers(monkeypatch):
    rasters, seen = _fake_reader(monkeypatch)

    result = trust.measure("storage", rasters, fx.record(), _Grid())

    assert seen == [("landcover", 10, 10, None), ("confidence", 10, 10, None), ("worldcover", 10, 10, None)]
    assert [layer["id"] for layer in result["layers"]] == ["weak_spots", "differs"]
    assert result["sources"] == ["Land-cover map", "Confidence map", "WorldCover 2021 reference"]


def test_measure_without_the_class_map_is_a_409_and_an_unreadable_one_a_503(monkeypatch):
    rasters, _ = _fake_reader(monkeypatch, missing=("landcover",))
    with pytest.raises(probe.ProbeError) as raised:
        trust.measure("storage", rasters, fx.record(), _Grid())
    assert (raised.value.status, raised.value.detail) == (409, "This run's land-cover map is not stored, so there is nothing to check.")

    rasters, _ = _fake_reader(monkeypatch, broken=("landcover",))
    with pytest.raises(probe.ProbeError) as raised:
        trust.measure("storage", rasters, fx.record(), _Grid())
    assert raised.value.status == 503


def test_measure_survives_an_optional_raster_that_cannot_be_read(monkeypatch):
    rasters, _ = _fake_reader(monkeypatch, broken=("worldcover",), missing=("confidence",))

    weak, differs = trust.measure("storage", rasters, fx.record(), _Grid())["layers"]

    assert weak["unavailable"] == probe.MISSING_NOTES[probe.CONFIDENCE]
    assert differs["unavailable"] == "WorldCover 2021 reference could not be read just now."
