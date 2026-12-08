"""`anki spotify`: the helper the Spotify lyrics add-on talks to, for Chinese and German songs."""

from __future__ import annotations

import os
import sys
import threading
from typing import TYPE_CHECKING

import typer

if TYPE_CHECKING:
    from .server import Helper

app = typer.Typer(help="Spotify lyrics study helper: words, translations, start learning.")


_LOG_LIMIT_BYTES = 2_000_000


def _log_to_file() -> None:
    """Under pythonw there is no stderr, so errors and crashes would vanish."""
    from ..paths import repo_root

    path = repo_root() / "data" / "cache" / "spotify_helper.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if path.exists() and path.stat().st_size > _LOG_LIMIT_BYTES else "a"
    log = path.open(mode, encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log


def _tray_icon(stop: threading.Event) -> None:
    import pystray
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill=(30, 215, 96))
    draw.rectangle((26, 16, 38, 48), fill=(20, 20, 20))

    def quit_helper(icon: pystray.Icon) -> None:
        stop.set()

    icon = pystray.Icon(
        "anki-spotify",
        image,
        "Spotify lyrics study helper",
        menu=pystray.Menu(pystray.MenuItem("Stop", quit_helper)),
    )
    threading.Thread(target=lambda: (stop.wait(), icon.stop()), daemon=True).start()
    icon.run()


def build_helper(german_level: float) -> Helper:
    """Both languages; each package owns its half."""
    from anki_chinese.spotify.language import build as build_chinese
    from anki_german.spotify.language import build as build_german

    from .server import Helper

    return Helper({"zh": build_chinese(), "de": build_german(level=german_level)})


@app.command()
def serve(
    tray: bool = typer.Option(True, help="Show a tray icon with Stop."),
    german_level: float = typer.Option(
        3.5, help="Your German level (A1=1 … C2=6): words at or below it count as known."
    ),
    while_spotify: bool = typer.Option(
        False,
        help="Exit when Spotify closes, and re-apply Spicetify if a Spotify update removed it.",
    ),
) -> None:
    """Run the helper until stopped from its tray icon or with Ctrl+C."""
    from .server import DEFAULT_PORT, make_server
    from .with_spotify import (
        reapply_spicetify,
        spicetify_wiped,
        spotify_dir,
        wait_while_spotify_runs,
    )

    if sys.stderr is None:
        _log_to_file()
    if while_spotify and spicetify_wiped(spotify_dir()):
        reapply_spicetify()
    server = make_server(build_helper(german_level))
    stop = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if while_spotify:
        threading.Thread(target=wait_while_spotify_runs, args=(stop,), daemon=True).start()
    typer.echo(f"Spotify lyrics helper on http://127.0.0.1:{DEFAULT_PORT}")
    try:
        if tray:
            _tray_icon(stop)
        else:
            stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


@app.command()
def install() -> None:
    """Start the helper whenever Spotify starts, through a Task Scheduler task (run as admin)."""
    from pathlib import Path

    from ..paths import repo_root
    from .with_spotify import TASK_NAME, install_task, running_as_admin

    if not running_as_admin():
        raise typer.BadParameter("run this once in an administrator PowerShell")
    install_task(repo_root())
    old_shortcut = (
        Path(os.environ["APPDATA"])
        / "Microsoft/Windows/Start Menu/Programs/Startup/Spotify lyrics helper.lnk"
    )
    old_shortcut.unlink(missing_ok=True)
    typer.echo(f"Installed Task Scheduler task {TASK_NAME}.")


@app.command()
def control(
    action: str = typer.Argument(
        help="Such as selftest or state; every action is in ACTIONS in apps/spotify-addon/src/control.ts."
    ),
    args: str = typer.Argument("{}", help='JSON arguments, such as {"ms": 60000}.'),
) -> None:
    """Send the running add-on a command and print its answer."""
    import json
    import urllib.error
    import urllib.request

    from .remote import DEFAULT_PORT

    try:
        arguments = json.loads(args)
    except json.JSONDecodeError as error:
        raise typer.BadParameter(f"not JSON: {error}") from error
    if not isinstance(arguments, dict):
        raise typer.BadParameter('give a JSON object, such as {"ms": 60000}')
    request = urllib.request.Request(
        f"http://127.0.0.1:{DEFAULT_PORT}/api/control",
        data=json.dumps({**arguments, "action": action}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        text = error.read().decode(errors="replace")
        body = (
            json.loads(text) if text.startswith("{") else {"error": f"{error.code} {error.reason}"}
        )
    except urllib.error.URLError as error:
        body = {"error": f"helper not running: {error.reason}"}
    typer.echo(json.dumps(body, ensure_ascii=False, indent=1))
    result = body.get("result")
    if "error" in body or (isinstance(result, dict) and "error" in result):
        raise typer.Exit(1)
