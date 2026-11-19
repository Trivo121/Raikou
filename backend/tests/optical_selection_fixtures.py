"""Shared fixtures for the optical selection chat tests: one run record, and what the page's own
tools return for a spot and for an outlined area, built with the real composers so a change in
their output shape is caught here."""

from __future__ import annotations

from app.services.optical import probe, zonal
from app.services.optical.record import build_optical_record

SCENE_ID = "6079c678-e128-49be-91cf-d53b21ecbec8"
RECORD_ARTIFACT = "0b0e0c4a-5d0c-4c55-9a1d-2b3c4d5e6f70"
NAMES = ["Built-up", "Agriculture", "Forest & natural vegetation", "Barren / wasteland", "Water bodies & wetlands"]
SHARES = [37.45, 2.07, 54.77, 2.58, 3.13]
ALL_CLASSES = dict(enumerate(NAMES, start=1))

POINT_SELECTION = {"kind": "point", "lon": 83.2, "lat": 17.7}
AREA_SELECTION = {"kind": "area", "polygon": [[83.2, 17.7], [83.22, 17.7], [83.22, 17.72], [83.2, 17.72]]}


def record(*, two_dates: bool = True) -> dict:
    stats = [
        {
            "class_id": str(i), "class_name": name, "area_sqkm": str(round(share * 1.0322, 4)),
            "area_hectares": str(round(share * 103.22, 2)), "share_of_mapped_%": str(share), "mean_score_%": "88.0",
            "worldcover_2021_area_sqkm": "10.0", "same_class_in_worldcover_2021_%": "80.0",
        }
        for i, (name, share) in enumerate(zip(NAMES, SHARES), start=1)
    ]
    matrix = [[0.0] * 5 for _ in range(5)]
    for i in range(5):
        matrix[i][i] = 18.0
    matrix[1][0] = 1.2
    matrix[2][1] = 0.4
    steps = [{"index": 0, "sensing_start": "2026-04-13T04:52:41+00:00", "valid_fraction": 1.0, "season": "summer"}]
    if two_dates:
        steps.append({"index": 1, "sensing_start": "2026-02-01T04:52:41+00:00", "valid_fraction": 0.2, "season": "winter"})
    summary = {
        "grid": {"epsg": 32644, "width": 1016, "height": 1016, "res": 10.0},
        "corners_lonlat": [[83.19, 17.77], [83.29, 17.77], [83.29, 17.67], [83.19, 17.67]],
        "timesteps": steps,
        "timesteps_used": [0],
        "run": {"valid_fraction": 0.9998},
        "stats": stats,
        "agreement": {"classes": NAMES, "matrix_km2": matrix},
        "model": {
            "name": "Raikou OlmoEarth India LULC (5 classes)", "version": "0.1.0", "base_model": "allenai/OlmoEarth-v1_2-Base",
            "single_date": {"agreement_overall": 0.8592, "mean_iou": 0.6385, "macro_f1": 0.7384},
        },
        "artifacts": {"lulc": "11111111-1111-4111-8111-111111111111", "true_color": "22222222-2222-4222-8222-222222222222"},
    }
    return build_optical_record(
        scene={"id": SCENE_ID, "name": "Land cover 2026-04-13"}, acquisition={"processing_units": 17.0}, summary=summary
    )


def point_facts(rec: dict | None = None, **overrides) -> dict:
    """What "Inspect a spot" returns for a clear forest pixel that WorldCover also calls forest."""
    values = dict(
        landcover=3, confidence=87.0, probabilities=[2, 3, 87, 4, 4], worldcover=3,
        dates={
            0: probe.DateValues(scl=4, clear=True, indices={"ndvi": 0.6667, "mndwi": -0.3333, "ndbi": -0.25}),
            1: probe.DateValues(scl=9, clear=False),
        },
        read=["landcover", "confidence", "probabilities", "worldcover"], unread={},
    )
    values.update(overrides)
    return probe.compose_probe(rec or record(), row=6, col=9, centre_lonlat=(83.2, 17.7), values=probe.PixelValues(**values))


def zone_facts(rec: dict | None = None, *, mapped: bool = True, reference: bool = True, with_spectral: bool = True) -> dict:
    """What "Measure an area" returns for a 2.31 km2 outline."""
    area = {
        "vertices": 4, "drawn_area_sqkm": 2.4, "area_sqkm": 2.31, "pixels": 23100,
        "mapped_pixels": 22800 if mapped else 0, "mapped_fraction": 0.987 if mapped else 0.0, "inside_run_fraction": 1.0,
    }
    classes = []
    for i, (name, share) in enumerate(zip(NAMES, SHARES), start=1):
        pixels = int(22800 * share / 100) if mapped else 0
        classes.append({
            "class_id": i, "class_name": name, "pixels": pixels, "area_sqkm": round(pixels * 1e-4, 4),
            "area_hectares": round(pixels * 0.01, 2), "share_pct": share if mapped else 0.0, "mean_score_pct": 88.0 if mapped else None,
            "worldcover_2021_area_sqkm": 0.5 if reference else None, "same_class_in_worldcover_2021_pct": 80.0 if reference else None,
        })
    matrix = [[0.8 if i == j else 0.0 for j in range(5)] for i in range(5)]
    matrix[1][0] = 0.21
    matrix[2][1] = 0.05
    agreement = {"classes": NAMES, "matrix_km2": matrix, "compared_sqkm": 2.2, "overall_pct": 85.9} if reference else None
    spectral = [
        {"date": "2026-04-13", "used_by_model": True, "class_id": 3, "class_name": NAMES[2], "clear_pixels": 12000,
         "clear_area_sqkm": 1.2, "ndvi_median": 0.61, "mndwi_median": -0.4, "ndbi_median": -0.1},
        {"date": "2026-04-13", "used_by_model": True, "class_id": 1, "class_name": NAMES[0], "clear_pixels": 8000,
         "clear_area_sqkm": 0.8, "ndvi_median": 0.18, "mndwi_median": -0.12, "ndbi_median": 0.04},
    ] if (with_spectral and mapped) else []
    read = ["landcover", "confidence", *(["worldcover"] if reference else []), *(["source:0"] if spectral else [])]
    unread = {} if reference else {"worldcover": "missing"}
    return zonal.compose_zonal(
        rec or record(), area=area, classes=classes, agreement=agreement, spectral=spectral, read=read, unread=unread, pixel_ha=0.01
    )
