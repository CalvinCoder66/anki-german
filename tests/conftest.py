from __future__ import annotations

import io
from pathlib import Path

import pytest
from rich.console import Console

from anki_chinese.cli.app import AppRuntime, build_runtime
from anki_chinese.notes import CharacterNote


@pytest.fixture
def full_note() -> CharacterNote:
    return CharacterNote(
        hanzi="水",
        meaning="water",
        pinyin="shuǐ",
        jyutping="seoi2",
        mandarin_audio="[sound:cmn_水_shuǐ.mp3]",
        cantonese_audio="[sound:yue_水_seoi2.mp3]",
        stroke_order="4",
        heisig_num="1",
        lesson="1",
        story="A stream of water.",
        sentence="我喝水。",
        sentence_pinyin="Wǒ hē shuǐ.",
        sentence_english="I drink water.",
        sentence_audio="[sound:cmn_sentence_我喝水。.mp3]",
    )


@pytest.fixture
def minimal_note() -> CharacterNote:
    return CharacterNote(hanzi="水", meaning="water")


@pytest.fixture
def runtime_factory(tmp_path: Path):
    def _make(**overrides) -> AppRuntime:
        base = build_runtime()
        defaults = {
            "source_records_path": tmp_path / "characters.json",
            "enriched_path": tmp_path / "enriched.json",
            "generated_audio_dir": tmp_path / "audio",
            "audio_manifest_path": tmp_path / "audio_manifest.json",
            "deck_output_dir": tmp_path / "decks",
            "anki_backup_dir": tmp_path / "backups",
            "song_lyrics_dir": tmp_path / "lyrics",
            "console": Console(file=io.StringIO(), force_terminal=False, width=120),
        }
        defaults.update(overrides)
        return AppRuntime(
            source_records_path=defaults["source_records_path"],
            enriched_path=defaults["enriched_path"],
            generated_audio_dir=defaults["generated_audio_dir"],
            audio_manifest_path=defaults["audio_manifest_path"],
            deck_output_dir=defaults["deck_output_dir"],
            anki_backup_dir=defaults["anki_backup_dir"],
            cedict_path=base.cedict_path,
            song_lyrics_dir=defaults["song_lyrics_dir"],
            load_notes=base.load_notes,
            save_notes=base.save_notes,
            enrich_notes=base.enrich_notes,
            build_deck=base.build_deck,
            build_tts_client=base.build_tts_client,
            build_anki_state=base.build_anki_state,
            build_anki_connect=base.build_anki_connect,
            console=defaults["console"],
        )

    return _make
