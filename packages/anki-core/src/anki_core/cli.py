from __future__ import annotations

import sys

import typer

from .anki_sync import AnkiSyncError, AnkiWebSyncClient


def create_app() -> typer.Typer:
    app = typer.Typer(
        name="anki",
        help="Unified CLI for Chinese and German Anki decks, sync, and study tools.",
        no_args_is_help=True,
    )

    @app.command("sync")
    def sync_cmd(
        force: bool = typer.Option(
            False, "--force", help="Force sync even if shadow cache is fresh."
        ),
    ) -> None:
        """Sync fresh mobile state from AnkiWeb into the local shadow collection."""
        client = AnkiWebSyncClient()
        try:
            client.ensure_fresh(force=force)
        except AnkiSyncError as error:
            typer.echo(f"Sync failed: {error}", err=True)
            raise typer.Exit(2) from None
        typer.echo(f"Synced AnkiWeb cache: {client.collection_path}")

    @app.command("doctor")
    def doctor_cmd(
        check_anki: bool = typer.Option(
            False, "--check-anki", help="Probe AnkiConnect version (read-only)."
        ),
    ) -> None:
        """Check local files, credentials, AnkiWeb/Desktop state, and deck coverage (read-only)."""
        from anki_chinese.cli.app import build_runtime
        from anki_chinese.cli.doctor import run_doctor

        run_doctor(build_runtime(), check_anki=check_anki)

    from anki_chinese.cli.app import create_app as create_chinese_app
    from anki_german.cli import app as german_app

    app.add_typer(
        create_chinese_app(), name="chinese", help="Mandarin/Cantonese deck and study tools."
    )
    app.add_typer(german_app, name="german", help="German Tatoeba, idioms, and topic decks.")

    from .spotify.cli import app as spotify_app

    app.add_typer(
        spotify_app, name="spotify", help="Spotify lyrics helper for Chinese and German songs."
    )
    return app


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
    # Fast-path tutor commands so `anki chinese tutor say` skips full CLI imports.
    if sys.argv[1:3] == ["chinese", "tutor"]:
        from anki_chinese.tutor.cli import app as tutor_app

        tutor_app(args=sys.argv[3:], prog_name="anki chinese tutor")
        return
    create_app()()


if __name__ == "__main__":
    main()
