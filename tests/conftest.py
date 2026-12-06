from __future__ import annotations

import io
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

from anki_chinese.cli.app import AppRuntime, build_runtime
from anki_chinese.notes import CharacterNote
from anki_core.anki_state import AnkiState
from anki_core.anki_sync import AnkiWebSyncClient
from anki_core.ankiconnect import AnkiConnectClient, CardRecall, LiveNoteCards


class OfflineAnkiState(AnkiState):
    """Test-safe AnkiState that never touches 127.0.0.1:8765 or AnkiWeb."""

    def __init__(
        self,
        *,
        studied: set[str] | None = None,
        active: set[str] | None = None,
        deck_info: dict[str, tuple[str, int]] | None = None,
    ) -> None:
        self._studied = set(studied or ())
        self._active = set(active or ())
        self._deck_info = dict(deck_info or {})

    def find_studied_characters(self) -> set[str]:
        return set(self._studied)

    def find_active_characters(self) -> set[str]:
        return set(self._active)

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, dict[str, Any]]:
        return {}

    def find_all_deck_info(self) -> dict[str, tuple[str, int]]:
        return dict(self._deck_info)

    def recall_by_char(self, chars: list[str]) -> dict[str, CardRecall]:
        return {}


class FakeAnkiMutationClient:
    """In-memory AnkiMutationClient for activation/resuspend/undo tests."""

    def __init__(
        self,
        notes: dict[str, dict[str, Any]],
        suspended: set[int] | None = None,
        *,
        deck_name: str = "Chinese RSH",
    ) -> None:
        self.notes = notes
        self.suspended: set[int] = set(suspended or ())
        self.deck_name = deck_name

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        return {
            ch: LiveNoteCards(
                character=ch,
                note_ids=(self.notes[ch]["noteId"],),
                card_ids=tuple(self.notes[ch]["cards"]),
            )
            for ch in chars
            if ch in self.notes
        }

    def find_notes_by_tag(self, tag: str) -> dict[str, LiveNoteCards]:
        return {
            ch: LiveNoteCards(
                character=ch,
                note_ids=(info["noteId"],),
                card_ids=tuple(info["cards"]),
            )
            for ch, info in self.notes.items()
            if tag in info["tags"]
        }

    def suspended_card_ids(self, card_ids: list[int]) -> set[int]:
        return {cid for cid in card_ids if cid in self.suspended}

    def unsuspend_cards(self, card_ids: list[int]) -> None:
        self.suspended.difference_update(card_ids)

    def suspend_cards(self, card_ids: list[int]) -> None:
        self.suspended.update(card_ids)

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        for info in self.notes.values():
            if info["noteId"] in note_ids and tag not in info["tags"]:
                info["tags"].append(tag)

    def remove_tags(self, note_ids: list[int], tag: str) -> None:
        for info in self.notes.values():
            if info["noteId"] in note_ids:
                info["tags"] = [t for t in info["tags"] if t != tag]


@contextmanager
def open_apkg_collection(apkg_path: Path, tmp_path: Path):
    """Import a generated .apkg into a real temporary Anki Collection."""
    from anki.collection import Collection, ImportAnkiPackageRequest

    col_path = tmp_path / f"{apkg_path.stem}.anki2"
    col = Collection(str(col_path))
    try:
        col.import_anki_package(ImportAnkiPackageRequest(package_path=str(apkg_path)))
        yield col
    finally:
        col.close()


@pytest.fixture(autouse=True)
def _block_live_anki_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail_connect(self: Any, action: str, **params: Any) -> Any:
        raise AssertionError(f"Live AnkiConnect call {action!r} in test; stub or monkeypatch it")

    def _fail_sync(self: Any, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Live AnkiWeb sync call in test; stub or monkeypatch it")

    monkeypatch.setattr(AnkiConnectClient, "_invoke", _fail_connect)
    monkeypatch.setattr(AnkiWebSyncClient, "sync", _fail_sync)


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
            "song_lyrics_dir": tmp_path / "lyrics",
            "build_anki_state": OfflineAnkiState,
            "console": Console(file=io.StringIO(), force_terminal=False, width=120),
        }
        defaults.update(overrides)
        return AppRuntime(
            source_records_path=defaults["source_records_path"],
            enriched_path=defaults["enriched_path"],
            generated_audio_dir=defaults["generated_audio_dir"],
            audio_manifest_path=defaults["audio_manifest_path"],
            deck_output_dir=defaults["deck_output_dir"],
            song_lyrics_dir=defaults["song_lyrics_dir"],
            load_notes=base.load_notes,
            save_notes=base.save_notes,
            enrich_notes=base.enrich_notes,
            build_deck=base.build_deck,
            build_tts_client=base.build_tts_client,
            build_anki_state=defaults["build_anki_state"],
            console=defaults["console"],
        )

    return _make
