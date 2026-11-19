"""Where to doubt an optical land-cover map: two layers drawn from the run's own stored rasters.

* Weak spots: pixels the model scored low, in two tiers, and pixels with no clear observation.
  The score is calibrated agreement with WorldCover-2021-derived labels, not accuracy, so a low
  score marks where to look first, not where the map is wrong.
* Differs from WorldCover: pixels where the map and WorldCover 2021 (remapped to the same five
  classes) give different classes. Differences that involve water are drawn apart, because
  agreement on water varies with the flood date. A difference mixes real change with errors in
  both maps; nothing here detects change.

Everything is a count of 10 m map pixels (mapped area), never an error-adjusted estimate. Each
layer is a palette PNG, transparent where there is nothing to flag, placed by the run's own
corners and drawn by the page like any other overlay. The sentences are written here, from the
numbers, and the caveats are the record's own.

``compose_trust`` is numpy only and takes the arrays it is given; ``measure`` reads the whole
class, score and WorldCover rasters of one run, one after the other.
"""

from __future__ import annotations

import base64
from io import BytesIO
import logging
from typing import Any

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

# A score below WEAK is a weak spot; from WEAK up to UNSURE the pixel is uncertain. Percent.
WEAK = 50
UNSURE = 70

# Palette indices of the two layers. Index 0 is transparent in both.
WEAK_SPOT, UNSURE_SPOT, NOT_MAPPED = 1, 2, 3
DIFFERS, DIFFERS_WATER = 1, 2

WEAK_SPOTS_COLORS = {WEAK_SPOT: ("#ef4444", 217), UNSURE_SPOT: ("#f59e0b", 204), NOT_MAPPED: ("#a1a1aa", 140)}
DIFFERS_COLORS = {DIFFERS: ("#d946ef", 217), DIFFERS_WATER: ("#22d3ee", 217)}

WEAK_NOTE = "A low score marks where to look first, not where the map is wrong."
DIFFERS_NOTE = "A difference mixes real change with errors in both maps; this run does not detect change."
WATER_NOTE = (
    "Land that floods seasonally can be mapped as water when the image date shows it flooded, "
    "while WorldCover 2021 may call it bare land or cropland, so agreement on water varies with the date."
)


def _area(km2: float) -> str:
    if km2 >= 1:
        return f"{km2:,.2f} km²"
    if km2 >= 0.01:
        return f"{km2 * 100:,.1f} ha"
    return f"{km2 * 1e6:,.0f} m²"  # a handful of 10 m pixels is still told apart


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def png_data_url(index: Any, colors: dict[int, tuple[str, int]]) -> str:
    """A palette PNG as a data URL: index 0 is transparent, others take ``colors[index] = (hex, alpha)``."""
    from PIL import Image

    height, width = index.shape
    image = Image.frombytes("P", (width, height), index.tobytes())
    top = max(colors)
    palette = [0, 0, 0]
    alphas = [0]
    for i in range(1, top + 1):
        hex_color, alpha = colors.get(i, ("#000000", 0))
        palette += list(_rgb(hex_color))
        alphas.append(alpha)
    image.putpalette(palette)
    buffer = BytesIO()
    image.save(buffer, format="PNG", transparency=bytes(alphas))
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def weak_spot_index(lc: Any, conf: Any) -> Any:
    """Palette indices (uint8, 0 = nothing to flag) for the weak-spots layer.

    ``lc`` is the class map (0 = no data); ``conf`` is the score raster, 0-100, where anything
    outside that range (255, or NaN in a float raster) means no data.
    """
    import numpy as np

    index = np.zeros(lc.shape, np.uint8)
    mapped = lc > 0
    index[~mapped] = NOT_MAPPED
    scored = mapped & np.isfinite(conf) & (conf >= 0) & (conf <= 100)
    index[scored & (conf < UNSURE)] = UNSURE_SPOT
    index[scored & (conf < WEAK)] = WEAK_SPOT
    return index


def differs_index(lc: Any, wc: Any, water_id: int | None) -> Any:
    """Palette indices for the layer of pixels where the map and WorldCover 2021 differ."""
    import numpy as np

    index = np.zeros(lc.shape, np.uint8)
    differs = (lc > 0) & (wc > 0) & (lc != wc)
    index[differs] = DIFFERS
    if water_id is not None:
        index[differs & ((lc == water_id) | (wc == water_id))] = DIFFERS_WATER
    return index


def _image(index: Any, colors: dict[int, tuple[str, int]], corners: list[list[float]]) -> dict[str, Any]:
    height, width = index.shape
    return {"data_url": png_data_url(index, colors), "width": int(width), "height": int(height), "corners_lonlat": corners}


def _legend(label: str, color: str, count: int, px_km2: float, of: int | None = None) -> dict[str, Any]:
    return {
        "label": label,
        "color": color,
        "area_sqkm": round(count * px_km2, 4),
        "share_pct": round(100.0 * count / of, 1) if of else None,
    }


def _weak_spots(record: dict[str, Any], lc: Any, conf: Any, corners: list[list[float]], px_km2: float) -> dict[str, Any]:
    import numpy as np

    index = weak_spot_index(lc, conf)
    counts = {i: int(np.count_nonzero(index == i)) for i in (WEAK_SPOT, UNSURE_SPOT, NOT_MAPPED)}
    mapped = int(np.count_nonzero(lc > 0))
    flagged = counts[WEAK_SPOT] + counts[UNSURE_SPOT]
    if mapped == 0:
        summary = "No pixel in this run has a clear observation, so there is nothing to score."
    elif flagged == 0:
        summary = f"No mapped pixel has a score below {UNSURE}%."
    else:
        summary = (
            f"{100 * flagged / mapped:.1f}% of the mapped area ({_area(flagged * px_km2)}) has a score below {UNSURE}%: "
            f"{_area(counts[WEAK_SPOT] * px_km2)} below {WEAK}% and {_area(counts[UNSURE_SPOT] * px_km2)} from {WEAK} to {UNSURE - 1}%."
        )
    caveats = matching_limitations(record, "not field-verified accuracy") or [AGREEMENT_NOTE]
    return {
        "id": "weak_spots",
        "label": "Weak spots",
        "summary": summary,
        "basis": "Shares are of the mapped area.",
        "image": _image(index, WEAK_SPOTS_COLORS, corners),
        "legend": [
            _legend(f"Score below {WEAK}%", WEAK_SPOTS_COLORS[WEAK_SPOT][0], counts[WEAK_SPOT], px_km2, mapped),
            _legend(f"Score {WEAK} to {UNSURE - 1}%", WEAK_SPOTS_COLORS[UNSURE_SPOT][0], counts[UNSURE_SPOT], px_km2, mapped),
            _legend("No clear observation", WEAK_SPOTS_COLORS[NOT_MAPPED][0], counts[NOT_MAPPED], px_km2),
        ],
        "caveats": [*caveats, WEAK_NOTE],
        "unavailable": None,
    }


def _differs(record: dict[str, Any], lc: Any, wc: Any, corners: list[list[float]], px_km2: float) -> dict[str, Any]:
    import numpy as np

    names = class_names(record)
    water_id = next((class_id for class_id, name in sorted(names.items()) if "water" in name.lower()), None)
    index = differs_index(lc, wc, water_id)
    compared = int(np.count_nonzero((lc > 0) & (wc > 0)))
    plain, water = int(np.count_nonzero(index == DIFFERS)), int(np.count_nonzero(index == DIFFERS_WATER))
    total = plain + water
    if compared == 0:
        summary = "The map and WorldCover 2021 have no pixels in common to compare."
    elif total == 0:
        summary = f"The map and WorldCover 2021 agree on every pixel they both cover ({_area(compared * px_km2)})."
    else:
        summary = (
            f"The map and WorldCover 2021 differ on {100 * total / compared:.1f}% of the {_area(compared * px_km2)} they both cover "
            f"({_area(total * px_km2)})."
        )
        if water:
            summary += f" {100 * water / total:.0f}% of that involves water, where agreement varies with the flood date."
    caveats = matching_limitations(record, "mix real change") or [DIFFERS_NOTE]
    if water:
        caveats = [*caveats, *(matching_limitations(record, "floods seasonally") or [WATER_NOTE])]
    return {
        "id": "differs",
        "label": "Differs from WorldCover",
        "summary": summary,
        "basis": "Shares are of the area both maps cover.",
        "image": _image(index, DIFFERS_COLORS, corners),
        "legend": [
            _legend("Differ", DIFFERS_COLORS[DIFFERS][0], plain, px_km2, compared),
            _legend("Differ where water is involved", DIFFERS_COLORS[DIFFERS_WATER][0], water, px_km2, compared),
        ],
        "caveats": caveats,
        "unavailable": None,
    }


def _unavailable(layer_id: str, label: str, reason: str) -> dict[str, Any]:
    return {
        "id": layer_id, "label": label, "summary": reason, "basis": "", "image": None, "legend": [], "caveats": [],
        "unavailable": reason,
    }


def compose_trust(
    record: dict[str, Any],
    *,
    lc: Any,
    conf: Any,
    wc: Any,
    corners: list[list[float]],
    res: float,
    read: list[str],
    unread: dict[str, str],
) -> dict[str, Any]:
    """The trust response (as a dict) for the arrays of one run. ``conf`` and ``wc`` may be None."""
    px_km2 = (res * res) / 1e6
    why = {
        name: MISSING_NOTES.get(name, f"{RASTER_LABELS.get(name, name)} is not stored for this run.")
        if state == "missing"
        else f"{RASTER_LABELS.get(name, name)} could not be read just now."
        for name, state in unread.items()
    }
    layers = [
        _weak_spots(record, lc, conf, corners, px_km2)
        if conf is not None
        else _unavailable("weak_spots", "Weak spots", why.get(CONFIDENCE, MISSING_NOTES[CONFIDENCE])),
        _differs(record, lc, wc, corners, px_km2)
        if wc is not None
        else _unavailable("differs", "Differs from WorldCover", why.get(WORLDCOVER, MISSING_NOTES[WORLDCOVER])),
    ]
    return {"layers": layers, "sources": [RASTER_LABELS[n] for n in (LANDCOVER, CONFIDENCE, WORLDCOVER) if n in read]}


def measure(storage: Any, rasters: dict[str, dict[str, Any]], record: dict[str, Any], grid: Any) -> dict[str, Any]:
    """Read a run's whole class, score and WorldCover rasters and draw both trust layers.

    The class map is required. The score map and the WorldCover reference are optional: one that
    is missing or unreadable makes its layer unavailable, with the reason, and the other is still
    drawn. The rasters are read one at a time and are as large as the run itself.
    """
    from rasterio.windows import Window

    window = Window(0, 0, grid.width, grid.height)
    read: list[str] = []
    unread: dict[str, str] = {}

    def grab(name: str) -> Any:
        info = rasters.get(name)
        if info is None:
            unread[name] = "missing"
            return None
        try:
            data = read_window(storage, info, window, None)
        except Exception:
            logger.warning("Could not read %s for the trust layers", name, exc_info=True)
            unread[name] = "unreadable"
            return None
        read.append(name)
        return data[0]

    lc = grab(LANDCOVER)
    if lc is None:
        if unread.get(LANDCOVER) == "missing":
            raise ProbeError(409, "This run's land-cover map is not stored, so there is nothing to check.")
        raise ProbeError(503, "The land-cover map could not be read just now. Try again shortly.")
    conf = grab(CONFIDENCE)
    wc = grab(WORLDCOVER)
    return compose_trust(
        record, lc=lc, conf=conf, wc=wc, corners=grid.corners_lonlat(), res=grid.res, read=read, unread=unread
    )
