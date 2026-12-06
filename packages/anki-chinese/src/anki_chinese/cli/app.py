from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from anki_core.anki_state import AnkiState
from anki_core.minimax import MiniMaxClient

from ..config import (
    AUDIO_MANIFEST_PATH,
    CANONICAL_SOURCE_PATH,
    DECK_OUTPUT_DIR,
    GENERATED_AUDIO_DIR,
    MODEL_NAME,
    RECOGNITION_TEMPLATE,
    SONG_LYRICS_DIR,
)
from ..notes import CharacterNote, CharacterSourceStore, enrich_notes, load_deck_notes


def preview_unless_confirmed(
    console: Console, *, dry_run: bool, confirm: bool, action: str
) -> bool:
    """Return True when the caller should stay in preview mode instead of mutating live Anki."""
    if dry_run or confirm:
        return dry_run
    console.print(f"[yellow]{action} requires --confirm; showing dry-run preview.[/yellow]")
    return True


@dataclass(frozen=True)
class AppRuntime:
    source_records_path: Path
    generated_audio_dir: Path
    audio_manifest_path: Path
    deck_output_dir: Path
    song_lyrics_dir: Path
    enrich_notes: Callable[[list[CharacterNote]], list[CharacterNote]]
    build_deck: Callable[..., Path]
    build_tts_client: Callable[[], MiniMaxClient]
    build_anki_state: Callable[[], AnkiState]
    console: Console = field(default_factory=Console)

    def load_source_notes(self) -> list[CharacterNote]:
        return CharacterSourceStore(self.source_records_path).load()

    def load_deck_notes(self) -> list[CharacterNote]:
        return load_deck_notes(self.source_records_path, self.generated_audio_dir)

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
        generated_audio_dir=GENERATED_AUDIO_DIR,
        audio_manifest_path=AUDIO_MANIFEST_PATH,
        deck_output_dir=DECK_OUTPUT_DIR,
        song_lyrics_dir=SONG_LYRICS_DIR,
        enrich_notes=enrich_notes,
        build_deck=_build_deck,
        build_tts_client=MiniMaxClient,
        build_anki_state=lambda: AnkiState(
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
    from . import activate, audio, build, card, doctor, songs, status, sync

    for module in (sync, audio, build, status, doctor, card, songs, activate):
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
