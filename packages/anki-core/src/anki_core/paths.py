from __future__ import annotations

from functools import cache
from pathlib import Path


@cache
def repo_root(start: Path | None = None) -> Path:
    anchor = (start or Path(__file__)).resolve()
    current = anchor if anchor.is_dir() else anchor.parent
    for candidate in (current, *current.parents):
        pyproject = candidate / "pyproject.toml"
        if pyproject.exists() and "[tool.uv.workspace]" in pyproject.read_text(encoding="utf-8"):
            return candidate
    raise RuntimeError(f"Could not locate uv workspace root from {anchor}")
