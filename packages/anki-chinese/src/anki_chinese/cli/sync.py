from __future__ import annotations

import typer

from ..audio.state import inspect_sentence_audio
from ..sync import plan_sync
from .app import AppRuntime
from .audio import run_audio
from .build import run_build
from .init import run_init


def run_sync(
    runtime: AppRuntime,
    *,
    dry_run: bool = False,
    audio_limit: int | None = None,
) -> None:
    deck_output = runtime.deck_output_dir / "chinese_rsh.apkg"
    plan = plan_sync(
        source_path=runtime.source_records_path,
        enriched_path=runtime.enriched_path,
        generated_audio_dir=runtime.generated_audio_dir,
        audio_manifest_path=runtime.audio_manifest_path,
        deck_output_path=deck_output,
    )
    if plan.up_to_date:
        runtime.console.print("[green]Everything is up to date.[/green]")
        return

    runtime.console.print(
        f"Plan: init={'yes' if plan.init_needed else 'no'}, "
        f"audio={'yes' if plan.audio_needed else 'no'} "
        f"(missing={plan.missing_sentence_audio}, stale={plan.stale_sentence_audio}), "
        f"build={'yes' if plan.build_needed else 'no'}"
    )
    if dry_run:
        return

    audio_needed = plan.audio_needed
    if plan.init_needed:
        notes = run_init(runtime)
        audio_needed = inspect_sentence_audio(
            notes,
            generated_audio_dir=runtime.generated_audio_dir,
            manifest_path=runtime.audio_manifest_path,
        ).needs_generation
    if audio_needed:
        run_audio(runtime, limit=audio_limit)
    if plan.build_needed or audio_needed:
        run_build(runtime)


def register(app: typer.Typer, runtime: AppRuntime) -> None:
    @app.command("sync")
    def sync_cmd(
        dry_run: bool = typer.Option(False, "--dry-run", help="Show what would run."),
        audio_limit: int | None = typer.Option(
            None, "--audio-limit", help="Limit sentence audio clips generated."
        ),
    ) -> None:
        """Run any needed init, sentence audio, and deck build stages."""
        run_sync(runtime, dry_run=dry_run, audio_limit=audio_limit)
