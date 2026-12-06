from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .ankiconnect import (
    CardRecall,
    LiveNoteCards,
    apply_recall_bands,
    classify_card_state,
    extract_field_hanzi,
    parse_heisig_num,
)
from .paths import repo_root


class AnkiSyncError(RuntimeError):
    pass


def default_shadow_collection_path() -> Path:
    return repo_root() / "data" / "cache" / "anki" / "collection.anki2"


def ankiweb_credentials_configured() -> bool:
    return bool(
        os.getenv("ANKIWEB_USERNAME", "").strip() and os.getenv("ANKIWEB_PASSWORD", "").strip()
    )


def _open_collection(col_path: Path) -> Any:
    # Lazy import keeps `anki-chinese tutor say` fast without loading Anki's Rust backend.
    from anki.collection import Collection

    col_path.parent.mkdir(parents=True, exist_ok=True)
    return Collection(str(col_path))


class AnkiWebSyncClient:
    def __init__(
        self,
        *,
        collection_path: Path | None = None,
        username: str | None = None,
        password: str | None = None,
        endpoint: str | None = None,
        model_name: str = "Chinese RSH",
        field_name: str = "Hanzi",
        activation_template: str = "Recognition",
        max_age_seconds: float = 300.0,
        collection_opener: Callable[[Path], Any] = _open_collection,
    ) -> None:
        self.collection_path = collection_path or default_shadow_collection_path()
        self._username = username
        self._password = password
        self.endpoint = endpoint or os.getenv("ANKIWEB_ENDPOINT", "").strip() or None
        self.model_name = model_name
        self.field_name = field_name
        self.activation_template = activation_template
        self.max_age_seconds = max_age_seconds
        self._open = collection_opener

    def _credentials(self) -> tuple[str, str]:
        user = (
            self._username if self._username is not None else os.getenv("ANKIWEB_USERNAME", "")
        ).strip()
        pwd = (
            self._password if self._password is not None else os.getenv("ANKIWEB_PASSWORD", "")
        ).strip()
        if not user or not pwd:
            raise AnkiSyncError(
                "ANKIWEB_USERNAME and ANKIWEB_PASSWORD are not set (docs/architecture.md#secrets)."
            )
        return user, pwd

    def sync(self, *, sync_media: bool = False) -> None:
        username, password = self._credentials()
        existed = self.collection_path.exists()
        col = self._open(self.collection_path)
        failed = False
        try:
            auth = col.sync_login(username, password, self.endpoint)
            resp = col.sync_collection(auth, sync_media=sync_media)
            # Shadow cache is read-only from AnkiWeb: always download on full-sync responses.
            if resp is not None and getattr(resp, "required", 0) in {2, 3, 4}:
                col.full_upload_or_download(
                    auth=auth,
                    server_usn=getattr(resp, "server_usn", None),
                    upload=False,
                )
        except Exception as error:
            failed = True
            raise AnkiSyncError(f"AnkiWeb sync failed: {error}") from error
        finally:
            col.close()
            if failed and not existed:
                for suffix in ("", "-wal", "-shm"):
                    sidecar = Path(f"{self.collection_path}{suffix}")
                    if sidecar.exists():
                        sidecar.unlink()
        if self.collection_path.exists():
            os.utime(self.collection_path, None)

    def ensure_fresh(self, *, force: bool = False) -> None:
        if force:
            self.sync(sync_media=False)
            return
        exists = self.collection_path.exists()
        if exists:
            age = time.time() - self.collection_path.stat().st_mtime
            if age < self.max_age_seconds:
                return
        has_creds = bool(
            (
                self._username if self._username is not None else os.getenv("ANKIWEB_USERNAME", "")
            ).strip()
            and (
                self._password if self._password is not None else os.getenv("ANKIWEB_PASSWORD", "")
            ).strip()
        )
        if has_creds:
            self.sync(sync_media=False)
        elif not exists:
            raise AnkiSyncError(
                "No local AnkiWeb cache and ANKIWEB_USERNAME/ANKIWEB_PASSWORD are not set."
            )

    def _note_char(self, note: Any) -> str:
        try:
            raw = note[self.field_name]
        except KeyError:
            return ""
        return extract_field_hanzi(str(raw))

    def find_studied_characters(self) -> set[str]:
        self.ensure_fresh()
        col = self._open(self.collection_path)
        try:
            card_ids = list(col.find_cards(f'note:"{self.model_name}"'))
            studied_note_ids: set[int] = set()
            for card_id in card_ids:
                card = col.get_card(card_id)
                if card.reps > 0:
                    studied_note_ids.add(card.nid)
            return {self._note_char(col.get_note(nid)) for nid in studied_note_ids} - {""}
        finally:
            col.close()

    def find_active_characters(self) -> set[str]:
        self.ensure_fresh()
        col = self._open(self.collection_path)
        try:
            card_ids = list(col.find_cards(f'note:"{self.model_name}" -is:suspended'))
            note_ids = {col.get_card(cid).nid for cid in card_ids}
            return {self._note_char(col.get_note(nid)) for nid in note_ids} - {""}
        finally:
            col.close()

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        self.ensure_fresh()
        wanted = set(chars)
        if not wanted:
            return {}
        col = self._open(self.collection_path)
        try:
            template_cards = set(
                col.find_cards(f'note:"{self.model_name}" card:"{self.activation_template}"')
            )
            found: dict[str, LiveNoteCards] = {}
            for nid in col.find_notes(f'note:"{self.model_name}"'):
                note = col.get_note(nid)
                char = self._note_char(note)
                if char not in wanted:
                    continue
                note_card_ids = [cid for cid in note.card_ids() if cid in template_cards]
                existing = found.get(char)
                found[char] = LiveNoteCards(
                    character=char,
                    note_ids=tuple([*(existing.note_ids if existing else ()), int(nid)]),
                    card_ids=tuple([*(existing.card_ids if existing else ()), *note_card_ids]),
                )
            return found
        finally:
            col.close()

    def recall_by_char(self, chars: list[str]) -> dict[str, CardRecall]:
        self.ensure_fresh()
        wanted = set(chars)
        if not wanted:
            return {}
        col = self._open(self.collection_path)
        try:
            template_cards = set(
                col.find_cards(f'note:"{self.model_name}" card:"{self.activation_template}"')
            )
            char_of: dict[int, str] = {}
            for nid in col.find_notes(f'note:"{self.model_name}"'):
                note = col.get_note(nid)
                char = self._note_char(note)
                if char not in wanted:
                    continue
                for cid in note.card_ids():
                    if cid in template_cards:
                        char_of[int(cid)] = char
            if not char_of:
                return {}

            found: dict[str, CardRecall] = {}
            reviewed: list[int] = []
            for cid, char in char_of.items():
                card = col.get_card(cid)
                state = classify_card_state(card.queue, card.type, card.reps)
                if state == "review":
                    reviewed.append(cid)
                found[char] = CardRecall(state)
            apply_recall_bands(
                reviewed,
                char_of,
                found,
                lambda cids, step: set(
                    col.find_cards(f"cid:{','.join(map(str, cids))} prop:r<{step}")
                ),
            )
            return found
        finally:
            col.close()

    def find_all_deck_info(self) -> tuple[list[str], set[str]]:
        self.ensure_fresh()
        col = self._open(self.collection_path)
        try:
            entries: list[tuple[int, str]] = []
            for nid in col.find_notes(f'note:"{self.model_name}"'):
                note = col.get_note(nid)
                char = self._note_char(note)
                if not char:
                    continue
                try:
                    heisig_num = parse_heisig_num(str(note["HeisigNum"]))
                except KeyError:
                    heisig_num = 0
                entries.append((heisig_num, char))
            entries.sort(key=lambda item: item[0])
            order = [char for _, char in entries]
            return order, set(order)
        finally:
            col.close()
