# German deck

`anki-german` builds a separate German Anki deck for an upper-intermediate
learner: conversational sentences graded by difficulty, separable verbs
highlighted, everyday idioms, and topic decks. It shares this repository's
tooling (uv, checks) but not the Mandarin deck's data, note type, or commands.

## What it does

- Takes short conversational German sentences with English translations from
  [Tatoeba](https://tatoeba.org) (CC BY 2.0 FR)
- Grades every word and sentence on one continuous scale (A1=1, A2=2, B1=3,
  B2=4, C1=5, C2=6), so 3.5 means borderline B1/B2
- Gives each card one target word, in a sentence whose other words are at or
  below your level; new cards arrive easiest first
- Shows the target word's English meaning on the back of the card (see
  [Word meanings](#word-meanings))
- Highlights both parts of separable verbs (*Ich **bog** rechts **ab***), and
  keeps modal particles and contractions (doch, mal, *hab's*) in sentences
  without ever making them the target
- Adds the everyday idioms in `data/german/source/german_idioms.json` and B2–C1
  vocabulary from *Frieren – Präludium* in `data/german/source/german_praeludium.json`
  (see [Hand-written phrases](#hand-written-phrases))
- Builds separate topic decks, such as attack and defence or air-combat
  vocabulary for mecha and fantasy scenes (see [Topic decks](#topic-decks))
- Reads German songs in Spotify with you and starts any word from them in Anki
  (see [Spotify lyrics](#spotify-lyrics))

## Start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and
[Anki desktop](https://apps.ankiweb.net). uv installs the right Python by itself.

From the repository root:

```bash
uv sync
uv run anki-german fetch            # Tatoeba, Goethe lists, Wiktionary: ~140 MB
uv run anki-german analyze          # grade ~240k sentences, a few minutes, once
uv run anki-german build --level 3.5
```

`fetch` and `analyze` run once. `build` takes seconds; add `--dry-run` to
preview the selection without writing the deck.

## Import into Anki

1. Open Anki desktop and choose **File → Import**, or double-click the file.
2. Pick `data/german/build/decks/german_tatoeba.apkg`.
3. The cards appear under the **German → Tatoeba** deck. Click it, then
   **Study Now**.

To study on your phone, sign in to a free AnkiWeb account in Anki desktop and
press **Sync**, then sign in to the same account in AnkiDroid (free) or
AnkiMobile (iOS). Later rebuilds reach your phone the same way.

## Word meanings

When you reveal a card, the highlighted word appears in its dictionary form
with a short English meaning underneath:

- Long meanings show their first ten words; tap the highlighted **…** to read
  the rest.
- Compound nouns that the dictionary lacks show how they split instead, such
  as *Ski + Unfall*, so you can work out the meaning from the parts.
- A few words have no meaning yet (about 6% at level 3.5); the sentence
  translation above still gives the sense.
- Idiom and novel-vocabulary cards show a hand-written meaning instead, with a
  literal translation for figurative phrases; both lists have been reviewed.

> **Where this comes from, and how far it is checked.** Meanings are taken
> automatically from English Wiktionary's German entries (via
> [kaikki.org](https://kaikki.org), CC BY-SA), and sentence translations come
> from [Tatoeba](https://tatoeba.org) volunteers. The tool also picks each
> card's dictionary form automatically. A review of 250 sample cards
> (about 5% of the deck) found mostly accurate translations but some
> meanings in the wrong sense or under the wrong dictionary form; those are
> corrected, but the rest of the deck has not been checked card by card.
> Treat a meaning as a hint and trust the sentence translation when they
> disagree.

To fix a card, edit `data/german/source/german_corrections.json` and rebuild. It
holds the hand corrections applied on every build: `meanings` replaces
Wiktionary's meaning for a word, `translations` replaces a sentence's English
(keyed by the Tatoeba ID shown on each card), and `drop_sentences` removes a
sentence from the deck.

## Move up a level

Rebuild with a higher level and import the new file:

```bash
uv run anki-german build --level 3.8
```

Notes are keyed by their target word or idiom, so re-importing updates
existing cards and keeps your review history instead of duplicating them.
`--span` sets how far above your level targets may reach (default 1.0), and
`--limit` keeps only the easiest N sentences.

## Hand-written phrases

Two lists are always added, slotted in among the sentences by level:

- `data/german/source/german_idioms.json`: everyday idioms (*Ich verstehe nur Bahnhof*).
- `data/german/source/german_praeludium.json`: about 180 B2–C1 words and phrases met
  in the preview of the novel *Frieren – Präludium* (levels 3.5–5.5). The
  example sentences are new and everyday, with no names or plot, so they
  spoil nothing; the cards are tagged `source::praeludium`.

A word that one of these lists covers gets no second, Tatoeba card. To add an
entry, edit the file and rebuild. Each entry has the phrase, an English
meaning, an optional literal translation, a level, and an example sentence. In
`example` (and `phrase`), `[...]` marks the target words and `{...}` a
separable particle:

```json
{
  "phrase": "jemandem einen Bären {auf}binden",
  "meaning": "to pull someone's leg; to tell someone a tall tale",
  "literal": "to tie a bear onto someone",
  "level": 4.5,
  "example": "Jetzt [bindest] du mir aber [einen Bären] [{auf}]!",
  "example_en": "Now you're pulling my leg!"
}
```

## Topic decks

A topic deck collects vocabulary for one kind of scene and imports as its own
deck next to `German::Tatoeba`, so you can study or pause it separately:

```bash
uv run anki-german topic          # list topics
uv run anki-german topic kampf    # write data/german/build/decks/german_kampf.apkg
```

| Topic | Deck | Covers |
| --- | --- | --- |
| `kampf` | German::Kampf & Abwehr | attacking and defending, piercing, shells, bullets, cannons, swords, armour, resistance, spells, tactics (pincer, flank, delaying action, spearhead), siege and supply, undermining, gas and masks (B2–C1) |
| `luftkampf` | German::Luftkampf | aircraft, missiles and bombs, heat-seeking and radar-guided weapons, guided munitions, radar and air defence, chaff and flares, dogfighting and manoeuvres (B2–C1) |

To add a topic, create `data/german/source/topics/<name>.json` with a deck title and
a phrase list in the same format as above:

```json
{"deck": "Reisen", "phrases": [{"phrase": "…", "meaning": "…", "level": 4.0, "example": "…", "example_en": "…"}]}
```

## Spotify lyrics

The Spotify add-on that shows pinyin for Chinese songs also works for German
ones. It finds German lyrics by itself and shows each word's dictionary form
above it (*rufe … an* → anrufen, on both parts). Words above your level are
underlined unless you already review them in Anki. Click a word to see its
article, level, and meaning, and to hear it. Press E for English.

**Start learning** never puts the lyric on a card:

- If the word has a card, the card moves to the front of your new cards and
  shows in your next session.
- If the word has no card, the add-on makes one from the easiest Tatoeba
  sentence that teaches the word, imports it into German::Tatoeba, and moves it
  to the front. Later `build` runs keep that card, whatever your level.
- If no Tatoeba sentence uses the word, nothing is added and the add-on says so.

Run the helper on the same computer as Spotify and Anki, with Anki open. On
Windows, run it from PowerShell, not WSL, because Anki has to open the card file
it writes:

```bash
uv run anki spotify serve --german-level 3.5
```

`fetch` and `analyze` must have run first. Install the add-on as in
[Spotify lyrics](chinese.md#spotify-lyrics). To undo the last Start learning
(it moves the card back, or deletes a card it added):

```bash
uv run anki german undo-start
```

Dictionary forms come from spaCy, so the local view is quick. When the English
translation (from the `claude` CLI) arrives, its forms replace spaCy's where
they differ, for example *Lass … los* → loslassen. The ▶ button uses MiniMax
(`MINIMAX_API_KEY`) and caches each clip under `data/german/build/spotify/`.

## How difficulty is graded

- **Words:** a word on the Goethe A1, A2, or B1 list gets that level. Other
  words are graded by how common they are, continuing the frequency drop seen
  across the Goethe levels; rare compounds are graded by their parts.
- **Sentences:** the higher of the hardest word and the hardest grammar
  (subordinate clauses A2; Konjunktiv II, passive, relative clauses B1;
  genitive B1+; *je … desto* B2; Konjunktiv I C1), plus a little for length.
- Pre-1996 spellings such as *daß* are skipped.

Downloads stay in gitignored folders under `data/german/reference/`; the Goethe lists
are copyrighted and are not committed.
