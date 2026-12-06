from __future__ import annotations

import typer
from rich.table import Table

from ..audio.state import inspect_sentence_audio
from ..notes import coverage_rows, flagged_notes, validation_issues
from .app import AppRuntime


def run_status(runtime: AppRuntime) -> None:
    if not runtime.enriched_path.exists():
        runtime.console.print(f"[red]Enriched notes not found: {runtime.enriched_path}[/red]")
        raise typer.Exit(1)

    notes = runtime.load_notes(runtime.enriched_path)
    total = len(notes)
    table = Table(title=f"Deck status ({total} notes)")
    table.add_column("Field")
    table.add_column("Filled", justify="right")
    table.add_column("Coverage", justify="right")
    for label, filled, _missing, pct in coverage_rows(notes):
        table.add_row(label, f"{filled}/{total}", f"{pct:.1f}%")
    runtime.console.print(table)

    audio_state = inspect_sentence_audio(
        notes,
        generated_audio_dir=runtime.generated_audio_dir,
        manifest_path=runtime.audio_manifest_path,
    )
    runtime.console.print(
        f"Sentence audio: {audio_state.total_sentences} total, "
        f"{audio_state.missing_count} missing, {audio_state.stale_count} stale"
    )

    learned = runtime.current_learned_hanzi()
    if learned is not None:
        runtime.console.print(f"Studied characters (live Anki): {len(learned)}")

    issues = validation_issues(notes)
    flagged = flagged_notes(notes)
    if issues:
        runtime.console.print(f"[yellow]Validation issues: {len(issues)}[/yellow]")
    if flagged:
        runtime.console.print(f"[yellow]Flagged for review: {len(flagged)}[/yellow]")


def register(app: typer.Typer, runtime: AppRuntime) -> None:
    @app.command("status")
    def status_cmd() -> None:
        """Show deck coverage, sentence audio state, and live Anki studied count."""
        run_status(runtime)
