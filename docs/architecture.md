# Architecture

![Anki workspace packages and sync flow](architecture.svg)

## Packages

| Path | Owns |
| --- | --- |
| `packages/anki-core` | Unified `anki` CLI, `check` runner, headless AnkiWeb sync, AnkiConnect, activation snapshots, MiniMax TTS, `claude` runner, Spotify helper server (`anki spotify`) |
| `packages/anki-chinese` | Chinese RSH deck builder, song planner, voiced tutor, Chinese Spotify lyrics |
| `packages/anki-german` | German Tatoeba/CEFR deck, idioms, topic decks, German Spotify lyrics |
| `apps/spotify-addon` | Spicetify extension (Biome, Vitest, esbuild) |

## Sync

AnkiWeb is the single source of truth across phone and desktop.

- When Anki Desktop is open, `AnkiState` reads and mutates via AnkiConnect (`127.0.0.1:8765`).
- When Anki Desktop is closed, `AnkiState` syncs a local shadow collection (`data/cache/anki/collection.anki2`) from AnkiWeb using the headless `anki` Python library (`anki.collection.Collection`) so agents, `tutor`, `songs`, and Spotify always read fresh mobile review state.

## Secrets

Encrypted in `secrets.sops.yaml` and injected with `sops exec-env secrets.sops.yaml <command>`:

| Variable | Used by | Purpose |
| --- | --- | --- |
| `MINIMAX_API_KEY` | `anki_core.minimax` | Mandarin sentence audio, tutor streaming, German lyric pronunciation |
| `MINIMAX_GERMAN_VOICE_ID` | `anki_german.spotify` | Optional German voice (default `German_FriendlyMan`) |
| `ANKIWEB_USERNAME` | `anki_core.anki_sync` | Headless AnkiWeb sync when Desktop is closed |
| `ANKIWEB_PASSWORD` | `anki_core.anki_sync` | Headless AnkiWeb sync when Desktop is closed |
| `ANKIWEB_ENDPOINT` | `anki_core.anki_sync` | Optional custom Anki sync server URL |
| `ANKICONNECT_API_KEY` | `anki_core.ankiconnect` | Optional AnkiConnect key when Desktop is open |

## Anki identity

Pinned IDs enforced by `tests/test_guardrails.py` (never change without a migration):

- Chinese RSH (`packages/anki-chinese/src/anki_chinese/config.py`): `MODEL_ID = 1_704_328_571`, `DECK_ID = 1_704_328_572`, `GUID = genanki.guid_for("chinese-rsh", hanzi)`, 14 fields (`Hanzi` through `SentenceEnglish`).
- German (`packages/anki-german/src/anki_german/config.py`): `MODEL_ID = 1_946_215_803`, `DECK_ID = 1_946_215_804`.
