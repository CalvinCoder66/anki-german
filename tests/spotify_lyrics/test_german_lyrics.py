import json
import sqlite3
import zipfile
from pathlib import Path

import genanki
import pytest

from anki_core.activation import SnapshotError, latest_start_snapshot, undo_new_cards_first
from anki_core.ankiconnect import LiveNoteCards
from anki_core.spotify.server import Helper
from anki_core.spotify.translate import LineTranslation, Translator
from anki_german.analysis import LemmaLevels, SentenceRecord, load_nlp
from anki_german.spotify.language import PROMPT, GermanData, GermanLyrics
from anki_german.spotify.learn import learn_word
from anki_german.spotify.study import LineReader


class FakeAnki:
    """Notes by key, each with its cards' new-queue positions."""

    def __init__(self, notes: dict[str, tuple[int, dict[int, int]]]) -> None:
        self.notes = notes
        self.reviewed: set[int] = set()
        self.tags: dict[int, str] = {}
        self.imported: list[tuple[str, str]] = []  # (Key field, GUID) of each imported note
        self.down_after_import = False

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        return {
            key: LiveNoteCards(key, (note_id,), tuple(cards))
            for key, (note_id, cards) in self.notes.items()
            if key in chars
        }

    def _positions(self) -> dict[int, int]:
        return {card: due for _, cards in self.notes.values() for card, due in cards.items()}

    def new_card_positions(self, card_ids: list[int]) -> dict[int, int]:
        if self.imported and self.down_after_import:
            raise RuntimeError("Anki closed")
        positions = self._positions()
        return {c: positions[c] for c in card_ids if c in positions and c not in self.reviewed}

    def set_new_card_position(self, card_id: int, position: int) -> None:
        for _, cards in self.notes.values():
            if card_id in cards:
                cards[card_id] = position

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        self.tags.update(dict.fromkeys(note_ids, tag))

    def remove_tags(self, note_ids: list[int], tag: str) -> None:
        for note_id in note_ids:
            self.tags.pop(note_id, None)

    def delete_notes(self, note_ids: list[int]) -> None:
        self.notes = {k: v for k, v in self.notes.items() if v[0] not in note_ids}

    def import_package(self, path: Path) -> None:
        with zipfile.ZipFile(path) as archive:
            database = path.parent / "imported.anki2"
            database.write_bytes(archive.read("collection.anki2"))
        with sqlite3.connect(database) as connection:
            (fields, guid), *_ = connection.execute("select flds, guid from notes").fetchall()
        key = fields.split("\x1f")[0]
        self.imported.append((key, guid))
        self.notes[key] = (99, {990: 5000})


def _sentence(lemma: str) -> SentenceRecord:
    return SentenceRecord(
        id=4242,
        german="Ruf mich morgen an!",
        english="Call me tomorrow!",
        target_lemma=lemma,
        target_level=2.0,
        support_level=1.0,
        separable=True,
        html="<b>Ruf</b> mich morgen <b>an</b>!",
        target_display=lemma,
        words=4,
    )


def _learn(anki: FakeAnki, lemma: str, tmp_path: Path, sentence: SentenceRecord | None = None):
    return learn_word(
        anki,
        lemma,
        sentence=sentence,
        meanings={"anrufen": "to call"},
        wanted_path=tmp_path / "wanted.json",
        work_dir=tmp_path,
        backup_dir=tmp_path / "backups",
    )


def test_starting_a_word_moves_only_its_new_cards_to_the_front_and_undo_puts_them_back(
    tmp_path: Path,
) -> None:
    anki = FakeAnki({"anrufen": (1, {10: 37, 11: 41}), "Haus": (2, {20: 5})})

    outcome, snapshot = _learn(anki, "anrufen", tmp_path)

    assert outcome == "started"
    assert anki.notes["anrufen"][1] == {10: 0, 11: 0}
    assert anki.notes["Haus"][1] == {20: 5}
    assert anki.tags == {1: "spotify-lyrics"}
    assert snapshot == latest_start_snapshot(tmp_path / "backups")

    anki.reviewed.add(11)  # studied since: undo must leave it alone
    result = undo_new_cards_first(anki, snapshot, backup_dir=tmp_path / "backups")

    assert result.restored_card_ids == (10,)
    assert result.reviewed_card_ids == (11,)
    assert anki.notes["anrufen"][1] == {10: 37, 11: 0}
    assert anki.tags == {}
    with pytest.raises(RuntimeError, match="Nothing to undo"):
        latest_start_snapshot(tmp_path / "backups")


def test_a_word_already_in_review_is_left_where_it_is(tmp_path: Path) -> None:
    anki = FakeAnki({"anrufen": (1, {10: 37})})
    anki.reviewed.add(10)

    assert _learn(anki, "anrufen", tmp_path) == ("already", None)
    assert anki.notes["anrufen"][1] == {10: 37}


def test_a_word_without_a_card_gets_one_from_its_tatoeba_sentence(tmp_path: Path) -> None:
    anki = FakeAnki({})

    outcome, snapshot = _learn(anki, "anrufen", tmp_path, _sentence("anrufen"))

    assert outcome == "added"
    # The same GUID `anki german build` gives this word, so a rebuild updates this note.
    assert anki.imported == [("anrufen", genanki.guid_for("german-tatoeba", "anrufen"))]
    assert anki.notes["anrufen"][1] == {990: 0}
    assert json.loads((tmp_path / "wanted.json").read_text()) == ["anrufen"]

    assert snapshot is not None
    result = undo_new_cards_first(anki, snapshot, backup_dir=tmp_path / "backups")
    assert result.deleted_note_ids == (99,)
    assert anki.notes == {}


def test_a_card_added_just_before_anki_closed_can_still_be_undone(tmp_path: Path) -> None:
    anki = FakeAnki({})
    anki.down_after_import = True

    with pytest.raises(RuntimeError, match="Anki closed"):
        _learn(anki, "anrufen", tmp_path, _sentence("anrufen"))
    anki.down_after_import = False

    snapshot = latest_start_snapshot(tmp_path / "backups")
    result = undo_new_cards_first(anki, snapshot, backup_dir=tmp_path / "backups")
    assert result.deleted_note_ids == (99,)
    assert anki.notes == {}


def test_undo_never_deletes_a_note_the_start_did_not_add(tmp_path: Path) -> None:
    anki = FakeAnki({})

    def import_fails(path: Path) -> None:
        raise RuntimeError("Anki closed")

    anki.import_package = import_fails
    with pytest.raises(RuntimeError, match="Anki closed"):
        _learn(anki, "anrufen", tmp_path, _sentence("anrufen"))
    anki.notes["anrufen"] = (7, {70: 5})  # a later `anki german build` adds it

    with pytest.raises(SnapshotError):
        undo_new_cards_first(anki, latest_start_snapshot(tmp_path / "backups"),
                             backup_dir=tmp_path / "backups")
    assert anki.notes == {"anrufen": (7, {70: 5})}


def test_a_word_with_no_sentence_adds_nothing(tmp_path: Path) -> None:
    anki = FakeAnki({})

    assert _learn(anki, "hereinbrechen", tmp_path) == ("no-sentence", None)
    assert anki.imported == []
    assert not (tmp_path / "wanted.json").exists()


@pytest.fixture(scope="module")
def reader() -> LineReader:
    levels = LemmaLevels({"anrufen": 1.0, "Nacht": 1.0, "lassen": 1.0, "festhalten": 3.0})
    meanings = {"Nacht": "night", "von": "from; of; by"}
    return LineReader(load_nlp(), meanings, frozenset(), frozenset(), levels)


def _helper(reader: LineReader, tmp_path: Path, started: list[str]) -> Helper:
    data = GermanData(reader, {"anrufen": _sentence("anrufen")})
    lyrics = GermanLyrics(
        Translator(tmp_path, PROMPT, run=lambda prompt, message: ""),
        data=lambda: data,
        level=3.5,
        studied=lambda: frozenset({"leuchten"}),
        in_deck=lambda: frozenset({"Nacht"}),
        learn=lambda lemma, data: (started.append(lemma), ("started", None))[1],
        speak=lambda text: Path(),
    )
    return Helper({"de": lyrics})


def test_a_german_song_marks_words_above_the_level_and_those_with_no_card(
    reader: LineReader, tmp_path: Path
) -> None:
    lines = ["Ich rufe dich an in der Nacht", "Die Sterne leuchten und funkeln"]

    song = _helper(reader, tmp_path, []).song(lines, lang="de")

    rufe, an = song["lines"][0][1], song["lines"][0][3]
    assert rufe["pinyin"] == an["pinyin"] == "anrufen"  # both parts show the infinitive
    assert song["lines"][0][6]["chars"] == [
        {"char": "Nacht", "pinyin": "die · A1", "gloss": "night"}
    ]
    # Studied in Anki (leuchten) or at/below the level (anrufen, Nacht) counts as known.
    assert "leuchten" not in song["unknown"] and "anrufen" not in song["unknown"]
    assert "funkeln" in song["unknown"]
    # Neither a card nor a Tatoeba sentence: nothing to start.
    assert "funkeln" in song["notInDeck"] and "Nacht" not in song["notInDeck"]
    assert "anrufen" not in song["notInDeck"]


def test_translation_forms_fix_vocabulary_but_never_turn_pronouns_into_words(
    reader: LineReader, tmp_path: Path
) -> None:
    helper = _helper(reader, tmp_path, [])
    key = helper.song(["Halt meine Hand fest"], lang="de")["key"]
    song = helper._song(key)
    words = [w.text for w in song.words[0]]
    forms = {"Halt": "festhalten", "fest": "festhalten", "meine": "mein"}
    line = LineTranslation("", "", ("",) * len(words), tuple(forms.get(w, "") for w in words))

    corrected = helper.languages["de"].translated(song, [line])

    assert corrected is not None
    lemmas = {w.text: w.entry and w.entry.lemma for w in corrected[0]}
    assert lemmas["Halt"] == lemmas["fest"] == "festhalten"
    assert lemmas["meine"] is None
    with pytest.raises(ValueError, match="not in a song"):
        helper.learn("Haus", lang="de")


def test_a_word_that_is_not_vocabulary_still_shows_its_meaning(
    reader: LineReader, tmp_path: Path
) -> None:
    song = _helper(reader, tmp_path, []).song(["Ich träume von der Nacht"], lang="de")

    von = next(w for w in song["lines"][0] if w["text"] == "von")
    assert von["gloss"] == "from; of; by"
    assert von["chars"] == []  # a meaning only: nothing to start learning
    assert "von" not in song["unknown"]


def test_a_translation_cached_for_an_older_word_split_keeps_the_words(
    reader: LineReader, tmp_path: Path
) -> None:
    helper = _helper(reader, tmp_path, [])
    song = helper._song(helper.song(["Halt meine Hand fest"], lang="de")["key"])
    stale = LineTranslation("", "", ("",), ("festhalten",))  # one form for four words

    assert helper.languages["de"].translated(song, [stale]) is None
