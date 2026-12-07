"""Start learning one German word from a song.

A word with a card moves to the front of the new cards. A word without one gets a
card from its best Tatoeba sentence, imported as a one-card APKG with the deck's own
note type and GUID, so a later `anki german build` updates that note instead of adding
a second one. The word joins the wanted list, so later builds keep its card. The
lyric itself never goes on a card.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol

from anki_core.activation import NewCardClient, StartResult, activate_new_cards_first

from ..config import MODEL_NAME
from ..deck import build_deck
from ..sources import load_wanted

if TYPE_CHECKING:
    from ..analysis import SentenceRecord

TAG = "spotify-lyrics"

Outcome = Literal["started", "added", "already", "no-sentence"]


class LearnClient(NewCardClient, Protocol):
    def import_package(self, path: Path) -> None: ...


def remember_wanted(lemma: str, path: Path) -> None:
    wanted = load_wanted(path)
    if lemma not in wanted:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(sorted([*wanted, lemma]), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def learn_word(
    client: LearnClient,
    lemma: str,
    *,
    sentence: SentenceRecord | None,
    meanings: Mapping[str, str],
    wanted_path: Path,
    work_dir: Path,
    backup_dir: Path,
) -> tuple[Outcome, Path | None]:
    def start(imported: bool = False) -> StartResult:
        return activate_new_cards_first(
            client, lemma, tag=TAG, backup_dir=backup_dir, model_name=MODEL_NAME, imported=imported
        )

    result = start()
    if result.found:
        return ("started", result.snapshot_path) if result.moved_card_ids else ("already", None)
    if sentence is None:
        return "no-sentence", None
    remember_wanted(lemma, wanted_path)
    package = build_deck([sentence], work_dir / "german_spotify_word.apkg", meanings)
    client.import_package(package)
    result = start(imported=True)
    if not result.moved_card_ids:
        raise RuntimeError(f"Anki imported {package} but shows no new card for {lemma!r}.")
    return "added", result.snapshot_path
