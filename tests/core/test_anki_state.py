from __future__ import annotations

from typing import Any

from anki_core.anki_state import AnkiState
from anki_core.ankiconnect import AnkiConnectError


class _StubConnect:
    def __init__(self, *, available: bool) -> None:
        self._available = available

    def version(self) -> int:
        if not self._available:
            raise AnkiConnectError("offline")
        return 6

    def find_studied_characters(self) -> set[str]:
        return {"水"}

    def find_active_characters(self) -> set[str]:
        return {"水", "火"}


class _StubSync:
    def find_studied_characters(self) -> set[str]:
        return {"山"}

    def find_active_characters(self) -> set[str]:
        return {"山", "木"}


def test_prefers_ankiconnect_when_desktop_is_open() -> None:
    connect: Any = _StubConnect(available=True)
    sync_client: Any = _StubSync()
    state = AnkiState(connect=connect, sync_client=sync_client)
    assert state.find_studied_characters() == {"水"}
    assert state.find_active_characters() == {"水", "火"}


def test_falls_back_to_ankiweb_sync_when_desktop_is_closed() -> None:
    connect: Any = _StubConnect(available=False)
    sync_client: Any = _StubSync()
    state = AnkiState(connect=connect, sync_client=sync_client)
    assert state.find_studied_characters() == {"山"}
    assert state.find_active_characters() == {"山", "木"}
