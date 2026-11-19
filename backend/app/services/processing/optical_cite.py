"""How to credit and cite a map from this run, as a chat answer.

The credit lines and references are those of ``services/optical/citation.py``, the block the page's
"Cite this map" card shows, so the two cannot disagree. Each line ends with a marker that numbers the
source it rests on, as in the answers from the reference notes. Pure: no I/O, no model.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.optical import citation
from app.services.optical.citation_data import REFERENCES
from app.services.optical.corpus_data import SOURCES
from app.services.processing.cited_text import Draft, Reply
from app.services.processing.optical_learn import reference_citation

CITE_MODE = "optical_record_cite"
NO_BLOCK = "I can't write credit lines for this run: its record is not a land-cover record."

# Where in each source the answer's lines come from, for the source cards.
_PLACES = {
    "sentinel-notice": ["the notice to give when Sentinel data have been adapted or modified"],
    "olmoearth-licence": ["section 3(a), cite Ai2 as the source", "section 2, the use restrictions"],
    "wc-pum": ["Section 5.2 (p. 19), the credit line and the dataset citation"],
    "wc-zenodo": ["the record: authors, title, version and DOI"],
    "olmoearth-v12": ["the arXiv record: authors, title and DOI"],
    "olmoearth-v1": ["the arXiv record: authors, title and DOI"],
    "drusch-2012": ["the Crossref record: authors, journal, volume, pages"],
}


def compose_cite_answer(record: Any, *, scene_id: str) -> Reply:
    """The credit lines, the references and the one licence restriction that matters, with numbered sources."""
    data = citation.compose(record)
    if data is None:
        return Reply(CITE_MODE, NO_BLOCK, [])
    lines = {line["id"]: line for line in data["credit_lines"]}
    references = data["references"]
    restriction = next(c for c in data["conditions"] if c["id"] == "olmoearth")
    wanted = [
        *lines["sentinel"]["source_ids"], *lines["model"]["source_ids"], *lines["worldcover"]["source_ids"],
        *[ref["source_id"] for ref in references], *restriction["source_ids"],
    ]
    draft = Draft({source_id: {} for source_id in dict.fromkeys(wanted)})

    draft.add("Put these lines on a figure or map made from this run:")
    for key in ("sentinel", "model"):
        draft.add(f"- {lines[key]['text']}", *lines[key]["source_ids"])
    draft.add("If the figure shows the WorldCover or Differs layer, or sets the map beside WorldCover, add:")
    draft.add(f"- {lines['worldcover']['text']}", *lines["worldcover"]["source_ids"])
    draft.blank()
    draft.add("To cite what the map rests on:")
    for ref in references:
        full = REFERENCES[ref["id"]]
        draft.add(f"- {citation.narrative(full)}: {full.apa_title}", ref["source_id"])
    draft.blank()
    draft.add(restriction["text"], *restriction["source_ids"])
    draft.blank()
    draft.add("The “Cite this map” card under Land cover has the full APA 7 references, BibTeX and a methods sentence, ready to copy.")
    text, order = draft.render()
    citations = [reference_citation(SOURCES[source_id], _PLACES[source_id], scene_id=scene_id, entry_id="cite") for source_id in order]
    return Reply(CITE_MODE, text, citations)


def plain_cite_answer(record: Any) -> str:
    """The same answer without markers, for the callers that have no citations to number."""
    return re.sub(r"[ \t]*\[\d+\]", "", compose_cite_answer(record, scene_id="").text)
