# Anki Decks

Python 3.13 `uv` workspace for building and studying Chinese and German Anki decks, with headless AnkiWeb sync, MiniMax TTS, a voiced Chinese tutor, and a Spicetify Spotify lyrics extension.

## Start

```bash
uv sync --all-packages --group dev
uv run anki --help
uv run check
```

## Guides

- [Architecture](docs/architecture.md) — workspace packages, AnkiWeb/Desktop sync flow, secrets, pinned Anki IDs
- [Chinese deck](docs/chinese.md) — cards, MiniMax audio, songs, Spotify lyrics, voiced tutor
- [German deck](docs/german.md) — Tatoeba CEFR deck, idioms, topic decks
