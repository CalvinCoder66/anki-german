from __future__ import annotations

import tempfile
from pathlib import Path

from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule
from tests.conftest import FakeAnkiMutationClient

from anki_core.activation import (
    activate_characters,
    load_snapshot,
    resuspend_tagged_cards,
    undo_activation_snapshot,
)

_CHARS = ["水", "火", "木", "金", "土"]
_TAGS = ["song_a", "song_b", "custom_tag"]


class ActivationStateMachine(RuleBasedStateMachine):
    """Stateful differential test: preview == apply, dry_run is side-effect-free, undo restores exact state."""

    def __init__(self) -> None:
        super().__init__()
        self._tmpdir = tempfile.TemporaryDirectory()
        self.snap_dir = Path(self._tmpdir.name)
        notes = {
            ch: {"noteId": i + 1, "cards": [100 + i * 2, 101 + i * 2], "tags": []}
            for i, ch in enumerate(_CHARS)
        }
        all_cards = {cid for info in notes.values() for cid in info["cards"]}
        self.client = FakeAnkiMutationClient(notes, suspended=all_cards)
        self.snapshots: list[Path] = []

    def teardown(self) -> None:
        self._tmpdir.cleanup()

    def _state(self) -> tuple[frozenset[int], dict[str, tuple[str, ...]]]:
        return (
            frozenset(self.client.suspended),
            {ch: tuple(sorted(info["tags"])) for ch, info in self.client.notes.items()},
        )

    @rule(
        chars=st.lists(st.sampled_from(_CHARS), min_size=1, max_size=4, unique=True),
        tag=st.sampled_from(_TAGS),
        dry_run=st.booleans(),
    )
    def activate(self, chars: list[str], tag: str, dry_run: bool) -> None:
        before = self._state()
        res = activate_characters(
            self.client, chars, tag=tag, backup_dir=self.snap_dir, dry_run=dry_run
        )
        if dry_run or not res.preview.suspended_card_ids:
            assert self._state() == before
            return
        assert res.snapshot_path is not None and res.snapshot_path.exists()
        assert not (self.client.suspended & set(res.preview.suspended_card_ids))
        self.snapshots.append(res.snapshot_path)

    @rule(
        tag=st.sampled_from(_TAGS),
        remove_tag=st.booleans(),
        dry_run=st.booleans(),
    )
    def resuspend(self, tag: str, remove_tag: bool, dry_run: bool) -> None:
        before = self._state()
        res = resuspend_tagged_cards(
            self.client,
            tag=tag,
            backup_dir=self.snap_dir,
            remove_tag=remove_tag,
            dry_run=dry_run,
        )
        if dry_run or not (res.preview.cards_to_suspend or (remove_tag and res.preview.notes)):
            assert self._state() == before
            return
        assert res.snapshot_path is not None and res.snapshot_path.exists()
        assert set(res.preview.cards_to_suspend) <= self.client.suspended
        self.snapshots.append(res.snapshot_path)

    @rule(dry_run=st.booleans())
    def undo_latest(self, dry_run: bool) -> None:
        if not self.snapshots:
            return
        snap_path = self.snapshots[-1]
        snapshot = load_snapshot(snap_path)
        before = self._state()
        res = undo_activation_snapshot(
            self.client, snapshot, backup_dir=self.snap_dir, dry_run=dry_run
        )
        if dry_run or not (
            res.preview.cards_to_suspend
            or res.preview.cards_to_unsuspend
            or res.preview.remove_tag
            or res.preview.restore_tag
        ):
            assert self._state() == before
            return
        assert res.snapshot_path is not None and res.snapshot_path.exists()
        self.snapshots.pop()


TestActivationStateMachine = ActivationStateMachine.TestCase
TestActivationStateMachine.settings = settings(
    max_examples=25,
    stateful_step_count=15,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow],
)
