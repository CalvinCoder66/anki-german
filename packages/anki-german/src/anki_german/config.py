"""Paths, Anki identity, and level scale for the German deck.

MODEL_ID and DECK_ID are random integers generated once. Changing them after the
first import makes Anki treat the next import as a new deck and note type.
"""

import zlib
from pathlib import Path

from anki_core.paths import repo_root

PROJECT_ROOT = repo_root(Path(__file__))
CARDS_DIR = Path(__file__).resolve().parent / "cards"

DATA_DIR = PROJECT_ROOT / "data" / "german"
TATOEBA_DIR = DATA_DIR / "reference" / "tatoeba"
GOETHE_DIR = DATA_DIR / "reference" / "goethe"
# Hand corrections from reviewing cards: dropped sentences, fixed translations,
# and meanings that Wiktionary lacks or gets wrong for the deck.
CORRECTIONS_PATH = DATA_DIR / "source" / "german_corrections.json"
IDIOMS_PATH = DATA_DIR / "source" / "german_idioms.json"
# B2+ words met in the Frieren – Präludium preview, with new example sentences.
PRAELUDIUM_PATH = DATA_DIR / "source" / "german_praeludium.json"
# One file per topic deck (attack/defence, ...): `anki-german topic NAME`.
TOPICS_DIR = DATA_DIR / "source" / "topics"
# Words started from the Spotify lyrics view: `anki german build` keeps a card for each.
WANTED_PATH = DATA_DIR / "state" / "german_wanted.json"
SENTENCES_PATH = DATA_DIR / "state" / "german_sentences.jsonl"
# Snapshots that undo a Spotify "start learning" (`anki german undo-start`).
BACKUP_DIR = DATA_DIR / "build" / "anki_backups"
SPOTIFY_DIR = DATA_DIR / "build" / "spotify"
DECKS_DIR = DATA_DIR / "build" / "decks"
DECK_OUTPUT_PATH = DECKS_DIR / "german_tatoeba.apkg"

TATOEBA_FILES = {
    "deu_sentences.tsv.bz2": "https://downloads.tatoeba.org/exports/per_language/deu/deu_sentences.tsv.bz2",
    "eng_sentences.tsv.bz2": "https://downloads.tatoeba.org/exports/per_language/eng/eng_sentences.tsv.bz2",
    "deu-eng_links.tsv.bz2": "https://downloads.tatoeba.org/exports/per_language/deu/deu-eng_links.tsv.bz2",
}
# English Wiktionary's German entries, extracted by kaikki.org (CC BY-SA). The
# 100 MB download is reduced to a small word -> meaning file once, on fetch.
KAIKKI_URL = "https://kaikki.org/dictionary/German/kaikki.org-dictionary-German.jsonl.gz"
KAIKKI_PATH = DATA_DIR / "reference" / "kaikki" / "german.jsonl.gz"
GLOSSES_PATH = DATA_DIR / "reference" / "kaikki" / "glosses.json"
# Goethe-Institut word lists, published through the DWDS API. They are
# copyrighted, so they stay in the gitignored download cache.
GOETHE_FILES = {
    level: f"https://www.dwds.de/api/lemma/goethe/{level}.csv" for level in ("A1", "A2", "B1")
}

MODEL_ID = 1_946_215_803
DECK_ID = 1_946_215_804
MODEL_NAME = "German Sentences"
DECK_NAME = "German::Tatoeba"


def topic_deck_id(name: str) -> int:
    """Stable per topic file name, so renaming a topic's deck title keeps its deck."""
    return DECK_ID + zlib.crc32(name.encode())


# One continuous scale: A1 = 1.0, A2 = 2.0, B1 = 3.0, B2 = 4.0, C1 = 5.0, C2 = 6.0.
BANDS = ("A1", "A2", "B1", "B2", "C1", "C2")
