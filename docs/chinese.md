# Chinese deck

Run `uv run anki chinese <command> --help` for full options.

## Cards and rebuilds

Edit canonical card content in `data/chinese/source/characters.json` via `card`, then rebuild:

```bash
uv run anki chinese card show 水
uv run anki chinese card set 水 --meaning "water"
uv run anki chinese sync
```

Card HTML/CSS templates live in `packages/anki-chinese/src/anki_chinese/cards/`. After editing templates, run `uv run anki chinese build`.

## Audio

MiniMax generates missing or stale Mandarin sentence clips (`cmn_sentence_*.mp3`). Existing single-character MP3s (`cmn_*.mp3`, `yue_*.mp3`) on disk are preserved during `init` and `build`.

```bash
sops exec-env secrets.sops.yaml uv run anki chinese audio
uv run anki chinese audio-clean --apply
```

## Songs and live activation

Read-only analysis works with Anki Desktop open (AnkiConnect) or closed (headless AnkiWeb sync). Live mutations write an undo snapshot under `data/chinese/build/anki_backups/` first. Lyric curation rules live in [Study target policy](decisions/study-target-policy.md).

```bash
uv run anki chinese songs verify
uv run anki chinese songs next
uv run anki chinese songs learn "泡沫" --dry-run
uv run anki chinese songs learn "泡沫" --confirm
uv run anki chinese activate undo latest --confirm
```

## Spotify lyrics

```bash
uv run anki spotify serve
```

The same helper serves German songs; see [German Spotify lyrics](german.md#spotify-lyrics).

Build and deploy the Spicetify extension from `apps/spotify-addon/` (reloads inside a running Spotify without stopping playback; restarts only if the add-on does not answer):

```bash
cd apps/spotify-addon && npm ci && npm run deploy
```

## Voiced tutor

```bash
sops exec-env secrets.sops.yaml uv run anki chinese tutor serve
```
