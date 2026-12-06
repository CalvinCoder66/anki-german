from __future__ import annotations

from pathlib import Path

import pytest

from anki_core.minimax import MiniMaxClient, TTSConfigurationError


def test_synthesize_skips_existing_file(tmp_path: Path) -> None:
    out = tmp_path / "clip.mp3"
    out.write_bytes(b"existing-mp3")
    client = MiniMaxClient()
    assert client.synthesize_to_file(text="你好", output_path=out) == out
    assert out.read_bytes() == b"existing-mp3"


def test_missing_api_key_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    client = MiniMaxClient()
    with pytest.raises(TTSConfigurationError):
        client.synthesize_to_file(text="你好", output_path=tmp_path / "new.mp3")
