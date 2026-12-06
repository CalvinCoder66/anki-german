from __future__ import annotations

from pathlib import Path

from anki_core.activation import (
    activate_characters,
    list_snapshots,
    resuspend_tagged_cards,
    undo_activation_snapshot,
)
from anki_core.ankiconnect import LiveNoteCards


class _FakeMutationClient:
    def __init__(self) -> None:
        self.notes = {"水": LiveNoteCards("水", (1,), (101,))}
        self.suspended = {101}
        self.tags: dict[int, set[str]] = {1: set()}

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        return {ch: self.notes[ch] for ch in chars if ch in self.notes}

    def find_notes_by_tag(self, tag: str) -> dict[str, LiveNoteCards]:
        return {
            ch: note
            for ch, note in self.notes.items()
            if any(tag in self.tags.get(nid, set()) for nid in note.note_ids)
        }

    def suspended_card_ids(self, card_ids: list[int]) -> set[int]:
        return {cid for cid in card_ids if cid in self.suspended}

    def unsuspend_cards(self, card_ids: list[int]) -> None:
        self.suspended.difference_update(card_ids)

    def suspend_cards(self, card_ids: list[int]) -> None:
        self.suspended.update(card_ids)

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        for nid in note_ids:
            self.tags.setdefault(nid, set()).add(tag)

    def remove_tags(self, note_ids: list[int], tag: str) -> None:
        for nid in note_ids:
            self.tags.setdefault(nid, set()).discard(tag)


def test_activate_resuspend_and_undo_lifecycle(tmp_path: Path) -> None:
    client = _FakeMutationClient()
    result = activate_characters(client, ["水"], tag="song:test", backup_dir=tmp_path)
    assert result.snapshot_path is not None
    assert 101 not in client.suspended
    assert "song:test" in client.tags[1]

    snapshots = list_snapshots(tmp_path)
    assert len(snapshots) == 1
    assert snapshots[0].found_chars == ("水",)

    undo_res = undo_activation_snapshot(client, snapshots[0], backup_dir=tmp_path, remove_tag=True)
    assert undo_res.snapshot_path is not None
    assert 101 in client.suspended
    assert "song:test" not in client.tags[1]

    activate_characters(client, ["水"], tag="song:test", backup_dir=tmp_path)
    resusp = resuspend_tagged_cards(client, "song:test", backup_dir=tmp_path, remove_tag=True)
    assert resusp.snapshot_path is not None
    assert 101 in client.suspended
