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

The add-on shows nothing without its helper (tray icon with Stop). Lyrics and words need no Anki; recall and **Start learning** need Anki open, English needs `claude` on PATH. Run it by hand, or once create a hidden Startup shortcut from the repo root in PowerShell so it starts at login:

```bash
uv run anki chinese spotify serve
```

```powershell
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'Spotify lyrics helper.lnk')); $s.TargetPath = "$PWD\.venv\Scripts\pythonw.exe"; $s.Arguments = '-m anki_core.cli chinese spotify serve'; $s.WorkingDirectory = "$PWD"; $s.Save()
```

English is cached per song. Claude translates only the uncached songs of the playing playlist (checked once a day) or a song whose **Translate** button you press in the info box. A line NetEase does not time keeps Spotify's line highlight.

Build and deploy the Spicetify extension from `apps/spotify-addon/` (reloads inside a running Spotify without stopping playback; restarts only if the add-on does not answer):

```bash
cd apps/spotify-addon && npm ci && npm run deploy
```

## Voiced tutor

```bash
sops exec-env secrets.sops.yaml uv run anki chinese tutor serve
```
