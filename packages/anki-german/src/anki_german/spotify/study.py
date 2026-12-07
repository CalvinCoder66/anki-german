"""German lyric words for the Spotify view: dictionary form, article, level, and meaning."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..analysis import LemmaLevels, analyze_line, level_label
from ..deck import _lookup

if TYPE_CHECKING:
    from spacy.language import Language

_GLOSS_CHARS = 60


@dataclass(frozen=True)
class Entry:
    lemma: str
    article: str
    level: float
    gloss: str

    @property
    def label(self) -> str:
        return " · ".join(part for part in (self.article, level_label(self.level)) if part)


@dataclass(frozen=True)
class Word:
    text: str
    base: str = ""  # the dictionary form, shown above the word when it differs
    entries: tuple[Entry, ...] = ()  # one entry for a word a card could teach

    def to_json(self) -> dict[str, Any]:
        """The add-on's word shape: ``pinyin`` is the reading row, ``chars`` the units."""
        return {
            "text": self.text,
            "pinyin": self.base,
            "chars": [{"char": e.lemma, "pinyin": e.label, "gloss": e.gloss} for e in self.entries],
        }


def short_gloss(gloss: str) -> str:
    """Whole senses up to about 60 characters, so the word panel stays one line or two."""
    senses = [sense for sense in gloss.split("; ") if sense]
    if not senses:
        return ""
    shown = senses[0]
    for sense in senses[1:]:
        if len(shown) + 2 + len(sense) > _GLOSS_CHARS:
            break
        shown += "; " + sense
    return shown if len(shown) <= _GLOSS_CHARS else shown[: _GLOSS_CHARS - 1].rstrip() + "…"


class LineReader:
    def __init__(
        self,
        nlp: Language,
        meanings: Mapping[str, str],
        headwords: frozenset[str],
        names: frozenset[str],
        levels: LemmaLevels,
    ) -> None:
        self.nlp = nlp
        self.meanings = meanings
        self.headwords = headwords
        self.names = names
        self.levels = levels

    def read(self, line: str) -> list[Word]:
        return [
            self.word(w.text, w.lemma, w.article) if w.learnable else Word(w.text)
            for w in analyze_line(line, self.nlp, self.headwords, self.names)
        ]

    def word(self, text: str, lemma: str, article: str = "") -> Word:
        gloss = _lookup(lemma, self.meanings, whole=True) or _lookup(lemma, self.meanings)
        article = article if lemma[:1].isupper() else ""  # the parser can tag "Hör" a noun
        entry = Entry(lemma, article, self.levels.level(lemma), short_gloss(gloss))
        return Word(text, lemma if lemma.lower() != text.lower() else "", (entry,))
