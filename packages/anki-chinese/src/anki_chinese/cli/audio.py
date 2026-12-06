from __future__ import annotations

import typer

from ..audio import (
    MiniMaxSettings,
    audio_tasks_for_note,
    collect_orphaned_audio,
    expected_sentence_audio_tag,
    is_valid_audio_tag,
    remove_orphaned_audio,
    sentence_audio_filename,
)
from ..audio.state import AudioManifest
from ..notes import filter_from_rsh, prioritize_learned
from .app import AppRuntime


def run_audio(
    runtime: AppRuntime,
    *,
    limit: int | None = None,
    force: bool = False,
    from_rsh: int | None = None,
    dry_run: bool = False,
) -> int:
    if not runtime.enriched_path.exists():
        runtime.console.print(f"[red]Enriched notes not found: {runtime.enriched_path}[/red]")
        raise typer.Exit(1)

    notes = runtime.load_notes(runtime.enriched_path)
    candidates = filter_from_rsh(notes, from_rsh) if from_rsh is not None else list(notes)
    learned = runtime.current_learned_hanzi()
    if learned:
        candidates = prioritize_learned(candidates, learned)

    manifest = AudioManifest(runtime.audio_manifest_path)
    settings = MiniMaxSettings.from_env()
    pending = [
        note
        for note in candidates
        if audio_tasks_for_note(
            note,
            force=force,
            is_valid_audio_tag_fn=lambda tag: is_valid_audio_tag(tag, runtime.generated_audio_dir),
        )
        or (
            note.sentence
            and not manifest.is_current(
                sentence_audio_filename(note.hanzi, note.sentence), settings
            )
        )
    ]
    if limit is not None:
        pending = pending[:limit]

    if not pending:
        runtime.console.print("[green]All sentence audio is up to date.[/green]")
        return 0
    if dry_run:
        runtime.console.print(f"Would generate {len(pending)} sentence audio clip(s).")
        return len(pending)

    client = runtime.build_tts_client()
    generated = 0
    try:
        for note in pending:
            filename = sentence_audio_filename(note.hanzi, note.sentence)
            output_path = runtime.generated_audio_dir / filename
            client.synthesize_to_file(text=note.sentence, output_path=output_path, force=True)
            note.sentence_audio = expected_sentence_audio_tag(note)
            manifest.record(filename, client.settings)
            generated += 1
    finally:
        if generated > 0:
            runtime.save_notes(notes, runtime.enriched_path)
            manifest.save()
    runtime.console.print(f"[green]Generated {generated} sentence audio clip(s).[/green]")
    return generated


def register(app: typer.Typer, runtime: AppRuntime) -> None:
    @app.command("audio")
    def audio_cmd(
        limit: int | None = typer.Option(None, "--limit", help="Max clips to generate."),
        force: bool = typer.Option(False, "--force", help="Regenerate existing clips."),
        from_rsh: int | None = typer.Option(None, "--from-rsh", help="Start at Heisig number."),
        dry_run: bool = typer.Option(False, "--dry-run", help="Preview pending clips."),
    ) -> None:
        """Generate missing or stale Mandarin sentence audio via MiniMax."""
        run_audio(runtime, limit=limit, force=force, from_rsh=from_rsh, dry_run=dry_run)

    @app.command("audio-clean")
    def audio_clean_cmd(
        apply: bool = typer.Option(False, "--apply", help="Delete orphaned MP3 files."),
    ) -> None:
        """List or remove orphaned MP3 files in generated audio directory."""
        if not runtime.enriched_path.exists():
            runtime.console.print(f"[red]Enriched notes not found: {runtime.enriched_path}[/red]")
            raise typer.Exit(1)
        notes = runtime.load_notes(runtime.enriched_path)
        if not apply:
            orphans = collect_orphaned_audio(notes, runtime.generated_audio_dir)
            runtime.console.print(
                f"Found {len(orphans)} orphaned audio file(s). Pass --apply to delete."
            )
            return
        removed = remove_orphaned_audio(notes, runtime.generated_audio_dir)
        runtime.console.print(f"[green]Removed {len(removed)} orphaned audio file(s).[/green]")
