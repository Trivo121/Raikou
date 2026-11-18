"""What a finished optical run says about one spot: its stored rasters, read at a single pixel.

``compose_probe`` is pure. It takes the numbers already read at the pixel and the run's
record, and builds the response. The record supplies the class names, the dates and the
caveats (its own ``limitations`` sentences), so the wording rules stay where they are
written. ``read_pixel_values`` is the only part that touches rasters: it reads one pixel
from each stored GeoTIFF and recomputes nothing but the three band ratios.

No model runs here and nothing is written. Every figure in an answer is a stored number.
Nothing heavy is imported at module level, so the composition can be tested without the
raster stack.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import os
import re
import tempfile
from typing import Any

from app.services.optical.artifacts import public_name

logger = logging.getLogger(__name__)

LANDCOVER = "landcover"
CONFIDENCE = "confidence"
WORLDCOVER = "worldcover"
PROBABILITIES = "probabilities"

# A raster's public file name (artifacts.public_name) ends in one of these: the
# current bundle layout first, then the flat names of runs made before the bundle
# was simplified.
RASTER_SUFFIXES = {
    LANDCOVER: ("_landcover.tif", "_lulc_10m.tif"),
    CONFIDENCE: ("_confidence.tif", "_score_10m.tif"),
    WORLDCOVER: ("_worldcover2021.tif", "_worldcover2021_10m.tif"),
    PROBABILITIES: ("_class_probabilities.tif", "_class_probabilities_10m.tif"),
}
RASTER_LABELS = {
    LANDCOVER: "Land-cover map",
    CONFIDENCE: "Confidence map",
    PROBABILITIES: "Class probabilities",
    WORLDCOVER: "WorldCover 2021 reference",
}
_SOURCE_KEY = re.compile(r"^source:s2-subset-t(\d+):v1$")

# Why a Sentinel-2 pixel is not clear: the values in process_api.SCL_INVALID. The scene
# classification is used as a mask only, so a clear pixel gets no label at all.
NOT_CLEAR_REASONS = {
    0: "no data",
    1: "saturated or defective",
    3: "cloud shadow",
    8: "cloud, medium probability",
    9: "cloud, high probability",
    10: "thin cirrus",
    11: "snow or ice",
}

MISSING_NOTES = {
    CONFIDENCE: "This run has no per-pixel confidence map. Reprocess it to add one; the stored imagery is reused, so no processing units are spent.",
    PROBABILITIES: "This run has no per-pixel class probabilities. Reprocess it to add them; the stored imagery is reused, so no processing units are spent.",
    WORLDCOVER: "The WorldCover 2021 reference is not stored for this run.",
}

# Used only if a record's own limitations list lacks the sentence (it should not).
AGREEMENT_NOTE = (
    "Scores and benchmark figures are agreement with WorldCover-2021-derived labels on held-out Indian tiles, "
    "not field-verified accuracy."
)
# About this one pixel, so written here rather than borrowed from the record's run-level list.
SIEVE_NOTE = (
    "The map class differs from the model's own top class here because regions smaller than about 400 m2 "
    "are merged into their neighbours."
)
INDEX_NOTE = "Index values describe the image on that date at this pixel; they are not field measurements."
OUTSIDE_RUN = "That spot is outside this run's area."

SIGNED_URL_SECONDS = 60
# A raster whose windowed read fails is fetched whole only up to this size.
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024
GDAL_OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_PAM_ENABLED": "NO",
    "GDAL_HTTP_TIMEOUT": "20",
    "GDAL_HTTP_MAX_RETRY": "2",
    "GDAL_HTTP_RETRY_DELAY": "1",
}


class ProbeError(RuntimeError):
    """A probe that cannot be answered, with the HTTP status the route should use."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class DateValues:
    """One date's source imagery at the pixel."""

    scl: int | None = None
    clear: bool | None = None
    indices: dict[str, float | None] = field(default_factory=dict)


@dataclass
class PixelValues:
    """The numbers read at one pixel. ``unread`` maps a raster to 'missing' or 'unreadable'."""

    landcover: int | None = None
    confidence: float | None = None
    probabilities: list[int] | None = None
    worldcover: int | None = None
    dates: dict[int, DateValues] = field(default_factory=dict)
    read: list[str] = field(default_factory=list)
    unread: dict[str, str] = field(default_factory=dict)


# --------------------------------------------------------------------------- finding the rasters


def find_rasters(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Name a run's stored rasters from its available ``scene_artifacts`` rows.

    Returns ``landcover``, ``confidence``, ``worldcover`` and ``probabilities`` where they
    exist, and ``source:<i>`` for the source imagery of the i-th date.
    """
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row.get("logical_key") or "")
        match = _SOURCE_KEY.match(key)
        if match:
            found[f"source:{int(match.group(1))}"] = row
            continue
        name = public_name(key)
        if not name or not name.lower().endswith(".tif"):
            continue
        for raster, suffixes in RASTER_SUFFIXES.items():
            if raster not in found and name.endswith(suffixes):
                found[raster] = row
    return found


# --------------------------------------------------------------------------- composing the answer


def class_names(record: dict[str, Any]) -> dict[int, str]:
    lulc = record.get("lulc") if isinstance(record.get("lulc"), dict) else {}
    names: dict[int, str] = {}
    for item in lulc.get("classes") or []:
        if isinstance(item, dict) and item.get("class_id") is not None and item.get("class_name"):
            names[int(item["class_id"])] = str(item["class_name"])
    return names


def _class(names: dict[int, str], class_id: int | None) -> dict[str, Any] | None:
    if class_id is None or class_id not in names:
        return None
    return {"class_id": int(class_id), "class_name": names[class_id]}


def _probabilities(names: dict[int, str], raw: list[int] | None) -> list[dict[str, Any]]:
    """The class probabilities, largest first. Band i of the raster is class i + 1; 255 marks no data."""
    ids = sorted(names)
    if not raw or len(raw) != len(ids) or ids != list(range(1, len(ids) + 1)):
        return []
    if any(not 0 <= p <= 100 for p in raw):
        return []
    rows = [{"class_id": cid, "class_name": names[cid], "pct": int(p)} for cid, p in zip(ids, raw)]
    return sorted(rows, key=lambda r: (-r["pct"], r["class_id"]))


def matching_limitations(record: dict[str, Any], *needles: str) -> list[str]:
    """The record's own limitation sentences that contain any of the (lower-case) needles."""
    items = [str(x) for x in record.get("limitations") or [] if isinstance(x, str)]
    return [x for x in items if any(n in x.lower() for n in needles)]


def _day(step: dict[str, Any]) -> str:
    return str(step.get("sensing_start", ""))[:10]


def locate(grid: Any, lon: float, lat: float) -> tuple[int, int, list[float]] | None:
    """The pixel holding a point and that pixel's centre in lon/lat; None outside the run's grid."""
    try:
        pixel = grid.pixel_of(lon, lat)
    except (OverflowError, ValueError):
        return None  # so far from the run's UTM zone that the point has no finite position on its grid
    if pixel is None:
        return None
    row, col = pixel
    west, south, east, north = grid.bboxes_lonlat([(row, row + 1, col, col + 1)])[0]
    return row, col, [(west + east) / 2, (south + north) / 2]


def compose_probe(
    record: dict[str, Any],
    *,
    row: int,
    col: int,
    centre_lonlat: tuple[float, float] | list[float],
    values: PixelValues,
) -> dict[str, Any]:
    """The probe response (as a dict) for one pixel. Pure: no I/O, no model."""
    names = class_names(record)
    notes: list[str] = []

    map_class = _class(names, values.landcover)
    if values.landcover == 0:
        notes.append("This pixel has no map class: there was no clear observation here.")

    probabilities = _probabilities(names, values.probabilities)
    top = probabilities[0] if probabilities else None
    sieved: bool | None = None
    if map_class and top:
        by_id = {r["class_id"]: r["pct"] for r in probabilities}
        # Equal percentages are a rounding tie, not a sieve decision.
        sieved = by_id[map_class["class_id"]] < top["pct"]

    score = values.confidence
    score_pct = int(round(score)) if score is not None and 0 <= score <= 100 else None

    reference = _class(names, values.worldcover)
    worldcover = None
    if reference is not None:
        worldcover = {**reference, "agrees": (reference["class_id"] == map_class["class_id"]) if map_class else None}

    imagery = record.get("imagery") if isinstance(record.get("imagery"), dict) else {}
    steps = [s for s in imagery.get("timesteps") or [] if isinstance(s, dict)]
    used = set(imagery.get("timesteps_used") or range(len(steps)))
    observations: list[dict[str, Any]] = []
    for i, step in enumerate(steps):
        item: dict[str, Any] = {
            "date": _day(step),
            "used_by_model": i in used,
            "stored": values.unread.get(f"source:{i}") != "missing",
        }
        got = values.dates.get(i)
        if got is not None:
            item.update(
                clear=got.clear,
                scl_value=got.scl,
                scl_label=NOT_CLEAR_REASONS.get(got.scl, "no data") if got.clear is False else None,
                **{k: got.indices.get(k) for k in ("ndvi", "mndwi", "ndbi")},
            )
        observations.append(item)

    caveats: list[str] = []

    def add(*needles: str) -> None:
        for text in matching_limitations(record, *needles):
            if text not in caveats:
                caveats.append(text)

    add("not field-verified accuracy")
    if not caveats:
        caveats.append(AGREEMENT_NOTE)
    involved = " ".join(c["class_name"].lower() for c in (map_class, top, reference) if c)
    if "water" in involved:
        add("floods seasonally")
    if sieved:
        caveats.append(SIEVE_NOTE)
    if "agricultur" in involved or "barren" in involved:
        add("single date")
    if (record.get("scene") or {}).get("in_training_domain") is False:
        add("outside india")
    if any(o.get("ndvi") is not None or o.get("mndwi") is not None or o.get("ndbi") is not None for o in observations):
        caveats.append(INDEX_NOTE)
    for o in observations:
        if o.get("clear") is False:
            caveats.append(f"No clear observation on {o['date']} ({o['scl_label']}), so no spectral indices are given for it.")

    for name, why in values.unread.items():
        if name.startswith("source:"):
            index = int(name.split(":", 1)[1])
            day = _day(steps[index]) if index < len(steps) else f"date {index + 1}"
            state = "not stored" if why == "missing" else "not readable just now"
            notes.append(f"The source imagery for {day} is {state}, so its spectral values are not available.")
        elif why == "missing":
            notes.append(MISSING_NOTES.get(name, f"{RASTER_LABELS.get(name, name)} is not stored for this run."))
        else:
            notes.append(f"{RASTER_LABELS.get(name, name)} could not be read just now.")

    sources = [RASTER_LABELS[name] for name in (LANDCOVER, CONFIDENCE, PROBABILITIES, WORLDCOVER) if name in values.read]
    sources += [f"Sentinel-2 L2A, {_day(steps[i])}" for i in sorted(values.dates) if i < len(steps)]

    lon, lat = centre_lonlat
    return {
        "pixel": {"row": int(row), "col": int(col), "lon": round(float(lon), 7), "lat": round(float(lat), 7)},
        "map_class": map_class,
        "model_top_class": {"class_id": top["class_id"], "class_name": top["class_name"]} if top else None,
        "sieved": sieved,
        "score_pct": score_pct,
        "probabilities": probabilities,
        "worldcover": worldcover,
        "observations": observations,
        "caveats": caveats,
        "sources": sources,
        "notes": notes,
    }


# --------------------------------------------------------------------------- reading the rasters


def read_window(storage: Any, info: dict[str, Any], window: Any, indexes: list[int] | None) -> Any:
    """Read ``indexes`` (all bands if None) of one stored GeoTIFF over a window, as (bands, h, w).

    GDAL reads just the blocks it needs over a short-lived signed URL, so a click or a drawn
    area does not download a whole raster. If that fails (an endpoint GDAL cannot reach, say)
    a small raster is fetched whole instead; a large one is reported as unreadable.
    """
    import rasterio

    key = str(info["storage_key"])
    try:
        with rasterio.Env(**GDAL_OPTIONS):
            with rasterio.open(storage.presign_download(key, SIGNED_URL_SECONDS)) as ds:
                return ds.read(indexes, window=window) if indexes else ds.read(window=window)
    except rasterio.errors.RasterioIOError:
        logger.info("Windowed read of %s failed; trying a download", info.get("logical_key"), exc_info=True)
    size = int(info.get("size_bytes") or 0)
    if not 0 < size <= MAX_DOWNLOAD_BYTES:
        raise ProbeError(503, "A stored raster could not be read.")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "raster.tif")
        storage.download_file(key, path)
        with rasterio.open(path) as ds:
            return ds.read(indexes, window=window) if indexes else ds.read(window=window)


def read_pixel_values(
    storage: Any, rasters: dict[str, dict[str, Any]], *, row: int, col: int, n_dates: int
) -> PixelValues:
    """Read one pixel from each stored raster of a run.

    The class map is required. Every other raster is optional: one that is missing or
    unreadable is recorded in ``unread`` and the rest are still answered.
    """
    from rasterio.windows import Window

    from app.services.optical.indices import BAND_INDEX, pixel_indices
    from app.services.optical.process_api import S2_BANDS, SCL_INVALID

    window = Window(col, row, 1, 1)
    values = PixelValues()

    def grab(name: str, indexes: list[int] | None = None) -> Any:
        info = rasters.get(name)
        if info is None:
            values.unread[name] = "missing"
            return None
        try:
            data = read_window(storage, info, window, indexes)
        except Exception:
            logger.warning("Could not read %s at row %s col %s", name, row, col, exc_info=True)
            values.unread[name] = "unreadable"
            return None
        values.read.append(name)
        return data

    landcover = grab(LANDCOVER)
    if landcover is None:
        if values.unread.get(LANDCOVER) == "missing":
            raise ProbeError(409, "This run's land-cover map is not stored, so there is nothing to inspect.")
        raise ProbeError(503, "The land-cover map could not be read just now. Try again shortly.")
    values.landcover = int(landcover[0, 0, 0])

    confidence = grab(CONFIDENCE)
    if confidence is not None:
        number = float(confidence[0, 0, 0])
        values.confidence = None if number != number else number  # NaN marks no data
    reference = grab(WORLDCOVER)
    if reference is not None:
        values.worldcover = int(reference[0, 0, 0])
    probabilities = grab(PROBABILITIES)
    if probabilities is not None:
        values.probabilities = [int(v) for v in probabilities[:, 0, 0]]

    # B02, B03, B04, B08, B11 and the scene classification layer, 1-based for rasterio.
    wanted = ("B02", "B03", "B04", "B08", "B11")
    indexes = [BAND_INDEX[b] + 1 for b in wanted] + [len(S2_BANDS) + 1]
    for i in range(n_dates):
        data = grab(f"source:{i}", indexes)
        if data is None:
            continue
        got = [int(v) for v in data[:, 0, 0]]
        bands = dict(zip(wanted, got[:-1]))
        scl = got[-1]
        # The pipeline's rule (process_api._rewrite_checked): SCL valid and B02 above zero.
        clear = scl not in SCL_INVALID and bands["B02"] > 0
        values.dates[i] = DateValues(scl=scl, clear=clear, indices=pixel_indices(bands) if clear else {})
    return values


def probe_point(
    storage: Any, rows: list[dict[str, Any]], record: dict[str, Any], grid: Any, lon: float, lat: float
) -> dict[str, Any]:
    """What a run's stored rasters say at a lon/lat, composed as the inspector shows it.

    The inspector route and the chat both call this, so the chat can say nothing the page
    cannot show. Raises ProbeError when the spot is outside the run or its class map cannot
    be read.
    """
    located = locate(grid, lon, lat)
    if located is None:
        raise ProbeError(422, OUTSIDE_RUN)
    row, col, centre = located
    n_dates = len((record.get("imagery") or {}).get("timesteps") or [])
    values = read_pixel_values(storage, find_rasters(rows), row=row, col=col, n_dates=n_dates)
    return compose_probe(record, row=row, col=col, centre_lonlat=centre, values=values)
