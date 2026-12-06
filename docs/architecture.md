# Architecture

<svg viewBox="0 0 760 230" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Anki workspace packages and sync flow">
  <style>
    text { font-family: ui-sans-serif, system-ui, sans-serif; font-size: 12px; fill: #1f2937; }
    .title { font-weight: 600; font-size: 13px; }
    .muted { fill: #6b7280; font-size: 11px; }
    .box { fill: #f9fafb; stroke: #d1d5db; stroke-width: 1.2; rx: 6; }
    .accent { fill: #eff6ff; stroke: #3b82f6; stroke-width: 1.2; rx: 6; }
  </style>
  <rect x="10" y="10" width="230" height="92" class="box" />
  <text x="22" y="30" class="title">packages/anki-chinese</text>
  <text x="22" y="50">• RSH deck + MiniMax sentences</text>
  <text x="22" y="68">• Songs, Spotify helper, tutor</text>
  <text x="22" y="86" class="muted">data/chinese/ • pypinyin, ToJyutping, rjieba</text>

  <rect x="260" y="10" width="230" height="92" class="box" />
  <text x="272" y="30" class="title">packages/anki-german</text>
  <text x="272" y="50">• Tatoeba CEFR-graded deck</text>
  <text x="272" y="68">• Idioms, Präludium, topic decks</text>
  <text x="272" y="86" class="muted">data/german/ • spacy, simplemma, wordfreq</text>

  <rect x="510" y="10" width="240" height="92" class="box" />
  <text x="522" y="30" class="title">apps/spotify-addon</text>
  <text x="522" y="50">• Spicetify TypeScript extension</text>
  <text x="522" y="68">• Simplified lyrics + recall panel</text>
  <text x="522" y="86" class="muted">Talks to helper on 127.0.0.1:8791</text>

  <rect x="10" y="124" width="740" height="96" class="accent" />
  <text x="22" y="144" class="title">packages/anki-core (shared CLI: `anki`, checks: `check`)</text>
  <text x="22" y="164">• AnkiState: uses AnkiConnect (127.0.0.1:8765) when Desktop is open, else headless AnkiWeb shadow DB</text>
  <text x="22" y="182">• Sync flow: Phone ↔ AnkiWeb (source of truth) ↔ data/cache/anki/collection.anki2</text>
  <text x="22" y="200">• Snapshot-backed activation/undo, MiniMax TTS + SSE streaming, isolated `claude -p` runner</text>
</svg>

## Packages

| Path | Owns |
| --- | --- |
| `packages/anki-core` | Unified `anki` CLI, `check` runner, headless AnkiWeb sync, AnkiConnect, activation snapshots, MiniMax TTS, `claude` runner |
| `packages/anki-chinese` | Chinese RSH deck builder, song planner, voiced tutor, Spotify helper |
| `packages/anki-german` | German Tatoeba/CEFR deck, idioms, and topic decks |
| `apps/spotify-addon` | Spicetify extension (Biome, Vitest, esbuild) |

## Sync

AnkiWeb is the single source of truth across phone and desktop.

- When Anki Desktop is open, `AnkiState` reads and mutates via AnkiConnect (`127.0.0.1:8765`).
- When Anki Desktop is closed, `AnkiState` syncs a local shadow collection (`data/cache/anki/collection.anki2`) from AnkiWeb using the headless `anki` Python library (`anki.collection.Collection`) so agents, `tutor`, `songs`, and Spotify always read fresh mobile review state.

## Secrets

Encrypted in `secrets.sops.yaml` and injected with `sops exec-env secrets.sops.yaml <command>`:

| Variable | Used by | Purpose |
| --- | --- | --- |
| `MINIMAX_API_KEY` | `anki_core.minimax` | Mandarin sentence audio and tutor streaming |
| `ANKIWEB_USERNAME` | `anki_core.anki_sync` | Headless AnkiWeb sync when Desktop is closed |
| `ANKIWEB_PASSWORD` | `anki_core.anki_sync` | Headless AnkiWeb sync when Desktop is closed |
| `ANKIWEB_ENDPOINT` | `anki_core.anki_sync` | Optional custom Anki sync server URL |
| `ANKICONNECT_API_KEY` | `anki_core.ankiconnect` | Optional AnkiConnect key when Desktop is open |

## Anki identity

Pinned IDs enforced by `tests/test_guardrails.py` (never change without a migration):

- Chinese RSH (`packages/anki-chinese/src/anki_chinese/config.py`): `MODEL_ID = 1_704_328_571`, `DECK_ID = 1_704_328_572`, `GUID = genanki.guid_for("chinese-rsh", hanzi)`, 14 fields (`Hanzi` through `SentenceEnglish`).
- German (`packages/anki-german/src/anki_german/config.py`): `MODEL_ID = 1_946_215_803`, `DECK_ID = 1_946_215_804`.
