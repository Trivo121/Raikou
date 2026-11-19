"""Questions about what the map's references say, answered from the curated corpus and never from a model.

A question is routed here only when it is phrased as a knowledge question ("what is NDVI", "how
accurate is WorldCover", "why is mapped area not an estimate") and the corpus covers it
(``corpus.search`` is strict about that). Everything else is left to the intents that already
exist, so a question about this run, or about a spot on the map, is never answered from a
reference note. Each sentence of an answer is a note's own sentence, and ends with markers that
number the sources it rests on, so the page can show where each one is from.

Pure: this module has no I/O and does not import the chat module, which imports it.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.optical.corpus import Hit, Source, corpus
from app.services.optical.corpus_data import SOURCES
from app.services.processing.cited_text import Draft, Reply

LEARN_MODE = "optical_learn"

# A question is a knowledge question when it is phrased as one.
_CUES = (
    r"^(?:what(?:'s| is| are| was| were)|whats)\b",
    r"^what (?:\w+ ){1,3}(?:is|are|does|do)\b",
    r"\bwhat (?:does|do|did)\b.*\b(?:mean|stand for|measure|show|represent|count as)\b",
    r"\bwhat counts as\b",
    r"\b(?:meaning|definition|formula|explanation|resolution|revisit) (?:of|for)\b",
    r"\b(?:define|explain|describe)\b",
    r"\btell me (?:more )?about\b",
    r"\bhow (?:is|are|was|were|do|does|did) .+ (?:calculated|computed|measured|defined|derived|made|validated|classified|mapped|grouped|decided|counted|masked|filtered|removed|excluded|labelled|labeled|collected)\b",
    r"\bhow (?:does|do) .+ (?:group|treat|handle|work|decide)\b",
    r"\bwhich (?:class|classes|band|bands|satellite|index)\b",
    r"\b(?:can|could|should) (?:i|we|you) (?:trust|rely)\b",
    r"\bhow (?:do|can|should) (?:i|we|you) (?:interpret|read|understand|use)\b",
    r"\bhow many (?:classes|bands|satellites|layers)\b",
    r"^who (?:made|created|produced|built|funded)\b",
    r"^when (?:was|were)\b",
    r"\b(?:is|are) .+ (?:free|open|licensed|available)\b",
    r"\b(?:is|are) .+ (?:accurate|reliable|right|correct|trustworthy|good|biased|validated)\b",
    r"\b(?:is|are) .+ (?:the )?same as\b",
    r"\bhow (?:accurate|reliable|good|often|big|large)\b",
    r"\bwhy (?:is|are|does|do|did|can't|cannot|isn't|aren't|can|should|would)\b",
    r"\b(?:difference|differences) between\b",
    r"\b(?:can|could|should|may|might) .+ (?:be )?(?:used|compared|trusted|relied)\b",
)
# Words that point back at the run or at something selected on the map: those questions are about the run.
_DEICTIC = re.compile(r"\b(?:this|that|these|those|here|selected|selection|clicked|outline|outlined|drawn|marked|my)\b")

NO_NOTE = "I don't have a verified note on that."


def _normalize(query: str) -> str:
    return " ".join(str(query or "").casefold().replace("’", "'").split())


def learn_question(query: str) -> Hit | None:
    """The note that covers a knowledge question, or None when the question is not one or no note covers it."""
    text = _normalize(query)
    if not text or _DEICTIC.search(text):
        return None
    if not any(re.search(cue, text) for cue in _CUES):
        return None
    return corpus().search(text)


def reference_citation(source: Source, locators: list[str], *, scene_id: str, entry_id: str) -> dict[str, Any]:
    """The source card for a reference document: where it is, who published it, and where in it to look."""
    return {
        "source_type": "reference_doc",
        "source_id": f"corpus:{source.id}",
        "scene_id": scene_id,
        "artifact_id": None,
        "why_provided": f"Cited for: {'; '.join(locators)}"[:500],
        "provenance": {
            "label": source.title,
            "kind": "reference",
            "is_detector_evidence": False,
            "entry": entry_id,
            "source_kind": source.kind,
            "url": source.url,
            "publisher": source.publisher,
            "version": source.version,
            "license": source.license,
            "citation": source.citation,
            "verified_on": source.verified_on,
            "locators": locators,
        },
    }


def compose_learn_answer(query: str, *, scene_id: str) -> Reply:
    """The note that covers the question, as sentences with numbered sources. Pure."""
    hit = learn_question(query)
    if hit is None:  # the router only sends a question here when a note covers it; this is a safe floor
        return Reply(LEARN_MODE, NO_NOTE, [])
    entry = hit.entry
    locators: dict[str, list[str]] = {}
    for claim in entry.claims:
        for source_id, where in claim.cites:
            found = locators.setdefault(source_id, [])
            if where not in found:
                found.append(where)
    draft = Draft({source_id: {} for source_id in locators})
    for claim in entry.claims:
        keys = tuple(dict.fromkeys(source_id for source_id, _ in claim.cites))
        draft.add(("- " if claim.bullet else "") + claim.text, *keys)
    if entry.note:
        draft.blank()
        draft.add(entry.note)
    if entry.follow_ups:
        draft.blank()
        draft.add("You could also ask: " + " ".join(f"“{question}”" for question in entry.follow_ups))
    text, order = draft.render()
    citations = [reference_citation(SOURCES[source_id], locators[source_id], scene_id=scene_id, entry_id=entry.id) for source_id in order]
    return Reply(LEARN_MODE, text, citations)
