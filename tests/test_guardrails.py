"""Repository guardrails not covered by Ruff TID251."""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

from anki_chinese.cli.doctor import run_doctor
from anki_core.ankiconnect import AnkiConnectClient, AnkiConnectError
from anki_core.paths import repo_root

HEAVY_CLI_IMPORTS = {
    "spacy",
    "wordfreq",
    "simplemma",
    "anki",
    "genanki",
    "ToJyutping",
    "pypinyin",
    "rjieba",
    "PIL",
}

SONG_PLANNING_ALLOWED = {
    "__future__",
    "collections",
    "dataclasses",
    "pathlib",
    "re",
    "anki_chinese.songs.analysis",
    "anki_chinese.songs.lyrics",
}


def test_cli_entrypoints_keep_heavy_imports_lazy() -> None:
    code = (
        "import sys, anki_core.cli, anki_chinese.cli.app, anki_german.cli; "
        f"loaded = sorted(set(sys.modules) & set({sorted(HEAVY_CLI_IMPORTS)!r})); "
        "assert not loaded, f'Heavy modules loaded on CLI import: {loaded}'"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr or result.stdout


def test_ankiconnect_port_stays_in_anki_core() -> None:
    root = repo_root()
    offenders = [
        str(p.relative_to(root))
        for pkg in ("anki-chinese", "anki-german")
        for p in (root / "packages" / pkg / "src").rglob("*.py")
        if ":8765" in p.read_text(encoding="utf-8")
    ]
    assert not offenders, f"Keep AnkiConnect port references in anki-core: {offenders}"


def test_song_planning_stays_offline_and_deterministic() -> None:
    root = repo_root()
    songs_dir = root / "packages" / "anki-chinese" / "src" / "anki_chinese" / "songs"
    offenders: list[str] = []
    for name in ("analysis.py", "lyrics.py"):
        tree = ast.parse((songs_dir / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name not in SONG_PLANNING_ALLOWED:
                        offenders.append(f"{name} -> {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if node.level:
                    mod = f"anki_chinese.songs.{mod}" if mod else "anki_chinese.songs"
                if mod not in SONG_PLANNING_ALLOWED:
                    offenders.append(f"{name} -> {mod}")
    assert not offenders, f"Song planning must stay offline and deterministic: {offenders}"


def test_doctor_is_read_only(tmp_path: Path, runtime_factory, monkeypatch) -> None:
    runtime = runtime_factory()
    monkeypatch.setattr(
        AnkiConnectClient,
        "version",
        lambda self: (_ for _ in ()).throw(AnkiConnectError("offline")),
    )
    before = {
        p.relative_to(tmp_path): p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file()
    }
    run_doctor(runtime, check_anki=True)
    after = {
        p.relative_to(tmp_path): p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file()
    }
    assert before == after


def test_markdown_links_and_html_guardrails() -> None:
    root = repo_root()
    md_files = [
        root / "README.md",
        root / "AGENTS.md",
        *sorted((root / "docs").rglob("*.md")),
        *sorted((root / ".agents" / "skills").rglob("*.md")),
        *sorted((root / ".github").rglob("*.md")),
    ]
    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    broken: list[str] = []
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        for target in link_re.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path_part = target.split("#", 1)[0]
            if path_part and not (md.parent / path_part).resolve().exists():
                broken.append(f"{md.relative_to(root)} -> {target}")
    assert not broken, f"Broken markdown links: {broken}"

    tracked_prefixes = (
        "packages/",
        "apps/",
        "tests/",
        "docs/",
        "data/chinese/source/",
        "data/german/source/",
    )
    code_re = re.compile(r"`([^`\s]+)`")
    missing_paths = [
        f"{md.relative_to(root)} -> `{token}`"
        for md in md_files
        for token in code_re.findall(md.read_text(encoding="utf-8"))
        if token.startswith(tracked_prefixes)
        and "*" not in token
        and "<" not in token
        and not (root / token.split("#", 1)[0].rstrip("/")).exists()
    ]
    assert not missing_paths, f"Missing backticked repo paths: {missing_paths}"

    inline_html_re = re.compile(r"<(?:svg|style)\b", re.IGNORECASE)
    inline_offenders = [
        str(md.relative_to(root))
        for md in md_files
        if inline_html_re.search(md.read_text(encoding="utf-8"))
    ]
    assert not inline_offenders, (
        f"Move inline <svg>/<style> to standalone .svg files for GitHub rendering: {inline_offenders}"
    )
