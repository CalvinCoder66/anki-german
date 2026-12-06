from __future__ import annotations

from pathlib import Path

import genanki
from tests.conftest import open_apkg_collection

import anki_chinese.deck as deck_module
from anki_chinese.config import DECK_ID, FIELDS, MODEL_ID
from anki_chinese.deck import _build_model, _StableNote, build_deck
from anki_chinese.notes import CharacterNote

MIGRATION_HINT = (
    "Changing Anki identity needs an explicit migration; see docs/architecture.md#anki-identity."
)


def test_anki_chinese_identity_is_pinned() -> None:
    model = _build_model()
    assert model.model_id == MODEL_ID == 1_704_328_571, MIGRATION_HINT
    assert DECK_ID == 1_704_328_572, MIGRATION_HINT
    assert (
        [field["name"] for field in model.fields]
        == FIELDS
        == [
            "Hanzi",
            "Meaning",
            "Pinyin",
            "Jyutping",
            "MandarinAudio",
            "CantoneseAudio",
            "StrokeOrder",
            "HeisigNum",
            "Lesson",
            "Story",
            "SentenceAudio",
            "Sentence",
            "SentencePinyin",
            "SentenceEnglish",
        ]
    ), MIGRATION_HINT


def test_note_guid_depends_only_on_hanzi() -> None:
    model = _build_model()
    first = _StableNote(hanzi="水", model=model, fields=["水", *[""] * (len(FIELDS) - 1)])
    edited = _StableNote(hanzi="水", model=model, fields=["水", "water", *[""] * (len(FIELDS) - 2)])
    assert first.guid == edited.guid == genanki.guid_for("chinese-rsh", "水"), MIGRATION_HINT
    assert first.guid == "+(L;_ZFC<", MIGRATION_HINT


def test_build_deck_imports_into_real_anki_collection(tmp_path: Path, monkeypatch) -> None:
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir(parents=True)
    (audio_dir / "cmn_人_rén.mp3").write_bytes(b"ID3fake")
    (audio_dir / "yue_人_jan4.mp3").write_bytes(b"ID3fake")

    deck_output_dir = tmp_path / "decks"
    monkeypatch.setattr(deck_module, "GENERATED_AUDIO_DIR", audio_dir)
    monkeypatch.setattr(deck_module, "DECK_OUTPUT_DIR", deck_output_dir)

    notes = [
        CharacterNote(
            hanzi="人",
            meaning="person",
            pinyin="rén",
            mandarin_audio="[sound:cmn_人_rén.mp3]",
            cantonese_audio="[sound:yue_人_jan4.mp3]",
            lesson="Lesson 1",
        ),
        CharacterNote(hanzi="日", meaning="day", pinyin="rì", lesson="Lesson 1"),
    ]
    assert len(notes[0].to_fields_list()) == len(FIELDS)

    output_path = build_deck(notes)
    assert output_path == deck_output_dir / "chinese_rsh.apkg"

    with open_apkg_collection(output_path, tmp_path) as col:
        note_ids = col.find_notes('note:"Chinese RSH"')
        assert len(note_ids) == 2
        hanzi = {col.get_note(nid)["Hanzi"] for nid in note_ids}
        assert hanzi == {"人", "日"}
        assert col.media.have("cmn_人_rén.mp3")
        assert col.media.have("yue_人_jan4.mp3")
