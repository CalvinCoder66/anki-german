from __future__ import annotations

from anki_chinese.spotify_lyrics.timing import align, find_song, parse_yrc, song_timing

YRC = "\n".join(
    [
        '{"t":0,"c":[{"tx":"credits"}]}',
        "[1000,2000](1000,500,0)夜里(1500,500,0)的(2000,500,0)风",
        "[4000,2000](4000,400,0)回到(4400,400,0)原(4800,400,0)地",
        "[7000,2000](7000,500,0)夜里(7500,500,0)的(8000,500,0)风",
    ]
)


def test_parse_yrc_spreads_multi_character_pieces() -> None:
    lines = parse_yrc(YRC)
    assert [line.text for line in lines] == ["夜里的风", "回到原地", "夜里的风"]
    assert lines[0].chars[:2] == (("夜", 1000), ("里", 1250))
    assert lines[1].start == 4000


def test_align_maps_repeats_in_order_and_shifts_to_spotify_clock() -> None:
    timing = align(
        ["夜里的风", "", "回到原地", "夜里的风"],
        [1300, 3000, 4300, 7300],
        parse_yrc(YRC),
    )
    assert timing.matched == 3 and timing.han_lines == 3
    assert timing.offset_ms == 300 and timing.spread_ms == 0
    assert timing.lines[0] == [1300, 1550, 1800, 2300]
    assert timing.lines[1] is None
    assert timing.lines[3] is not None and timing.lines[3][0] == 7300


def test_align_interpolates_characters_spelled_differently() -> None:
    timing = align(["夜里地风"], [1000], parse_yrc(YRC))
    assert timing.lines[0] == [1000, 1250, 1625, 2000]


def test_align_survives_netease_breaking_lines_differently() -> None:
    timing = align(["夜里的风回到原地", "夜里的风"], [1000, 7000], parse_yrc(YRC))
    assert timing.matched == 2
    assert timing.lines[0] == [1000, 1250, 1500, 2000, 4000, 4200, 4400, 4800]
    assert timing.lines[1] == [7000, 7250, 7500, 8000]


def test_unmatched_lines_stay_untimed() -> None:
    timing = align(["完全不同的一句"], [0], parse_yrc(YRC))
    assert timing.matched == 0 and timing.lines == [None]


def fake_netease(duration: int = 200_000) -> dict:
    return {
        "search": {"result": {"songs": [{"id": 7, "name": "夜风 (Live)", "duration": duration}]}},
        "lyric": {"yrc": {"lyric": YRC}},
    }


def _get(responses: dict):
    return lambda url: responses["search"] if "search" in url else responses["lyric"]


def test_find_song_needs_a_close_title_and_duration() -> None:
    assert find_song("夜风", "某人", 201_000, _get(fake_netease())) == 7
    assert find_song("夜风", "某人", 260_000, _get(fake_netease())) is None
    assert find_song("别的歌", "某人", 200_000, _get(fake_netease())) is None


def test_song_timing_gives_up_when_clocks_disagree() -> None:
    lines = ["夜里的风", "回到原地", "夜里的风"]
    ok = song_timing("夜风", "某人", 200_000, lines, [1000, 4000, 7000], _get(fake_netease()))
    assert ok is not None and ok.matched == 3
    wild = song_timing("夜风", "某人", 200_000, lines, [1000, 9000, 30000], _get(fake_netease()))
    assert wild is None


def test_song_timing_rejects_a_version_that_matches_few_lines() -> None:
    lines = ["夜里的风", "完全不同", "另一句话", "还有一句"]
    found = song_timing(
        "夜风", "某人", 200_000, lines, [1000, 3000, 5000, 7000], _get(fake_netease())
    )
    assert found is None


def test_find_song_retries_with_the_artist_when_the_title_alone_finds_nothing() -> None:
    queries: list[str] = []

    def get(url: str) -> dict:
        queries.append(url)
        return fake_netease()["search"] if len(queries) == 2 else {"result": {"songs": []}}

    assert find_song("夜风", "Someone", 200_000, get) == 7
    assert "Someone" in queries[1] and "Someone" not in queries[0]


def test_timing_is_looked_up_once_per_song(tmp_path, monkeypatch) -> None:
    from anki_chinese.spotify_lyrics import timing

    calls: list[str] = []

    def fake(title, artist, duration_ms, lines, starts_ms):
        calls.append(title)
        return None

    monkeypatch.setattr(timing, "song_timing", fake)
    args = ("k", "夜风", "某人", 200_000, ["夜里的风"], [1000])
    assert timing.cached_song_timing(tmp_path, *args) == {"source": None}
    assert timing.cached_song_timing(tmp_path, *args) == {"source": None}
    assert calls == ["夜风"]
    assert '"matched": 0' in (tmp_path / "coverage.jsonl").read_text(encoding="utf-8")
