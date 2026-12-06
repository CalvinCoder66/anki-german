from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from anki.collection import Collection, ImportAnkiPackageRequest

from anki_chinese.deck import build_deck
from anki_chinese.notes import CharacterNote
from anki_core.anki_sync import AnkiSyncError, AnkiWebSyncClient

_REAL_SYNC = AnkiWebSyncClient.sync


def _seed_real_collection(tmp_path: Path) -> Path:
    apkg = build_deck(
        [
            CharacterNote(hanzi="水", meaning="water", heisig_num="10"),
            CharacterNote(hanzi="火", meaning="fire", heisig_num="2"),
            CharacterNote(hanzi="山", meaning="mountain", heisig_num="5"),
        ],
        output_path=tmp_path / "seed.apkg",
        audio_dir=tmp_path / "audio",
    )
    col_path = tmp_path / "collection.anki2"
    col = Collection(str(col_path))
    try:
        col.import_anki_package(ImportAnkiPackageRequest(package_path=str(apkg)))
        for nid in col.find_notes('note:"Chinese RSH"'):
            note = col.get_note(nid)
            for cid in note.card_ids():
                card = col.get_card(cid)
                if note["Hanzi"] == "水":
                    card.reps = 5
                    card.queue = 2
                    card.type = 2
                elif note["Hanzi"] == "山":
                    card.queue = -1
                col.update_card(card)
    finally:
        col.close()
    return col_path


def test_queries_against_real_anki_collection(tmp_path: Path) -> None:
    col_path = _seed_real_collection(tmp_path)
    client = AnkiWebSyncClient(collection_path=col_path)

    assert client.find_studied_characters() == {"水"}
    assert client.find_active_characters() == {"水", "火"}
    assert client.find_all_deck_info() == (["火", "山", "水"], {"火", "山", "水"})

    recall = client.recall_by_char(["水", "火", "山"])
    assert recall["水"].state == "review"
    assert recall["火"].state == "new"
    assert recall["山"].state == "suspended"


def test_missing_credentials_and_cache_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(AnkiWebSyncClient, "sync", _REAL_SYNC)
    monkeypatch.delenv("ANKIWEB_USERNAME", raising=False)
    monkeypatch.delenv("ANKIWEB_PASSWORD", raising=False)
    client = AnkiWebSyncClient(collection_path=tmp_path / "missing.anki2")
    with pytest.raises(AnkiSyncError):
        client.ensure_fresh()


def test_sync_triggers_full_download_when_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(AnkiWebSyncClient, "sync", _REAL_SYNC)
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
    monkeypatch.setattr(AnkiWebSyncClient, "sync", _REAL_SYNC)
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
