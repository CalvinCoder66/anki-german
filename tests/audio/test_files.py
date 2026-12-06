from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from anki_chinese.audio.files import (
    audio_tasks_for_note,
    collect_orphaned_audio,
    expected_cantonese_audio_tag,
    expected_mandarin_audio_tag,
    expected_sentence_audio_tag,
    is_valid_audio_tag,
    preview_mandarin_filename,
    referenced_audio_files,
    remove_orphaned_audio,
    sentence_audio_filename,
)
from anki_chinese.notes import CharacterNote


@given(text=st.text(min_size=1, max_size=120))
@settings(max_examples=50, derandomize=True, database=None)
def test_audio_filenames_are_windows_safe_and_writable(text: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in (preview_mandarin_filename(text), sentence_audio_filename("水", text)):
            assert name.endswith(".mp3")
            path = root / name
            path.write_bytes(b"mp3")
            assert path.exists()


@pytest.mark.parametrize(
    ("note", "force", "valid", "expected"),
    [
        (CharacterNote(hanzi="水", meaning="water"), False, True, []),
        (
            CharacterNote(hanzi="水", meaning="water", sentence="我喝水。"),
            False,
            True,
            ["sentence"],
        ),
        (
            CharacterNote(
                hanzi="水",
                meaning="water",
                sentence="我喝水。",
                sentence_audio="[sound:cmn_sentence_我喝水。.mp3]",
            ),
            False,
            True,
            [],
        ),
        (
            CharacterNote(
                hanzi="水",
                meaning="water",
                sentence="我喝水。",
                sentence_audio="[sound:cmn_sentence_我喝水。.mp3]",
            ),
            False,
            False,
            ["sentence"],
        ),
        (
            CharacterNote(
                hanzi="水",
                meaning="water",
                sentence="我喝水。",
                sentence_audio="[sound:cmn_sentence_我喝水。.mp3]",
            ),
            True,
            True,
            ["sentence"],
        ),
    ],
)
def test_audio_tasks_for_note(
    note: CharacterNote, force: bool, valid: bool, expected: list[str]
) -> None:
    assert (
        audio_tasks_for_note(note, force=force, is_valid_audio_tag_fn=lambda _: valid) == expected
    )


def test_expected_tags_and_validation(tmp_path: Path) -> None:
    note = CharacterNote(
        hanzi="水", meaning="water", pinyin="shuǐ", jyutping="seoi2", sentence="我喝水。"
    )
    assert expected_mandarin_audio_tag(note) == "[sound:cmn_水_shuǐ.mp3]"
    assert expected_cantonese_audio_tag(note) == "[sound:yue_水_seoi2.mp3]"
    assert expected_sentence_audio_tag(note) == "[sound:cmn_sentence_我喝水。.mp3]"

    (tmp_path / "good.mp3").write_bytes(b"ok")
    (tmp_path / "empty.mp3").write_bytes(b"")
    assert is_valid_audio_tag("[sound:good.mp3]", tmp_path)
    assert not is_valid_audio_tag("[sound:empty.mp3]", tmp_path)
    assert not is_valid_audio_tag("[sound:good.mp3]]", tmp_path)
    assert not is_valid_audio_tag("bad", tmp_path)


def test_orphan_audio_collection_and_removal(tmp_path: Path, full_note: CharacterNote) -> None:
    for name in referenced_audio_files([full_note]):
        (tmp_path / name).write_bytes(b"keep")
    orphan = tmp_path / "cmn_sentence_old.mp3"
    orphan.write_bytes(b"drop")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")

    assert collect_orphaned_audio([full_note], tmp_path) == [orphan]
    assert remove_orphaned_audio([full_note], tmp_path) == [orphan]
    assert not orphan.exists()
    assert (tmp_path / "manifest.json").exists()
