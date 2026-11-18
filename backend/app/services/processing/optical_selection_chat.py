"""Chat about what the user selected on the map: a spot, or an outlined area.

The facts come from the readers the page's own tools use (``services/optical/probe.py`` for a
spot, ``zonal.py`` for an area), so the chat can say nothing the page cannot show. Every sentence
is written here, in code, from those facts and from the run's record; no model writes any of it.
Each sentence ends with markers such as [1] naming the evidence it was built from, and the markers
number the citations in order of first use.

Wording rules, shared with ``optical_chat``:
* scores and benchmarks are agreement with WorldCover-2021-derived labels, never "accuracy";
* where the map and WorldCover 2021 differ those are differences, and a difference mixes real
  change with errors in both maps;
* areas are mapped area (pixel counts), not error-adjusted estimates;
* the stored data shows what is at a place, never why the model decided.

Pure functions only: the chat route owns I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Literal

from app.services.optical.probe import RASTER_LABELS
from app.services.processing.optical_chat import (
    OPTICAL_RECORD_TYPE,
    OpticalIntent,
    benchmark_sentence,
    classify_optical_query,
    message_mode,
)

SelectionKind = Literal["point", "area"]
Focus = Literal["cover", "agreement", "spectral"]

# --------------------------------------------------------------------------- routing

# A question that names the whole run is about the run, whatever is selected.
_RUN_WIDE = (
    r"\bwhole\b", r"\bentire\b", r"\boverall\b", r"\beverywhere\b", r"\b(?:the|this) (?:run|scene|map)\b",
    r"\bacross (?:the|this) (?:map|run|area|scene)\b",
)
# Words that point back at the selection. A strong one beats "the map"; a weak one does not.
_STRONG = (
    r"\bhere\b", r"\b(?:selected|selection|chosen|clicked|outlined|outline|drawn|marked|spot|pixel|polygon)\b",
    r"\bmy (?:area|plot|field|zone|site)\b",
)
_WEAK = (r"\b(?:this|that|these|those)\b", r"\bits?\b")
_AGREE = (r"\bworldcover\b", r"\bagree\w*", r"\bdisagree\w*", r"\bdiffer\w*", r"\bmatch\w*", r"\breference\b")
# Questions that ask for an amount, which a single pixel cannot give.
_AMOUNT = (
    r"\bhow (?:much|many)\b", r"\bpercent\w*", r"%", r"\bshares?\b", r"\bhectares?\b", r"\bha\b", r"\bkm2\b|km²|\bsq ?km\b",
    r"\bsquare (?:km|kilomet\w+)\b", r"\bproportion\b", r"\bfraction\b", r"\bbreakdown\b", r"\bcomposition\b", r"\barea\b",
)
_CLEARNESS = (r"\bclear\b", r"\bclouds?\b|\bcloudy\b", r"\bobserv\w*", r"\bshadows?\b", r"\bsnow\b", r"\bhaze\b")
_WHY = (
    r"\bwhy\b",
    r"\bhow (?:was|is|did|does) (?:it|this|that|the (?:map|model))\b[^?]*\b(?:classif\w*|label\w*|decid\w*|predict\w*|chose|call\w*)\b",
)

NOT_WHY = "I can show what the stored data says here, not why the model decided."
NOT_CHANGE = (
    "This compares the map with ESA WorldCover 2021, a reference map: it shows where the two agree or differ, not change detection."
)
POINT_HAS_NO_AREA = (
    "A single 10 m pixel has no area. To measure how much of each class there is, use “Measure an area” on the map and ask again."
)


def _normalize(query: str) -> str:
    return " ".join(str(query or "").casefold().replace("’", "'").split())


def _matches(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


@dataclass(frozen=True)
class Route:
    """Where a question is answered from: the run's record, or what the stored rasters say at the selection."""

    scope: Literal["run", "selection"]
    intent: OpticalIntent
    focus: Focus = "cover"
    benchmark: bool = False  # a trust question also gets the run-wide benchmark, named as such
    hint_area: bool = False  # an area question asked about a single spot
    why: bool = False  # the question asks why; the data cannot say


def route_question(query: str, selection: SelectionKind | None) -> Route:
    """Route a question given what, if anything, is selected on the map.

    Refusals come first and never depend on the selection. With a selection, questions that are
    about a place (what is here, how sure, does WorldCover agree, what are the indices) are
    answered from the selection; questions about the method, the files or similar areas, and
    anything that names the whole run, stay run-level.
    """
    intent = classify_optical_query(query)
    run = Route("run", intent)
    if selection is None or intent.startswith("refuse_") or intent in ("download", "similarity"):
        return run
    text = _normalize(query)
    strong, weak = _matches(_STRONG, text), _matches(_WEAK, text)
    if _matches(_RUN_WIDE, text) and not strong:
        return run
    here = strong or weak
    agree = _matches(_AGREE, text)
    why = _matches(_WHY, text)

    def local(focus: Focus = "cover", **flags: bool) -> Route:
        return Route("selection", intent, focus, why=why, **flags)

    if intent == "method":
        # "model" and "WorldCover" put a question here; about the selection, it is a question of agreement or class.
        if strong or (agree and weak):
            return local("agreement" if agree else "cover")
        return run
    if intent == "general":
        return local("agreement" if agree else "cover") if here else run
    if intent == "area":
        if selection == "area":
            return local("cover")
        return local("cover", hint_area=_matches(_AMOUNT, text)) if here else run
    if intent == "imagery":
        return local("spectral") if _matches(_CLEARNESS, text) else run
    if intent == "change":
        return local("agreement")
    if intent == "trust":
        return local("cover", benchmark=True)
    if intent == "spectral":
        return local("spectral")
    return local("cover")  # summary


def route_mode(route: Route, selection: SelectionKind | None) -> str:
    """The message mode that records which path produced an answer."""
    if route.scope == "selection" and selection is not None:
        return f"optical_selection_{selection}"
    return message_mode(route.intent)


# --------------------------------------------------------------------------- numbered evidence


@dataclass(frozen=True)
class Reply:
    mode: str
    text: str
    citations: list[dict[str, Any]]


class _Draft:
    """Sentences with the evidence each was built from, numbered in order of first use."""

    def __init__(self, evidence: dict[str, dict[str, Any]]) -> None:
        self.evidence = evidence
        self.rows: list[tuple[str, tuple[str, ...]]] = []

    def add(self, text: str, *keys: str) -> None:
        missing = [key for key in keys if key not in self.evidence]
        if missing:
            raise KeyError(f"sentence cites evidence that was not registered: {missing}")
        self.rows.append((text, tuple(dict.fromkeys(keys))))

    def blank(self) -> None:
        if self.rows and self.rows[-1][0]:
            self.rows.append(("", ()))

    def render(self) -> tuple[str, list[str]]:
        """The text with [n] markers, and the evidence keys in citation order."""
        order: list[str] = []
        for _, keys in self.rows:
            order += [key for key in keys if key not in order]
        number = {key: index for index, key in enumerate(order, start=1)}
        lines = []
        for text, keys in self.rows:
            marks = "".join(f"[{n}]" for n in sorted(number[key] for key in keys))
            lines.append(f"{text} {marks}" if marks else text)
        while lines and not lines[-1]:
            lines.pop()
        return "\n".join(lines), order


def _citation(spec: dict[str, Any], *, scene_id: str, record_artifact_id: str | None) -> dict[str, Any]:
    if spec.get("is_record"):
        return {
            "source_type": "metadata",
            "source_id": scene_id,
            "scene_id": scene_id,
            "artifact_id": record_artifact_id,
            "why_provided": spec["why"],
            "provenance": {"label": spec["label"], "kind": "scene_record", "record_type": OPTICAL_RECORD_TYPE},
        }
    return {
        "source_type": "raster_query",
        "source_id": spec["id"],
        "scene_id": scene_id,
        "artifact_id": None,
        "why_provided": spec["why"],
        "provenance": {"label": spec["label"], "is_detector_evidence": False, **spec["provenance"]},
    }


_RECORD_EVIDENCE = {
    "is_record": True,
    "label": "Run record",
    "why": "The optical scene record: class names, image dates and this run's limitations.",
}


# --------------------------------------------------------------------------- small formatters


def _coords(lat: float, lon: float) -> str:
    return f"{abs(lat):.4f}° {'N' if lat >= 0 else 'S'}, {abs(lon):.4f}° {'E' if lon >= 0 else 'W'}"


def _area_phrase(km2: float) -> str:
    return f"{km2:,.2f} km²" if km2 >= 1 else f"{km2 * 100:,.1f} ha"


def _used(flag: Any) -> str:
    return "used by the model" if flag else "not used by the model: too cloudy"


def _index_values(row: dict[str, Any], suffix: str = "") -> str:
    return ", ".join(f"{k.upper()} {row[k + suffix]:.2f}" for k in ("ndvi", "mndwi", "ndbi") if row.get(k + suffix) is not None)


AGREEMENT_PHRASE = "not field-verified accuracy"
# The per-date line already says a pixel was not clear, so its caveat would only repeat it.
_REPEATED_CAVEAT = re.compile(r"^No clear observation on ")


def _caveats_and_notes(draft: _Draft, record: dict[str, Any], facts: dict[str, Any]) -> None:
    """The caveats that travel with the numbers, then notes about what could not be read.

    A caveat that repeats what an earlier line of the answer already said is left out.
    """
    limits = {str(x) for x in record.get("limitations") or [] if isinstance(x, str)}
    said = " ".join(text for text, _ in draft.rows)
    caveats = [
        c
        for c in (str(c) for c in facts.get("caveats") or [])
        if not _REPEATED_CAVEAT.match(c) and not (AGREEMENT_PHRASE in c and AGREEMENT_PHRASE in said)
    ]
    if caveats:
        draft.blank()
        draft.add("Keep in mind:")
        for caveat in caveats:
            draft.add(f"- {caveat}", *(("record",) if caveat in limits else ()))
    notes = [str(n) for n in facts.get("notes") or []]
    if notes:
        draft.blank()
        for note in notes:
            draft.add(note)


# --------------------------------------------------------------------------- a spot


def _compose_point(route: Route, record: dict[str, Any], p: dict[str, Any], selection: dict[str, Any]) -> _Draft:
    read = set(p.get("sources") or [])
    pixel = p["pixel"]
    evidence: dict[str, dict[str, Any]] = {
        "record": _RECORD_EVIDENCE,
        "map": {
            "id": f"probe:{pixel['row']}:{pixel['col']}:map",
            "label": "Map, score and class probabilities at your spot",
            "why": "This run's stored land-cover, confidence and class-probability rasters, read at the 10 m pixel you selected.",
            "provenance": {
                "kind": "probe",
                "rasters": [RASTER_LABELS[n] for n in ("landcover", "confidence", "probabilities") if RASTER_LABELS[n] in read],
                "pixel": pixel,
                "selection": selection,
            },
        },
        "wc": {
            "id": f"probe:{pixel['row']}:{pixel['col']}:worldcover",
            "label": "WorldCover 2021 at your spot",
            "why": "ESA WorldCover 2021, remapped to the same five classes and stored on this run's grid, read at the same pixel.",
            "provenance": {"kind": "probe", "rasters": [RASTER_LABELS["worldcover"]] if RASTER_LABELS["worldcover"] in read else [], "pixel": pixel},
        },
    }
    for o in p.get("observations") or []:
        if o.get("clear") is not None:
            evidence[f"obs:{o['date']}"] = {
                "id": f"probe:{pixel['row']}:{pixel['col']}:{o['date']}",
                "label": f"Sentinel-2 L2A, {o['date']}, at your spot",
                "why": f"The stored Sentinel-2 L2A bands and scene classification for {o['date']}, read at the same pixel.",
                "provenance": {"kind": "probe", "rasters": [f"Sentinel-2 L2A, {o['date']}"], "pixel": pixel, "used_by_model": bool(o.get("used_by_model"))},
            }
    draft = _Draft(evidence)
    map_class, top, score_pct, sieved = p.get("map_class"), p.get("model_top_class"), p.get("score_pct"), p.get("sieved")
    wc = p.get("worldcover")
    where = f"At the spot you selected ({_coords(pixel['lat'], pixel['lon'])})"

    def intro() -> None:
        """Always first: what the answer is about, and the class the map gives there."""
        if map_class:
            draft.add(f"{where}, the map says {map_class['class_name']}.", "map")
        else:
            draft.add(f"{where}, the map has no class: there was no clear observation here.", "map")

    def score() -> None:
        meaning = f"calibrated agreement with WorldCover-2021-derived labels, {AGREEMENT_PHRASE}"
        if score_pct is not None and map_class:
            if sieved and top:
                draft.add(
                    f"The model's own top class there is {top['class_name']}, with a score of {score_pct}% ({meaning}). "
                    f"The map shows {map_class['class_name']} instead because regions smaller than about 400 m² are merged into their neighbours.",
                    "map",
                )
            else:
                draft.add(f"The model's score for it is {score_pct}%: {meaning}.", "map")
        shown = [r for r in p.get("probabilities") or [] if r["pct"] > 0][:3]
        if shown:
            draft.add("Class probabilities there: " + ", ".join(f"{r['class_name']} {r['pct']}%" for r in shown) + ".", "map")

    def agreement() -> None:
        if wc is None:
            return
        if map_class and wc.get("agrees"):
            draft.add(f"ESA WorldCover 2021 also says {wc['class_name']} here, so the two maps agree at this spot.", "wc", "map")
        elif map_class:
            draft.add(
                f"ESA WorldCover 2021 says {wc['class_name']} here, while this map says {map_class['class_name']}: the two maps differ at this spot. "
                "A difference mixes real change with errors in both maps, so check it against the true-colour image.",
                "wc",
                "map",
            )
        else:
            draft.add(f"ESA WorldCover 2021 says {wc['class_name']} here, but the map has no class at this spot to compare it with.", "wc")

    def spectral() -> None:
        for o in p.get("observations") or []:
            key = f"obs:{o['date']}"
            if o.get("clear") is True:
                values = _index_values(o)
                if values:
                    draft.add(f"On {o['date']} ({_used(o.get('used_by_model'))}) the pixel was clear: {values}.", key)
            elif o.get("clear") is False:
                draft.add(
                    f"On {o['date']} ({_used(o.get('used_by_model'))}) the pixel was not clear ({o.get('scl_label') or 'no data'}), "
                    "so there are no spectral indices for it.",
                    key,
                )

    intro()
    order = {"agreement": (agreement, score, spectral), "spectral": (spectral, score, agreement)}.get(route.focus, (score, agreement, spectral))
    for section in order:
        section()
    _tail(draft, route, record, "spot")
    _caveats_and_notes(draft, record, p)
    return draft


def _tail(draft: _Draft, route: Route, record: dict[str, Any], what: str) -> None:
    """Lines that answer how the question was asked: the change framing, the benchmark, the area hint, the 'why' limit."""
    if route.intent == "change":
        draft.blank()
        draft.add(NOT_CHANGE)
    if route.benchmark:
        sentence = benchmark_sentence(record)
        if sentence:
            draft.blank()
            draft.add(f"{sentence} That is a benchmark over many tiles, not a measure of this {what}.", "record")
    if route.hint_area:
        draft.blank()
        draft.add(POINT_HAS_NO_AREA)
    if route.why:
        draft.blank()
        draft.add(NOT_WHY)


# --------------------------------------------------------------------------- an outlined area


def _compose_zone(route: Route, record: dict[str, Any], z: dict[str, Any], selection: dict[str, Any]) -> _Draft:
    read = set(z.get("sources") or [])
    area = z["area"]
    classes = sorted((c for c in z.get("classes") or [] if c.get("pixels", 0) > 0), key=lambda c: -c["share_pct"])
    spectral_rows = [r for r in z.get("spectral") or [] if (r.get("clear_pixels") or 0) > 0]
    evidence: dict[str, dict[str, Any]] = {
        "record": _RECORD_EVIDENCE,
        "zmap": {
            "id": "zonal:map",
            "label": "Map and score inside your outline",
            "why": "This run's stored land-cover and confidence rasters, counted over the 10 m pixels whose centres fall inside the outline you drew.",
            "provenance": {
                "kind": "zonal",
                "rasters": [RASTER_LABELS[n] for n in ("landcover", "confidence") if RASTER_LABELS[n] in read],
                "area": area,
                "selection": selection,
            },
        },
        "zwc": {
            "id": "zonal:worldcover",
            "label": "WorldCover 2021 inside your outline",
            "why": "ESA WorldCover 2021, remapped to the same five classes and stored on this run's grid, counted over the same pixels.",
            "provenance": {"kind": "zonal", "rasters": [RASTER_LABELS["worldcover"]] if RASTER_LABELS["worldcover"] in read else [], "area": area},
        },
    }
    for date in sorted({r["date"] for r in spectral_rows}):
        evidence[f"zobs:{date}"] = {
            "id": f"zonal:{date}",
            "label": f"Sentinel-2 L2A, {date}, inside your outline",
            "why": f"The stored Sentinel-2 L2A bands and scene classification for {date}, summarised over the same pixels.",
            "provenance": {"kind": "zonal", "rasters": [f"Sentinel-2 L2A, {date}"], "area": area},
        }
    draft = _Draft(evidence)
    agreement_block = z.get("agreement")

    def intro() -> None:
        """Always first: what the answer is about, and how much of it could be mapped."""
        scope = f"In the area you outlined ({area['vertices']} corners; {_area_phrase(area['area_sqkm'])} inside this run)"
        if classes:
            draft.add(f"{scope}, {round(100 * area['mapped_fraction'])}% has a clear observation and is mapped.", "zmap")
        else:
            draft.add(f"{scope}, no pixel has a clear observation, so there is no map class to report.", "zmap")

    def cover() -> None:
        for c in classes:
            line = f"- {c['class_name']}: {c['share_pct']:.1f}% of the mapped area ({_area_phrase(c['area_sqkm'])}"
            if c.get("mean_score_pct") is not None:
                line += f"; mean score {c['mean_score_pct']:.0f}%"
            draft.add(line + ")", "zmap")
        if classes:
            draft.add(f"The largest class is {classes[0]['class_name']}.", "zmap")

    def agreement(full: bool) -> None:
        if not agreement_block or not (agreement_block.get("compared_sqkm") or 0) > 0 or agreement_block.get("overall_pct") is None:
            return
        draft.add(
            f"The two maps agree on {agreement_block['overall_pct']:.1f}% of the {_area_phrase(agreement_block['compared_sqkm'])} they both cover.",
            "zwc",
            "zmap",
        )
        if not full:
            return
        names, matrix = agreement_block["classes"], agreement_block["matrix_km2"]
        cells = sorted(
            ((v, names[i], names[j]) for i, row in enumerate(matrix) for j, v in enumerate(row) if i != j and v > 0), reverse=True
        )[:3]
        if cells:
            draft.add("Where they differ, the largest differences are:", "zwc")
            for v, reference, mapped in cells:
                draft.add(f"- WorldCover 2021 says {reference}, this map says {mapped}: {_area_phrase(v)}", "zwc", "zmap")
        draft.add("A difference mixes real change with errors in both maps, so check it against the true-colour image.")

    def spectral() -> None:
        for date in sorted({r["date"] for r in spectral_rows}):
            day = [r for r in spectral_rows if r["date"] == date]
            key = f"zobs:{date}"
            draft.add(f"On {date} ({_used(any(r.get('used_by_model') for r in day))}), median index values over the clear pixels of each class:", key)
            for r in day:
                draft.add(f"- {r['class_name']}: {_index_values(r, '_median')} ({_area_phrase(r['clear_area_sqkm'])} clear)", key)

    intro()
    if route.focus == "agreement":
        agreement(True)
        cover()
    elif route.focus == "spectral":
        spectral()
        cover()
    else:
        cover()
        agreement(False)
        if spectral_rows:
            draft.add("Ask about NDVI, MNDWI or NDBI to see the index values for this area.")
    _tail(draft, route, record, "area")
    _caveats_and_notes(draft, record, z)
    return draft


# --------------------------------------------------------------------------- replies


def compose_selection_answer(
    route: Route,
    record: dict[str, Any],
    facts: dict[str, Any],
    *,
    selection: dict[str, Any],
    scene_id: str,
    record_artifact_id: str | None,
) -> Reply:
    """The answer to a question about the selection, with the citations its markers number.

    ``facts`` is what ``probe_point`` (a spot) or ``zonal.measure`` (an area) returned;
    ``selection`` is the request's own selection, kept in the citation so an answer can be replayed.
    """
    kind: SelectionKind = "point" if selection.get("kind") == "point" else "area"
    draft = (_compose_point if kind == "point" else _compose_zone)(route, record, facts, selection)
    text, order = draft.render()
    citations = [_citation(draft.evidence[key], scene_id=scene_id, record_artifact_id=record_artifact_id) for key in order]
    return Reply(route_mode(route, kind), text, citations)


UNAVAILABLE = "I couldn't read this run's stored rasters just now, so I can't say what is at your selection."
WHOLE_RUN_STILL_WORKS = "Questions about the whole run still work."


def compose_selection_failure(status: int | None, detail: str | None) -> Reply:
    """A plain account of why the selection could not be read. Its wording is written in code, never by a model."""
    if status == 422 and detail:
        text = f"{detail} Choose a spot or outline inside the run, or ask about the whole run."
    elif status == 409 and detail:
        text = f"{detail} {WHOLE_RUN_STILL_WORKS}"
    else:
        text = f"{UNAVAILABLE} {WHOLE_RUN_STILL_WORKS} Try the selection again shortly."
    return Reply("optical_selection_unavailable", text, [])
