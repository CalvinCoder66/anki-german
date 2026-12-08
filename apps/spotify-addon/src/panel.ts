import { HELPER, post } from "./helper-api";
import {
	canStartLearning,
	learnMessage,
	type Recall,
	recallLabel,
	type WordInfo,
} from "./lines";
import { div } from "./page";
import { renderAll } from "./render";
import { type Song, song } from "./song";

export let panel: HTMLDivElement | null = null;

let panelFor: { line: number; word: number } | null = null;

export function closePanel(): void {
	panel?.remove();
	panel = null;
	panelFor = null;
}

const recalls = new Map<string, Recall>();

// Anki answers each lookup with a dozen searches, so a character is asked about once per session.
const lookedUp = new Set<string>();

let recallsLoaded = false;

function playButton(text: string, pinyin: string): HTMLButtonElement {
	const b = document.createElement("button");
	b.className = "sl-play";
	b.dataset.action = "play";
	b.dataset.text = text;
	b.dataset.pinyin = pinyin;
	// Drawn, not the ▶ character: Spotify's fonts lack it, and the fallback sits off-centre.
	b.innerHTML =
		'<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M3 1.5v7l5.5-3.5z" fill="currentColor"/></svg>';
	b.title = "Hear it";
	return b;
}

const DUCKED_VOLUME = 0.2;

export async function playSound(text: string, pinyin: string): Promise<void> {
	const res = await fetch(`${HELPER}/api/sound`, {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ text, pinyin, lang: song?.lang ?? "zh" }),
	});
	if (!res.ok) {
		Spicetify.showNotification(`No recording of ${text}`);
		return;
	}
	const url = URL.createObjectURL(await res.blob());
	const audio = new Audio(url);
	const volume = Spicetify.Player.getVolume();
	Spicetify.Player.setVolume(Math.min(volume, DUCKED_VOLUME));
	const restore = () => {
		Spicetify.Player.setVolume(volume);
		URL.revokeObjectURL(url);
	};
	audio.addEventListener("ended", restore);
	audio.addEventListener("error", restore);
	await audio.play().catch(restore);
}

async function loadRecalls(line: number, word: number): Promise<void> {
	const units = (song?.words?.[line]?.[word]?.chars ?? [])
		.map((c) => c.char)
		.filter((u) => !lookedUp.has(u));
	if (!units.length) {
		recallsLoaded = true;
		return;
	}
	recallsLoaded = false;
	try {
		const found = await post<Record<string, Recall>>("/api/memory", {
			units,
			lang: song?.lang ?? "zh",
		});
		for (const [c, r] of Object.entries(found)) recalls.set(c, r);
		for (const u of units) lookedUp.add(u);
	} catch {
		// Anki closed: the panel just leaves recall out.
	}
	recallsLoaded = true;
	fillPanel();
}

export function fillPanel(): void {
	if (!panel || !panelFor || !song?.words) return;
	const word = song.words[panelFor.line]?.[panelFor.word];
	if (!word) {
		closePanel();
		return;
	}
	const meaning = song.translation?.[panelFor.line]?.meanings[panelFor.word];
	if (song.lang === "de") {
		fillGermanPanel(panel, song, word, meaning);
		return;
	}
	const head = div("");
	const p = document.createElement("span");
	p.className = "sl-panel-pinyin";
	p.textContent = word.pinyin;
	head.append(
		span("sl-panel-word", word.text),
		p,
		playButton(word.text, word.pinyin),
	);
	panel.replaceChildren(head, div("", inLineText(meaning)));
	for (const c of word.chars) {
		const row = div("sl-panel-row");
		row.append(
			span("sl-panel-char", c.char),
			playButton(c.char, c.pinyin),
			div("sl-panel-muted", [c.pinyin, c.gloss].filter(Boolean).join("  ")),
			...recallAndStart(c.char, song),
		);
		panel.appendChild(row);
	}
}

function span(className: string, text: string): HTMLSpanElement {
	const s = document.createElement("span");
	s.className = className;
	s.textContent = text;
	return s;
}

/** A unit's recall, and Start learning when it is new and in the deck. */
function recallAndStart(char: string, current: Song): HTMLElement[] {
	const [label, verdict] = recallLabel(recalls.get(char));
	const parts: HTMLElement[] = [
		div(
			`sl-recall ${verdict ? `sl-${verdict}` : "sl-panel-muted"}`,
			recalls.has(char) || recallsLoaded ? label : "",
		),
	];
	if (canStartLearning(char, current.unknown, current.notInDeck)) {
		const button = document.createElement("button");
		button.dataset.action = "learn";
		button.dataset.char = char;
		button.textContent = "Start learning";
		parts.push(button);
	}
	return parts;
}

export function openPanel(
	line: number,
	word: number,
	anchor: DOMRect,
	lookUpRecall = true,
): void {
	closePanel();
	panel = document.createElement("div");
	panel.className = "sl-panel";
	panelFor = { line, word };
	document.body.appendChild(panel);
	fillPanel();
	if (lookUpRecall) void loadRecalls(line, word);
	const width = panel.offsetWidth;
	const height = panel.offsetHeight;
	const below = anchor.bottom + 8 + height < innerHeight;
	panel.style.left = `${Math.max(8, Math.min(anchor.left, innerWidth - width - 8))}px`;
	panel.style.top = `${below ? anchor.bottom + 8 : Math.max(8, anchor.top - height - 8)}px`;
}

export async function learn(char: string): Promise<void> {
	try {
		const { outcome } = await post<{ outcome: string }>("/api/learn", {
			char,
			lang: song?.lang ?? "zh",
		});
		if (["started", "already", "added"].includes(outcome))
			song?.unknown.delete(char);
		lookedUp.delete(char);
		recalls.delete(char);
		Spicetify.showNotification(learnMessage(char, outcome));
		renderAll();
		fillPanel();
	} catch (error) {
		Spicetify.showNotification(
			`Couldn't start ${char}: ${(error as Error).message}`,
		);
	}
}

function inLineText(meaning: string | undefined): string {
	if (meaning) return `In this line: ${meaning}`;
	return song?.translationStatus === "translating"
		? "Meaning in this line is coming…"
		: "";
}

/** One dictionary form per German word, so it gets a card-like layout, not one row per character. */
function fillGermanPanel(
	box: HTMLElement,
	current: Song,
	word: WordInfo,
	meaning: string | undefined,
): void {
	const entry = word.chars[0];
	const base = entry?.char ?? word.text;
	const head = div("sl-panel-head");
	head.append(span("sl-panel-word", base), playButton(base, ""));
	if (entry?.pinyin) head.append(div("sl-panel-level", entry.pinyin));
	const parts: HTMLElement[] = [head];
	if (base !== word.text)
		parts.push(div("sl-panel-muted", `Sung: ${word.text}`));
	const gloss = entry?.gloss || word.gloss;
	parts.push(
		gloss
			? div("sl-panel-gloss", gloss)
			: div("sl-panel-muted", "No dictionary meaning"),
	);
	const inLine = inLineText(meaning);
	if (inLine) parts.push(div("sl-panel-muted", inLine));
	if (entry) {
		const foot = div("sl-panel-foot");
		foot.append(...recallAndStart(entry.char, current));
		parts.push(foot);
	}
	box.replaceChildren(...parts);
}
