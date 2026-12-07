"""Local helper the Spotify add-on calls: song study data, translations, start learning (stdlib only)."""

from __future__ import annotations

import functools
import json
import os
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from anki_core.ankiconnect import CardRecall
from anki_core.loopback import local_request

from .. import tutor
from ..config import (
    ANKI_BACKUP_DIR,
    CANONICAL_SOURCE_PATH,
    GENERATED_AUDIO_DIR,
    SPOTIFY_LYRICS_DIR,
)
from ..notes.source import CharacterSourceStore
from .learn import learn_character, sound_file
from .remote import DEFAULT_PORT, Remote, control_allowed
from .study import Word, is_hanzi, song_hanzi, song_key, split_line, validate_lines
from .timing import cached_song_timing
from .translate import Translator

SPOTIFY_ORIGIN = "https://xpui.app.spotify.com"
_MAX_BODY_BYTES = 64_000
# More than a long playlist, so the playlist check never pushes out the playing song.
_SONGS_KEPT = 300
_LEARN_INTERVAL_SECONDS = 1.0
_MAX_WORD_CHARS = 8
_COMMAND_WAIT_SECONDS = 20.0


def request_allowed(
    *, method: str, host: str | None, origin: str | None, content_type: str | None, port: int
) -> bool:
    """Keeps web pages out: they could unsuspend cards or spend Claude usage. A program on
    this computer can send Spotify's Origin header, so local programs are trusted."""
    return (
        origin == SPOTIFY_ORIGIN
        and method in {"GET", "OPTIONS", "POST"}
        and local_request(method=method, host=host, content_type=content_type, port=port)
    )


@dataclass
class Song:
    lines: list[str]
    words: list[list[Word]]
    meta: SongMeta


@dataclass(frozen=True)
class SongMeta:
    title: str = ""
    artist: str = ""
    duration_ms: int = 0
    starts_ms: tuple[int, ...] = ()


def validate_meta(body: dict[str, Any], line_count: int) -> SongMeta:
    starts = body.get("starts", [])
    if not isinstance(starts, list) or not all(isinstance(s, int) for s in starts):
        raise ValueError("starts must be a list of whole milliseconds")
    if starts and len(starts) != line_count:
        raise ValueError("starts must have one entry per line")
    duration = body.get("durationMs", 0)
    return SongMeta(
        title=str(body.get("title", ""))[:200],
        artist=str(body.get("artist", ""))[:200],
        duration_ms=duration if isinstance(duration, int) else 0,
        starts_ms=tuple(starts),
    )


class Helper:
    def __init__(
        self,
        translator: Translator,
        learn: Callable[[str], tuple[str, Path | None]],
        known: Callable[[], frozenset[str]],
        refresh_known: Callable[[], frozenset[str]],
        in_deck: Callable[[], frozenset[str]],
        timing: Callable[[str, Song], dict[str, Any]] = lambda key, song: {"source": None},
        recall: Callable[[list[str]], dict[str, CardRecall]] = lambda chars: {},
        sounds_dir: Path = GENERATED_AUDIO_DIR,
    ) -> None:
        self.translator = translator
        self._recall = recall
        self.sounds_dir = sounds_dir
        self._timing = timing
        self._learn = learn
        self._known = known
        self._refresh_known = refresh_known
        self._in_deck = in_deck
        self._songs: OrderedDict[str, Song] = OrderedDict()
        self._songs_lock = threading.Lock()
        self._learn_lock = threading.Lock()
        self._last_learn = 0.0

    def song(self, lines: list[str], meta: SongMeta | None = None) -> dict[str, Any]:
        key = song_key(lines)
        song = Song(
            lines=lines, words=[split_line(line) for line in lines], meta=meta or SongMeta()
        )
        with self._songs_lock:
            self._songs[key] = song
            self._songs.move_to_end(key)
            while len(self._songs) > _SONGS_KEPT:
                self._songs.popitem(last=False)
        try:
            unknown = "".join(sorted(song_hanzi(lines) - self._known()))
        except tutor.KnownUnavailableError as error:
            # Known characters only mark words; the lyrics still load without them.
            print(f"known characters unavailable: {error}", file=sys.stderr, flush=True)
            unknown = ""
        return {
            "key": key,
            "lines": [[asdict(w) for w in words] for words in song.words],
            "unknown": unknown,
            "notInDeck": "".join(sorted(song_hanzi(lines) - self._in_deck())),
            "hanzi": len(song_hanzi(lines)),
            "translated": self.translator.is_cached(key),
        }

    def _from_a_song(self, text: str) -> str:
        if not 1 <= len(text) <= _MAX_WORD_CHARS or not all(is_hanzi(c) for c in text):
            raise ValueError("send one word of Chinese characters")
        with self._songs_lock:
            if not any(text in line for song in self._songs.values() for line in song.lines):
                raise ValueError("that word is not in a song you opened")
        return text

    def memory(self, chars: str) -> dict[str, Any]:
        found = self._recall(list(dict.fromkeys(self._from_a_song(chars))))
        return {char: asdict(recall) for char, recall in found.items()}

    def sound(self, text: str, pinyin: str) -> Path:
        path = sound_file(self._from_a_song(text), pinyin[:80], self.sounds_dir)
        if path is None:
            raise ValueError("no recording of that word")
        return path

    def _song(self, key: str) -> Song:
        with self._songs_lock:
            song = self._songs.get(key)
            if song is not None:
                self._songs.move_to_end(key)
        if song is None:
            raise ValueError("unknown song; send its lines first")
        return song

    def translation(self, key: str) -> dict[str, Any]:
        song = self._song(key)
        result = self.translator.translate(key, song.lines, song.words)
        return {"lines": [asdict(x) for x in result]}

    def timing(self, key: str) -> dict[str, Any]:
        song = self._song(key)
        if not song.meta.title or not song.meta.starts_ms:
            print(
                f"timing skipped: title={song.meta.title!r} starts={len(song.meta.starts_ms)}",
                file=sys.stderr,
                flush=True,
            )
            return {"source": None}
        return self._timing(key, song)

    def learn(self, char: str) -> dict[str, Any]:
        if not is_hanzi(char):
            raise ValueError("send exactly one Chinese character")
        with self._songs_lock:
            in_song = any(char in line for song in self._songs.values() for line in song.lines)
        if not in_song:
            raise ValueError("that character is not in a song you opened")
        with self._learn_lock:
            if time.monotonic() - self._last_learn < _LEARN_INTERVAL_SECONDS:
                raise ValueError("one character at a time")
            self._last_learn = time.monotonic()
            outcome, snapshot = self._learn(char)
            if outcome == "started":
                self._refresh_known()
        return {"char": char, "outcome": outcome, "snapshot": str(snapshot) if snapshot else None}


def _known_from(load: Callable[[], tutor.KnownCharacters]) -> Callable[[], frozenset[str]]:
    def known() -> frozenset[str]:
        data = load()
        return data.studied | data.unlocked

    return known


@functools.cache
def _deck_characters() -> frozenset[str]:
    return frozenset(note.hanzi for note in CharacterSourceStore(CANONICAL_SOURCE_PATH).load())


def build_helper() -> Helper:
    from anki_core.ankiconnect import AnkiConnectClient

    def learn(char: str) -> tuple[str, Path | None]:
        client = AnkiConnectClient(api_key=os.getenv("ANKICONNECT_API_KEY", "").strip())
        return learn_character(client, char, ANKI_BACKUP_DIR)

    def timing(key: str, song: Song) -> dict[str, Any]:
        meta = song.meta
        return cached_song_timing(
            SPOTIFY_LYRICS_DIR,
            key,
            meta.title,
            meta.artist,
            meta.duration_ms,
            song.lines,
            list(meta.starts_ms),
        )

    def recall(chars: list[str]) -> dict[str, CardRecall]:
        from anki_core.anki_state import AnkiState

        return AnkiState().recall_by_char(chars)

    return Helper(
        translator=Translator(),
        learn=learn,
        recall=recall,
        known=_known_from(tutor.load_known),
        refresh_known=_known_from(tutor.refresh_known),
        in_deck=_deck_characters,
        timing=timing,
    )


def make_server(
    helper: Helper, port: int = DEFAULT_PORT, remote: Remote | None = None
) -> ThreadingHTTPServer:
    remote = remote or Remote()

    class Handler(BaseHTTPRequestHandler):
        # A client that sends less body than it promised would otherwise hold a thread forever.
        timeout = 30

        def log_message(self, format: str, *args: Any) -> None:
            if "/api/control/next" not in str(args) and "OPTIONS" not in str(args):
                print(format % args, file=sys.stderr, flush=True)

        def _allowed(self) -> bool:
            ok = request_allowed(
                method=self.command,
                host=self.headers.get("Host"),
                origin=self.headers.get("Origin"),
                content_type=self.headers.get("Content-Type"),
                port=port,
            )
            if not ok:
                self.send_error(HTTPStatus.FORBIDDEN)
            return ok

        def _cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", SPOTIFY_ORIGIN)
            self.send_header("Vary", "Origin")

        def _json(self, body: object, status: HTTPStatus = HTTPStatus.OK) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= _MAX_BODY_BYTES:
                raise ValueError("request too large")
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("expected a JSON object")
            return body

        def do_OPTIONS(self) -> None:
            if not self._allowed():
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            self._cors()
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            # Chromium asks before an https page may reach a loopback address.
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()

        def do_GET(self) -> None:
            if not self._allowed():
                return
            if self.path == "/api/health":
                self._json({"ok": True})
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def _control(self) -> None:
            if not control_allowed(
                host=self.headers.get("Host"),
                origin=self.headers.get("Origin"),
                content_type=self.headers.get("Content-Type"),
                port=port,
            ):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            try:
                self._json({"result": remote.send(self._body())})
            except ValueError as error:
                self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except TimeoutError as error:
                self._json({"error": str(error)}, HTTPStatus.GATEWAY_TIMEOUT)

        def do_POST(self) -> None:
            if self.path == "/api/control":
                self._control()
                return
            if not self._allowed():
                return
            try:
                body = self._body()
                if self.path == "/api/control/next":
                    self._json({"command": remote.next(wait=_COMMAND_WAIT_SECONDS)})
                elif self.path == "/api/control/answer":
                    remote.answer(str(body.get("id", "")), body.get("result"))
                    self._json({"ok": True})
                elif self.path == "/api/song":
                    lines = validate_lines(body.get("lines"))
                    self._json(helper.song(lines, validate_meta(body, len(lines))))
                elif self.path == "/api/log":
                    print(
                        f"add-on: {str(body.get('message', ''))[:500]}", file=sys.stderr, flush=True
                    )
                    self._json({"ok": True})
                elif self.path == "/api/timing":
                    self._json(helper.timing(str(body.get("key", ""))))
                elif self.path == "/api/translation":
                    self._json(helper.translation(str(body.get("key", ""))))
                elif self.path == "/api/memory":
                    self._json(helper.memory(str(body.get("chars", ""))))
                elif self.path == "/api/sound":
                    data = helper.sound(
                        str(body.get("text", "")), str(body.get("pinyin", ""))
                    ).read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self._cors()
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif self.path == "/api/learn":
                    self._json(helper.learn(str(body.get("char", ""))))
                else:
                    self.send_error(HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except (RuntimeError, OSError, tutor.KnownUnavailableError) as error:
                self._json({"error": str(error)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    return _ExclusiveServer(("127.0.0.1", port), Handler)


class _ExclusiveServer(ThreadingHTTPServer):
    # On Windows, address reuse lets a second program bind the same port and take requests.
    allow_reuse_address = False
