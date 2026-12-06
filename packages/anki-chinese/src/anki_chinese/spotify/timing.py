"""When each character of a Spotify lyric line is sung, from NetEase Cloud Music's word-timed lyrics.

NetEase's lyric endpoints are unofficial and may stop working; callers fall back
to estimating within each line.
"""

from __future__ import annotations

import json
import re
import statistics
import threading
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from pathlib import Path

from .study import is_hanzi

_HEADERS = {"Referer": "https://music.163.com", "User-Agent": "Mozilla/5.0"}
_LINE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
_PIECE = re.compile(r"\((\d+),(\d+),\d+\)([^(]*)")
_BRACKETS = re.compile(r"[（(\[【].*?[)）\]】]")
_MIN_LINE_MATCH = 0.75
_MIN_ANCHORED = 0.5
_MAX_SPREAD_MS = 1500
_MAX_DURATION_GAP_MS = 6000
_MIN_SONG_MATCH = 0.5


@dataclass(frozen=True)
class TimedLine:
    start: int
    chars: tuple[tuple[str, int], ...]

    @property
    def text(self) -> str:
        return "".join(c for c, _ in self.chars)


@dataclass(frozen=True)
class SongTiming:
    source: str
    lines: list[list[int] | None]
    matched: int
    han_lines: int
    offset_ms: int
    spread_ms: int


def parse_yrc(text: str) -> list[TimedLine]:
    """Han characters with start times; a piece covering several characters is spread evenly."""
    lines: list[TimedLine] = []
    for raw in text.splitlines():
        m = _LINE.match(raw.strip())
        if not m:
            continue
        chars: list[tuple[str, int]] = []
        for start, duration, piece in _PIECE.findall(m.group(3)):
            han = [c for c in piece if is_hanzi(c)]
            step = int(duration) / max(len(han), 1)
            chars.extend((c, int(int(start) + i * step)) for i, c in enumerate(han))
        if chars:
            lines.append(TimedLine(start=int(m.group(1)), chars=tuple(chars)))
    return lines


def _han(text: str) -> str:
    return "".join(c for c in text if is_hanzi(c))


def _fill_gaps(times: list[int | None]) -> list[int] | None:
    """Interpolate characters NetEase spells differently between their matched neighbours."""
    known = [(i, t) for i, t in enumerate(times) if t is not None]
    if not known:
        return None
    out: list[int] = []
    for i, t in enumerate(times):
        if t is not None:
            out.append(t)
            continue
        before = max(((j, v) for j, v in known if j < i), default=None)
        after = min(((j, v) for j, v in known if j > i), default=None)
        if before and after:
            out.append(
                before[1] + (after[1] - before[1]) * (i - before[0]) // (after[0] - before[0])
            )
        else:
            out.append((before or after or known[0])[1])
    return out


def align(spotify_lines: list[str], starts_ms: list[int], timed: list[TimedLine]) -> SongTiming:
    """Find where each line sits in NetEase's lyrics from runs of two or more matching characters
    across the whole song (so NetEase may break lines differently and a repeated chorus maps to
    the right repeat), match the line's characters only around there, then shift NetEase's clock
    to Spotify's. A lone shared character is too common to place a line by."""
    spotify_text = "".join(_han(line) for line in spotify_lines)
    netease = [char for line in timed for char in line.chars]
    netease_text = "".join(c for c, _ in netease)
    anchor: list[int | None] = [None] * len(spotify_text)
    matcher = SequenceMatcher(None, spotify_text, netease_text, autojunk=False)
    for block in matcher.get_matching_blocks():
        if block.size >= 2:
            for k in range(block.size):
                anchor[block.a + k] = block.b + k

    raw: list[list[int] | None] = [None] * len(spotify_lines)
    offsets: list[int] = []
    han_lines = 0
    cursor = 0
    for i, line in enumerate(spotify_lines):
        text = _han(line)
        anchors = [a for a in anchor[cursor : cursor + len(text)] if a is not None]
        cursor += len(text)
        if not text:
            continue
        han_lines += 1
        if len(anchors) < len(text) * _MIN_ANCHORED:
            continue
        start = max(0, min(anchors) - len(text))
        window = netease[start : max(anchors) + len(text) + 1]
        times: list[int | None] = [None] * len(text)
        local = SequenceMatcher(None, text, "".join(c for c, _ in window), autojunk=False)
        for block in local.get_matching_blocks():
            for k in range(block.size):
                times[block.a + k] = window[block.b + k][1]
        if sum(t is not None for t in times) < len(text) * _MIN_LINE_MATCH:
            continue
        filled = _fill_gaps(times)
        if filled:
            raw[i] = filled
            offsets.append(starts_ms[i] - filled[0])
    if not offsets:
        return SongTiming("netease", [None] * len(spotify_lines), 0, han_lines, 0, 0)
    offset = int(statistics.median(offsets))
    spread = int(statistics.median(abs(o - offset) for o in offsets))
    lines = [[t + offset for t in times] if times else None for times in raw]
    return SongTiming("netease", lines, len(offsets), han_lines, offset, spread)


def _clean_title(title: str) -> str:
    return _BRACKETS.sub("", title).split(" - ")[0].strip()


def _get_json(url: str) -> dict:
    request = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def find_song(
    title: str, artist: str, duration_ms: int, get: Callable[[str], dict] = _get_json
) -> int | None:
    """Search by title alone first: Spotify often gives an English artist name NetEase doesn't use."""
    wanted = _han(_clean_title(title)) or _clean_title(title).lower()
    for query in (_clean_title(title), f"{_clean_title(title)} {artist}"):
        url = f"https://music.163.com/api/search/get?s={urllib.parse.quote(query)}&type=1&limit=20"
        songs = (get(url).get("result") or {}).get("songs") or []
        for song in songs:
            name = _han(_clean_title(song.get("name", ""))) or song.get("name", "").lower()
            close = abs(int(song.get("duration") or 0) - duration_ms) <= _MAX_DURATION_GAP_MS
            if SequenceMatcher(None, wanted, name).ratio() >= 0.6 and (close or not duration_ms):
                return int(song["id"])
    return None


def fetch_yrc(song_id: int, get: Callable[[str], dict] = _get_json) -> str:
    data = get(f"https://music.163.com/api/song/lyric/v1?id={song_id}&lv=1&yv=1")
    return ((data.get("yrc") or {}).get("lyric")) or ""


def song_timing(
    title: str,
    artist: str,
    duration_ms: int,
    lines: list[str],
    starts_ms: list[int],
    get: Callable[[str], dict] = _get_json,
) -> SongTiming | None:
    """None when NetEase has no word timing for the song or its clock disagrees with Spotify's."""
    song_id = find_song(title, artist, duration_ms, get)
    if song_id is None:
        return None
    timed = parse_yrc(fetch_yrc(song_id, get))
    if not timed:
        return None
    result = align(lines, starts_ms, timed)
    # A different version (live, remix, cover) matches only a few lines.
    if (
        result.han_lines == 0
        or result.matched < result.han_lines * _MIN_SONG_MATCH
        or result.spread_ms > _MAX_SPREAD_MS
    ):
        return None
    return result


# The playing song and the playlist check can ask for the same song at once.
_LOOKUP = threading.Lock()


def cached_song_timing(
    cache_dir: Path,
    key: str,
    title: str,
    artist: str,
    duration_ms: int,
    lines: list[str],
    starts_ms: list[int],
) -> dict[str, object]:
    path = cache_dir / f"timing-{key}.json"
    with _LOOKUP:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8")) or {"source": None}
        found = song_timing(title, artist, duration_ms, lines, starts_ms)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(found) if found else None), encoding="utf-8")
        _record_coverage(cache_dir / "coverage.jsonl", title, artist, lines, found)
    return asdict(found) if found else {"source": None}


def _record_coverage(
    path: Path, title: str, artist: str, lines: list[str], found: SongTiming | None
) -> None:
    """One line per song: how much of it NetEase timed, and how far its clock sat from Spotify's."""
    entry = {
        "title": title,
        "artist": artist,
        "han_lines": sum(1 for line in lines if any(is_hanzi(c) for c in line)),
        "matched": found.matched if found else 0,
        "offset_ms": found.offset_ms if found else None,
        "spread_ms": found.spread_ms if found else None,
    }
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False) + "\n")
