"""Start learning one German word from a song.

A word with a card moves to the front of the new cards. A word without one gets a
card from its best Tatoeba sentence, imported as a one-card APKG with the deck's own
note type and GUID, so a later `anki german build` updates that note instead of adding
a second one. The word joins the wanted list, so later builds keep its card. The
lyric itself never goes on a card.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from anki_core.activation import ImportClient, activate_new_cards_first, import_new_cards_first

from ..config import MODEL_NAME
from ..deck import build_deck
from ..sources import load_wanted, save_wanted

if TYPE_CHECKING:
    from anki_core.ankiconnect import AnkiConnectClient

    from ..analysis import SentenceRecord

TAG = "spotify-lyrics"

Outcome = Literal["started", "added", "already", "no-sentence"]


def anki_client() -> AnkiConnectClient:
    from anki_core.ankiconnect import AnkiConnectClient

    return AnkiConnectClient(model_name=MODEL_NAME, field_name="Key", activation_template="Reading")


def learn_word(
    client: ImportClient,
    lemma: str,
    *,
    sentence: SentenceRecord | None,
    meanings: Mapping[str, str],
    wanted_path: Path,
    work_dir: Path,
    backup_dir: Path,
) -> tuple[Outcome, Path | None]:
    started = activate_new_cards_first(
        client, lemma, tag=TAG, backup_dir=backup_dir, model_name=MODEL_NAME
    )
    if started.found:
        return ("started", started.snapshot_path) if started.moved_card_ids else ("already", None)
    if sentence is None:
        return "no-sentence", None
    package = build_deck([sentence], work_dir / "german_spotify_word.apkg", meanings)
    added = import_new_cards_first(
        client, lemma, package, tag=TAG, backup_dir=backup_dir, model_name=MODEL_NAME
    )
    wanted = load_wanted(wanted_path)
    if lemma not in wanted:
        save_wanted([*wanted, lemma], wanted_path)
    return "added", added.snapshot_path
