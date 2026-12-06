from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from anki_core.anki_sync import AnkiSyncError, AnkiWebSyncClient


@dataclass
class _FakeCard:
    cid: int
    nid: int
    reps: int = 0
    queue: int = 0
    type: int = 0


class _FakeNote:
    def __init__(self, nid: int, fields: dict[str, str], card_ids: list[int]) -> None:
        self.id = nid
        self._fields = fields
        self._card_ids = card_ids

    def __getitem__(self, key: str) -> str:
        return self._fields[key]

    def card_ids(self) -> list[int]:
        return list(self._card_ids)


class _FakeCollection:
    def __init__(self, notes: list[_FakeNote], cards: list[_FakeCard]) -> None:
        self._notes = {n.id: n for n in notes}
        self._cards = {c.cid: c for c in cards}
        self.sync_calls: list[tuple[str, str, str | None, bool]] = []
        self.closed = False

    def sync_login(
        self, username: str, password: str, endpoint: str | None
    ) -> tuple[str, str, str | None]:
        return (username, password, endpoint)

    def sync_collection(
        self, auth: tuple[str, str, str | None], *, sync_media: bool = False
    ) -> None:
        self.sync_calls.append((*auth, sync_media))

    def find_cards(self, query: str) -> list[int]:
        if "-is:suspended" in query:
            return [c.cid for c in self._cards.values() if c.queue != -1]
        if "prop:r<" in query:
            step = float(query.split("prop:r<")[1])
            return [c.cid for c in self._cards.values() if c.type == 2 and step >= 0.85]
        return list(self._cards.keys())

    def find_notes(self, query: str) -> list[int]:
        return list(self._notes.keys())

    def get_card(self, cid: int) -> _FakeCard:
        return self._cards[cid]

    def get_note(self, nid: int) -> _FakeNote:
        return self._notes[nid]

    def close(self) -> None:
        self.closed = True


def _sample_collection() -> _FakeCollection:
    notes = [
        _FakeNote(1, {"Hanzi": "水", "HeisigNum": "10"}, [101]),
        _FakeNote(2, {"Hanzi": "火", "HeisigNum": "2"}, [102]),
        _FakeNote(3, {"Hanzi": "山", "HeisigNum": "5"}, [103]),
    ]
    cards = [
        _FakeCard(101, 1, reps=5, queue=2, type=2),
        _FakeCard(102, 2, reps=0, queue=0, type=0),
        _FakeCard(103, 3, reps=0, queue=-1, type=0),
    ]
    return _FakeCollection(notes, cards)


def test_sync_and_queries(tmp_path: Path) -> None:
    col_path = tmp_path / "collection.anki2"
    fake = _sample_collection()

    def opener(path: Path) -> Any:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"sqlite")
        return fake

    client = AnkiWebSyncClient(
        collection_path=col_path,
        username="user@example.com",
        password="secret",
        collection_opener=opener,
    )

    assert client.find_studied_characters() == {"水"}
    assert client.find_active_characters() == {"水", "火"}
    assert client.find_all_deck_info() == (["火", "山", "水"], {"火", "山", "水"})
    assert len(fake.sync_calls) == 1
    assert fake.closed

    recall = client.recall_by_char(["水", "火", "山"])
    assert recall["水"].state == "review"
    assert recall["水"].recall == 0.82
    assert recall["火"].state == "new"
    assert recall["山"].state == "suspended"


def test_missing_credentials_and_cache_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANKIWEB_USERNAME", raising=False)
    monkeypatch.delenv("ANKIWEB_PASSWORD", raising=False)
    client = AnkiWebSyncClient(collection_path=tmp_path / "missing.anki2")
    with pytest.raises(AnkiSyncError):
        client.ensure_fresh()


def test_sync_triggers_full_download_when_required(tmp_path: Path) -> None:
    col_path = tmp_path / "collection.anki2"
    downloads: list[tuple[int | None, bool]] = []

    class _Resp:
        required = 3
        server_usn = 42

    class _FullSyncCol:
        def sync_login(self, u: str, p: str, ep: str | None) -> tuple[str, str, str | None]:
            return (u, p, ep)

        def sync_collection(self, auth: Any, *, sync_media: bool = False) -> _Resp:
            return _Resp()

        def full_upload_or_download(
            self, *, auth: Any, server_usn: int | None, upload: bool
        ) -> None:
            downloads.append((server_usn, upload))

        def close(self) -> None:
            pass

    def opener(path: Path) -> Any:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"sqlite")
        return _FullSyncCol()

    client = AnkiWebSyncClient(
        collection_path=col_path,
        username="u",
        password="p",
        collection_opener=opener,
    )
    client.sync()
    assert downloads == [(42, False)]


def test_failed_initial_sync_removes_empty_cache_and_force_requires_creds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    col_path = tmp_path / "collection.anki2"

    class _FailingCol:
        def sync_login(self, u: str, p: str, ep: str | None) -> None:
            raise RuntimeError("offline")

        def close(self) -> None:
            pass

    def opener(path: Path) -> Any:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"empty-sqlite")
        return _FailingCol()

    client = AnkiWebSyncClient(
        collection_path=col_path,
        username="u",
        password="p",
        collection_opener=opener,
    )
    with pytest.raises(AnkiSyncError):
        client.sync()
    assert not col_path.exists()

    col_path.write_bytes(b"existing-cache")
    monkeypatch.delenv("ANKIWEB_USERNAME", raising=False)
    monkeypatch.delenv("ANKIWEB_PASSWORD", raising=False)
    no_creds = AnkiWebSyncClient(collection_path=col_path)
    with pytest.raises(AnkiSyncError):
        no_creds.ensure_fresh(force=True)
