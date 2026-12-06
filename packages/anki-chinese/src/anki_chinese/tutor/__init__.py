"""Chat tutor: which characters you know, voicing replies, logging new characters.

Imports nothing from the CLI composition root, so a tutor turn starts fast.
Reads Anki state through a daily cache: fine for choosing chat words, never
for planning live changes (see the live safety skill).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from ..config import BUILD_AUDIO_DIR, STATE_DATA_DIR

TUTOR_VOICE_ID = "Chinese_wenrounvxing"
TUTOR_AUDIO_DIR = BUILD_AUDIO_DIR / "tutor"
KNOWN_PATH = STATE_DATA_DIR / "tutor_known.json"
LOG_PATH = STATE_DATA_DIR / "tutor_log.jsonl"
ANKI_COLLECTION_PATH = Path(
    os.getenv("ANKI_COLLECTION_PATH")
    or Path(os.getenv("APPDATA", "~")) / "Anki2" / "User 1" / "collection.anki2"
).expanduser()

HANZI = re.compile(r"[㐀-䶿一-鿿\U00020000-\U0002ebef]")
_SUSPENDED_QUEUE = -1


class KnownUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class KnownCharacters:
    studied: frozenset[str]
    unlocked: frozenset[str]
    source: str
    updated: str

    def new_in(self, text: str) -> list[str]:
        known = self.studied | self.unlocked
        return list(dict.fromkeys(c for c in HANZI.findall(text) if c not in known))


def has_hanzi(text: str) -> bool:
    return HANZI.search(text) is not None


def extract_hanzi(raw_field: str) -> str:
    # Rare glyphs are stored as <img src="<codepoint hex>.gif">.
    match = re.search(r'src="([0-9a-fA-F]+)\.gif"', raw_field)
    if "<img" in raw_field and match:
        return chr(int(match.group(1), 16))
    return re.sub(r"<[^>]+>", "", raw_field).strip()


def refresh_known(path: Path = KNOWN_PATH) -> KnownCharacters:
    from anki_core.anki_state import AnkiConnectError, AnkiState, AnkiSyncError

    try:
        studied, unlocked, source = AnkiState().read_known()
    except (AnkiConnectError, AnkiSyncError, OSError) as error:
        raise KnownUnavailableError(
            f"Could not read live Anki state ({error}); open Anki Desktop or set ANKIWEB_USERNAME/ANKIWEB_PASSWORD."
        ) from error
    known = KnownCharacters(
        studied=frozenset(studied),
        unlocked=frozenset(unlocked),
        source=source,
        updated=datetime.now().isoformat(timespec="seconds"),
    )
    payload = {
        "updated": known.updated,
        "source": source,
        "studied": "".join(sorted(studied)),
        "unlocked": "".join(sorted(unlocked)),
    }
    _write_atomic(path, json.dumps(payload, ensure_ascii=False, indent=1))
    return known


def load_known(path: Path = KNOWN_PATH) -> KnownCharacters:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["updated"][:10] == date.today().isoformat():
            return KnownCharacters(
                studied=frozenset(data["studied"]),
                unlocked=frozenset(data["unlocked"]),
                source=data["source"],
                updated=data["updated"],
            )
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return refresh_known(path)


def _write_atomic(path: Path, text: str) -> None:
    # Several sessions may refresh at once; a reader must never see half a file.
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def voice_lines(lines: list[str], *, voice_id: str = TUTOR_VOICE_ID) -> dict[str, Path | Exception]:
    """Voice each line in parallel; a failed line keeps its error, not the others'."""
    from anki_core.minimax import MiniMaxClient, MiniMaxSettings

    from ..audio.files import preview_mandarin_filename

    # One folder per voice, so switching voice never replays another voice's clip.
    out_dir = TUTOR_AUDIO_DIR / voice_id
    out_dir.mkdir(parents=True, exist_ok=True)
    base = MiniMaxSettings.from_env()
    client = MiniMaxClient(
        settings=MiniMaxSettings(
            api_host=base.api_host,
            model=base.model,
            mandarin_voice_id=voice_id,
            timeout_seconds=base.timeout_seconds,
        )
    )

    def voice(line: str) -> Path | Exception:
        try:
            return client.synthesize_to_file(
                text=line,
                output_path=out_dir / preview_mandarin_filename(line),
            )
        except Exception as error:  # noqa: BLE001 - reported per line to the caller
            return error

    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(lines, pool.map(voice, lines), strict=True))


def play_in_background(paths: Iterable[Path]) -> bool:
    player = shutil.which("ffplay")
    if player is None:
        return False
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    script = (
        "import subprocess,sys\n"
        "for clip in sys.argv[2:]:\n"
        "    subprocess.run([sys.argv[1],'-nodisp','-autoexit','-loglevel','quiet',clip],"
        f"creationflags={no_window})\n"
    )
    detached = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    subprocess.Popen(
        [sys.executable, "-c", script, player, *map(str, paths)],
        creationflags=detached,
        start_new_session=sys.platform != "win32",
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
    return True


def log_new(new_chars: dict[str, str], path: Path = LOG_PATH) -> None:
    if not new_chars:
        return
    today = date.today().isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        for char, sentence in new_chars.items():
            entry = {"date": today, "char": char, "sentence": sentence}
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")


def recent_new(days: int = 7, path: Path = LOG_PATH) -> list[str]:
    if not path.exists():
        return []
    cutoff = date.fromordinal(date.today().toordinal() - days).isoformat()
    chars: dict[str, None] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # a line torn by two sessions appending at once
        if entry.get("date", "") >= cutoff and entry.get("char"):
            chars[entry["char"]] = None
    return list(chars)
