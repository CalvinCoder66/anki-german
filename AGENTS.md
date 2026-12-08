# Agent instructions

Python 3.13 `uv` workspace for Chinese and German Anki decks, shared sync/TTS (`anki-core`), and the Spotify lyrics extension (`apps/spotify-addon`).

Checks: `uv run check` (runs ruff, ty, pytest, song verification, and Spotify add-on checks).

| Task | Owner |
| --- | --- |
| Setup / start | [README](README.md#start) |
| Architecture, sync, secrets, Anki IDs | [Architecture](docs/architecture.md) |
| Chinese workflows | [Chinese deck](docs/chinese.md) |
| German deck | [German deck](docs/german.md) |
| Checking Spotify add-on changes | [Checking the add-on](docs/chinese.md#checking-the-add-on) |
| Lyric curation policy | [Study target policy](docs/decisions/study-target-policy.md) |

## Guardrails

[`tests/test_guardrails.py`](tests/test_guardrails.py) enforces these from source ASTs and markdown files:

- Change Chinese `MODEL_ID`, `DECK_ID`, 14-field order, or GUID behavior only with an explicit migration.
- Keep AnkiConnect and headless AnkiWeb (`anki`) transport inside `packages/anki-core/`.
- `doctor` is strictly read-only; `--check-anki` only probes `version()`.
- Runtime song planning in `anki_chinese.songs` stays deterministic and offline.
- Markdown links and backticked repository paths in root and `docs/` must resolve.
