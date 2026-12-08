import json
from datetime import date
from pathlib import Path

import pytest

from anki_chinese import tutor


def test_new_in_ignores_known_characters_and_punctuation() -> None:
    known = tutor.KnownCharacters(
        studied=frozenset("你好"), unlocked=frozenset("学"), source="t", updated="t"
    )

    assert known.new_in("你好！我学中文，2026 OK 中。") == ["我", "中", "文"]


def test_load_known_uses_todays_cache_without_reading_anki(tmp_path: Path, monkeypatch) -> None:
    cache = tmp_path / "known.json"
    payload = {
        "updated": f"{date.today()}T08:00:00",
        "source": "s",
        "studied": "你",
        "unlocked": "",
    }
    cache.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(tutor, "refresh_known", lambda path: (_ for _ in ()).throw(AssertionError))

    assert tutor.load_known(cache).studied == {"你"}


def test_log_new_feeds_recent_new(tmp_path: Path) -> None:
    log = tmp_path / "log.jsonl"
    tutor.log_new({"处": "好处很多。", "模": "新模型"}, log)
    tutor.log_new({"处": "又是处。"}, log)

    assert tutor.recent_new(path=log) == ["处", "模"]


def test_refresh_known_reports_unavailable_state(tmp_path: Path, monkeypatch) -> None:
    from anki_core.anki_state import AnkiState, AnkiSyncError

    monkeypatch.setattr(
        AnkiState,
        "read_known",
        lambda self: (_ for _ in ()).throw(AnkiSyncError("offline")),
    )

    with pytest.raises(tutor.KnownUnavailableError):
        tutor.refresh_known(tmp_path / "known.json")


def test_recent_new_skips_torn_lines(tmp_path: Path) -> None:
    log = tmp_path / "log.jsonl"
    entry = json.dumps({"date": str(date.today()), "char": "处", "sentence": "s"})
    log.write_text(entry + '\n{"da\n', encoding="utf-8")

    assert tutor.recent_new(path=log) == ["处"]


def test_load_known_falls_back_to_an_older_cache_when_anki_is_unreachable(
    tmp_path: Path, monkeypatch
) -> None:
    cache = tmp_path / "known.json"
    payload = {"updated": "2026-01-01T08:00:00", "source": "s", "studied": "你", "unlocked": ""}
    cache.write_text(json.dumps(payload), encoding="utf-8")

    def offline(path: Path) -> tutor.KnownCharacters:
        raise tutor.KnownUnavailableError("offline")

    monkeypatch.setattr(tutor, "refresh_known", offline)

    assert tutor.load_known(cache).studied == {"你"}
