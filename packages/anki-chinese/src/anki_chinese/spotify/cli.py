"""`anki-chinese spotify`: the helper the Spotify lyrics add-on talks to."""

from __future__ import annotations

import threading

import typer

app = typer.Typer(help="Spotify lyrics study helper: words, translations, start learning.")


def _tray_icon(stop: threading.Event) -> None:
    import pystray
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill=(30, 215, 96))
    draw.rectangle((26, 16, 38, 48), fill=(20, 20, 20))

    def quit_helper(icon: pystray.Icon) -> None:
        stop.set()
        icon.stop()

    icon = pystray.Icon(
        "anki-chinese-spotify",
        image,
        "Spotify lyrics study helper",
        menu=pystray.Menu(pystray.MenuItem("Stop", quit_helper)),
    )
    icon.run()


@app.command()
def serve(
    tray: bool = typer.Option(True, help="Show a tray icon with Stop."),
) -> None:
    """Run the helper until stopped from its tray icon or with Ctrl+C."""
    from .server import DEFAULT_PORT, build_helper, make_server

    server = make_server(build_helper())
    stop = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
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


def register(parent: typer.Typer) -> None:
    parent.add_typer(app, name="spotify")
