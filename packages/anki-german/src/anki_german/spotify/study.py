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
    entry: Entry | None = None  # for a word a card could teach
    gloss: str = ""  # the meaning of a word no card teaches, such as "von"

    @property
    def base(self) -> str:
        """The dictionary form, shown above the word when it differs."""
        lemma = self.entry.lemma if self.entry else ""
        return lemma if lemma.lower() != self.text.lower() else ""

    def to_json(self) -> dict[str, Any]:
        """The add-on's word shape: ``pinyin`` is the reading row, ``chars`` the units."""
        e = self.entry
        return {
            "text": self.text,
            "pinyin": self.base,
            "chars": [{"char": e.lemma, "pinyin": e.label, "gloss": e.gloss}] if e else [],
            "gloss": self.gloss,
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
            self.word(w.text, w.lemma, w.article)
            if w.learnable
            else Word(w.text, gloss=short_gloss(self.meaning(w.lemma)))
            for w in analyze_line(line, self.nlp, self.headwords, self.names)
        ]

    def meaning(self, lemma: str) -> str:
        return _lookup(lemma, self.meanings, whole=True) or _lookup(lemma, self.meanings)

    def word(self, text: str, lemma: str, article: str = "") -> Word:
        gloss = self.meaning(lemma)
        article = article if lemma[:1].isupper() else ""  # the parser can tag "Hör" a noun
        return Word(text, Entry(lemma, article, self.levels.level(lemma), short_gloss(gloss)))
