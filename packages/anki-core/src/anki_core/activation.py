from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from .ankiconnect import LiveNoteCards


class SnapshotError(RuntimeError):
    pass


@dataclass(frozen=True)
class ActivationSnapshot:
    path: Path
    filename: str
    operation: str
    created_at: str
    model_name: str
    tag: str
    note_ids: tuple[int, ...]
    card_ids: tuple[int, ...]
    suspended_card_ids: tuple[int, ...]
    found_chars: tuple[str, ...]
    missing_chars: tuple[str, ...]

    @property
    def note_count(self) -> int:
        return len(self.note_ids)

    @property
    def card_count(self) -> int:
        return len(self.card_ids)

    @property
    def mutation_card_count(self) -> int:
        if self.operation.startswith("resuspend"):
            return max(0, len(self.card_ids) - len(self.suspended_card_ids))
        return len(self.suspended_card_ids)

    def summary_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "operation": self.operation,
            "created_at": self.created_at,
            "tag": self.tag,
            "note_count": self.note_count,
            "card_count": self.card_count,
            "mutation_card_count": self.mutation_card_count,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "created_at": self.created_at,
            "model_name": self.model_name,
            "tag": self.tag,
            "note_ids": list(self.note_ids),
            "card_ids": list(self.card_ids),
            "suspended_card_ids": list(self.suspended_card_ids),
            "found_chars": list(self.found_chars),
            "missing_chars": list(self.missing_chars),
        }


@dataclass(frozen=True)
class ActivationPreview:
    requested_chars: tuple[str, ...]
    found_chars: tuple[str, ...]
    missing_chars: tuple[str, ...]
    already_active_chars: tuple[str, ...]
    note_ids: tuple[int, ...]
    card_ids: tuple[int, ...]
    suspended_card_ids: tuple[int, ...]

    @property
    def will_change(self) -> bool:
        return bool(self.suspended_card_ids)


@dataclass(frozen=True)
class ActivationResult:
    preview: ActivationPreview
    snapshot_path: Path | None


@dataclass(frozen=True)
class ResuspendPreview:
    tag: str
    notes: tuple[LiveNoteCards, ...]
    already_suspended_card_ids: tuple[int, ...]
    cards_to_suspend: tuple[int, ...]

    @property
    def found_chars(self) -> tuple[str, ...]:
        return tuple(note.character for note in self.notes)

    @property
    def note_ids(self) -> tuple[int, ...]:
        return tuple(sorted({nid for note in self.notes for nid in note.note_ids}))

    @property
    def card_ids(self) -> tuple[int, ...]:
        return tuple(sorted({cid for note in self.notes for cid in note.card_ids}))

    @property
    def note_ids_to_suspend(self) -> tuple[int, ...]:
        target = set(self.cards_to_suspend)
        return tuple(
            sorted(
                {
                    nid
                    for note in self.notes
                    for nid in note.note_ids
                    if any(cid in target for cid in note.card_ids)
                }
            )
        )

    @property
    def will_change_cards(self) -> bool:
        return bool(self.cards_to_suspend)


@dataclass(frozen=True)
class ResuspendResult:
    preview: ResuspendPreview
    snapshot_path: Path | None


@dataclass(frozen=True)
class SnapshotUndoPreview:
    snapshot_path: Path
    source_operation: str
    tag: str
    found_chars: tuple[str, ...]
    note_ids: tuple[int, ...]
    card_ids: tuple[int, ...]
    already_suspended_card_ids: tuple[int, ...]
    cards_to_suspend: tuple[int, ...]
    cards_to_unsuspend: tuple[int, ...]
    remove_tag: bool
    restore_tag: bool

    @property
    def will_change(self) -> bool:
        return bool(
            self.cards_to_suspend
            or self.cards_to_unsuspend
            or (self.remove_tag and self.note_ids)
            or (self.restore_tag and self.note_ids)
        )

    @property
    def changed_card_count(self) -> int:
        return len(self.cards_to_suspend) + len(self.cards_to_unsuspend)


@dataclass(frozen=True)
class SnapshotUndoResult:
    preview: SnapshotUndoPreview
    snapshot_path: Path | None
    dry_run: bool


class AnkiMutationClient(Protocol):
    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]: ...
    def find_notes_by_tag(self, tag: str) -> dict[str, LiveNoteCards]: ...
    def suspended_card_ids(self, card_ids: list[int]) -> set[int]: ...
    def unsuspend_cards(self, card_ids: list[int]) -> None: ...
    def suspend_cards(self, card_ids: list[int]) -> None: ...
    def add_tags(self, note_ids: list[int], tag: str) -> None: ...
    def remove_tags(self, note_ids: list[int], tag: str) -> None: ...


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return 0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF or 0x20000 <= code <= 0x2A6DF


def normalize_target_characters(raw_chars: list[str]) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    for item in raw_chars:
        for ch in item:
            if _is_cjk(ch) and ch not in seen:
                seen.add(ch)
                ordered.append(ch)
    return ordered


def _write_snapshot(backup_dir: Path, prefix: str, payload: dict[str, Any]) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = backup_dir / f"{prefix}_{stamp}.json"
    counter = 1
    while path.exists():
        path = backup_dir / f"{prefix}_{stamp}_{counter}.json"
        counter += 1
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _int_tuple(raw: Any, field: str, path: Path) -> tuple[int, ...]:
    if not isinstance(raw, list):
        raise SnapshotError(f"Snapshot '{path.name}' field '{field}' must be a list of integers.")
    result: list[int] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, int):
            raise SnapshotError(f"Snapshot '{path.name}' field '{field}' must contain integers.")
        result.append(item)
    return tuple(result)


def _str_tuple(raw: Any, field: str, path: Path) -> tuple[str, ...]:
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        raise SnapshotError(f"Snapshot '{path.name}' field '{field}' must be a list of strings.")
    return tuple(raw)


def load_snapshot(path: Path) -> ActivationSnapshot:
    if not path.exists():
        raise SnapshotError(f"Snapshot not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SnapshotError(f"Could not read snapshot '{path}': {error}") from error
    if not isinstance(data, dict):
        raise SnapshotError(f"Snapshot '{path.name}' must be a JSON object.")

    operation = data.get("operation", "activate_characters")
    if not isinstance(operation, str):
        raise SnapshotError(f"Snapshot '{path.name}' has invalid 'operation'.")

    return ActivationSnapshot(
        path=path,
        filename=path.name,
        operation=operation,
        created_at=str(data.get("created_at", "")),
        model_name=str(data.get("model_name", "")),
        tag=str(data.get("tag", "")),
        note_ids=_int_tuple(data.get("note_ids", []), "note_ids", path),
        card_ids=_int_tuple(data.get("card_ids", []), "card_ids", path),
        suspended_card_ids=_int_tuple(
            data.get("suspended_card_ids", []), "suspended_card_ids", path
        ),
        found_chars=_str_tuple(data.get("found_chars", []), "found_chars", path),
        missing_chars=_str_tuple(data.get("missing_chars", []), "missing_chars", path),
    )


def list_snapshots(backup_dir: Path, *, limit: int | None = None) -> list[ActivationSnapshot]:
    if not backup_dir.exists():
        return []
    snapshots: list[ActivationSnapshot] = []
    for path in sorted(backup_dir.glob("*.json"), reverse=True):
        snapshots.append(load_snapshot(path))
    snapshots.sort(key=lambda item: (item.created_at, item.filename), reverse=True)
    return snapshots[:limit] if limit else snapshots


def resolve_snapshot(backup_dir: Path, identifier: str) -> ActivationSnapshot:
    if identifier == "latest":
        snapshots = list_snapshots(backup_dir)
        if not snapshots:
            raise SnapshotError(f"No snapshots found in {backup_dir}")
        return snapshots[0]
    candidate = Path(identifier)
    if candidate.exists():
        return load_snapshot(candidate)
    direct = backup_dir / identifier
    if direct.exists():
        return load_snapshot(direct)
    if not identifier.endswith(".json"):
        with_ext = backup_dir / f"{identifier}.json"
        if with_ext.exists():
            return load_snapshot(with_ext)
    raise SnapshotError(f"Snapshot not found: {identifier}")


def preview_activation(client: AnkiMutationClient, raw_chars: list[str]) -> ActivationPreview:
    requested = normalize_target_characters(raw_chars)
    found_map = client.find_notes_by_chars(requested)
    found_chars = tuple(ch for ch in requested if ch in found_map)
    missing_chars = tuple(ch for ch in requested if ch not in found_map)
    note_ids = tuple(sorted({nid for ch in found_chars for nid in found_map[ch].note_ids}))
    card_ids = tuple(sorted({cid for ch in found_chars for cid in found_map[ch].card_ids}))
    suspended = client.suspended_card_ids(list(card_ids))
    suspended_tuple = tuple(sorted(suspended))
    already_active = tuple(
        ch for ch in found_chars if not any(cid in suspended for cid in found_map[ch].card_ids)
    )
    return ActivationPreview(
        requested_chars=tuple(requested),
        found_chars=found_chars,
        missing_chars=missing_chars,
        already_active_chars=already_active,
        note_ids=note_ids,
        card_ids=card_ids,
        suspended_card_ids=suspended_tuple,
    )


def activate_characters(
    client: AnkiMutationClient,
    raw_chars: list[str],
    *,
    tag: str,
    backup_dir: Path,
    model_name: str = "Chinese RSH",
    operation: str = "activate_characters",
    dry_run: bool = False,
) -> ActivationResult:
    preview = preview_activation(client, raw_chars)
    if dry_run or not preview.will_change:
        return ActivationResult(preview=preview, snapshot_path=None)

    snapshot_path = _write_snapshot(
        backup_dir,
        "activation_undo",
        {
            "operation": operation,
            "created_at": datetime.now(UTC).isoformat(),
            "model_name": model_name,
            "tag": tag,
            "requested_chars": list(preview.requested_chars),
            "found_chars": list(preview.found_chars),
            "missing_chars": list(preview.missing_chars),
            "note_ids": list(preview.note_ids),
            "card_ids": list(preview.card_ids),
            "suspended_card_ids": list(preview.suspended_card_ids),
        },
    )
    client.unsuspend_cards(list(preview.suspended_card_ids))
    if tag and preview.note_ids:
        client.add_tags(list(preview.note_ids), tag)
    return ActivationResult(preview=preview, snapshot_path=snapshot_path)


def preview_resuspend_by_tag(client: AnkiMutationClient, tag: str) -> ResuspendPreview:
    found_map = client.find_notes_by_tag(tag)
    notes = tuple(found_map[ch] for ch in sorted(found_map))
    all_cards = sorted({cid for note in notes for cid in note.card_ids})
    suspended = client.suspended_card_ids(all_cards)
    to_suspend = tuple(cid for cid in all_cards if cid not in suspended)
    return ResuspendPreview(
        tag=tag,
        notes=notes,
        already_suspended_card_ids=tuple(sorted(suspended)),
        cards_to_suspend=to_suspend,
    )


def resuspend_tagged_cards(
    client: AnkiMutationClient,
    tag: str,
    *,
    backup_dir: Path,
    model_name: str = "Chinese RSH",
    operation: str = "resuspend_tagged_cards",
    remove_tag: bool = False,
    dry_run: bool = False,
) -> ResuspendResult:
    preview = preview_resuspend_by_tag(client, tag)
    will_change = preview.will_change_cards or (remove_tag and bool(preview.note_ids))
    if dry_run or not will_change:
        return ResuspendResult(preview=preview, snapshot_path=None)

    snapshot_path = _write_snapshot(
        backup_dir,
        "resuspend_undo",
        {
            "operation": operation,
            "created_at": datetime.now(UTC).isoformat(),
            "model_name": model_name,
            "tag": tag,
            "found_chars": list(preview.found_chars),
            "missing_chars": [],
            "note_ids": list(preview.note_ids),
            "card_ids": list(preview.card_ids),
            "suspended_card_ids": list(preview.already_suspended_card_ids),
        },
    )
    if preview.cards_to_suspend:
        client.suspend_cards(list(preview.cards_to_suspend))
    if remove_tag and preview.note_ids:
        client.remove_tags(list(preview.note_ids), tag)
    return ResuspendResult(preview=preview, snapshot_path=snapshot_path)


def preview_undo_snapshot(
    client: AnkiMutationClient,
    snapshot: ActivationSnapshot,
    *,
    remove_tag: bool = False,
    restore_tag: bool = False,
) -> SnapshotUndoPreview:
    current_suspended = client.suspended_card_ids(list(snapshot.card_ids))
    target_suspended = set(snapshot.suspended_card_ids)
    to_suspend = tuple(sorted(cid for cid in target_suspended if cid not in current_suspended))
    to_unsuspend = tuple(
        sorted(
            cid
            for cid in snapshot.card_ids
            if cid not in target_suspended and cid in current_suspended
        )
    )
    return SnapshotUndoPreview(
        snapshot_path=snapshot.path,
        source_operation=snapshot.operation,
        tag=snapshot.tag,
        found_chars=snapshot.found_chars,
        note_ids=snapshot.note_ids,
        card_ids=snapshot.card_ids,
        already_suspended_card_ids=tuple(sorted(current_suspended)),
        cards_to_suspend=to_suspend,
        cards_to_unsuspend=to_unsuspend,
        remove_tag=remove_tag and bool(snapshot.tag),
        restore_tag=restore_tag and bool(snapshot.tag),
    )


def undo_activation_snapshot(
    client: AnkiMutationClient,
    snapshot: ActivationSnapshot,
    *,
    backup_dir: Path,
    model_name: str = "Chinese RSH",
    remove_tag: bool = False,
    restore_tag: bool = False,
    keep_tag: bool = False,
    dry_run: bool = False,
) -> SnapshotUndoResult:
    if keep_tag:
        remove_tag = False
        restore_tag = False
    elif not remove_tag and not restore_tag and snapshot.tag:
        if snapshot.operation.startswith("activate"):
            remove_tag = True
        elif snapshot.operation.startswith("resuspend"):
            restore_tag = True
    preview = preview_undo_snapshot(
        client, snapshot, remove_tag=remove_tag, restore_tag=restore_tag
    )
    if dry_run or not preview.will_change:
        return SnapshotUndoResult(preview=preview, snapshot_path=None, dry_run=dry_run)

    snapshot_path = _write_snapshot(
        backup_dir,
        "snapshot_restore_undo",
        {
            "operation": "undo_activation_snapshot",
            "created_at": datetime.now(UTC).isoformat(),
            "model_name": model_name,
            "tag": preview.tag,
            "found_chars": list(preview.found_chars),
            "missing_chars": [],
            "note_ids": list(preview.note_ids),
            "card_ids": list(preview.card_ids),
            "suspended_card_ids": list(preview.already_suspended_card_ids),
        },
    )
    if preview.cards_to_suspend:
        client.suspend_cards(list(preview.cards_to_suspend))
    if preview.cards_to_unsuspend:
        client.unsuspend_cards(list(preview.cards_to_unsuspend))
    if preview.remove_tag and preview.note_ids:
        client.remove_tags(list(preview.note_ids), preview.tag)
    if preview.restore_tag and preview.note_ids:
        client.add_tags(list(preview.note_ids), preview.tag)
    return SnapshotUndoResult(preview=preview, snapshot_path=snapshot_path, dry_run=False)


class NewCardClient(Protocol):
    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]: ...
    def new_card_positions(self, card_ids: list[int]) -> dict[int, int]: ...
    def set_new_card_position(self, card_id: int, position: int) -> None: ...
    def add_tags(self, note_ids: list[int], tag: str) -> None: ...
    def remove_tags(self, note_ids: list[int], tag: str) -> None: ...
    def delete_notes(self, note_ids: list[int]) -> None: ...


class ImportClient(NewCardClient, Protocol):
    def import_package(self, path: Path) -> None: ...


@dataclass(frozen=True)
class StartResult:
    found: bool
    moved_card_ids: tuple[int, ...]
    snapshot_path: Path | None


@dataclass(frozen=True)
class StartUndoResult:
    key: str
    imported: bool
    restored_card_ids: tuple[int, ...]
    reviewed_card_ids: tuple[int, ...]
    deleted_note_ids: tuple[int, ...]
    snapshot_path: Path


def _write_start_snapshot(
    backup_dir: Path,
    key: str,
    *,
    tag: str,
    model_name: str,
    note: LiveNoteCards | None,
    positions: dict[int, int],
) -> Path:
    return _write_snapshot(
        backup_dir,
        "start_undo",
        {
            "operation": "start_new_cards",
            "created_at": datetime.now(UTC).isoformat(),
            "model_name": model_name,
            "tag": tag,
            "found_chars": [key],
            "note_ids": list(note.note_ids) if note else [],
            "card_ids": sorted(positions),
            "previous_positions": {str(card): due for card, due in positions.items()},
            "imported": note is None,
        },
    )


def _move_to_front(
    client: NewCardClient, note: LiveNoteCards, positions: dict[int, int], tag: str
) -> tuple[int, ...]:
    for card_id in sorted(positions):
        client.set_new_card_position(card_id, 0)
    if tag:
        client.add_tags(list(note.note_ids), tag)
    return tuple(sorted(positions))


def activate_new_cards_first(
    client: NewCardClient, key: str, *, tag: str, backup_dir: Path, model_name: str
) -> StartResult:
    """Move a note's new cards to the front of the new queue (position 0), so the
    next study session shows them. Other cards keep their positions."""
    note = client.find_notes_by_chars([key]).get(key)
    if note is None:
        return StartResult(found=False, moved_card_ids=(), snapshot_path=None)
    positions = client.new_card_positions(list(note.card_ids))
    if not positions:
        return StartResult(found=True, moved_card_ids=(), snapshot_path=None)
    snapshot_path = _write_start_snapshot(
        backup_dir, key, tag=tag, model_name=model_name, note=note, positions=positions
    )
    moved = _move_to_front(client, note, positions, tag)
    return StartResult(found=True, moved_card_ids=moved, snapshot_path=snapshot_path)


def import_new_cards_first(
    client: ImportClient, key: str, package: Path, *, tag: str, backup_dir: Path, model_name: str
) -> StartResult:
    """Import the note for ``key`` and move its new cards to the front. The snapshot
    names the imported note as soon as Anki shows it, so undo deletes that note and
    never another one with the same key."""
    snapshot_path = _write_start_snapshot(
        backup_dir, key, tag=tag, model_name=model_name, note=None, positions={}
    )
    try:
        client.import_package(package)
    except BaseException:
        snapshot_path.unlink()
        raise
    note = client.find_notes_by_chars([key]).get(key)
    if note is None:
        raise RuntimeError(f"Anki imported {package} but shows no note for {key!r}.")
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    data.update(note_ids=list(note.note_ids), card_ids=list(note.card_ids))
    snapshot_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    positions = client.new_card_positions(list(note.card_ids))
    if not positions:
        raise RuntimeError(f"Anki imported {package} but shows no new card for {key!r}.")
    moved = _move_to_front(client, note, positions, tag)
    return StartResult(found=True, moved_card_ids=moved, snapshot_path=snapshot_path)


def undo_new_cards_first(
    client: NewCardClient, snapshot_path: Path, *, backup_dir: Path
) -> StartUndoResult:
    """Reverse a start: cards still new go back to their old positions, or an
    imported note is deleted. Reviewed cards are left alone."""
    snapshot = load_snapshot(snapshot_path)
    if snapshot.operation != "start_new_cards":
        raise SnapshotError(f"'{snapshot.filename}' is not a start-learning snapshot.")
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    key = snapshot.found_chars[0] if snapshot.found_chars else ""
    imported = bool(data.get("imported"))
    note_ids, card_ids = snapshot.note_ids, snapshot.card_ids
    previous = {int(card): int(due) for card, due in data["previous_positions"].items()}
    current = client.new_card_positions(list(card_ids))
    reviewed = tuple(card for card in card_ids if card not in current)
    deleted = note_ids if imported and not reviewed else ()
    undo_path = _write_snapshot(
        backup_dir,
        "start_restore",
        {
            "operation": "undo_start_new_cards",
            "created_at": datetime.now(UTC).isoformat(),
            "model_name": snapshot.model_name,
            "undoes": snapshot.filename,
            "found_chars": list(snapshot.found_chars),
            "note_ids": list(note_ids),
            "card_ids": list(card_ids),
            "positions_before_undo": {str(card): due for card, due in current.items()},
            "deleted_note_ids": list(deleted),
        },
    )
    restored: tuple[int, ...] = ()
    if deleted:
        client.delete_notes(list(deleted))
    else:
        restored = tuple(card for card in card_ids if card in current and card in previous)
        for card_id in restored:
            client.set_new_card_position(card_id, previous[card_id])
        if snapshot.tag and note_ids:
            client.remove_tags(list(note_ids), snapshot.tag)
    return StartUndoResult(
        key=key,
        imported=imported,
        restored_card_ids=restored,
        reviewed_card_ids=reviewed,
        deleted_note_ids=deleted,
        snapshot_path=undo_path,
    )


def latest_start_snapshot(backup_dir: Path) -> Path:
    """The newest start-learning snapshot that has not been undone."""
    undone: set[str] = set()
    starts: list[ActivationSnapshot] = []
    for snapshot in list_snapshots(backup_dir):
        if snapshot.operation == "start_new_cards":
            starts.append(snapshot)
        elif snapshot.operation == "undo_start_new_cards":
            undone.add(str(json.loads(snapshot.path.read_text(encoding="utf-8")).get("undoes")))
    for snapshot in starts:
        if snapshot.filename not in undone:
            return snapshot.path
    raise SnapshotError(f"Nothing to undo in {backup_dir}")
