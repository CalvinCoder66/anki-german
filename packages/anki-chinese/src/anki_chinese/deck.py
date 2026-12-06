"""Build the Anki deck package from note data and card files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import genanki

from .config import (
    CARDS_DIR,
    DECK_ID,
    DECK_NAME,
    DECK_OUTPUT_DIR,
    FIELDS,
    GENERATED_AUDIO_DIR,
    LISTENING_TEMPLATE,
    MODEL_ID,
    MODEL_NAME,
    RECOGNITION_TEMPLATE,
)
from .notes import CharacterNote


def _read_card_file(name: str) -> str:
    path = CARDS_DIR / name
    return path.read_text(encoding="utf-8")


def _build_model() -> genanki.Model:
    css = _read_card_file("style.css")
    tone_script = _read_card_file("tone_script.html")
    reading_script = _read_card_file("reading_script.html")

    return genanki.Model(
        MODEL_ID,
        MODEL_NAME,
        fields=[{"name": field_name} for field_name in FIELDS],
        sort_field_index=FIELDS.index("HeisigNum"),
        templates=[
            {
                "name": RECOGNITION_TEMPLATE,
                "qfmt": _read_card_file("recognition_front.html") + reading_script,
                "afmt": _read_card_file("recognition_back.html") + tone_script + reading_script,
            },
            {
                "name": LISTENING_TEMPLATE,
                "qfmt": _read_card_file("recall_front.html"),
                "afmt": _read_card_file("recognition_back.html") + tone_script + reading_script,
            },
        ],
        css=css,
    )


class _StableNote(genanki.Note):
    """Note subclass with a stable GUID based on hanzi only."""

    def __init__(self, hanzi: str, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.guid = genanki.guid_for("chinese-rsh", hanzi)  # type: ignore[assignment]


def build_deck(
    notes: list[CharacterNote],
    *,
    output_path: Path | None = None,
    audio_dir: Path | None = None,
) -> Path:
    model = _build_model()
    deck = genanki.Deck(DECK_ID, DECK_NAME)

    for note in notes:
        anki_note = _StableNote(
            hanzi=note.hanzi,
            model=model,
            fields=note.to_fields_list(),
            tags=note.apkg_tags(),
        )
        deck.add_note(anki_note)

    resolved_audio_dir = audio_dir or GENERATED_AUDIO_DIR
    media_files: list[str] = []
    if resolved_audio_dir.exists():
        media_files = [str(path) for path in resolved_audio_dir.glob("*.mp3")]

    resolved_output = output_path or (DECK_OUTPUT_DIR / "chinese_rsh.apkg")
    resolved_output.parent.mkdir(parents=True, exist_ok=True)

    package = genanki.Package(deck)
    package.media_files = media_files
    package.write_to_file(str(resolved_output))
    return resolved_output
