"""Architecture guardrails enforced directly from source ASTs."""

from __future__ import annotations

import ast
import re
from functools import cache
from pathlib import Path

import genanki

import anki_chinese
import anki_core
import anki_german
from anki_chinese.config import DECK_ID, FIELDS, MODEL_ID
from anki_chinese.deck import _build_model, _StableNote
from anki_core.paths import repo_root

MIGRATION_HINT = (
    "Changing Anki identity needs an explicit migration; see docs/architecture.md#anki-identity."
)

PACKAGES = {
    "anki_core": Path(anki_core.__file__).parent,
    "anki_chinese": Path(anki_chinese.__file__).parent,
    "anki_german": Path(anki_german.__file__).parent,
}


@cache
def _modules() -> dict[str, Path]:
    modules: dict[str, Path] = {}
    for pkg_name, pkg_dir in PACKAGES.items():
        for path in pkg_dir.rglob("*.py"):
            parts = [pkg_name, *path.relative_to(pkg_dir).with_suffix("").parts]
            if parts[-1] == "__init__":
                parts.pop()
            modules[".".join(parts)] = path
    return modules


@cache
def _imports(module: str) -> frozenset[tuple[str, str | None]]:
    path = _modules()[module]
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    found: set[tuple[str, str | None]] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update((alias.name, None) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = package.split(".")[: len(package.split(".")) - node.level + 1]
                base = ".".join([*anchor, base] if base else anchor)
            for alias in node.names:
                submodule = f"{base}.{alias.name}"
                if submodule in _modules():
                    found.add((submodule, None))
                else:
                    found.add((base, alias.name))
    return frozenset(found)


def _imported_modules(module: str) -> set[str]:
    return {name for name, _ in _imports(module)}


def _closure(*roots: str) -> set[str]:
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        module = stack.pop()
        if module in seen:
            continue
        seen.add(module)
        stack.extend(m for m in _imported_modules(module) if m in _modules())
    return seen


def test_anki_chinese_identity_is_pinned() -> None:
    model = _build_model()
    assert model.model_id == MODEL_ID == 1_704_328_571, MIGRATION_HINT
    assert DECK_ID == 1_704_328_572, MIGRATION_HINT
    assert (
        [field["name"] for field in model.fields]
        == FIELDS
        == [
            "Hanzi",
            "Meaning",
            "Pinyin",
            "Jyutping",
            "MandarinAudio",
            "CantoneseAudio",
            "StrokeOrder",
            "HeisigNum",
            "Lesson",
            "Story",
            "SentenceAudio",
            "Sentence",
            "SentencePinyin",
            "SentenceEnglish",
        ]
    ), MIGRATION_HINT


def test_anki_german_identity_is_pinned() -> None:
    from anki_german.config import DECK_ID as DE_DECK_ID
    from anki_german.config import MODEL_ID as DE_MODEL_ID

    assert DE_MODEL_ID == 1_946_215_803
    assert DE_DECK_ID == 1_946_215_804


def test_note_guid_depends_only_on_hanzi() -> None:
    model = _build_model()
    first = _StableNote(hanzi="水", model=model, fields=["水", *[""] * (len(FIELDS) - 1)])
    edited = _StableNote(hanzi="水", model=model, fields=["水", "water", *[""] * (len(FIELDS) - 2)])
    assert first.guid == edited.guid == genanki.guid_for("chinese-rsh", "水"), MIGRATION_HINT
    assert first.guid == "+(L;_ZFC<", MIGRATION_HINT


def test_anki_transport_stays_in_anki_core() -> None:
    offenders = [
        module
        for module in _modules()
        if not module.startswith("anki_core")
        and (
            any(m == "anki" or m.startswith("anki.") for m in _imported_modules(module))
            or ":8765" in _modules()[module].read_text(encoding="utf-8")
        )
    ]
    assert not offenders, f"Keep Anki/AnkiConnect transport in anki_core: {offenders}"


def test_doctor_is_read_only() -> None:
    doctor = "anki_chinese.cli.doctor"
    tree = ast.parse(_modules()[doctor].read_text(encoding="utf-8"))
    forbidden_attrs = {"write_text", "write_bytes", "mkdir", "unlink", "rmdir", "touch", "dump"}
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in forbidden_attrs:
            offenders.append(f".{node.attr}")
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "open":
            offenders.append("open()")
    assert not offenders, f"`doctor` must stay read-only: {offenders}"


SONG_PLANNING_ALLOWED = {
    "__future__",
    "collections",
    "dataclasses",
    "pathlib",
    "re",
    "anki_chinese.songs.analysis",
    "anki_chinese.songs.lyrics",
}


def test_song_planning_imports_only_allowlisted_modules() -> None:
    reachable = _closure("anki_chinese.songs.analysis", "anki_chinese.songs.lyrics")
    offenders = sorted(
        f"{module} -> {imported}"
        for module in reachable
        for imported in _imported_modules(module)
        if imported not in SONG_PLANNING_ALLOWED
    )
    assert not offenders, f"Song planning must stay offline and deterministic: {offenders}"


def _top_level_imports(module: str) -> set[str]:
    path = _modules()[module]
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


def test_cli_entrypoints_keep_heavy_imports_lazy() -> None:
    heavy = {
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
    entrypoints = ("anki_core.cli", "anki_chinese.cli.app", "anki_german.cli")
    offenders = [
        f"{mod} -> {sorted(_top_level_imports(mod) & heavy)}"
        for mod in entrypoints
        if _top_level_imports(mod) & heavy
    ]
    assert not offenders, f"CLI entrypoints must lazy-import heavy deps: {offenders}"


def test_markdown_links_resolve() -> None:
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
            if not path_part:
                continue
            resolved = (md.parent / path_part).resolve()
            if not resolved.exists():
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
    missing_paths: list[str] = []
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        for token in code_re.findall(text):
            if not token.startswith(tracked_prefixes) or "*" in token or "<" in token:
                continue
            path_part = token.split("#", 1)[0].rstrip("/")
            if not (root / path_part).exists():
                missing_paths.append(f"{md.relative_to(root)} -> `{token}`")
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
