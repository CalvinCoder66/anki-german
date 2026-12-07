from __future__ import annotations

from pathlib import Path

import pytest

import anki_chinese.notes.enrich as enrich_module
from anki_chinese.config import FIELDS
from anki_chinese.notes import (
    CharacterNote,
    CharacterSourceStore,
    Curriculum,
    add_source_record,
    coverage_rows,
    enrich_notes,
    filter_from_rsh,
    flagged_notes,
    heisig_index,
    load_deck_notes,
    prioritize_learned,
    update_source_record,
    validation_issues,
)


def test_character_note_fields_and_roundtrip(full_note: CharacterNote) -> None:
    fields = full_note.to_fields_list()
    assert len(fields) == len(FIELDS)
    assert fields[0] == "水"
    assert CharacterNote.from_dict(full_note.to_dict()) == full_note


def test_source_store_roundtrip_update_and_add(tmp_path: Path) -> None:
    path = tmp_path / "characters.json"
    notes = [
        CharacterNote(
            hanzi="水",
            meaning="water",
            pinyin="shuǐ",
            jyutping="seoi2",
            heisig_num="1",
            lesson="1",
            curriculum=Curriculum(track="rsh", rsh_number=1, lesson="1"),
        )
    ]
    store = CharacterSourceStore(path)
    store.save(notes)
    assert store.load()[0].hanzi == "水"

    update_source_record(path, "水", {"meaning": "liquid water"})
    assert store.load()[0].meaning == "liquid water"

    add_source_record(
        path,
        CharacterNote(
            hanzi="火",
            meaning="fire",
            pinyin="huǒ",
            jyutping="fo2",
            curriculum=Curriculum(track="custom"),
        ),
    )
    assert [n.hanzi for n in store.load()] == ["水", "火"]

    with pytest.raises(ValueError, match="Duplicate"):
        store.save(
            [CharacterNote(hanzi="水", meaning="a"), CharacterNote(hanzi=" 水 ", meaning="b")]
        )


def test_load_deck_notes_attaches_only_existing_audio(tmp_path: Path) -> None:
    source = tmp_path / "characters.json"
    audio = tmp_path / "audio"
    audio.mkdir()
    CharacterSourceStore(source).save(
        [
            CharacterNote(
                hanzi="水", meaning="water", pinyin="shuǐ", jyutping="seoi2", sentence="我喝水。"
            )
        ]
    )
    (audio / "cmn_水_shuǐ.mp3").write_bytes(b"mp3")

    loaded = load_deck_notes(source, audio)
    assert loaded[0].mandarin_audio == "[sound:cmn_水_shuǐ.mp3]"
    assert loaded[0].cantonese_audio == ""
    assert loaded[0].sentence_audio == ""


def test_enrich_notes_fills_missing_and_real_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    notes = [CharacterNote(hanzi="水", meaning="water"), CharacterNote(hanzi="火", meaning="fire")]
    enrich_notes(notes)
    assert (notes[0].pinyin, notes[0].jyutping) == ("shuǐ", "seoi2")
    assert (notes[1].pinyin, notes[1].jyutping) == ("huǒ", "fo2")

    monkeypatch.setattr(enrich_module, "lookup_jyutping", lambda _: ("mock", False))
    monkeypatch.setattr(enrich_module, "lookup_pinyin", lambda _: ("mock", False))
    kept = CharacterNote(hanzi="水", meaning="water", pinyin="keep", jyutping="keep")
    enrich_notes([kept])
    assert (kept.pinyin, kept.jyutping) == ("keep", "keep")


def test_report_helpers(full_note: CharacterNote) -> None:
    incomplete = CharacterNote(hanzi="火", meaning="", heisig_num="10", needs_review=True)
    notes = [full_note, incomplete]

    assert heisig_index(full_note) == 1
    assert [n.hanzi for n in filter_from_rsh(notes, 5)] == ["火"]
    assert [n.hanzi for n in prioritize_learned(notes, {"火"})] == ["火", "水"]
    assert len(flagged_notes(notes)) == 1
    assert len(validation_issues(notes)) >= 1
    rows = {label: filled for label, filled, _missing, _pct in coverage_rows(notes)}
    assert rows["Meaning"] == 1
