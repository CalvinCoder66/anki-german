from __future__ import annotations

from .anki_sync import AnkiSyncError, AnkiWebSyncClient
from .ankiconnect import (
    AnkiConnectClient,
    AnkiConnectError,
    CardRecall,
    LiveNoteCards,
)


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

    def _desktop_available(self) -> bool:
        try:
            self.connect.version()
            return True
        except AnkiConnectError:
            return False

    def _reader(self) -> AnkiConnectClient | AnkiWebSyncClient:
        if self._desktop_available():
            return self.connect
        return self.sync_client

    def read_known(self) -> tuple[set[str], set[str], str]:
        if self._desktop_available():
            studied = self.connect.find_studied_characters()
            return studied, self.connect.find_active_characters() - studied, "ankiconnect"
        studied = self.sync_client.find_studied_characters()
        return studied, self.sync_client.find_active_characters() - studied, "ankiweb"

    def find_studied_characters(self) -> set[str]:
        return self._reader().find_studied_characters()

    def find_active_characters(self) -> set[str]:
        return self._reader().find_active_characters()

    def find_all_deck_info(self) -> tuple[list[str], set[str]]:
        return self._reader().find_all_deck_info()

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        return self._reader().find_notes_by_chars(chars)

    def recall_by_char(self, chars: list[str]) -> dict[str, CardRecall]:
        return self._reader().recall_by_char(chars)


__all__ = ["AnkiConnectError", "AnkiState", "AnkiSyncError"]
