"""The `claude` CLI as a plain text model: no tools, MCP servers, settings or slash commands."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def isolated_command(model: str, prompt_file: Path, *extra: str) -> list[str]:
    claude = shutil.which("claude")
    if claude is None:
        raise RuntimeError("claude CLI not found on PATH")
    return [
        claude, "-p", "--model", model, "--tools", "",
        "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
        "--system-prompt-file", str(prompt_file), *extra,
    ]  # fmt: skip


def environment() -> dict[str, str]:
    return {**os.environ, "MAX_THINKING_TOKENS": "0"}
