"""A small, curated body of notes about the map's references, and a strict way to look things up in it.

The notes (``corpus_data.py``) are written in Raikou's own words. Each sentence is a ``Claim`` that
names the source it rests on and where in that source to look, and each source records when it was
last checked against the live document. Nothing here is copied from a source; nothing is added from
memory. A question is answered from a note only when the note's own vocabulary covers the question,
so a question about anything else is left alone rather than answered loosely.

Lookup is BM25 over a note's title, its aliases and its sentences, but it only considers notes whose
title-and-alias vocabulary contains every content word of the question (one may be missing from a
long question), and at least one of those words must be a term that identifies a note, such as
"NDVI" or "WorldCover", not a generic word like "map". That keeps precision high; recall grows by
adding aliases, which is measured by the golden table in the tests.

Standard library only.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Iterable

# --------------------------------------------------------------------------- the data model


@dataclass(frozen=True)
class Source:
    """Where a claim comes from, and what was checked about it, when."""

    id: str
    title: str
    kind: str  # "report (PDF)", "web page", "journal article", "dataset record", "first-party"
    url: str | None
    verified_on: str  # ISO date the source was last read against the live document
    checked: str  # what was verified, in a phrase
    publisher: str | None = None
    version: str | None = None
    license: str | None = None
    citation: str | None = None


@dataclass(frozen=True)
class Claim:
    """One sentence of a note: its text, the numbers in it, and where each came from."""

    text: str
    cites: tuple[tuple[str, str], ...]  # (source id, where in the source)
    numbers: tuple[str, ...] = ()  # every number written in the text, as the tokens ``numbers_in`` reads
    bullet: bool = False


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    aliases: tuple[str, ...]  # other names and ways of asking; they are what a question is matched against
    claims: tuple[Claim, ...]
    note: str | None = None  # a sentence written here that is not a claim: a caveat or a pointer
    follow_ups: tuple[str, ...] = ()  # questions that go on from this note; each is itself answerable


# --------------------------------------------------------------------------- reading text

_WORD = re.compile(r"[a-z0-9]+")
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")

# Words that carry no topic, and the words a question puts around its topic.
STOPWORDS = frozenset(
    "a an the and or of in on at to for from by with without about as is are was were be been being do does did "
    "can could should would will it its this that these those i me my we our you your they their what whats which "
    "whom whose when where why how if then than so such not no yes also very just up there here has have had each raikou".split()
)
# "who" is left out on purpose: "who made WorldCover" is a question about its authors, and with "who" counted it reaches
# only a note that has a "who" name, instead of reducing to "WorldCover" and being answered by the overview.
FILLER = frozenset(
    "mean means meaning define definition defined explain explanation tell describe work works used use using "
    "calculated calculate computed compute measured measure derived derive made make stand stands between show shows "
    "tell more much many".split()
)
# Words that name no note on their own: every note is "about the map".
GENERIC = frozenset({"map", "class", "area", "run", "image", "layer", "data", "value"})


def numbers_in(text: str) -> set[str]:
    """The numbers written in a text, without thousands commas."""
    return {match.group(0).replace(",", "") for match in _NUMBER.finditer(text)}


def stem(token: str) -> str:
    """A light stemmer, applied to notes and questions alike: plurals only."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith(("sses", "xes", "ches", "shes")):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def content_tokens(text: str) -> list[str]:
    """The topic words of a text, stemmed, in order, without repeats; numbers and one-letter words are dropped."""
    seen: dict[str, None] = {}
    for word in _WORD.findall(text.casefold().replace("’", "'")):
        if len(word) < 2 or word.isdigit():
            continue
        token = stem(word)
        if word in STOPWORDS or word in FILLER or token in STOPWORDS or token in FILLER:
            continue
        seen.setdefault(token, None)
    return list(seen)


# --------------------------------------------------------------------------- lookup


@dataclass(frozen=True)
class Hit:
    entry: Entry
    score: float
    matched: tuple[str, ...]
    missing: tuple[str, ...]


class Corpus:
    def __init__(self, entries: Iterable[Entry]) -> None:
        self.entries = tuple(entries)
        self._vocab: dict[str, frozenset[str]] = {}
        self._names: dict[str, list[frozenset[str]]] = {}
        self._terms: dict[str, list[str]] = {}
        for entry in self.entries:
            vocab = content_tokens(" ".join([entry.title, *entry.aliases]))
            self._vocab[entry.id] = frozenset(vocab)
            # Each name (the title, each alias) as the set of its topic words: a question names an entry
            # when it contains every word of one of them.
            self._names[entry.id] = [n for n in (frozenset(content_tokens(name)) for name in [entry.title, *entry.aliases]) if n]
            # Title and aliases weigh three times a sentence: they are what the entry is called.
            words = [stem(w) for w in _WORD.findall(" ".join(c.text for c in entry.claims).casefold()) if not w.isdigit()]
            self._terms[entry.id] = [*vocab, *vocab, *vocab, *words]
        n = len(self.entries)
        df: dict[str, int] = {}
        for terms in self._terms.values():
            for term in set(terms):
                df[term] = df.get(term, 0) + 1
        self._idf = {term: math.log(1 + (n - count + 0.5) / (count + 0.5)) for term, count in df.items()}
        self._avg = sum(len(t) for t in self._terms.values()) / max(n, 1)
        # A term that identifies some entry: one of its names, and not a generic word.
        self.anchors = frozenset(t for v in self._vocab.values() for t in v) - GENERIC

    def vocabulary(self, entry_id: str) -> frozenset[str]:
        return self._vocab[entry_id]

    def _bm25(self, entry: Entry, query: list[str], k1: float = 1.4, b: float = 0.6) -> float:
        terms = self._terms[entry.id]
        length = len(terms)
        score = 0.0
        for term in query:
            tf = terms.count(term)
            if tf:
                score += self._idf.get(term, 0.0) * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * length / self._avg))
        return score

    def search(self, query: str) -> Hit | None:
        """The entry that covers the question, or None. Strict by design, on two counts: every topic word of
        the question (all but one, if it has four or more) must be a word the entry is named by, and the
        question must contain all the words of at least one of the entry's names, so "the score" does not
        find the note called "low score"."""
        words = content_tokens(query)
        if not words:
            return None
        allowed_missing = 0 if len(words) <= 3 else 1
        asked = set(words)
        best: Hit | None = None
        best_rank: tuple = ()
        for entry in self.entries:
            vocab = self._vocab[entry.id]
            missing = tuple(w for w in words if w not in vocab)
            matched = tuple(w for w in words if w in vocab)
            if len(missing) > allowed_missing or not any(w in self.anchors for w in matched):
                continue
            named = [name for name in self._names[entry.id] if name <= asked]
            if not named:
                continue
            hit = Hit(entry, self._bm25(entry, list(matched)), matched, missing)
            # Best first: an entry with a name that is exactly the question's topic, then the one whose name
            # accounts for most of the question, then the better BM25 score.
            rank = (any(name == asked for name in named), max(len(name) for name in named), hit.score)
            if best is None or rank > best_rank:
                best, best_rank = hit, rank
        return best

    def ranked(self, query: str, limit: int = 3) -> list[Hit]:
        """Every entry that covers the question, best first (used to measure how often the right one is first)."""
        words = content_tokens(query)
        out = []
        for entry in self.entries:
            vocab = self._vocab[entry.id]
            matched = tuple(w for w in words if w in vocab)
            missing = tuple(w for w in words if w not in vocab)
            if matched:
                out.append(Hit(entry, self._bm25(entry, list(matched)), matched, missing))
        return sorted(out, key=lambda h: (-h.score, len(h.missing)))[:limit]


def load() -> Corpus:
    from app.services.optical.corpus_data import ENTRIES

    return Corpus(ENTRIES)


_CORPUS: Corpus | None = None


def corpus() -> Corpus:
    """The corpus, built on first use."""
    global _CORPUS
    if _CORPUS is None:
        _CORPUS = load()
    return _CORPUS
