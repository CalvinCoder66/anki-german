import {
	alignRows,
	charSpans,
	charStartTimes,
	currentLineIndex,
	hasStudyText,
	lineStarts,
	phraseGroups,
	sungCount,
	sungUnits,
	syllables,
	type WordInfo,
	wordGaps,
} from "./lines";
import {
	convertNode,
	convertTree,
	fullViewLines,
	HAN,
	LINE_TEXT,
	lineTextFor,
	lyricsView,
	OURS,
	reactText,
} from "./page";
import { type Song, song } from "./song";

export const rendered = new Set<HTMLElement>();

const pending = new Set<HTMLElement>();

export function lineIndexOf(el: HTMLElement, current: Song): number {
	const wrapper = el.parentElement;
	const container = wrapper?.parentElement;
	if (!wrapper || !container) return -1;
	const shown = [...container.children].filter((c) =>
		c.querySelector(LINE_TEXT),
	);
	const rows = shown.map((row) => {
		const text = row.querySelector<HTMLElement>(LINE_TEXT);
		return text ? reactText(text) : "";
	});
	return alignRows(rows, current.lines)[shown.indexOf(wrapper)] ?? -1;
}

function englishText(
	current: Song,
	line: number,
): { en: string; note: string } {
	if (current.translation) {
		const t = current.translation[line];
		return { en: t?.en || "(no translation)", note: t?.note ?? "" };
	}
	return {
		en: {
			"not-asked": "Not translated yet",
			translating: "Translating…",
			failed: "Translation unavailable",
		}[current.translationStatus],
		note: "",
	};
}

function fillEnglish(box: HTMLElement, current: Song, line: number): void {
	const { en, note } = englishText(current, line);
	box.replaceChildren(document.createTextNode(en));
	if (note) {
		const n = document.createElement("div");
		n.className = "sl-note";
		n.textContent = note;
		box.appendChild(n);
	}
	box.hidden = !englishOn;
}

function unrender(el: HTMLElement): void {
	el.querySelector(":scope > .sl-line")?.remove();
	el.classList.remove("sl-hidden-text");
	rendered.delete(el);
}

export const renderMisses = new Map<string, number>();

function missed(reason: string): void {
	renderMisses.set(reason, (renderMisses.get(reason) ?? 0) + 1);
}

function render(el: HTMLElement): void {
	const current = song;
	unrender(el);
	if (!current?.words) {
		missed("no words yet");
		return;
	}
	if (!el.isConnected) {
		missed("detached");
		return;
	}
	const line = lineIndexOf(el, current);
	const words = current.words[line];
	if (line < 0) {
		missed("no matching line");
		return;
	}
	if (!words?.length || !hasStudyText(current.lines[line] ?? "", current.lang))
		return;
	renderMisses.set("drawn", (renderMisses.get("drawn") ?? 0) + 1);

	const box = document.createElement("div");
	box.className = current.lang === "de" ? "sl-line sl-de" : "sl-line";
	box.dataset.line = String(line);
	let hanIndex = 0;
	const groups = phraseGroups(current.lines[line] ?? "", words, current.lang);
	const phrases = groups.map(() => {
		const phrase = document.createElement("span");
		phrase.className = "sl-phrase";
		box.appendChild(phrase);
		return phrase;
	});
	const phraseOf = new Map<number, HTMLElement>();
	groups.forEach((group, g) => {
		for (const i of group) phraseOf.set(i, phrases[g] as HTMLElement);
	});
	const gaps =
		current.lang === "de" ? wordGaps(current.lines[line] ?? "", words) : [];
	words.forEach((word, i) => {
		const span = document.createElement("span");
		span.className = "sl-word";
		span.dataset.line = String(line);
		span.dataset.word = String(i);
		const phrase = phraseOf.get(i) ?? box;
		if (current.lang === "de") {
			// Punctuation before a space stays with the word before it; the rest leads this word.
			const gap = gaps[i] ?? "";
			const space = gap.search(/\s/);
			const after = space < 0 ? "" : gap.slice(0, space);
			const before = space < 0 ? gap : gap.slice(gap.search(/\S*$/));
			if (after) (i > 0 ? (phraseOf.get(i - 1) ?? box) : phrase).append(after);
			if (before) phrase.append(before);
			span.appendChild(germanWord(word, current.unknown, i));
			phrase.appendChild(span);
			return;
		}
		const readings = syllables(word);
		let k = 0;
		for (const c of charSpans(word, current.unknown)) {
			const ch = document.createElement("span");
			ch.textContent = c.char;
			if (HAN.test(c.char)) {
				ch.classList.add("sl-c");
				ch.dataset.py = readings[k++] ?? "";
				ch.dataset.i = String(hanIndex++);
			}
			if (c.isNew) ch.classList.add("sl-new");
			span.appendChild(ch);
		}
		phrase.appendChild(span);
	});
	const tail = gaps.at(-1)?.trim();
	if (tail) (phrases.at(-1) ?? box).append(tail);
	const eye = document.createElement("span");
	eye.className = "sl-eye";
	eye.dataset.line = String(line);
	eye.textContent = "EN";
	eye.title = "Show English (E)";
	(phrases.at(-1) ?? box).appendChild(eye);
	const english = document.createElement("div");
	english.className = "sl-en";
	fillEnglish(english, current, line);
	box.appendChild(english);

	el.appendChild(box);
	el.classList.add("sl-hidden-text");
	rendered.add(el);
}

/** A German word is highlighted whole; its dictionary form shows above it. */
function germanWord(
	word: WordInfo,
	unknown: ReadonlySet<string>,
	index: number,
): HTMLElement {
	const ch = document.createElement("span");
	ch.textContent = word.text;
	ch.classList.add("sl-c");
	ch.dataset.py = word.pinyin;
	ch.dataset.i = String(index);
	if (word.chars.some((c) => unknown.has(c.char))) ch.classList.add("sl-new");
	return ch;
}

/** Spotify sometimes swaps lyric elements without a change the observer catches; draw any it left bare. */
export function drawMissing(): void {
	if (!song?.words) return;
	for (const el of document.querySelectorAll<HTMLElement>(LINE_TEXT)) {
		if (
			!el.querySelector(":scope > .sl-line") &&
			hasStudyText(reactText(el), song.lang)
		) {
			missed("redrawn");
			render(el);
		}
	}
}

export function renderAll(): void {
	for (const el of [...rendered]) unrender(el);
	for (const el of document.querySelectorAll<HTMLElement>(LINE_TEXT))
		render(el);
}

export function refreshEnglish(): void {
	if (!song) return;
	for (const box of document.querySelectorAll<HTMLElement>(".sl-line .sl-en")) {
		const line = Number(box.parentElement?.dataset.line);
		fillEnglish(box, song, line);
	}
}

export let englishOn = false;

/** Pinyin and English make lines taller; keep the line being sung where it was on screen. */
function keepPlace(change: () => void): number {
	const view = lyricsView();
	const lines = fullViewLines();
	const viewTop = view?.getBoundingClientRect().top ?? 0;
	const anchor =
		lines.find((b) => b.classList.contains("sl-active")) ??
		lines.find((b) => b.getBoundingClientRect().top >= viewTop);
	const before = anchor?.getBoundingClientRect().top;
	change();
	if (!view || !anchor || before === undefined) return 0;
	view.scrollTop += anchor.getBoundingClientRect().top - before;
	return Math.round(anchor.getBoundingClientRect().top - before);
}

export function toggleEnglish(): number {
	return keepPlace(() => {
		englishOn = !englishOn;
		refreshEnglish();
	});
}

export function togglePinyin(): number {
	return keepPlace(() => document.body.classList.toggle("sl-pinyin-on"));
}

function schedule(el: HTMLElement): void {
	if (pending.size === 0) {
		requestAnimationFrame(() => {
			for (const p of pending) render(p);
			pending.clear();
		});
	}
	pending.add(el);
}

export function onMutations(mutations: MutationRecord[]): void {
	for (const m of mutations) {
		if (m.type === "characterData") {
			convertNode(m.target);
			const el = lineTextFor(m.target);
			if (el && song?.words) schedule(el);
			continue;
		}
		for (const node of m.addedNodes) {
			if (node instanceof Element && node.closest(OURS)) continue;
			convertTree(node);
			if (!song?.words) continue;
			const own = lineTextFor(node);
			if (own) schedule(own);
			if (node instanceof Element) {
				for (const el of node.querySelectorAll<HTMLElement>(LINE_TEXT))
					schedule(el);
			}
		}
	}
}

export let shownKey = "";

export function highlightSung(): void {
	const current = song;
	if (!current?.words || rendered.size === 0) return;
	const progress = Spicetify.Player.getProgress();
	const starts = lineStarts(current.starts, current.charTimes);
	const line = currentLineIndex(starts, progress);
	const count = sungUnits(
		current.lines[line] ?? "",
		current.words[line],
		current.lang,
	);
	const charStarts = charStartTimes(current.charTimes?.[line], count);
	const sung = sungCount(charStarts, progress);
	const key = `${line}:${sung}:${rendered.size}`;
	if (key === shownKey) return;
	shownKey = key;
	for (const box of document.querySelectorAll<HTMLElement>(".sl-line")) {
		const active = Number(box.dataset.line) === line;
		box.classList.toggle("sl-active", active);
		for (const ch of box.querySelectorAll<HTMLElement>(".sl-c")) {
			ch.classList.toggle("sl-sung", active && Number(ch.dataset.i) < sung);
		}
	}
}
