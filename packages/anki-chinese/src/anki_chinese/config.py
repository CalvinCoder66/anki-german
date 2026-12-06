from __future__ import annotations

from pathlib import Path

from anki_core.paths import repo_root

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = repo_root(PACKAGE_DIR)
CARDS_DIR = PACKAGE_DIR / "cards"

DATA_DIR = PROJECT_ROOT / "data" / "chinese"
SOURCE_DATA_DIR = DATA_DIR / "source"
REFERENCE_DATA_DIR = DATA_DIR / "reference"
STATE_DATA_DIR = DATA_DIR / "state"
BUILD_DATA_DIR = DATA_DIR / "build"
SONG_DATA_DIR = DATA_DIR / "songs"
SPOTIFY_LYRICS_DIR = BUILD_DATA_DIR / "spotify_lyrics"
BUILD_AUDIO_DIR = BUILD_DATA_DIR / "audio"
ANKI_BACKUP_DIR = BUILD_DATA_DIR / "anki_backups"
GENERATED_AUDIO_DIR = BUILD_AUDIO_DIR / "generated"
DECK_OUTPUT_DIR = BUILD_DATA_DIR / "decks"

CANONICAL_SOURCE_PATH = SOURCE_DATA_DIR / "characters.json"
ENRICHED_PATH = STATE_DATA_DIR / "enriched.json"
AUDIO_MANIFEST_PATH = STATE_DATA_DIR / "audio_manifest.json"
SONG_LYRICS_DIR = SONG_DATA_DIR / "lyrics"
CEDICT_PATH = REFERENCE_DATA_DIR / "cedict_1_0_ts_utf-8_mdbg.txt"

# Pinned genanki IDs — changing these makes Anki treat rebuilds as a brand new deck/model.
MODEL_ID = 1_704_328_571
DECK_ID = 1_704_328_572

DECK_NAME = "Chinese"
MODEL_NAME = "Chinese RSH"
RECOGNITION_TEMPLATE = "Recognition"
LISTENING_TEMPLATE = "Listening"

FIELDS = [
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
