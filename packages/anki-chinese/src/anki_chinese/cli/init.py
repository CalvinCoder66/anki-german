from __future__ import annotations

from pathlib import Path

import typer

from ..audio import (
    expected_cantonese_audio_tag,
    expected_mandarin_audio_tag,
    expected_sentence_audio_tag,
    is_valid_audio_tag,
)
from ..notes import CharacterNote
from .app import AppRuntime


def _restore_existing_audio_tags(
    notes: list[CharacterNote],
    *,
    previous_by_hanzi: dict[str, CharacterNote],
    generated_audio_dir: Path,
) -> None:
    """Preserve existing single-character and sentence audio tags when their MP3s exist on disk."""
    for note in notes:
        prev = previous_by_hanzi.get(note.hanzi)

        for attr, expected in (
            ("mandarin_audio", expected_mandarin_audio_tag(note)),
            ("cantonese_audio", expected_cantonese_audio_tag(note)),
            ("sentence_audio", expected_sentence_audio_tag(note)),
        ):
            if expected and is_valid_audio_tag(expected, generated_audio_dir):
                setattr(note, attr, expected)
            elif prev is not None:
                prev_tag = getattr(prev, attr, "")
                if prev_tag and is_valid_audio_tag(prev_tag, generated_audio_dir):
                    setattr(note, attr, prev_tag)


def run_init(runtime: AppRuntime) -> list[CharacterNote]:
    if not runtime.source_records_path.exists():
        runtime.console.print(f"[red]Source file not found: {runtime.source_records_path}[/red]")
        raise typer.Exit(1)

    previous_by_hanzi: dict[str, CharacterNote] = {}
    if runtime.enriched_path.exists():
        previous_by_hanzi = {n.hanzi: n for n in runtime.load_notes(runtime.enriched_path)}

    notes = runtime.load_source_notes()
    enriched = runtime.enrich_notes(notes)
    _restore_existing_audio_tags(
        enriched,
        previous_by_hanzi=previous_by_hanzi,
        generated_audio_dir=runtime.generated_audio_dir,
    )
    runtime.save_notes(enriched, runtime.enriched_path)
    runtime.console.print(
        f"[green]Enriched {len(enriched)} notes -> {runtime.enriched_path}[/green]"
    )
    return enriched


def register(app: typer.Typer, runtime: AppRuntime) -> None:
    @app.command("init")
    def init_cmd() -> None:
        """Enrich characters.json into data/chinese/state/enriched.json."""
        run_init(runtime)
