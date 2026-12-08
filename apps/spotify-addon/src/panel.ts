import { HELPER, post } from "./helper-api";
import {
	canStartLearning,
	learnMessage,
	type Recall,
	recallLabel,
} from "./lines";
import { div, HAN } from "./page";
import { renderAll } from "./render";
import { song } from "./song";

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
	b.textContent = "▶";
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
	const info = song?.words?.[line]?.[word];
	const lang = song?.lang ?? "zh";
	// Chinese asks about each character of the word; German about its dictionary form.
	const units = (
		lang === "de"
			? (info?.chars.map((c) => c.char) ?? [])
			: [...(info?.text ?? "")].filter((c) => HAN.test(c))
	).filter((u) => !lookedUp.has(u));
	if (!units.length) {
		recallsLoaded = true;
		return;
	}
	recallsLoaded = false;
	try {
		const found = await post<Record<string, Recall>>("/api/memory", {
			chars: units.join(""),
			lang,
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
	const head = div("");
	const w = document.createElement("span");
	w.className = "sl-panel-word";
	w.textContent = word.text;
	const p = document.createElement("span");
	p.className = "sl-panel-pinyin";
	p.textContent = word.pinyin;
	head.append(w, p, playButton(word.text, word.pinyin));
	const inLine = div(
		"",
		meaning
			? `In this line: ${meaning}`
			: song.translationStatus === "translating"
				? "Meaning in this line is coming…"
				: "",
	);
	panel.replaceChildren(head, inLine);
	for (const c of word.chars) {
		const row = div("sl-panel-row");
		const ch = document.createElement("span");
		ch.className = "sl-panel-char";
		ch.textContent = c.char;
		const [label, verdict] = recallLabel(recalls.get(c.char));
		row.append(
			ch,
			playButton(c.char, c.pinyin),
			div("sl-panel-muted", [c.pinyin, c.gloss].filter(Boolean).join("  ")),
			div(
				`sl-recall ${verdict ? `sl-${verdict}` : "sl-panel-muted"}`,
				recalls.has(c.char) || recallsLoaded ? label : "",
			),
		);
		if (canStartLearning(c.char, song.unknown, song.notInDeck)) {
			const button = document.createElement("button");
			button.dataset.action = "learn";
			button.dataset.char = c.char;
			button.textContent = "Start learning";
			row.appendChild(button);
		}
		panel.appendChild(row);
	}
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
