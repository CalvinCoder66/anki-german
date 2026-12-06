from __future__ import annotations

import os

import typer

from anki_core.anki_sync import ankiweb_credentials_configured, default_shadow_collection_path
from anki_core.ankiconnect import AnkiConnectClient, AnkiConnectError

from ..sync import plan_sync
from .app import AppRuntime


def run_doctor(runtime: AppRuntime, *, check_anki: bool = False) -> None:
    runtime.console.print("[bold]anki-chinese doctor[/bold]")

    source_ok = runtime.source_records_path.exists()
    runtime.console.print(
        f"  Source characters.json: {'[green]ok[/green]' if source_ok else '[red]missing[/red]'}"
    )

    minimax_ok = bool(os.getenv("MINIMAX_API_KEY", "").strip())
    runtime.console.print(
        f"  MINIMAX_API_KEY: {'[green]set[/green]' if minimax_ok else '[yellow]unset[/yellow]'}"
    )

    ankiweb_ok = ankiweb_credentials_configured()
    shadow_ok = default_shadow_collection_path().exists()
    runtime.console.print(
        f"  AnkiWeb creds: {'[green]set[/green]' if ankiweb_ok else '[yellow]unset[/yellow]'} "
        f"(shadow cache: {'present' if shadow_ok else 'none'})"
    )

    if check_anki:
        try:
            version = AnkiConnectClient(timeout_seconds=2.0).version()
            runtime.console.print(f"  AnkiConnect: [green]v{version}[/green]")
        except AnkiConnectError as error:
            runtime.console.print(f"  AnkiConnect: [yellow]unreachable[/yellow] ({error})")

    plan = plan_sync(
        source_path=runtime.source_records_path,
        enriched_path=runtime.enriched_path,
        generated_audio_dir=runtime.generated_audio_dir,
        audio_manifest_path=runtime.audio_manifest_path,
        deck_output_path=runtime.deck_output_dir / "chinese_rsh.apkg",
    )
    if plan.up_to_date:
        runtime.console.print("  Pipeline: [green]up to date[/green]")
    else:
        runtime.console.print(
            f"  Pipeline: init={plan.init_needed}, audio={plan.audio_needed}, build={plan.build_needed}"
        )


def register(app: typer.Typer, runtime: AppRuntime) -> None:
    @app.command("doctor")
    def doctor_cmd(
        check_anki: bool = typer.Option(
            False, "--check-anki", help="Probe AnkiConnect version (read-only)."
        ),
    ) -> None:
        """Check local files, credentials, and pipeline state (read-only)."""
        run_doctor(runtime, check_anki=check_anki)
