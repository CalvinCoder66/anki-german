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

MiniMax generates missing or stale Mandarin sentence clips (`cmn_sentence_*.mp3`). Existing single-character MP3s (`cmn_*.mp3`, `yue_*.mp3`) on disk are preserved during `build`.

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

The add-on shows nothing without its helper (tray icon with Stop). Lyrics and words need no Anki; recall and **Start learning** need Anki open, English needs `claude` on PATH. Run it by hand with `uv run anki spotify serve`, or have Windows start it whenever Spotify starts. It then exits when Spotify closes, re-applies Spicetify after a Spotify update, and logs to `data/cache/spotify_helper.log`.

Once, in an administrator PowerShell at the repo root (it also turns on Windows' record of program starts, which the task's trigger reads):

```bash
uv run anki spotify install
```

The same helper serves German songs; see [German Spotify lyrics](german.md#spotify-lyrics).

English is cached per song. Claude translates only the uncached songs of the playing playlist (checked once a day) or a song whose **Translate** button you press in the info box. A line NetEase does not time keeps Spotify's line highlight.

Build and deploy the Spicetify extension from `apps/spotify-addon/` (reloads inside a running Spotify without stopping playback; restarts only if the add-on does not answer):

```bash
cd apps/spotify-addon && npm ci && npm run deploy
```

### Checking the add-on

Agents verify add-on changes themselves, both ways, before asking for a look:

| Check | What it covers |
| --- | --- |
| `npm run check` (part of `uv run check` and CI) | Unit tests in happy-dom, plus `*.browser.test.ts` in headless Chromium for layout, which happy-dom cannot measure. Each browser test saves a screenshot to look at, in a gitignored `__screenshots__` folder beside it. |
| `uv run anki spotify control selftest` | The same layout checks (`panelLayoutProblems` in `checks.ts`) inside the running Spotify. Other actions (`play`, `word`, `state`, ...) are listed in `ACTIONS` in `control.ts`; `style` measures computed CSS in Spotify, for example `control style '{"selector": ".sl-panel", "props": "width,font-size"}'`. |

## Voiced tutor

```bash
sops exec-env secrets.sops.yaml uv run anki chinese tutor serve
```
