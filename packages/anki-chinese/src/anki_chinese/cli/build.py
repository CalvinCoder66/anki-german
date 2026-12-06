from __future__ import annotations

from pathlib import Path

import typer

from .app import AppRuntime


def run_build(
    runtime: AppRuntime,
    *,
    output: Path | None = None,
) -> Path:
    if not runtime.enriched_path.exists():
        runtime.console.print(f"[red]Enriched notes not found: {runtime.enriched_path}[/red]")
        raise typer.Exit(1)
    notes = runtime.load_notes(runtime.enriched_path)
    output_path = output or (runtime.deck_output_dir / "chinese_rsh.apkg")
    built = runtime.build_deck(
        notes,
        output_path=output_path,
        audio_dir=runtime.generated_audio_dir,
    )
    runtime.console.print(f"[green]Built deck ({len(notes)} notes): {built}[/green]")
    return built


def register(app: typer.Typer, runtime: AppRuntime) -> None:
    @app.command("build")
    def build_cmd(
        output: Path | None = typer.Option(None, "-o", "--output", help="Output .apkg path."),
    ) -> None:
        """Build the Chinese RSH .apkg deck from enriched notes."""
        run_build(runtime, output=output)
