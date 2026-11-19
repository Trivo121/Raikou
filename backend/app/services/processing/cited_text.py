"""Sentences that name what they were built from, with the sources numbered in order of first use.

An answer is a list of sentences; each sentence names the evidence it came from by key. Rendering
puts a marker such as [1] after each sentence and numbers the evidence in the order it is first
used, so the citations that go with the answer line up with the markers. Both the answers about a
selection on the map and the answers from the reference corpus are built this way.

Pure: no I/O, no model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Reply:
    """A finished answer: the message mode that records its path, its text, and its citations."""

    mode: str
    text: str
    citations: list[dict[str, Any]]


class Draft:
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
