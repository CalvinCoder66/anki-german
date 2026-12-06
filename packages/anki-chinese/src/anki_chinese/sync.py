from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .audio.state import inspect_sentence_audio
from .config import CARDS_DIR
from .notes import load_notes


@dataclass(frozen=True)
class SyncPlan:
    init_needed: bool
    audio_needed: bool
    build_needed: bool
    missing_sentence_audio: int
    stale_sentence_audio: int

    @property
    def up_to_date(self) -> bool:
        return not (self.init_needed or self.audio_needed or self.build_needed)


def _is_newer(source: Path, target: Path) -> bool:
    if not target.exists():
        return True
    if not source.exists():
        return False
    return source.stat().st_mtime > target.stat().st_mtime


def _cards_newer_than(target: Path, cards_dir: Path = CARDS_DIR) -> bool:
    if not target.exists():
        return True
    target_mtime = target.stat().st_mtime
    return any(p.is_file() and p.stat().st_mtime > target_mtime for p in cards_dir.iterdir())


def plan_sync(
    *,
    source_path: Path,
    enriched_path: Path,
    generated_audio_dir: Path,
    audio_manifest_path: Path,
    deck_output_path: Path,
    cards_dir: Path = CARDS_DIR,
) -> SyncPlan:
    init_needed = _is_newer(source_path, enriched_path)
    missing = 0
    stale = 0
    if enriched_path.exists():
        notes = load_notes(enriched_path)
        audio_state = inspect_sentence_audio(
            notes,
            generated_audio_dir=generated_audio_dir,
            manifest_path=audio_manifest_path,
        )
        missing = audio_state.missing_count
        stale = audio_state.stale_count
    audio_needed = missing > 0 or stale > 0
    build_needed = (
        init_needed
        or audio_needed
        or _is_newer(enriched_path, deck_output_path)
        or _cards_newer_than(deck_output_path, cards_dir)
    )
    return SyncPlan(
        init_needed=init_needed,
        audio_needed=audio_needed,
        build_needed=build_needed,
        missing_sentence_audio=missing,
        stale_sentence_audio=stale,
    )
