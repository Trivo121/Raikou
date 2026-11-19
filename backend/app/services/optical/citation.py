"""What to say when you publish a map from a run: credit lines, a methods sentence and references.

Written in code from the run's record and the sources' own wording (``citation_data.py``), never by a model.
Every credit line is a source's exact notice, every reference is formatted from a record that the check
script reads against the live source, and every number in the methods sentence comes from the record.
The wording rules hold here as everywhere: model figures are *agreement*, never accuracy, and the
WorldCover comparison shows differences, never change.

Pure: no I/O. ``compose`` returns None for a record that is not a Raikou land-cover record.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.optical.citation_data import (
    OLMOEARTH_REPORTS,
    REFERENCES,
    SENTINEL_CREDIT,
    WORLDCOVER_CREDIT,
    Reference,
)
from app.services.optical.corpus_data import SOURCES, VERIFIED

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
NUMBER_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}

# --------------------------------------------------------------------------- references


def _initials(given: str) -> str:
    """APA initials: 'Patrick Alan' -> 'P. A.', 'Nandin-Erdene' -> 'N.-E.', 'M.' -> 'M.'."""
    out = []
    for token in given.replace(".", ". ").split():
        parts = [part.strip(".") for part in token.split("-") if part.strip(".")]
        out.append("-".join(part[0].upper() + "." for part in parts))
    return " ".join(out)


def _apa_authors(authors: tuple[tuple[str, str], ...]) -> str:
    """APA 7: every author up to 20; from 21, the first 19, an ellipsis and the last."""
    names = [f"{family}, {_initials(given)}" for family, given in authors]
    if len(names) == 1:
        return names[0]
    if len(names) <= 20:
        return ", ".join(names[:-1]) + ", & " + names[-1]
    return ", ".join(names[:19]) + ", . . . " + names[-1]


def _who(ref: Reference) -> str:
    families = [family for family, _ in ref.authors]
    return families[0] if len(families) == 1 else f"{families[0]} & {families[1]}" if len(families) == 2 else f"{families[0]} et al."


def in_text(ref: Reference) -> str:
    """The author-year form for inside parentheses: 'Tseng et al., 2026'."""
    return f"{_who(ref)}, {ref.year}"


def narrative(ref: Reference) -> str:
    """The author-year form for running text: 'Tseng et al. (2026)'."""
    return f"{_who(ref)} ({ref.year})"


def apa_parts(ref: Reference) -> list[dict[str, Any]]:
    """The APA 7 reference as runs of text, each marked italic or not, so a page can set the italics itself."""
    head = f"{_apa_authors(ref.authors)} ({ref.year}). "
    if ref.kind == "article":
        issue = f"({ref.issue})" if ref.issue else ""
        pages = (ref.pages or "").replace("-", "–")
        runs = [(head + ref.apa_title + ". ", False), (ref.container, True), (", ", False), (ref.volume, True), (f"{issue}, {pages}. {ref.url}", False)]
    elif ref.kind == "dataset":
        runs = [(head, False), (ref.apa_title, True), (f" [Data set]. {ref.container}. {ref.url}", False)]
    else:
        runs = [(head, False), (ref.apa_title, True), (f". {ref.container}. {ref.url}", False)]
    return [{"text": text, "italic": italic} for text, italic in runs if text]


def apa_plain(ref: Reference) -> str:
    return "".join(part["text"] for part in apa_parts(ref))


def _tex(text: str) -> str:
    return re.sub(r"([&%$#_])", r"\\\1", text)


def bibtex(ref: Reference) -> str:
    fields: list[tuple[str, str]] = [
        ("author", " and ".join(f"{family}, {given}" for family, given in ref.authors)),
        ("title", "{" + _tex(ref.title) + "}"),
        ("year", str(ref.year)),
    ]
    if ref.kind == "article":
        entry = "article"
        fields += [("journal", _tex(ref.container or "")), ("volume", ref.volume or ""), ("pages", (ref.pages or "").replace("-", "--"))]
    elif ref.kind == "dataset":
        entry = "misc"
        fields += [("publisher", _tex(ref.container or ""))]
    else:
        entry = "misc"
        fields += [("eprint", ref.eprint or ""), ("archivePrefix", "arXiv"), ("primaryClass", ref.arxiv_class or "")]
    fields += [("doi", ref.doi), ("url", ref.url)]
    if ref.kind == "dataset":
        fields.append(("note", "Data set"))
    body = ",\n".join(f"  {name} = {{{value}}}" for name, value in fields if value)
    return f"@{entry}{{{ref.id},\n{body}\n}}"


# --------------------------------------------------------------------------- reading the record


def _dates_used(record: dict[str, Any]) -> list[str]:
    """The days (YYYY-MM-DD) of the images the model used, in order."""
    imagery = record.get("imagery") if isinstance(record.get("imagery"), dict) else {}
    steps = [s for s in imagery.get("timesteps") or [] if isinstance(s, dict)]
    used = imagery.get("timesteps_used") or list(range(len(steps)))
    days = [str(steps[i].get("sensing_start", ""))[:10] for i in used if isinstance(i, int) and 0 <= i < len(steps)]
    return [day for day in days if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)]


def _day(iso: str) -> str:
    year, month, day = iso.split("-")
    return f"{int(day)} {MONTHS[int(month) - 1]} {year}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _base_model(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """('v1.2', 'OlmoEarth v1.2 Base') from the repository name the run's model card gives, or (None, None)."""
    lulc = record.get("lulc") if isinstance(record.get("lulc"), dict) else {}
    model = lulc.get("model") if isinstance(lulc.get("model"), dict) else {}
    match = re.search(r"OlmoEarth-v(\d+)(?:_(\d+))?-([A-Za-z]+)\s*$", str(model.get("base_model") or ""))
    if not match:
        return None, None
    version = f"v{match.group(1)}" + (f".{match.group(2)}" if match.group(2) else "")
    return version, f"OlmoEarth {version} {match.group(3)}"


def agreement(record: dict[str, Any]) -> tuple[float, float] | None:
    """(share of the compared area where the map and WorldCover 2021 give the same class, that area in km2).

    The same sums as the page's agreement table: the diagonal of the km2 matrix over all of it.
    """
    matrix = (record.get("reference") or {}).get("agreement_matrix_km2")
    if not isinstance(matrix, list) or not matrix or not all(isinstance(row, list) for row in matrix):
        return None
    try:
        total = sum(float(value or 0) for row in matrix for value in row)
        same = sum(float(row[i] or 0) for i, row in enumerate(matrix) if i < len(row))
    except (TypeError, ValueError):
        return None
    return (100 * same / total, total) if total > 0 else None


# --------------------------------------------------------------------------- the block


def _methods(record: dict[str, Any], dates: list[str], years: str, base_label: str | None, reports: list[Reference]) -> str:
    lulc = record.get("lulc") if isinstance(record.get("lulc"), dict) else {}
    model = lulc.get("model") if isinstance(lulc.get("model"), dict) else {}
    grid = (record.get("scene") or {}).get("grid") or {}
    drusch, zanaga = REFERENCES["drusch2012"], REFERENCES["zanaga2022"]
    try:
        resolution = f"{float(grid.get('res') or 10):g} m"
    except (TypeError, ValueError):
        resolution = "10 m"

    imagery = "Sentinel-2 L2A imagery" if not dates else "a Sentinel-2 L2A image" if len(dates) == 1 else "Sentinel-2 L2A images"
    when = f" of {_join([_day(day) for day in dates])}" if dates else ""
    notice = SENTINEL_CREDIT.format(years=years or "[year]")
    sentences = [f"Land cover was mapped at {resolution} resolution from {imagery}{when} ({notice}; {in_text(drusch)})."]

    name = model.get("name") or "the Raikou land-cover model"
    version = f", version {model['version']}" if model.get("version") else ""
    cited = "; ".join(in_text(ref) for ref in sorted(reports, key=lambda ref: (ref.authors[0][0].casefold(), ref.year)))
    built = f", built on {base_label}" + (f" ({cited})" if cited else "") if base_label else ""
    sentences.append(f"The classifier is {name}{version}{built}.")
    classes = [str(c.get("class_name")) for c in lulc.get("classes") or [] if isinstance(c, dict) and c.get("class_name")]
    remap = f", remapped to {NUMBER_WORDS.get(len(classes), str(len(classes)))} classes: {_join(classes)}" if len(classes) > 1 else ""
    sentences.append(f"It was fine-tuned on Indian Sentinel-2 imagery with labels derived from ESA WorldCover 2021 ({in_text(zanaga)}){remap}.")

    compared = agreement(record)
    if compared is not None:
        share, area = compared
        sentences.append(
            f"Over the {area:,.1f} km² compared, the map and WorldCover 2021 give the same class on {share:.1f}% of the area; "
            "this is agreement between two maps, not accuracy against ground truth."
        )
    if (record.get("scene") or {}).get("in_training_domain") is False:
        outside = next((x for x in record.get("limitations") or [] if isinstance(x, str) and "outside India" in x), None)
        if outside:
            sentences.append(outside)
    return " ".join(sentences)


def _summary(source_id: str) -> dict[str, Any]:
    source = SOURCES[source_id]
    return {
        "id": source.id,
        "title": source.title,
        "url": source.url,
        "publisher": source.publisher,
        "license": source.license,
        "verified_on": source.verified_on,
    }


def compose(record: Any) -> dict[str, Any] | None:
    """The "Cite this map" block for a run's record, or None when it is not a land-cover record."""
    if not isinstance(record, dict) or not isinstance(record.get("lulc"), dict):
        return None
    dates = _dates_used(record)
    years = ", ".join(sorted({day[:4] for day in dates}))
    base_version, base_label = _base_model(record)
    # Only a base model whose report was read is cited by it; any other is left to the person to cite.
    listed = base_version in OLMOEARTH_REPORTS
    reports = [REFERENCES[key] for key in OLMOEARTH_REPORTS[base_version]] if listed else []
    chosen = [REFERENCES["drusch2012"], REFERENCES["zanaga2022"], *reports]
    chosen.sort(key=lambda ref: (ref.authors[0][0].casefold(), ref.year))

    credit_lines = [
        {
            "id": "sentinel",
            "when": "Always",
            "text": SENTINEL_CREDIT.format(years=years or "[year of the image]"),
            "source_ids": ["sentinel-notice"],
        },
        {
            "id": "model",
            "when": "Always",
            "text": f"Land cover from Raikou, built on {base_label or 'an OlmoEarth foundation model'} by Ai2",
            "source_ids": ["olmoearth-licence"],
        },
        {
            "id": "worldcover",
            "when": "Also, if your figure shows the WorldCover or Differs layer, or sets this map beside WorldCover",
            "text": WORLDCOVER_CREDIT,
            "source_ids": ["wc-pum"],
        },
    ]
    conditions = [
        {
            "id": "sentinel",
            "label": "Sentinel data",
            "text": "The EU's legal notice asks you to say where Sentinel data came from when you publish or distribute them, and to use "
            "“Contains modified Copernicus Sentinel data [year]” when they have been adapted, as they are in a map made from them.",
            "source_ids": ["sentinel-notice"],
        },
        {
            "id": "worldcover",
            "label": "WorldCover",
            "text": "Its manual asks for the WorldCover credit line when its data are used as a layer in a published map, and its "
            "licence (CC BY 4.0) asks you to credit the creators, link to the licence and say whether you changed the data.",
            "source_ids": ["wc-pum", "cc-by-4"],
        },
        {
            "id": "olmoearth",
            "label": "OlmoEarth",
            "text": "The model's licence asks you to cite Ai2 as the source when you distribute the model or work derived from it, "
            "and to pass on its use restrictions: no military or defence use, including intelligence gathering, human surveillance and "
            "policing, and no extractive use such as mining, drilling or deforestation. If you are unsure whether it covers what you share, read it.",
            "source_ids": ["olmoearth-licence"],
        },
    ]
    notes = [
        "Raikou has no publication of its own to cite yet: name the model and its version, as in the sentence above.",
        f"Each source was last read on {VERIFIED}; the links open the record it was checked against.",
    ]
    if not listed:
        named = f"names {base_label} as its base model" if base_label else "does not name its OlmoEarth base model"
        notes.insert(
            0,
            f"This run's record {named}, and the report for that model is not in this list. "
            "Cite the report for the model you used: the OlmoEarth repository lists them.",
        )

    used_sources: list[str] = []
    for ids in (*[line["source_ids"] for line in credit_lines], *[c["source_ids"] for c in conditions], [ref.source_id for ref in chosen]):
        for source_id in ids:
            if source_id not in used_sources:
                used_sources.append(source_id)

    return {
        "verified_on": VERIFIED,
        "credit_lines": credit_lines,
        "methods": _methods(record, dates, years, base_label, reports),
        "references": [
            {
                "id": ref.id,
                "label": ref.label,
                "apa": apa_plain(ref),
                "apa_parts": apa_parts(ref),
                "bibtex": bibtex(ref),
                "url": ref.url,
                "source_id": ref.source_id,
            }
            for ref in chosen
        ],
        "conditions": conditions,
        "notes": notes,
        "sources": [_summary(source_id) for source_id in used_sources],
    }
