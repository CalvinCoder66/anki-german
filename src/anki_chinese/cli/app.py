"""CLI composition root."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from ..audio import TTSProvider, build_tts_provider
from ..config import (
    AUDIO_MANIFEST_PATH,
    CANONICAL_SOURCE_PATH,
    DECK_OUTPUT_DIR,
    ENRICHED_PATH,
    GENERATED_AUDIO_DIR,
    HSK_VOCAB_PATH,
    PIPELINE_STATE_PATH,
    SAMPLE_AUDIO_DIR,
    SONG_LYRICS_DIR,
    SOURCE_DECK_PATH,
)
from ..deck import build_deck
from ..notes import (
    CharacterNote,
    JsonNoteStore,
    enrich_notes,
    load_deck_hanzi_from_apkg,
    load_learned_hanzi_from_apkg,
    parse_apkg,
    update_note_fields_in_apkg,
)
from ..tui.dashboard import run_dashboard
from .interaction import is_interactive_terminal


@dataclass
class AppRuntime:
    source_deck_path: Path
    song_lyrics_dir: Path
    hsk_vocab_path: Path
    note_store: JsonNoteStore
    generated_audio_dir: Path
    sample_audio_dir: Path
    deck_output_path: Path
    pipeline_state_path: Path
    audio_manifest_path: Path
    parse_deck_export: Callable[[Path], list[CharacterNote]]
    load_learned_hanzi: Callable[[Path], set[str]]
    load_deck_hanzi: Callable[[Path], set[str]]
    enrich_notes: Callable[..., list[CharacterNote]]
    build_deck: Callable[[list[CharacterNote]], Path]
    update_source_note: Callable[[Path, str, dict[str, Any]], CharacterNote]
    tts_provider_factory: Callable[[Path], TTSProvider]
    tts_provider: TTSProvider
    sentence_tts_provider: TTSProvider | None = None
    source_records_path: Path | None = None
    learned_state_path: Path | None = None
    console: Console = field(default_factory=Console)

    @property
    def source_content_path(self) -> Path:
        """Return the canonical source, falling back to the legacy APKG."""

        if self.source_records_path is not None and self.source_records_path.exists():
            return self.source_records_path
        return self.source_deck_path

    def current_learned_hanzi(self) -> set[str] | None:
        """Return learned Hanzi only when a current scheduling snapshot exists."""

        if self.learned_state_path is None:
            return None
        return self.load_learned_hanzi(self.learned_state_path)


def _build_sentence_tts_provider(generated_audio_dir: Path) -> TTSProvider:
    """MiniMax for sentence audio — better quality for longer text."""
    return build_tts_provider(generated_audio_dir=generated_audio_dir, provider_name="minimax")


def build_runtime() -> AppRuntime:
    return AppRuntime(
        source_deck_path=SOURCE_DECK_PATH,
        source_records_path=CANONICAL_SOURCE_PATH,
        song_lyrics_dir=SONG_LYRICS_DIR,
        hsk_vocab_path=HSK_VOCAB_PATH,
        note_store=JsonNoteStore(ENRICHED_PATH),
        generated_audio_dir=GENERATED_AUDIO_DIR,
        sample_audio_dir=SAMPLE_AUDIO_DIR,
        deck_output_path=DECK_OUTPUT_DIR / "chinese_rsh.apkg",
        pipeline_state_path=PIPELINE_STATE_PATH,
        audio_manifest_path=AUDIO_MANIFEST_PATH,
        parse_deck_export=parse_apkg,
        load_learned_hanzi=load_learned_hanzi_from_apkg,
        load_deck_hanzi=load_deck_hanzi_from_apkg,
        enrich_notes=enrich_notes,
        build_deck=build_deck,
        update_source_note=update_note_fields_in_apkg,
        tts_provider_factory=lambda generated_audio_dir: build_tts_provider(
            generated_audio_dir=generated_audio_dir
        ),
        tts_provider=build_tts_provider(generated_audio_dir=GENERATED_AUDIO_DIR),
        sentence_tts_provider=_build_sentence_tts_provider(GENERATED_AUDIO_DIR),
    )


def create_app(runtime: AppRuntime | None = None) -> typer.Typer:
    runtime = runtime or build_runtime()
    app = typer.Typer(
        name="anki-chinese",
        help="Generate Anki decks for Chinese (Mandarin + Cantonese) using Heisig RSH.",
        no_args_is_help=False,
    )

    @app.callback(invoke_without_command=True)
    def main(ctx: typer.Context) -> None:
        """Open the workbench in a terminal, or show help in non-interactive contexts."""
        if ctx.invoked_subcommand is not None:
            return
        if is_interactive_terminal():
            run_dashboard(runtime)
            return
        typer.echo(ctx.get_help())

    audio_command = import_module(".audio", __package__)
    activate_command = import_module(".activate", __package__)
    build_command = import_module(".build", __package__)
    card_command = import_module(".card", __package__)
    dashboard_command = import_module(".dashboard", __package__)
    doctor_command = import_module(".doctor", __package__)
    frequency_command = import_module(".frequency", __package__)
    init_command = import_module(".init", __package__)
    keywords_command = import_module(".keywords", __package__)
    radicals_command = import_module(".radicals", __package__)
    sentences_command = import_module(".sentences", __package__)
    songs_command = import_module(".songs", __package__)
    status_command = import_module(".status", __package__)
    source_command = import_module(".source", __package__)
    sync_command = import_module(".sync", __package__)
    test_tts_command = import_module(".test_tts", __package__)

    activate_command.register(app, runtime)
    card_command.register(app, runtime)
    dashboard_command.register(app, runtime)
    doctor_command.register(app, runtime)
    frequency_command.register(app, runtime)
    init_command.register(app, runtime)
    sentences_command.register(app, runtime)
    songs_command.register(app, runtime)
    keywords_command.register(app, runtime)
    radicals_command.register(app, runtime)
    audio_command.register(app, runtime)
    build_command.register(app, runtime)
    status_command.register(app, runtime)
    source_command.register(app, runtime)
    sync_command.register(app, runtime)
    test_tts_command.register(app, runtime)
    import_module("..tutor.cli", __package__).register(app)
    import_module("..spotify_lyrics.cli", __package__).register(app)
    return app


app = create_app()
