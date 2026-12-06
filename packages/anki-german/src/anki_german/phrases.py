"""Hand-written phrase lists (idioms, novel vocabulary, topic decks), turned
into the same records as Tatoeba sentences.

In ``example`` and ``phrase``, ``[...]`` marks the target words and ``{...}`` a
separable-verb particle, so cards highlight them like Tatoeba targets.
``literal`` is optional. A topic file in ``data/german/source/topics/`` wraps such a
list as ``{"deck": "<deck title>", "phrases": [...]}`` and builds its own deck.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .analysis import SentenceRecord
from .config import TOPICS_DIR

_MARKUP = re.compile(r"[\[\]{}]")


def _render(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = re.sub(r"\[(.+?)\]", r'<b class="target">\1</b>', escaped)
    return re.sub(r"\{(.+?)\}", r'<span class="sep">\1</span>', escaped)


def _plain(text: str) -> str:
    return _MARKUP.sub("", text)


def load_phrases(path: Path, source: str) -> list[SentenceRecord]:
    return _records(json.loads(path.read_text(encoding="utf-8")), source)


def topic_names() -> list[str]:
    return sorted(path.stem for path in TOPICS_DIR.glob("*.json"))


def load_topic(name: str) -> tuple[str, list[SentenceRecord]]:
    """The topic's deck title and its cards, tagged ``source::topic-<name>``."""
    data = json.loads((TOPICS_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return data["deck"], _records(data["phrases"], f"topic-{name}")


def _records(items: list[dict], source: str) -> list[SentenceRecord]:
    records: list[SentenceRecord] = []
    for index, item in enumerate(items):
        separable = "{" in item["example"]
        literal = f" · lit. “{item['literal']}”" if item.get("literal") else ""
        gloss = html.escape(item["meaning"] + literal, quote=False)
        badge = ' <span class="badge">trennbar</span>' if separable else ""
        records.append(
            SentenceRecord(
                id=index,
                german=_plain(item["example"]),
                english=item["example_en"],
                html=_render(item["example"]),
                target_lemma=_plain(item["phrase"]),
                target_display=f'{_render(item["phrase"])}{badge}<div class="gloss">{gloss}</div>',
                target_level=float(item["level"]),
                separable=separable,
                support_level=1.0,
                words=len(_plain(item["example"]).split()),
                source=source,
            )
        )
    return records
