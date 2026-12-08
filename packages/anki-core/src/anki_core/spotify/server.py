"""Local helper the Spotify add-on calls: song study data, translations, start learning (stdlib only).

Everything that depends on the song's language (splitting lines into words, what you
know, recordings, starting a card) sits behind :class:`Language`; Chinese and German
each provide one.
"""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Protocol

from ..ankiconnect import CardRecall
from ..loopback import local_request
from .remote import DEFAULT_PORT, Remote, control_allowed
from .translate import Translator

SPOTIFY_ORIGIN = "https://xpui.app.spotify.com"
MAX_LINES = 200
MAX_LINE_CHARS = 200
_MAX_BODY_BYTES = 64_000
_MAX_RECALL_UNITS = 8
# More than a long playlist, so the playlist check never pushes out the playing song.
_SONGS_KEPT = 300
_LEARN_INTERVAL_SECONDS = 1.0
_COMMAND_WAIT_SECONDS = 20.0


def request_allowed(
    *, method: str, host: str | None, origin: str | None, content_type: str | None, port: int
) -> bool:
    """Keeps web pages out: they could change cards or spend Claude usage. A program on
    this computer can send Spotify's Origin header, so local programs are trusted."""
    return (
        origin == SPOTIFY_ORIGIN
        and method in {"GET", "OPTIONS", "POST"}
        and local_request(method=method, host=host, content_type=content_type, port=port)
    )


def song_key(lines: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:32]


def validate_lines(lines: object) -> list[str]:
    if not isinstance(lines, list) or not 0 < len(lines) <= MAX_LINES:
        raise ValueError(f"lines must be a list of 1-{MAX_LINES} strings")
    if not all(isinstance(line, str) and len(line) <= MAX_LINE_CHARS for line in lines):
        raise ValueError(f"each line must be a string of at most {MAX_LINE_CHARS} characters")
    return [line.strip() for line in lines]


@dataclass(frozen=True)
class SongMeta:
    title: str = ""
    artist: str = ""
    duration_ms: int = 0
    starts_ms: tuple[int, ...] = ()


@dataclass
class Song:
    lang: str
    lines: list[str]
    words: list[list[Any]]
    meta: SongMeta


def validate_meta(body: Mapping[str, Any], line_count: int) -> SongMeta:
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


class Language(Protocol):
    """One language's half of the helper. ``opened`` is every song of this language the
    add-on has sent, so a request can only touch words from songs you actually opened."""

    translator: Translator

    def split(self, line: str) -> list[Any]:
        """Words in reading order, each with a ``text``."""
        ...

    def to_json(self, word: Any) -> dict[str, Any]: ...

    def summary(self, lines: list[str], words: list[list[Any]]) -> dict[str, Any]:
        """``unknown`` and ``notInDeck`` (what to mark and what can't be started) and ``total``."""
        ...

    def translated(self, song: Song, lines: list[Any]) -> list[list[Any]] | None:
        """Words corrected from the translation, or None to keep them."""
        ...

    def timing(self, key: str, song: Song) -> dict[str, Any]: ...

    def memory(self, units: list[str], opened: list[Song]) -> dict[str, CardRecall]: ...

    def sound(self, text: str, reading: str, opened: list[Song]) -> Path: ...

    def learn(self, unit: str, opened: list[Song]) -> tuple[str, Path | None]: ...


class Helper:
    def __init__(self, languages: Mapping[str, Language]) -> None:
        self.languages = dict(languages)
        self._songs: OrderedDict[str, Song] = OrderedDict()
        self._songs_lock = threading.Lock()
        self._learn_lock = threading.Lock()
        self._last_learn = 0.0

    def _language(self, lang: str) -> Language:
        language = self.languages.get(lang)
        if language is None:
            raise ValueError(f"no helper for language {lang!r}")
        return language

    def _opened(self, lang: str) -> list[Song]:
        with self._songs_lock:
            return [song for song in self._songs.values() if song.lang == lang]

    def song(
        self, lines: list[str], meta: SongMeta | None = None, lang: str = "zh"
    ) -> dict[str, Any]:
        language = self._language(lang)
        key = song_key(lines)
        words = [language.split(line) for line in lines]
        song = Song(lang=lang, lines=lines, words=words, meta=meta or SongMeta())
        with self._songs_lock:
            self._songs[key] = song
            self._songs.move_to_end(key)
            while len(self._songs) > _SONGS_KEPT:
                self._songs.popitem(last=False)
        return {
            "key": key,
            "lang": lang,
            "lines": [[language.to_json(w) for w in line] for line in words],
            **language.summary(lines, words),
            "translated": language.translator.is_cached(key),
        }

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
        language = self._language(song.lang)
        result = language.translator.translate(key, song.lines, song.words)
        body: dict[str, Any] = {"lines": [asdict(x) for x in result]}
        corrected = language.translated(song, result)
        if corrected is not None:
            song.words = corrected
            body["words"] = [[language.to_json(w) for w in line] for line in corrected]
            body.update(language.summary(song.lines, corrected))
        return body

    def timing(self, key: str) -> dict[str, Any]:
        song = self._song(key)
        if not song.meta.title or not song.meta.starts_ms:
            print(
                f"timing skipped: title={song.meta.title!r} starts={len(song.meta.starts_ms)}",
                file=sys.stderr,
                flush=True,
            )
            return {"source": None}
        return self._language(song.lang).timing(key, song)

    def memory(self, units: object, lang: str = "zh") -> dict[str, Any]:
        if (
            not isinstance(units, list)
            or not 1 <= len(units) <= _MAX_RECALL_UNITS
            or not all(isinstance(u, str) for u in units)
        ):
            raise ValueError(f"units must be a list of 1-{_MAX_RECALL_UNITS} strings")
        found = self._language(lang).memory(units, self._opened(lang))
        return {unit: asdict(recall) for unit, recall in found.items()}

    def sound(self, text: str, reading: str, lang: str = "zh") -> Path:
        return self._language(lang).sound(text, reading[:80], self._opened(lang))

    def learn(self, unit: str, lang: str = "zh") -> dict[str, Any]:
        language = self._language(lang)
        opened = self._opened(lang)
        with self._learn_lock:
            if time.monotonic() - self._last_learn < _LEARN_INTERVAL_SECONDS:
                raise ValueError("one at a time")
            try:
                outcome, snapshot = language.learn(unit, opened)
            except ValueError:
                raise  # a rejected request changed nothing, so it does not use up the slot
            except BaseException:
                self._last_learn = time.monotonic()
                raise
            self._last_learn = time.monotonic()
            return {
                "char": unit,
                "outcome": outcome,
                "snapshot": str(snapshot) if snapshot else None,
            }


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
                lang = str(body.get("lang", "zh"))
                if self.path == "/api/control/next":
                    self._json({"command": remote.next(wait=_COMMAND_WAIT_SECONDS)})
                elif self.path == "/api/control/answer":
                    remote.answer(str(body.get("id", "")), body.get("result"))
                    self._json({"ok": True})
                elif self.path == "/api/song":
                    lines = validate_lines(body.get("lines"))
                    self._json(helper.song(lines, validate_meta(body, len(lines)), lang))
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
                    self._json(helper.memory(body.get("units"), lang))
                elif self.path == "/api/sound":
                    data = helper.sound(
                        str(body.get("text", "")), str(body.get("pinyin", "")), lang
                    ).read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self._cors()
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif self.path == "/api/learn":
                    self._json(helper.learn(str(body.get("char", "")), lang))
                else:
                    self.send_error(HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except (RuntimeError, OSError) as error:
                self._json({"error": str(error)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    return _ExclusiveServer(("127.0.0.1", port), Handler)


class _ExclusiveServer(ThreadingHTTPServer):
    # On Windows, address reuse lets a second program bind the same port and take requests.
    allow_reuse_address = False
