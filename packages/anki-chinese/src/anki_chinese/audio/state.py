from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from anki_core.minimax import MiniMaxSettings

from .files import expected_sentence_audio_tag, is_valid_audio_tag

if TYPE_CHECKING:
    from ..notes import CharacterNote


def _profile_hash(profile: dict[str, Any]) -> str:
    payload = json.dumps(profile, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


@dataclass(frozen=True)
class SentenceAudioState:
    total_sentences: int
    missing_count: int
    stale_count: int

    @property
    def needs_generation(self) -> bool:
        return self.missing_count > 0 or self.stale_count > 0


class AudioManifest:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._entries: dict[str, dict[str, Any]] = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                entries = data.get("entries", data)
                if isinstance(entries, dict):
                    self._entries = {k: v for k, v in entries.items() if isinstance(v, dict)}
            except (OSError, json.JSONDecodeError):
                pass

    def record(self, filename: str, settings: MiniMaxSettings) -> None:
        profile = settings.profile_dict()
        self._entries[filename] = {
            "profile_hash": _profile_hash(profile),
            "provider": "minimax",
            "model": settings.model,
            "voice": settings.mandarin_voice_id,
            "updated_at": datetime.now(UTC).isoformat(),
        }

    def is_current(self, filename: str, settings: MiniMaxSettings) -> bool:
        entry = self._entries.get(filename)
        if not entry:
            return True
        return entry.get("profile_hash") == _profile_hash(settings.profile_dict())

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 2, "entries": self._entries}
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def inspect_sentence_audio(
    notes: list[CharacterNote],
    *,
    generated_audio_dir: Path,
    manifest_path: Path,
    settings: MiniMaxSettings | None = None,
) -> SentenceAudioState:
    active = settings or MiniMaxSettings.from_env()
    manifest = AudioManifest(manifest_path)
    total = 0
    missing = 0
    stale = 0
    for note in notes:
        tag = expected_sentence_audio_tag(note)
        if not tag:
            continue
        total += 1
        if note.sentence_audio != tag or not is_valid_audio_tag(tag, generated_audio_dir):
            missing += 1
            continue
        filename = tag[7:-1]
        if not manifest.is_current(filename, active):
            stale += 1
    return SentenceAudioState(total_sentences=total, missing_count=missing, stale_count=stale)
