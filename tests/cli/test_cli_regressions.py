from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from anki_chinese.cli.build import run_build
from anki_chinese.cli.songs import run_songs_fetch
from anki_chinese.cli.status import run_status
from anki_chinese.cli.sync import run_sync
from anki_chinese.notes import CharacterNote, CharacterSourceStore, save_notes
from anki_chinese.songs.fetch import FetchedLyrics
from anki_core.activation import (
    activate_characters,
    list_snapshots,
    resuspend_tagged_cards,
    undo_activation_snapshot,
)
from anki_core.ankiconnect import LiveNoteCards


class _FakeMutationClient:
    def __init__(self) -> None:
        self.notes = {"水": LiveNoteCards("水", (1,), (101,))}
        self.suspended = {101}
        self.tags: dict[int, set[str]] = {1: set()}

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        return {ch: self.notes[ch] for ch in chars if ch in self.notes}

    def find_notes_by_tag(self, tag: str) -> dict[str, LiveNoteCards]:
        return {
            ch: note
            for ch, note in self.notes.items()
            if any(tag in self.tags.get(nid, set()) for nid in note.note_ids)
        }

    def suspended_card_ids(self, card_ids: list[int]) -> set[int]:
        return {cid for cid in card_ids if cid in self.suspended}

    def unsuspend_cards(self, card_ids: list[int]) -> None:
        self.suspended.difference_update(card_ids)

    def suspend_cards(self, card_ids: list[int]) -> None:
        self.suspended.update(card_ids)

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        for nid in note_ids:
            self.tags.setdefault(nid, set()).add(tag)

    def remove_tags(self, note_ids: list[int], tag: str) -> None:
        for nid in note_ids:
            self.tags.setdefault(nid, set()).discard(tag)


def test_run_build_accepts_custom_output_and_audio_dir(runtime_factory, tmp_path: Path) -> None:
    runtime = runtime_factory()
    save_notes([CharacterNote(hanzi="水", meaning="water", pinyin="shuǐ")], runtime.enriched_path)
    out = tmp_path / "custom.apkg"
    built = run_build(runtime, output=out)
    assert built == out
    assert built.exists() and built.stat().st_size > 0


def test_run_status_shows_filled_over_total(runtime_factory) -> None:
    runtime = runtime_factory()
    save_notes(
        [
            CharacterNote(hanzi="水", meaning="water", pinyin="shuǐ", jyutping="seoi2"),
            CharacterNote(hanzi="火", meaning="fire", pinyin="huǒ", jyutping="fo2"),
        ],
        runtime.enriched_path,
    )
    run_status(runtime)
    output = runtime.console.file.getvalue()
    assert "2/2" in output
    assert "2/0" not in output


def test_run_sync_generates_audio_after_init_creates_enriched(runtime_factory) -> None:
    runtime = runtime_factory()
    CharacterSourceStore(runtime.source_records_path).save(
        [
            CharacterNote(
                hanzi="水", meaning="water", pinyin="shuǐ", jyutping="seoi2", sentence="我喝水。"
            )
        ]
    )
    synthesized: list[str] = []

    class _FakeTTS:
        from anki_core.minimax import MiniMaxSettings

        settings = MiniMaxSettings()

        def synthesize_to_file(self, *, text: str, output_path: Path, force: bool = False) -> Path:
            synthesized.append(text)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"ID3")
            return output_path

    runtime = replace(runtime, build_tts_client=lambda: _FakeTTS())  # type: ignore[arg-type]
    run_sync(runtime)
    assert synthesized == ["我喝水。"]
    assert (runtime.deck_output_dir / "chinese_rsh.apkg").exists()


def test_undo_defaults_tag_removal_and_restoration_and_limit_zero(tmp_path: Path) -> None:
    client = _FakeMutationClient()
    activate_characters(client, ["水"], tag="song:test", backup_dir=tmp_path)
    snaps = list_snapshots(tmp_path, limit=0)
    assert len(snaps) == 1

    undo_activation_snapshot(client, snaps[0], backup_dir=tmp_path)
    assert "song:test" not in client.tags[1]

    activate_characters(client, ["水"], tag="song:test", backup_dir=tmp_path)
    resuspend_tagged_cards(
        client,
        "song:test",
        backup_dir=tmp_path,
        operation="resuspend-tagged-cards",
        remove_tag=True,
    )
    latest = list_snapshots(tmp_path, limit=0)[0]
    assert latest.operation == "resuspend-tagged-cards"
    assert latest.mutation_card_count == 1
    assert "song:test" not in client.tags[1]

    undo_activation_snapshot(client, latest, backup_dir=tmp_path)
    assert "song:test" in client.tags[1]


def test_songs_fetch_accepts_bare_numeric_id(runtime_factory) -> None:
    runtime = runtime_factory()
    fetched = FetchedLyrics(title="泡沫", artist="邓紫棋", lyrics="阳光下的泡沫", source_id=652)
    with patch("anki_chinese.cli.songs.fetch_lyrics_by_id", return_value=fetched) as mock_fetch:
        saved = run_songs_fetch(runtime, "", lyrics_dir=runtime.song_lyrics_dir, url="652")
    assert saved is not None and saved.exists()
    mock_fetch.assert_called_once_with(652)


def test_lyric_starting_with_zhe_does_not_crash() -> None:
    from anki_chinese.songs.lyrics import normalize_lyric_text_for_study

    assert normalize_lyric_text_for_study("著迷") == "著迷"


def test_run_audio_regenerates_stale_file_even_when_force_false(runtime_factory) -> None:
    from anki_chinese.audio.state import AudioManifest
    from anki_chinese.cli.audio import run_audio
    from anki_core.minimax import MiniMaxSettings

    runtime = runtime_factory()
    note = CharacterNote(
        hanzi="水",
        meaning="water",
        sentence="我喝水。",
        sentence_audio="[sound:cmn_sentence_我喝水。.mp3]",
    )
    save_notes([note], runtime.enriched_path)
    runtime.generated_audio_dir.mkdir(parents=True, exist_ok=True)
    mp3 = runtime.generated_audio_dir / "cmn_sentence_我喝水。.mp3"
    mp3.write_bytes(b"old-audio")
    manifest = AudioManifest(runtime.audio_manifest_path)
    manifest.record(mp3.name, MiniMaxSettings(model="old-model"))
    manifest.save()

    forced_calls: list[bool] = []

    class _FakeTTS:
        settings = MiniMaxSettings()

        def synthesize_to_file(self, *, text: str, output_path: Path, force: bool = False) -> Path:
            forced_calls.append(force)
            output_path.write_bytes(b"new-audio")
            return output_path

    runtime = replace(runtime, build_tts_client=lambda: _FakeTTS())  # type: ignore[arg-type]
    count = run_audio(runtime, force=False)
    assert count == 1
    assert forced_calls == [True]
    assert mp3.read_bytes() == b"new-audio"


def test_run_audio_saves_partial_progress_on_mid_batch_error(runtime_factory) -> None:
    import pytest

    from anki_chinese.cli.audio import run_audio
    from anki_chinese.notes import load_notes
    from anki_core.minimax import MiniMaxSettings

    runtime = runtime_factory()
    save_notes(
        [
            CharacterNote(hanzi="水", meaning="water", sentence="我喝水。"),
            CharacterNote(hanzi="火", meaning="fire", sentence="火很热。"),
        ],
        runtime.enriched_path,
    )
    calls = 0

    class _FlakyTTS:
        settings = MiniMaxSettings()

        def synthesize_to_file(self, *, text: str, output_path: Path, force: bool = False) -> Path:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("boom")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"ID3")
            return output_path

    runtime = replace(runtime, build_tts_client=lambda: _FlakyTTS())  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="boom"):
        run_audio(runtime)
    saved = load_notes(runtime.enriched_path)
    assert saved[0].sentence_audio == "[sound:cmn_sentence_我喝水。.mp3]"
    assert saved[1].sentence_audio == ""
    assert runtime.audio_manifest_path.exists()
