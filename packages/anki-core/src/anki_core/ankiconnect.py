from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

ANKICONNECT_URL = "http://127.0.0.1:8765"

# Anki answers recall only as a search filter, so we narrow to bands between steps.
_RECALL_STEPS = (0.3, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 0.98, 1.01)


class AnkiConnectError(RuntimeError):
    pass


@dataclass(frozen=True)
class LiveNoteCards:
    character: str
    note_ids: tuple[int, ...]
    card_ids: tuple[int, ...]


@dataclass(frozen=True)
class CardRecall:
    state: str
    recall: float | None = None


def extract_field_hanzi(raw: str) -> str:
    if "<img" in raw:
        match = re.search(r'src="([0-9a-fA-F]+)\.gif"', raw)
        if match:
            return chr(int(match.group(1), 16))
    return re.sub(r"<[^>]+>", "", raw).strip()


def classify_card_state(queue: int, card_type: int, reps: int) -> str:
    if queue == -1 and reps == 0:
        return "suspended"
    if card_type == 0:
        return "new"
    if card_type in (1, 3):
        return "learning"
    return "review"


def apply_recall_bands(
    reviewed: list[int],
    char_of: dict[int, str],
    found: dict[str, CardRecall],
    find_below: Callable[[list[int], float], set[int]],
) -> None:
    low = 0.0
    remaining = list(reviewed)
    for step in _RECALL_STEPS:
        if not remaining:
            break
        below = find_below(remaining, step)
        for cid in below:
            if cid in char_of:
                found[char_of[cid]] = CardRecall("review", round((low + min(step, 1.0)) / 2, 2))
        remaining = [cid for cid in remaining if cid not in below]
        low = step


def parse_heisig_num(raw: str) -> int:
    try:
        return int(re.sub(r"<[^>]+>", "", raw).strip() or "0")
    except ValueError:
        return 0


class AnkiConnectClient:
    def __init__(
        self,
        *,
        url: str = ANKICONNECT_URL,
        api_key: str | None = None,
        model_name: str = "Chinese RSH",
        field_name: str = "Hanzi",
        activation_template: str = "Recognition",
        timeout_seconds: float = 10.0,
    ) -> None:
        self.url = url
        self.api_key = (
            api_key if api_key is not None else os.getenv("ANKICONNECT_API_KEY", "").strip()
        )
        self.model_name = model_name
        self.field_name = field_name
        self.activation_template = activation_template
        self.timeout_seconds = timeout_seconds

    def _invoke(self, action: str, params: dict[str, Any] | None = None) -> Any:
        payload: dict[str, Any] = {"action": action, "version": 6, "params": params or {}}
        if self.api_key:
            payload["key"] = self.api_key

        try:
            response = httpx.post(self.url, json=payload, timeout=self.timeout_seconds)
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise AnkiConnectError(
                f"AnkiConnect is not available at {self.url}. "
                "Open Anki with the AnkiConnect add-on installed, then retry."
            ) from error

        if not isinstance(body, dict) or "error" not in body or "result" not in body:
            raise AnkiConnectError("AnkiConnect returned an unexpected response shape.")
        if body["error"] is not None:
            raise AnkiConnectError(str(body["error"]))
        return body["result"]

    def version(self) -> int:
        result = self._invoke("version")
        if not isinstance(result, int):
            raise AnkiConnectError("version returned an unexpected response shape.")
        return result

    def _find_note_ids(self, char: str) -> list[int]:
        result = self._invoke(
            "findNotes",
            {"query": f'note:"{self.model_name}" {self.field_name}:{char}'},
        )
        if not isinstance(result, list):
            raise AnkiConnectError("findNotes returned an unexpected response shape.")
        return [int(note_id) for note_id in result]

    def _find_all_model_note_ids(self) -> list[int]:
        result = self._invoke("findNotes", {"query": f'note:"{self.model_name}"'})
        if not isinstance(result, list):
            raise AnkiConnectError("findNotes returned an unexpected response shape.")
        return [int(note_id) for note_id in result]

    def _notes_info(self, note_ids: list[int]) -> list[dict[str, Any]]:
        infos = self._invoke("notesInfo", {"notes": note_ids})
        if not isinstance(infos, list):
            raise AnkiConnectError("notesInfo returned an unexpected response shape.")
        return [info for info in infos if isinstance(info, dict)]

    def _info_character(self, info: dict[str, Any]) -> str:
        fields = info.get("fields", {})
        if not isinstance(fields, dict):
            return ""
        field = fields.get(self.field_name, {})
        value = field.get("value", "") if isinstance(field, dict) else ""
        return extract_field_hanzi(value)

    def _collect_exact_infos(
        self, chars: set[str], infos: list[dict[str, Any]]
    ) -> dict[str, LiveNoteCards]:
        found: dict[str, LiveNoteCards] = {}
        for info in infos:
            char = self._info_character(info)
            if char not in chars:
                continue
            existing = found.get(char)
            note_ids = tuple([*(existing.note_ids if existing else ()), int(info["noteId"])])
            card_ids = tuple(
                [
                    *(existing.card_ids if existing else ()),
                    *(int(card_id) for card_id in info.get("cards", [])),
                ]
            )
            found[char] = LiveNoteCards(character=char, note_ids=note_ids, card_ids=card_ids)
        return found

    def _template_card_ids(self, template: str) -> set[int]:
        result = self._invoke(
            "findCards",
            {"query": f'note:"{self.model_name}" card:"{template}"'},
        )
        if not isinstance(result, list):
            raise AnkiConnectError("findCards returned an unexpected response shape.")
        return {int(card_id) for card_id in result}

    def _only_template_cards(
        self, notes: dict[str, LiveNoteCards], template: str
    ) -> dict[str, LiveNoteCards]:
        if not notes:
            return {}
        template_card_ids = self._template_card_ids(template)
        return {
            char: LiveNoteCards(
                character=char,
                note_ids=note.note_ids,
                card_ids=tuple(c for c in note.card_ids if c in template_card_ids),
            )
            for char, note in notes.items()
        }

    def find_notes_by_chars(self, chars: list[str]) -> dict[str, LiveNoteCards]:
        found: dict[str, LiveNoteCards] = {}
        for char in chars:
            note_ids = self._find_note_ids(char)
            if note_ids:
                found.update(self._collect_exact_infos({char}, self._notes_info(note_ids)))

        missing = set(chars) - set(found)
        if missing:
            all_note_ids = self._find_all_model_note_ids()
            found.update(self._collect_exact_infos(missing, self._notes_info(all_note_ids)))
        return self._only_template_cards(found, self.activation_template)

    def find_notes_by_tag(self, tag: str) -> dict[str, LiveNoteCards]:
        if not tag:
            return {}
        result = self._invoke("findNotes", {"query": f'note:"{self.model_name}" tag:"{tag}"'})
        if not isinstance(result, list):
            raise AnkiConnectError("findNotes returned an unexpected response shape.")
        note_ids = [int(note_id) for note_id in result]
        if not note_ids:
            return {}
        found: dict[str, LiveNoteCards] = {}
        for info in self._notes_info(note_ids):
            char = self._info_character(info)
            if not char:
                continue
            existing = found.get(char)
            found[char] = LiveNoteCards(
                character=char,
                note_ids=tuple([*(existing.note_ids if existing else ()), int(info["noteId"])]),
                card_ids=tuple(
                    [
                        *(existing.card_ids if existing else ()),
                        *(int(card_id) for card_id in info.get("cards", [])),
                    ]
                ),
            )
        return self._only_template_cards(found, self.activation_template)

    def suspended_card_ids(self, card_ids: list[int]) -> set[int]:
        if not card_ids:
            return set()
        result = self._invoke("areSuspended", {"cards": card_ids})
        if not isinstance(result, list):
            raise AnkiConnectError("areSuspended returned an unexpected response shape.")
        return {card_id for card_id, suspended in zip(card_ids, result, strict=True) if suspended}

    def unsuspend_cards(self, card_ids: list[int]) -> None:
        if card_ids:
            self._invoke("unsuspend", {"cards": card_ids})

    def suspend_cards(self, card_ids: list[int]) -> None:
        if card_ids:
            self._invoke("suspend", {"cards": card_ids})

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        if note_ids and tag:
            self._invoke("addTags", {"notes": note_ids, "tags": tag})

    def remove_tags(self, note_ids: list[int], tag: str) -> None:
        if note_ids and tag:
            self._invoke("removeTags", {"notes": note_ids, "tags": tag})

    def new_card_positions(self, card_ids: list[int]) -> dict[int, int]:
        """Queue position of each card that is new and not suspended or buried."""
        if not card_ids:
            return {}
        infos = self._invoke("cardsInfo", {"cards": card_ids})
        if not isinstance(infos, list):
            raise AnkiConnectError("cardsInfo returned an unexpected response shape.")
        return {
            int(info["cardId"]): int(info["due"])
            for info in infos
            if info and info.get("type") == 0 and info.get("queue") == 0
        }

    def set_new_card_position(self, card_id: int, position: int) -> None:
        result = self._invoke(
            "setSpecificValueOfCard",
            {"card": card_id, "keys": ["due"], "newValues": [position]},
        )
        if not isinstance(result, list) or any(item is not True for item in result):
            raise AnkiConnectError(f"Could not move card {card_id}: {result}")

    def import_package(self, path: Path) -> None:
        """Import an APKG; Anki matches notes by GUID and note types by ID."""
        if self._invoke("importPackage", {"path": str(path)}) is not True:
            raise AnkiConnectError(f"Anki did not import {path}")

    def delete_notes(self, note_ids: list[int]) -> None:
        if note_ids:
            self._invoke("deleteNotes", {"notes": note_ids})

    def recall_by_char(self, chars: list[str]) -> dict[str, CardRecall]:
        notes = self.find_notes_by_chars(chars)
        char_of = {card_id: char for char, note in notes.items() for card_id in note.card_ids}
        if not char_of:
            return {}
        infos = self._invoke("cardsInfo", {"cards": list(char_of)})
        if not isinstance(infos, list):
            raise AnkiConnectError("cardsInfo returned an unexpected response shape.")
        found: dict[str, CardRecall] = {}
        reviewed: list[int] = []
        for info in infos:
            card_id = int(info["cardId"])
            state = classify_card_state(int(info["queue"]), int(info["type"]), int(info["reps"]))
            if state == "review":
                reviewed.append(card_id)
            found[char_of[card_id]] = CardRecall(state)
        apply_recall_bands(
            reviewed,
            char_of,
            found,
            lambda cids, step: {
                int(c)
                for c in self._invoke(
                    "findCards", {"query": f"cid:{','.join(map(str, cids))} prop:r<{step}"}
                )
            },
        )
        return found

    def find_studied_characters(self) -> set[str]:
        card_ids = self._invoke("findCards", {"query": f'note:"{self.model_name}"'})
        if not isinstance(card_ids, list) or not card_ids:
            return set()
        cards_info = self._invoke("cardsInfo", {"cards": [int(c) for c in card_ids]})
        if not isinstance(cards_info, list):
            raise AnkiConnectError("cardsInfo returned an unexpected response shape.")
        studied_note_ids: set[int] = set()
        for info in cards_info:
            if not isinstance(info, dict):
                raise AnkiConnectError("cardsInfo returned an unexpected response shape.")
            try:
                if int(info["reps"]) > 0:
                    studied_note_ids.add(int(info["note"]))
            except (KeyError, TypeError, ValueError) as error:
                raise AnkiConnectError(
                    "cardsInfo returned a card without valid note/review fields."
                ) from error
        if not studied_note_ids:
            return set()
        infos = self._notes_info(sorted(studied_note_ids))
        return {self._info_character(info) for info in infos} - {""}

    def find_active_characters(self) -> set[str]:
        note_ids = self._find_all_model_note_ids()
        if not note_ids:
            return set()
        infos = self._notes_info(note_ids)
        card_ids = [int(c) for info in infos for c in info.get("cards", [])]
        suspended = self.suspended_card_ids(card_ids)
        active: set[str] = set()
        for info in infos:
            char = self._info_character(info)
            if not char:
                continue
            if any(int(c) not in suspended for c in info.get("cards", [])):
                active.add(char)
        return active

    def find_all_deck_info(self) -> tuple[list[str], set[str]]:
        note_ids = self._find_all_model_note_ids()
        if not note_ids:
            return [], set()
        entries: list[tuple[int, str]] = []
        for info in self._notes_info(note_ids):
            char = self._info_character(info)
            if not char:
                continue
            heisig_field = info.get("fields", {}).get("HeisigNum", {})
            raw = heisig_field.get("value", "0") if isinstance(heisig_field, dict) else "0"
            entries.append((parse_heisig_num(raw), char))
        entries.sort(key=lambda item: item[0])
        deck_order = [char for _, char in entries]
        return deck_order, set(deck_order)
