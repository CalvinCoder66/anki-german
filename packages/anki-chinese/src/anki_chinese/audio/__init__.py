from __future__ import annotations

from anki_core.minimax import MiniMaxClient, MiniMaxSettings, TTSConfigurationError, TTSError

from .files import (
    audio_tasks_for_note,
    collect_orphaned_audio,
    expected_cantonese_audio_tag,
    expected_mandarin_audio_tag,
    expected_sentence_audio_tag,
    is_valid_audio_file,
    is_valid_audio_tag,
    mandarin_audio_filename,
    preview_mandarin_filename,
    remove_orphaned_audio,
    sentence_audio_filename,
)

__all__ = [
    "MiniMaxClient",
    "MiniMaxSettings",
    "TTSConfigurationError",
    "TTSError",
    "audio_tasks_for_note",
    "collect_orphaned_audio",
    "expected_cantonese_audio_tag",
    "expected_mandarin_audio_tag",
    "expected_sentence_audio_tag",
    "is_valid_audio_file",
    "is_valid_audio_tag",
    "mandarin_audio_filename",
    "preview_mandarin_filename",
    "remove_orphaned_audio",
    "sentence_audio_filename",
]
