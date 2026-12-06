from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

from .anki_sync import AnkiSyncError, AnkiWebSyncClient
from .ankiconnect import (
    AnkiConnectClient,
    AnkiConnectError,
    CardRecall,
    LiveNoteCards,
)

_T = TypeVar("_T")
_PROBE_TTL_SECONDS = 20.0


class AnkiState:
    """Reads live Anki state from AnkiConnect when Desktop is open, else AnkiWeb shadow cache."""

    def __init__(
        self,
        *,
        connect: AnkiConnectClient | None = None,
        sync_client: AnkiWebSyncClient | None = None,
        model_name: str = "Chinese RSH",
        field_name: str = "Hanzi",
        activation_template: str = "Recognition",
        probe_ttl_seconds: float = _PROBE_TTL_SECONDS,
    ) -> None:
        self.connect = connect or AnkiConnectClient(
            model_name=model_name,
            field_name=field_name,
            activation_template=activation_template,
            timeout_seconds=1.5,
        )
        self.sync_client = sync_client or AnkiWebSyncClient(
            model_name=model_name,
            field_name=field_name,
            activation_template=activation_template,
        )
        self._probe_ttl = probe_ttl_seconds
        self._desktop_ok: bool | None = None
        self._desktop_checked_at: float = 0.0

    def _desktop_available(self) -> bool:
        now = time.monotonic()
        if self._desktop_ok is not None and (now - self._desktop_checked_at) < self._probe_ttl:
            return self._desktop_ok
        try:
            self.connect.version()
            self._desktop_ok = True
        except AnkiConnectError:
            self._desktop_ok = False
        self._desktop_checked_at = now
        return self._desktop_ok

    def _call(self, fn: Callable[[AnkiConnectClient | AnkiWebSyncClient], _T]) -> _T:
        if self._desktop_available():
            try:
                return fn(self.connect)
            except AnkiConnectError:
                self._desktop_ok = False
                self._desktop_checked_at = time.monotonic()
        return fn(self.sync_client)

    def read_known(self) -> tuple[set[str], set[str], str]:
        if self._desktop_available():
            try:
                studied = self.connect.find_studied_characters()
                return studied, self.connect.find_active_characters() - studied, "ankiconnect"
            except AnkiConnectError:
                self._desktop_ok = False
                self._desktop_checked_at = time.monotonic()
        studied = self.sync_client.find_studied_characters()
        return studied, self.sync_client.find_active_characters() - studied, "ankiweb"

    def find_studied_characters(self) -> set[str]:
        return self._call(lambda r: r.find_studied_characters())

    def find_active_characters(self) -> set[str]:
        return self._call(lambda r: r.find_active_characters())

    def find_all_deck_info(self) -> tuple[list[str], set[str]]:
        return self._call(lambda r: r.find_all_deck_info())

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        return self._call(lambda r: r.find_notes_by_chars(chars))

    def recall_by_char(self, chars: list[str]) -> dict[str, CardRecall]:
        return self._call(lambda r: r.recall_by_char(chars))


__all__ = ["AnkiConnectError", "AnkiState", "AnkiSyncError"]
