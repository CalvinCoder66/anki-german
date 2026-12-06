from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from .paths import repo_root


def _run(cmd: list[str], *, cwd: Path) -> None:
    print(f"==> {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, cwd=cwd)
    if result.returncode != 0:
        sys.exit(result.returncode)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    python_only = "--python-only" in args
    root = repo_root()
    py = sys.executable

    _run([py, "-m", "ruff", "check"], cwd=root)
    _run([py, "-m", "ruff", "format", "--check"], cwd=root)
    _run([py, "-m", "ty", "check"], cwd=root)
    _run([py, "-m", "pytest", "-q"], cwd=root)
    _run([py, "-m", "anki_core.cli", "chinese", "songs", "verify"], cwd=root)
    _run([py, "-m", "anki_core.cli", "--help"], cwd=root)

    if not python_only:
        addon_dir = root / "apps" / "spotify-addon"
        npm = shutil.which("npm")
        if npm and (addon_dir / "node_modules").exists():
            _run([npm, "run", "check"], cwd=addon_dir)


if __name__ == "__main__":
    main()
