"""probe_point: the spot reader the inspector route and the chat share, with the raster reads faked."""

from __future__ import annotations

import pytest

from app.services.optical import probe
import optical_selection_fixtures as fx


class _Grid:
    """A 100 x 100 grid of 0.001 degree pixels whose north-west corner is (83.0, 18.0)."""

    def pixel_of(self, lon, lat):
        if lon != lon or abs(lon) > 1e6:
            raise OverflowError("no finite position on this grid")
        col, row = int((lon - 83.0) / 0.001), int((18.0 - lat) / 0.001)
        return (row, col) if 0 <= row < 100 and 0 <= col < 100 else None

    def bboxes_lonlat(self, windows):
        (row0, row1, col0, col1), = windows
        return [(83.0 + col0 * 0.001, 18.0 - row1 * 0.001, 83.0 + col1 * 0.001, 18.0 - row0 * 0.001)]


def test_locate_gives_the_pixel_and_its_centre():
    row, col, centre = probe.locate(_Grid(), 83.0125, 17.9875)

    assert (row, col) == (12, 12)
    assert centre == pytest.approx([83.0125, 17.9875])


@pytest.mark.parametrize(("lon", "lat"), [(82.9, 17.9), (83.05, 18.5), (float("nan"), 17.9), (1e9, 17.9)])
def test_a_spot_outside_the_grid_or_off_its_zone_has_no_pixel(lon, lat):
    assert probe.locate(_Grid(), lon, lat) is None


def test_probe_point_reads_the_located_pixel_and_composes_what_the_inspector_shows(monkeypatch):
    seen = {}

    def fake_read(storage, rasters, *, row, col, n_dates):
        seen.update(storage=storage, rasters=rasters, row=row, col=col, n_dates=n_dates)
        return probe.PixelValues(
            landcover=3, confidence=87.0, probabilities=[2, 3, 87, 4, 4], worldcover=3,
            dates={0: probe.DateValues(scl=4, clear=True, indices={"ndvi": 0.5, "mndwi": -0.3, "ndbi": -0.2})},
            read=["landcover", "confidence", "probabilities", "worldcover"],
        )

    monkeypatch.setattr(probe, "read_pixel_values", fake_read)
    record = fx.record(two_dates=False)
    rows = [{"logical_key": "source:s2-subset-t0:v1", "storage_key": "k/0", "size_bytes": 1}]

    result = probe.probe_point("storage", rows, record, _Grid(), 83.0125, 17.9875)

    assert (seen["storage"], seen["row"], seen["col"], seen["n_dates"]) == ("storage", 12, 12, 1)
    assert set(seen["rasters"]) == {"source:0"}  # found from the run's own rows
    assert result["pixel"]["row"] == 12 and result["pixel"]["col"] == 12
    assert result["map_class"] == {"class_id": 3, "class_name": "Forest & natural vegetation"}
    assert result["score_pct"] == 87 and result["worldcover"]["agrees"] is True


def test_probe_point_outside_the_run_is_a_422_that_never_reads_a_raster(monkeypatch):
    def never(*args, **kwargs):
        raise AssertionError("no raster may be read for a spot outside the run")

    monkeypatch.setattr(probe, "read_pixel_values", never)

    with pytest.raises(probe.ProbeError) as raised:
        probe.probe_point("storage", [], fx.record(), _Grid(), 82.0, 17.0)

    assert (raised.value.status, raised.value.detail) == (422, "That spot is outside this run's area.")
