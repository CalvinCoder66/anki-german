from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from anki_core.anki_state import AnkiState
from anki_core.ankiconnect import AnkiConnectClient
from anki_core.minimax import MiniMaxClient

from ..config import (
    ANKI_BACKUP_DIR,
    AUDIO_MANIFEST_PATH,
    CANONICAL_SOURCE_PATH,
    CEDICT_PATH,
    DECK_OUTPUT_DIR,
    ENRICHED_PATH,
    GENERATED_AUDIO_DIR,
    MODEL_NAME,
    RECOGNITION_TEMPLATE,
    SONG_LYRICS_DIR,
)
from ..notes import (
    CharacterNote,
    CharacterSourceStore,
    JsonNoteStore,
    enrich_notes,
    load_notes,
    save_notes,
)


@dataclass(frozen=True)
class AppRuntime:
    source_records_path: Path
    enriched_path: Path
    generated_audio_dir: Path
    audio_manifest_path: Path
    deck_output_dir: Path
    anki_backup_dir: Path
    cedict_path: Path
    song_lyrics_dir: Path
    load_notes: Callable[[Path], list[CharacterNote]]
    save_notes: Callable[[list[CharacterNote], Path], None]
    enrich_notes: Callable[[list[CharacterNote]], list[CharacterNote]]
    build_deck: Callable[..., Path]
    build_tts_client: Callable[[], MiniMaxClient]
    build_anki_state: Callable[[], AnkiState]
    build_anki_connect: Callable[[], AnkiConnectClient]
    console: Console = field(default_factory=Console)

    @property
    def note_store(self) -> JsonNoteStore:
        return JsonNoteStore(self.enriched_path)

    def load_source_notes(self) -> list[CharacterNote]:
        return CharacterSourceStore(self.source_records_path).load()

    def current_learned_hanzi(self) -> set[str] | None:
        try:
            return self.build_anki_state().find_studied_characters()
        except Exception:
            return None


def _build_deck(
    notes: list[CharacterNote],
    *,
    output_path: Path | None = None,
    audio_dir: Path | None = None,
) -> Path:
    from ..deck import build_deck

    return build_deck(notes, output_path=output_path, audio_dir=audio_dir)


def build_runtime() -> AppRuntime:
    return AppRuntime(
        source_records_path=CANONICAL_SOURCE_PATH,
        enriched_path=ENRICHED_PATH,
        generated_audio_dir=GENERATED_AUDIO_DIR,
        audio_manifest_path=AUDIO_MANIFEST_PATH,
        deck_output_dir=DECK_OUTPUT_DIR,
        anki_backup_dir=ANKI_BACKUP_DIR,
        cedict_path=CEDICT_PATH,
        song_lyrics_dir=SONG_LYRICS_DIR,
        load_notes=load_notes,
        save_notes=save_notes,
        enrich_notes=enrich_notes,
        build_deck=_build_deck,
        build_tts_client=MiniMaxClient,
        build_anki_state=lambda: AnkiState(
            model_name=MODEL_NAME,
            field_name="Hanzi",
            activation_template=RECOGNITION_TEMPLATE,
        ),
        build_anki_connect=lambda: AnkiConnectClient(
            model_name=MODEL_NAME,
            field_name="Hanzi",
            activation_template=RECOGNITION_TEMPLATE,
        ),
    )


def create_app(runtime: AppRuntime | None = None) -> typer.Typer:
    active_runtime = runtime or build_runtime()
    app = typer.Typer(
        name="anki-chinese",
        help="Build and study Mandarin/Cantonese Anki decks.",
        no_args_is_help=True,
    )

    from ..spotify.cli import register as register_spotify
    from ..tutor.cli import register as register_tutor
    from . import activate, audio, build, card, doctor, init, songs, status, sync

    for module in (sync, init, audio, build, status, doctor, card, songs, activate):
        module.register(app, active_runtime)
    register_tutor(app)
    register_spotify(app)

    return app


def main() -> None:
    create_app()()


def __getattr__(name: str) -> Any:
    if name == "app":
        return create_app()
    raise AttributeError(name)
