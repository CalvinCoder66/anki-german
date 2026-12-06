import json
import zipfile
from pathlib import Path

import anki_chinese.deck as deck_module
from anki_chinese.config import FIELDS
from anki_chinese.deck import build_deck
from anki_chinese.notes import CharacterNote


def test_build_deck_empty_notes_produces_valid_apkg(tmp_path: Path, monkeypatch) -> None:
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir(parents=True)
    deck_output_dir = tmp_path / "decks"
    monkeypatch.setattr(deck_module, "GENERATED_AUDIO_DIR", audio_dir)
    monkeypatch.setattr(deck_module, "DECK_OUTPUT_DIR", deck_output_dir)

    output_path = build_deck([])

    assert output_path == deck_output_dir / "chinese_rsh.apkg"
    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_build_deck_packs_notes_fields_and_audio_media(tmp_path: Path, monkeypatch) -> None:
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

    with zipfile.ZipFile(output_path) as zf:
        names = zf.namelist()
        assert any(name.endswith(".anki2") or name == "collection.anki2" for name in names)
        packed = set(json.loads(zf.read("media")).values())
        assert {"cmn_人_rén.mp3", "yue_人_jan4.mp3"} <= packed
