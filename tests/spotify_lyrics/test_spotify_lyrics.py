from __future__ import annotations

import json
from pathlib import Path

import pytest

from anki_chinese import tutor
from anki_chinese.spotify.language import ChineseLyrics
from anki_chinese.spotify.learn import TAG, learn_character
from anki_chinese.spotify.study import split_line
from anki_core.ankiconnect import CardRecall, LiveNoteCards
from anki_core.spotify.server import (
    SPOTIFY_ORIGIN,
    Helper,
    make_server,
    request_allowed,
    validate_lines,
)
from anki_core.spotify.translate import Translator, parse_reply

LINE = "夜里的风吹过安静的街"
NO_DEFS = lambda char: []  # noqa: E731


def test_split_line_keeps_words_with_pinyin_and_characters() -> None:
    words = split_line(LINE + "，ok", NO_DEFS)
    assert "".join(w.text for w in words) == LINE + "ok"
    quiet = next(w for w in words if w.text == "安静")
    assert quiet.pinyin == "ān jìng"
    assert [c.char for c in quiet.chars] == ["安", "静"]
    assert words[-1].chars == ()


def test_validate_lines_rejects_oversized_input() -> None:
    assert validate_lines([" a "]) == ["a"]
    for bad in ([], ["x"] * 201, ["x" * 201], [1], "text"):
        with pytest.raises(ValueError, match=r".+"):
            validate_lines(bad)


def _words() -> list[list]:
    return [split_line(LINE, NO_DEFS), split_line("好", NO_DEFS)]


def test_parse_reply_drops_meanings_that_do_not_line_up() -> None:
    words = _words()
    reply = json.dumps(
        {
            "lines": [
                {"en": "Night wind", "note": "", "meanings": ["m"] * len(words[0])},
                {"en": "Good", "note": "n", "meanings": ["too", "many"]},
            ]
        }
    )
    first, second = parse_reply(f"```json\n{reply}\n```", words)
    assert first.meanings == ("m",) * len(words[0])
    assert second.en == "Good"
    assert second.meanings == ("",)


def test_parse_reply_needs_one_entry_per_line() -> None:
    with pytest.raises(ValueError, match=r".+"):
        parse_reply('{"lines": []}', _words())


def test_translator_runs_claude_once_per_song(tmp_path: Path) -> None:
    calls: list[str] = []
    words = _words()

    def fake_run(prompt: str, message: str) -> str:
        calls.append(message)
        return json.dumps(
            {"lines": [{"en": "x", "note": "", "meanings": [""] * len(w)} for w in words]}
        )

    translator = Translator(tmp_path, "prompt", run=fake_run)
    assert not translator.is_cached("k")
    first = translator.translate("k", [LINE, "好"], words)
    assert translator.is_cached("k")
    assert translator.translate("k", [LINE, "好"], words) == first
    assert len(calls) == 1
    assert json.loads(calls[0])["lines"][1] == {"text": "好", "words": ["好"]}


def test_only_spotify_may_call_the_helper() -> None:
    ok = {"host": "127.0.0.1:8791", "origin": SPOTIFY_ORIGIN, "port": 8791}
    assert request_allowed(method="POST", content_type="application/json", **ok)
    assert request_allowed(method="OPTIONS", content_type=None, **ok)
    assert not request_allowed(method="POST", content_type="text/plain", **ok)
    for change in ({"origin": None}, {"origin": "https://evil.example"}, {"host": "evil:8791"}):
        args = {**ok, **change}
        assert not request_allowed(method="GET", content_type=None, **args)


def test_a_second_helper_cannot_share_the_port() -> None:
    first = make_server(_helper([]), 0)
    port = first.server_address[1]
    try:
        with pytest.raises(OSError, match=r".+"):
            make_server(_helper([]), port)
    finally:
        first.server_close()


def _helper(learned: list[str]) -> Helper:
    def learn(char: str) -> tuple[str, Path | None]:
        learned.append(char)
        return "started", None

    known = lambda: frozenset("夜里的")  # noqa: E731
    chinese = ChineseLyrics(
        Translator(Path(), "", run=lambda p, m: ""),
        learn,
        known,
        known,
        in_deck=lambda: frozenset(LINE[:-1]),
    )
    return Helper({"zh": chinese})


def test_song_reports_characters_not_yet_known() -> None:
    song = _helper([]).song([LINE])
    assert set(song["unknown"]) == set(LINE) - set("夜里的")
    assert song["lines"][0][0]["text"] == "夜里"


def test_song_loads_when_known_characters_cannot_be_read() -> None:
    def offline() -> frozenset[str]:
        raise tutor.KnownUnavailableError("Anki closed")

    chinese = ChineseLyrics(
        Translator(Path(), "", run=lambda p, m: ""),
        lambda char: ("started", None),
        offline,
        offline,
        in_deck=lambda: frozenset(LINE),
    )
    song = Helper({"zh": chinese}).song([LINE])
    assert song["unknown"] == []
    assert song["lines"][0][0]["text"] == "夜里"


def test_song_names_characters_the_deck_lacks_so_none_is_offered_to_learn() -> None:
    assert _helper([]).song([LINE])["notInDeck"] == [LINE[-1]]


def test_learn_only_takes_one_character_from_an_opened_song() -> None:
    learned: list[str] = []
    helper = _helper(learned)
    with pytest.raises(ValueError, match=r".+"):
        helper.learn("静")
    helper.song([LINE])
    for bad in ("安静", "好", "a"):
        with pytest.raises(ValueError, match=r".+"):
            helper.learn(bad)
    assert helper.learn("静")["outcome"] == "started"
    with pytest.raises(ValueError, match="one at a time"):
        helper.learn("街")
    assert learned == ["静"]


def test_recall_takes_the_characters_the_add_on_has_not_looked_up_yet() -> None:
    asked: list[str] = []

    def recall(chars: list[str]) -> dict[str, CardRecall]:
        asked.extend(chars)
        return {c: CardRecall("review", 0.9) for c in chars}

    nothing = lambda: frozenset[str]()  # noqa: E731
    chinese = ChineseLyrics(
        Translator(Path(), "", run=lambda p, m: ""),
        lambda char: ("started", None),
        nothing,
        nothing,
        in_deck=nothing,
        recall=recall,
    )
    helper = Helper({"zh": chinese})
    helper.song([LINE])
    # Not side by side in the line: the add-on leaves out characters it already asked about.
    assert set(helper.memory(["夜", "风"])) == {"夜", "风"}
    for bad in (["好"], ["安静"], [], ["夜"] * 9):
        with pytest.raises(ValueError, match=r".+"):
            helper.memory(bad)
    assert asked == ["夜", "风"]


class FakeAnki:
    def __init__(self, notes: dict[str, LiveNoteCards], suspended: set[int]) -> None:
        self.notes = notes
        self.suspended = suspended
        self.tags: list[tuple[list[int], str]] = []

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        return {c: self.notes[c] for c in chars if c in self.notes}

    def suspended_card_ids(self, card_ids: list[int]) -> set[int]:
        return self.suspended & set(card_ids)

    def unsuspend_cards(self, card_ids: list[int]) -> None:
        self.suspended -= set(card_ids)

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        self.tags.append((note_ids, tag))


def test_learn_character_unsuspends_with_snapshot_and_tag(tmp_path: Path) -> None:
    anki = FakeAnki(
        {
            "静": LiveNoteCards("静", (1,), (10,)),
            "街": LiveNoteCards("街", (2,), (20,)),
            "风": LiveNoteCards("风", (3,), ()),
        },
        suspended={10},
    )
    outcome, snapshot = learn_character(anki, "静", tmp_path)
    assert outcome == "started" and snapshot is not None and snapshot.exists()
    assert anki.suspended == set() and anki.tags == [([1], TAG)]
    assert learn_character(anki, "街", tmp_path) == ("already", None)
    assert learn_character(anki, "风", tmp_path) == ("no-card", None)
    assert learn_character(anki, "龘", tmp_path) == ("missing", None)


def test_a_start_learning_click_can_be_undone(tmp_path: Path) -> None:
    from anki_core.activation import (
        load_snapshot as load_activation_snapshot,
    )
    from anki_core.activation import (
        preview_undo_snapshot as preview_snapshot_undo,
    )

    anki = FakeAnki({"静": LiveNoteCards("静", (1,), (10,))}, suspended={10})
    _, snapshot = learn_character(anki, "静", tmp_path)
    assert snapshot is not None
    undo = preview_snapshot_undo(anki, load_activation_snapshot(snapshot))
    assert undo.cards_to_suspend == (10,)


def test_only_a_local_program_may_send_the_add_on_commands() -> None:
    from anki_core.spotify.remote import control_allowed

    local = {"host": "127.0.0.1:8791", "content_type": "application/json", "port": 8791}
    assert control_allowed(origin=None, **local)
    assert not control_allowed(origin="https://example.com", **local)
    assert not control_allowed(origin=SPOTIFY_ORIGIN, **local)
    assert not control_allowed(
        origin=None, host="evil.test:8791", content_type="application/json", port=8791
    )


def test_a_command_waits_for_the_add_on_to_answer() -> None:
    import threading

    from anki_core.spotify.remote import Remote

    remote = Remote()

    def add_on() -> None:
        command = remote.next(wait=5)
        assert command is not None
        remote.answer(command["id"], {"did": command["action"]})

    threading.Thread(target=add_on).start()
    assert remote.send({"action": "state"}, timeout=5) == {"did": "state"}
    try:
        remote.send({"action": "state"}, timeout=0.05)
    except TimeoutError:
        pass
    else:
        raise AssertionError("expected a timeout")
    assert remote.next() is None


def test_sound_plays_the_deck_recording_of_a_word_from_an_opened_song(tmp_path: Path) -> None:
    (tmp_path / "cmn_安静_ān_jìng.mp3").write_bytes(b"a")
    (tmp_path / "cmn_夜_yè.mp3").write_bytes(b"b")
    helper = _helper([])
    helper.languages["zh"].sounds_dir = tmp_path  # type: ignore[attr-defined]
    with pytest.raises(ValueError, match="not in a song"):
        helper.sound("安静", "ān jìng")
    helper.song([LINE])
    assert helper.sound("安静", "ān jìng").name == "cmn_安静_ān_jìng.mp3"
    assert helper.sound("夜", "").name == "cmn_夜_yè.mp3"
    for bad in ("../x", "a", "安静" * 5):
        with pytest.raises(ValueError, match=r".+"):
            helper.sound(bad, "")
    (tmp_path.parent / "outside.mp3").write_bytes(b"c")
    with pytest.raises(ValueError, match=r".+"):
        helper.sound("夜", "x/../../outside")


def test_recall_is_banded_from_anki_searches() -> None:
    from anki_core.ankiconnect import AnkiConnectClient

    r_of = {1: 0.95, 2: 0.4}

    class Fake(AnkiConnectClient):
        def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
            ids = {"夜": 1, "风": 2, "街": 3}
            return {c: LiveNoteCards(c, (ids[c] * 10,), (ids[c],)) for c in chars}

        def _invoke(self, action: str, params: dict | None = None) -> object:
            assert params is not None
            if action == "cardsInfo":
                return [
                    {"cardId": c, "type": 0 if c == 3 else 2, "queue": 2, "reps": 1}
                    for c in params["cards"]
                ]
            ids, step = params["query"].removeprefix("cid:").split(" prop:r<")
            return [int(c) for c in ids.split(",") if r_of[int(c)] < float(step)]

    found = Fake().recall_by_char(["夜", "风", "街"])
    assert found["夜"].recall == 0.96 and found["风"].recall == 0.4
    assert found["街"].state == "new" and found["街"].recall is None


def test_control_fails_when_the_add_on_answers_with_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket
    import threading

    from typer.testing import CliRunner

    from anki_core.spotify import cli
    from anki_core.spotify import remote as remote_module
    from anki_core.spotify.remote import Remote

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    queue = Remote()
    server = make_server(_helper([]), port, queue)
    monkeypatch.setattr(remote_module, "DEFAULT_PORT", port)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def add_on() -> None:
        command = queue.next(wait=5)
        assert command is not None
        queue.answer(command["id"], {"error": "unknown action reload"})

    threading.Thread(target=add_on).start()
    try:
        result = CliRunner().invoke(cli.app, ["control", "reload"])
    finally:
        server.shutdown()
        server.server_close()
    assert "unknown action reload" in result.output
    assert result.exit_code == 1
