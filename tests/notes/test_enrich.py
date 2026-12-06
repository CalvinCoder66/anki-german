from __future__ import annotations

import anki_chinese.notes.enrich as enrich_module
from anki_chinese.notes import CharacterNote, enrich_notes


def test_enrich_notes_fills_only_missing_pronunciations(monkeypatch) -> None:
    monkeypatch.setattr(enrich_module, "lookup_jyutping", lambda _: ("seoi2", False))
    monkeypatch.setattr(enrich_module, "lookup_pinyin", lambda _: ("shuǐ", False))

    existing = CharacterNote(hanzi="水", meaning="water", pinyin="keep", jyutping="keep")
    missing = CharacterNote(hanzi="水", meaning="water")
    enrich_notes([existing, missing])

    assert (existing.pinyin, existing.jyutping) == ("keep", "keep")
    assert (missing.pinyin, missing.jyutping) == ("shuǐ", "seoi2")


def test_enrich_notes_real_dictionary_lookup() -> None:
    notes = [CharacterNote(hanzi="水", meaning="water"), CharacterNote(hanzi="火", meaning="fire")]
    enrich_notes(notes)
    assert notes[0].pinyin == "shuǐ"
    assert notes[0].jyutping == "seoi2"
    assert notes[1].pinyin == "huǒ"
    assert notes[1].jyutping == "fo2"
