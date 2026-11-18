"""Class statistics for an area drawn inside a finished optical run.

The counting rules are the release's own (``raikou_phase0.gis_export.class_stats`` and
``agreement_matrix``), applied to the 10 m pixels whose centres fall inside the outline, so an
outline that covers the whole run reproduces the run's class table. Areas are counts of map
pixels (mapped area), not error-adjusted area estimates (Olofsson et al., 2014).

Geometry and composition use the standard library only; numpy and rasterio are imported inside
the functions that need them, so those parts can be tested without the raster stack.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Sequence

from app.services.optical.probe import (
    AGREEMENT_NOTE,
    CONFIDENCE,
    LANDCOVER,
    MISSING_NOTES,
    RASTER_LABELS,
    WORLDCOVER,
    ProbeError,
    class_names,
    matching_limitations,
    read_window,
)

logger = logging.getLogger(__name__)

Point = tuple[float, float]

AREA_NOTE = (
    "Areas count 10 m map pixels whose centres fall inside your outline (mapped area). "
    "They are not error-adjusted area estimates (Olofsson et al., 2014)."
)
NO_OVERLAP = "That outline does not overlap this run's area."
CROSSES_ITSELF = "The outline crosses itself. Draw it again without crossing lines."
IN_A_LINE = "The corners lie in a straight line. Draw an area."
TOO_SMALL = "That area is too small to contain the centre of a 10 m pixel. Draw a larger one."
# An outline enclosing less than this is a line, whatever rounding in the projection says.
MIN_DRAWN_M2 = 1.0
# Below this many mapped pixels (about 1 ha) shares are rough.
SMALL_AREA_PIXELS = 100
# Say so when more than this share of the pixels inside the outline is unmapped.
UNMAPPED_NOTE_FRACTION = 0.02


# --------------------------------------------------------------------------- geometry (standard library only)


def normalise_ring(points: Sequence[Sequence[float]]) -> list[Point]:
    """The corners without repeats, and without a closing corner equal to the first."""
    ring: list[Point] = []
    for lon, lat in points:
        corner = (float(lon), float(lat))
        if not ring or corner != ring[-1]:
            ring.append(corner)
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring.pop()
    if len(ring) < 3:
        raise ProbeError(422, "Draw at least three different corners.")
    return ring


def ring_area(ring: Sequence[Point]) -> float:
    """The area a ring encloses (the shoelace formula), in the ring's own units squared."""
    total = 0.0
    for (x1, y1), (x2, y2) in zip(ring, [*ring[1:], ring[0]]):
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _within(a: Point, b: Point, p: Point) -> bool:
    """Whether p, already known to be collinear with a-b, lies inside that segment's box."""
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _segments_meet(p1: Point, p2: Point, p3: Point, p4: Point) -> bool:
    d1, d2 = _cross(p3, p4, p1), _cross(p3, p4, p2)
    d3, d4 = _cross(p1, p2, p3), _cross(p1, p2, p4)
    if ((d1 > 0 > d2) or (d1 < 0 < d2)) and ((d3 > 0 > d4) or (d3 < 0 < d4)):
        return True
    return (
        (d1 == 0 and _within(p3, p4, p1))
        or (d2 == 0 and _within(p3, p4, p2))
        or (d3 == 0 and _within(p1, p2, p3))
        or (d4 == 0 and _within(p1, p2, p4))
    )


def is_simple(ring: Sequence[Point]) -> bool:
    """True when no two edges of the ring meet except at the corner they share."""
    n = len(ring)
    for i in range(n):
        a1, a2 = ring[i], ring[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue  # neighbouring edges share a corner by construction
            if _segments_meet(a1, a2, ring[j], ring[(j + 1) % n]):
                return False
    return True


def clip_ring(ring: Sequence[Point], xmin: float, ymin: float, xmax: float, ymax: float) -> list[Point]:
    """The ring cut to a rectangle (Sutherland-Hodgman). Fewer than three corners left means no overlap."""

    def cut(points: list[Point], inside: Any, meet: Any) -> list[Point]:
        out: list[Point] = []
        for i, current in enumerate(points):
            previous = points[i - 1]
            if inside(current):
                if not inside(previous):
                    out.append(meet(previous, current))
                out.append(current)
            elif inside(previous):
                out.append(meet(previous, current))
        return out

    def at_x(x: float) -> Any:
        return lambda a, b: (x, a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]))

    def at_y(y: float) -> Any:
        return lambda a, b: (a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]), y)

    points = list(ring)
    for inside, meet in (
        (lambda p: p[0] >= xmin, at_x(xmin)),
        (lambda p: p[0] <= xmax, at_x(xmax)),
        (lambda p: p[1] >= ymin, at_y(ymin)),
        (lambda p: p[1] <= ymax, at_y(ymax)),
    ):
        if not points:
            break
        points = cut(points, inside, meet)
    return points


def pixel_window(grid: Any, ring: Sequence[Point]) -> tuple[int, int, int, int]:
    """(row0, row1, col0, col1): the grid pixels a ring's bounding box touches, clipped to the grid."""
    res = grid.res
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    col0 = max(0, math.floor((min(xs) - grid.x0) / res))
    col1 = min(grid.width, math.ceil((max(xs) - grid.x0) / res))
    row0 = max(0, math.floor((grid.y_top - max(ys)) / res))
    row1 = min(grid.height, math.ceil((grid.y_top - min(ys)) / res))
    return row0, row1, col0, col1


def project_ring(grid: Any, ring: Sequence[Point]) -> list[Point]:
    """The ring's corners in the run's UTM zone, in metres."""
    from app.services.optical.grid import _transform

    try:
        xs, ys = _transform(4326, grid.epsg, [p[0] for p in ring], [p[1] for p in ring])
    except Exception:
        raise ProbeError(422, NO_OVERLAP) from None
    points = list(zip(xs, ys))
    if not all(math.isfinite(x) and math.isfinite(y) for x, y in points):
        raise ProbeError(422, NO_OVERLAP)  # so far from the zone that it has no position on the grid
    return points


# --------------------------------------------------------------------------- statistics (numpy)


def class_rows(
    names: dict[int, str], lc: Any, conf: Any, wc: Any, inside: Any, px_km2: float
) -> list[dict[str, Any]]:
    """One row per class for the pixels of ``inside``, by the release's ``class_stats`` rules.

    ``lc`` and ``wc`` are the exported class rasters (1..K, 0 no data); ``conf`` is the score
    raster as floats (anything outside 0-100 is no data) or None; ``wc`` may be None.
    """
    import numpy as np

    mapped = max(int((inside & (lc > 0)).sum()), 1)
    scorable = None if conf is None else (np.isfinite(conf) & (conf >= 0) & (conf <= 100))
    rows: list[dict[str, Any]] = []
    for class_id in sorted(names):
        in_class = inside & (lc == class_id)
        count = in_class.sum()
        row: dict[str, Any] = {
            "class_id": class_id,
            "class_name": names[class_id],
            "pixels": int(count),
            "area_sqkm": float(round(count * px_km2, 4)),
            "area_hectares": float(round(count * px_km2 * 100, 2)),
            "share_pct": float(round(100 * count / mapped, 2)),
            "mean_score_pct": None,
            "worldcover_2021_area_sqkm": None,
            "same_class_in_worldcover_2021_pct": None,
        }
        if scorable is not None:
            scored = in_class & scorable
            if scored.any():
                row["mean_score_pct"] = float(round(float(conf[scored].astype(np.float64).mean()), 1))
        if wc is not None:
            row["worldcover_2021_area_sqkm"] = float(round((inside & (wc == class_id)).sum() * px_km2, 4))
            both = in_class & (wc > 0)
            if both.any():
                row["same_class_in_worldcover_2021_pct"] = float(round(100 * float((wc[both] == class_id).mean()), 1))
        rows.append(row)
    return rows


def agreement_block(names: dict[int, str], lc: Any, wc: Any, inside: Any, px_km2: float) -> dict[str, Any]:
    """The agreement matrix in km2 (rows WorldCover 2021, columns this map) over pixels where both have data."""
    import numpy as np

    ids = sorted(names)
    k = len(ids)
    both = inside & (lc > 0) & (wc > 0) & (lc <= k) & (wc <= k)
    index = (wc[both].astype(np.int64) - 1) * k + (lc[both].astype(np.int64) - 1)
    counts = np.bincount(index, minlength=k * k).reshape(k, k)
    total = int(counts.sum())
    return {
        "classes": [names[i] for i in ids],
        "matrix_km2": [[float(round(float(v) * px_km2, 4)) for v in row] for row in counts],
        "compared_sqkm": float(round(total * px_km2, 4)),
        "overall_pct": float(round(100 * int(np.trace(counts)) / total, 1)) if total else None,
    }


# --------------------------------------------------------------------------- composing the answer


def _day(step: dict[str, Any]) -> str:
    return str(step.get("sensing_start", ""))[:10]


def compose_zonal(
    record: dict[str, Any],
    *,
    area: dict[str, Any],
    classes: list[dict[str, Any]],
    agreement: dict[str, Any] | None,
    spectral: list[dict[str, Any]],
    read: list[str],
    unread: dict[str, str],
    pixel_ha: float,
) -> dict[str, Any]:
    """The zonal response (as a dict) with the caveats, sources and notes that go with the numbers. Pure."""
    caveats = [AREA_NOTE]

    def add(*needles: str) -> int:
        added = 0
        for text in matching_limitations(record, *needles):
            if text not in caveats:
                caveats.append(text)
                added += 1
        return added

    if not add("not field-verified accuracy"):
        caveats.append(AGREEMENT_NOTE)
    present = " ".join(c["class_name"].lower() for c in classes if c["pixels"] > 0)
    reference_water = any(
        "water" in c["class_name"].lower() and (c.get("worldcover_2021_area_sqkm") or 0) > 0 for c in classes
    )
    if "water" in present or reference_water:
        add("floods seasonally")
    if "agricultur" in present or "barren" in present:
        add("single date")
    if (record.get("scene") or {}).get("in_training_domain") is False:
        add("outside india")
    if any(row["clear_pixels"] > 0 for row in spectral):
        add("not field measurements")
    pixels, mapped = area["pixels"], area["mapped_pixels"]
    if pixels and (pixels - mapped) / pixels > UNMAPPED_NOTE_FRACTION:
        caveats.append(
            f"{100 * (pixels - mapped) / pixels:.0f}% of the pixels inside the outline had no clear observation and are left unmapped."
        )
    if 0 < mapped < SMALL_AREA_PIXELS:
        caveats.append(f"This area holds only {mapped} mapped pixels (about {mapped * pixel_ha:.2f} ha), so its shares are rough.")

    imagery = record.get("imagery") if isinstance(record.get("imagery"), dict) else {}
    steps = [s for s in imagery.get("timesteps") or [] if isinstance(s, dict)]
    notes: list[str] = []
    if area["inside_run_fraction"] < 0.995:
        notes.append(
            f"{100 * (1 - area['inside_run_fraction']):.0f}% of the outline you drew lies outside this run; only the part inside is measured."
        )
    for name, why in unread.items():
        if name.startswith("source:"):
            index = int(name.split(":", 1)[1])
            day = _day(steps[index]) if index < len(steps) else f"date {index + 1}"
            state = "not stored" if why == "missing" else "not readable just now"
            notes.append(f"The source imagery for {day} is {state}, so its spectral values are not available.")
        elif why == "missing":
            notes.append(MISSING_NOTES.get(name, f"{RASTER_LABELS.get(name, name)} is not stored for this run."))
        else:
            notes.append(f"{RASTER_LABELS.get(name, name)} could not be read just now.")

    sources = [RASTER_LABELS[n] for n in (LANDCOVER, CONFIDENCE, WORLDCOVER) if n in read]
    sources += [f"Sentinel-2 L2A, {_day(step)}" for i, step in enumerate(steps) if f"source:{i}" in read]
    return {
        "area": area,
        "classes": classes,
        "agreement": agreement,
        "spectral": spectral,
        "caveats": caveats,
        "sources": sources,
        "notes": notes,
    }


# --------------------------------------------------------------------------- measuring an outline


def measure(
    storage: Any, rasters: dict[str, dict[str, Any]], record: dict[str, Any], grid: Any, polygon: Sequence[Sequence[float]]
) -> dict[str, Any]:
    """Class statistics for the part of a [lon, lat] outline that lies inside the run.

    The class map is required. The score map, the WorldCover reference and each date's source
    imagery are optional: one that is missing or unreadable becomes a note and the rest still
    answer. Dates are read one at a time, so only one date's bands are in memory at once.
    """
    import numpy as np
    from rasterio.features import geometry_mask
    from rasterio.transform import Affine
    from rasterio.windows import Window

    from app.services.optical.indices import BAND_INDEX, zone_index_rows
    from app.services.optical.process_api import S2_BANDS, SCL_INVALID

    ring = normalise_ring(polygon)
    projected = project_ring(grid, ring)
    if not is_simple(projected):
        raise ProbeError(422, CROSSES_ITSELF)
    drawn_m2 = ring_area(projected)
    if drawn_m2 < MIN_DRAWN_M2:
        raise ProbeError(422, IN_A_LINE)
    left, bottom, right, top = grid.bounds
    clipped = clip_ring(projected, left, bottom, right, top)
    clipped_m2 = ring_area(clipped) if len(clipped) >= 3 else 0.0
    if clipped_m2 <= 0.0:
        raise ProbeError(422, NO_OVERLAP)
    row0, row1, col0, col1 = pixel_window(grid, clipped)
    if row1 <= row0 or col1 <= col0:
        raise ProbeError(422, NO_OVERLAP)
    height, width = row1 - row0, col1 - col0
    res = grid.res
    inside = geometry_mask(
        [{"type": "Polygon", "coordinates": [[[x, y] for x, y in [*clipped, clipped[0]]]]}],
        out_shape=(height, width),
        transform=Affine(res, 0.0, grid.x0 + col0 * res, 0.0, -res, grid.y_top - row0 * res),
        invert=True,
        all_touched=False,
    )
    pixels = int(inside.sum())
    if pixels == 0:
        raise ProbeError(422, TOO_SMALL)

    window = Window(col0, row0, width, height)
    read: list[str] = []
    unread: dict[str, str] = {}

    def grab(name: str, indexes: list[int] | None = None) -> Any:
        info = rasters.get(name)
        if info is None:
            unread[name] = "missing"
            return None
        try:
            data = read_window(storage, info, window, indexes)
        except Exception:
            logger.warning("Could not read %s for a drawn area", name, exc_info=True)
            unread[name] = "unreadable"
            return None
        read.append(name)
        return data

    landcover = grab(LANDCOVER)
    if landcover is None:
        if unread.get(LANDCOVER) == "missing":
            raise ProbeError(409, "This run's land-cover map is not stored, so there is nothing to measure.")
        raise ProbeError(503, "The land-cover map could not be read just now. Try again shortly.")
    lc = landcover[0]
    scores = grab(CONFIDENCE)
    conf = None if scores is None else scores[0].astype(np.float32)
    reference = grab(WORLDCOVER)
    wc = None if reference is None else reference[0]

    names = class_names(record)
    px_km2 = (res * res) / 1e6
    classes = class_rows(names, lc, conf, wc, inside, px_km2)
    agreement = None if wc is None else agreement_block(names, lc, wc, inside, px_km2)
    mapped_pixels = int((inside & (lc > 0)).sum())

    imagery = record.get("imagery") if isinstance(record.get("imagery"), dict) else {}
    steps = [s for s in imagery.get("timesteps") or [] if isinstance(s, dict)]
    used = set(imagery.get("timesteps_used") or range(len(steps)))
    wanted = ("B02", "B03", "B04", "B08", "B11")
    indexes = [BAND_INDEX[b] + 1 for b in wanted] + [len(S2_BANDS) + 1]  # 1-based, then the scene classification
    ordered = [names[i] for i in sorted(names)]
    spectral: list[dict[str, Any]] = []
    for i, step in enumerate(steps):
        data = grab(f"source:{i}", indexes)
        if data is None:
            continue
        bands = {b: data[j] for j, b in enumerate(wanted)}
        # The pipeline's rule (process_api._rewrite_checked): SCL valid and B02 above zero.
        valid = ~np.isin(data[len(wanted)], SCL_INVALID) & (bands["B02"] > 0)
        spectral += zone_index_rows(bands, valid, lc, inside, ordered, _day(step), i in used)
        del data, bands, valid

    area = {
        "vertices": len(ring),
        "drawn_area_sqkm": round(drawn_m2 / 1e6, 4),
        "area_sqkm": round(pixels * px_km2, 4),
        "pixels": pixels,
        "mapped_pixels": mapped_pixels,
        "mapped_fraction": round(mapped_pixels / pixels, 4),
        "inside_run_fraction": round(min(1.0, clipped_m2 / drawn_m2), 4),
    }
    return compose_zonal(
        record,
        area=area,
        classes=classes,
        agreement=agreement,
        spectral=spectral,
        read=read,
        unread=unread,
        pixel_ha=(res * res) / 1e4,
    )
