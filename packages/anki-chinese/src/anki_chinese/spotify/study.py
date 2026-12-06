"""Turn a song's Simplified lyric lines into words, pinyin and per-character glosses."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

import rjieba

from ..config import CEDICT_PATH
from ..data_sources import lookup_char_defs, lookup_pinyin_word
from ..tutor import HANZI

_GLOSS_CHARS = 40


@dataclass(frozen=True)
class Char:
    char: str
    pinyin: str
    gloss: str


@dataclass(frozen=True)
class Word:
    text: str
    pinyin: str
    chars: tuple[Char, ...]


def is_hanzi(char: str) -> bool:
    return len(char) == 1 and HANZI.fullmatch(char) is not None


def _short_gloss(defs: list[str]) -> str:
    gloss = "; ".join(defs[:2])
    return gloss if len(gloss) <= _GLOSS_CHARS else gloss[: _GLOSS_CHARS - 1] + "…"


def char_info(char: str, defs: Callable[[str], list[str]] | None = None) -> Char:
    lookup = defs or (lambda c: lookup_char_defs(c, CEDICT_PATH))
    return Char(char=char, pinyin=lookup_pinyin_word(char), gloss=_short_gloss(lookup(char)))


def split_line(line: str, defs: Callable[[str], list[str]] | None = None) -> list[Word]:
    """Words in reading order; spaces and punctuation are dropped, Latin text kept as one word."""
    words: list[Word] = []
    for token in rjieba.cut(line):
        token = token.strip()
        if not token or not any(ch.isalnum() for ch in token):
            continue
        if any(is_hanzi(ch) for ch in token):
            chars = tuple(char_info(ch, defs) for ch in token if is_hanzi(ch))
            words.append(Word(text=token, pinyin=lookup_pinyin_word(token), chars=chars))
        else:
            words.append(Word(text=token, pinyin="", chars=()))
    return words


def song_hanzi(lines: Iterable[str]) -> set[str]:
    return {ch for line in lines for ch in line if is_hanzi(ch)}
