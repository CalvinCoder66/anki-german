from __future__ import annotations

import json
from collections import Counter
from typing import TYPE_CHECKING

import typer

from .config import (
    DECK_OUTPUT_PATH,
    DECKS_DIR,
    IDIOMS_PATH,
    PRAELUDIUM_PATH,
    SENTENCES_PATH,
    topic_deck_id,
)

if TYPE_CHECKING:
    from .analysis import SentenceRecord

app = typer.Typer(
    help="German deck from Tatoeba. Levels use one scale: A1=1, A2=2, B1=3, B2=4, C1=5, C2=6.",
    no_args_is_help=True,
)


def _histogram(records: list[SentenceRecord]) -> str:
    from .analysis import level_label

    counts = Counter(level_label(r.difficulty) for r in records)
    return "  ".join(f"{band}: {counts[band]}" for band in sorted(counts))


@app.command()
def fetch(force: bool = typer.Option(False, help="Download again even if cached.")) -> None:
    """Download Tatoeba sentences, the Goethe A1-B1 lists, and Wiktionary meanings."""
    from .sources import fetch_sources

    written = fetch_sources(force=force)
    typer.echo("\n".join(f"Downloaded {path}" for path in written) or "All sources cached.")


@app.command("analyze")
def analyze_command() -> None:
    """Parse and grade every conversational sentence (deterministic, a few minutes)."""
    from .analysis import LemmaLevels, analyze
    from .sources import load_glossary, load_goethe_levels, load_pairs

    levels = LemmaLevels(load_goethe_levels())
    glossary = load_glossary()
    records = analyze(
        load_pairs(),
        levels,
        headwords=frozenset(glossary.glosses),
        names=glossary.names,
        progress=lambda n: typer.echo(f"  parsed {n:,}"),
    )
    SENTENCES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SENTENCES_PATH.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
    typer.echo(f"Wrote {len(records):,} graded sentences to {SENTENCES_PATH}")
    typer.echo(_histogram(records))


@app.command()
def build(
    level: float = typer.Option(..., help="Your level, e.g. 3.5 for borderline B1/B2."),
    span: float = typer.Option(1.0, help="How far above your level targets may reach."),
    limit: int | None = typer.Option(None, help="Keep only the easiest N cards."),
    dry_run: bool = typer.Option(False, help="Show the selection without writing the APKG."),
) -> None:
    """Pick one sentence per new word for LEVEL, add the phrase lists, and write the APKG."""
    from .analysis import level_label
    from .deck import best_sentences, build_deck, select_cards
    from .phrases import load_phrases
    from .sources import load_corrections, load_glossary, load_sentences, load_wanted

    if not SENTENCES_PATH.exists():
        raise typer.BadParameter("Run `anki-german fetch` and `anki-german analyze` first.")
    fixes = load_corrections()
    records = load_sentences(fixes=fixes)
    # Hand-written phrases slot in by level; their head word gets no second Tatoeba card.
    phrases = load_phrases(IDIOMS_PATH, "idiom") + load_phrases(PRAELUDIUM_PATH, "praeludium")
    covered = {p.target_lemma.split()[-1].strip(".!?") for p in phrases}
    sentences = [r for r in records if r.target_lemma not in covered]
    selected = select_cards(sentences, level=level, span=span, limit=limit)
    # Words started from Spotify keep their card whatever the level.
    wanted = set(load_wanted()) - {r.target_lemma for r in selected}
    selected += best_sentences(r for r in sentences if r.target_lemma in wanted).values()
    cards = sorted(selected + phrases, key=lambda r: (r.difficulty, r.target_lemma))
    typer.echo(f"{len(cards):,} cards for level {level} ({level_label(level)})")
    typer.echo(_histogram(cards))
    for card in cards[:: max(1, len(cards) // 10)][:10]:
        typer.echo(f"  {card.difficulty:.1f}  {card.target_lemma:<18} {card.german}")
    if not dry_run:
        meanings = {**load_glossary().glosses, **fixes.meanings}
        typer.echo(f"Wrote {build_deck(cards, DECK_OUTPUT_PATH, meanings)}")


@app.command()
def topic(
    name: str | None = typer.Argument(None, help="Topic file name, e.g. kampf."),
) -> None:
    """Write a separate deck for one topic (German::<title>); without NAME, list topics."""
    from .deck import build_deck
    from .phrases import load_topic, topic_names

    names = topic_names()
    if name is None:
        for known in names:
            title, cards = load_topic(known)
            typer.echo(f"{known:<12} German::{title} ({len(cards)} cards)")
        return
    if name not in names:
        raise typer.BadParameter(f"Unknown topic {name!r}; choose from: {', '.join(names)}")
    title, cards = load_topic(name)
    cards.sort(key=lambda r: (r.difficulty, r.target_lemma))
    typer.echo(f"{len(cards)} cards for German::{title}")
    typer.echo(_histogram(cards))
    output = DECKS_DIR / f"german_{name}.apkg"
    path = build_deck(cards, output, deck_id=topic_deck_id(name), deck_name=f"German::{title}")
    typer.echo(f"Wrote {path}")


@app.command("undo-start")
def undo_start(
    snapshot: str = typer.Argument(
        "latest", help="A start_undo_*.json snapshot, or latest for the newest not yet undone."
    ),
) -> None:
    """Undo a Spotify "start learning": move the card back, or delete the card it added."""
    from anki_core.activation import (
        SnapshotError,
        latest_start_snapshot,
        resolve_snapshot,
        undo_new_cards_first,
    )
    from anki_core.ankiconnect import AnkiConnectClient, AnkiConnectError

    from .config import BACKUP_DIR, MODEL_NAME, WANTED_PATH
    from .sources import load_wanted

    try:
        path = (
            latest_start_snapshot(BACKUP_DIR)
            if snapshot == "latest"
            else resolve_snapshot(BACKUP_DIR, snapshot).path
        )
        client = AnkiConnectClient(
            model_name=MODEL_NAME, field_name="Key", activation_template="Reading"
        )
        result = undo_new_cards_first(client, path, backup_dir=BACKUP_DIR)
    except (SnapshotError, AnkiConnectError) as error:
        raise typer.BadParameter(str(error)) from None
    if result.deleted_note_ids:
        wanted = [w for w in load_wanted() if w != result.key]
        WANTED_PATH.write_text(json.dumps(wanted, ensure_ascii=False, indent=2) + "\n", "utf-8")
        typer.echo(
            f"Deleted the card added for {result.key!r} and dropped it from the wanted list."
        )
    elif result.restored_card_ids:
        typer.echo(f"Moved {len(result.restored_card_ids)} card(s) of {result.key!r} back.")
    if result.reviewed_card_ids:
        typer.echo(f"Left {len(result.reviewed_card_ids)} card(s) you already studied as they are.")
    typer.echo(f"Undo snapshot: {result.snapshot_path}")
