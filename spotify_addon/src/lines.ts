export interface CharInfo {
	char: string;
	pinyin: string;
	gloss: string;
}

export interface WordInfo {
	text: string;
	pinyin: string;
	chars: CharInfo[];
}

export interface LineTranslation {
	en: string;
	note: string;
	meanings: string[];
}

export function currentLineIndex(
	startTimesMs: number[],
	progressMs: number,
): number {
	let current = -1;
	startTimesMs.forEach((start, i) => {
		if (start <= progressMs) current = i;
	});
	return current;
}

/**
 * Position wins when Spotify shows every line; otherwise the matching line nearest
 * it, because a repeated chorus line appears more than once.
 */
export function lineIndexFor(
	text: string,
	position: number,
	shownCount: number,
	songLines: string[],
	previous = -1,
): number {
	const clean = text.trim();
	if (previous >= 0 && songLines[previous + 1]?.trim() === clean)
		return previous + 1;
	if (shownCount === songLines.length && songLines[position]?.trim() === clean)
		return position;
	let best = -1;
	songLines.forEach((line, i) => {
		if (line.trim() !== clean) return;
		if (best === -1 || Math.abs(i - position) < Math.abs(best - position))
			best = i;
	});
	return best;
}

export interface CharSpan {
	char: string;
	isNew: boolean;
}

export function charSpans(
	word: WordInfo,
	unknown: ReadonlySet<string>,
): CharSpan[] {
	return [...word.text].map((char) => ({ char, isNew: unknown.has(char) }));
}

const FILLER = /[\s\p{P}\p{S}]/gu;

/**
 * Spaces and punctuation in a line mark its sung phrases, so a long line wraps
 * between phrases rather than in the middle of one.
 */
export function phraseGroups(line: string, words: WordInfo[]): number[][] {
	const sizes = line
		.split(/[\s\p{P}]+/u)
		.map((p) => p.replace(FILLER, "").length)
		.filter((n) => n > 0);
	const groups: number[][] = [];
	let group: number[] = [];
	let phrase = 0;
	let filled = 0;
	words.forEach((word, i) => {
		group.push(i);
		filled += word.text.replace(FILLER, "").length;
		if (filled >= (sizes[phrase] ?? Number.POSITIVE_INFINITY)) {
			groups.push(group);
			group = [];
			filled = 0;
			phrase++;
		}
	});
	if (group.length) groups.push(group);
	return groups;
}

const MS_PER_CHAR = 450;
const SUNG_SHARE = 0.85;

/**
 * When each character starts: NetEase's times when the line has them, otherwise
 * spread over most of the gap to the next line, at no slower than a typical pace.
 */
export function charStartTimes(
	timed: number[] | null | undefined,
	lineStart: number,
	nextStart: number | undefined,
	count: number,
): number[] {
	if (timed && timed.length === count) return timed;
	const gap =
		nextStart === undefined ? Number.POSITIVE_INFINITY : nextStart - lineStart;
	const span = Math.min(gap * SUNG_SHARE, count * MS_PER_CHAR);
	return Array.from(
		{ length: count },
		(_, i) => lineStart + (span * i) / count,
	);
}

export function lineStarts(
	starts: number[],
	charTimes: (number[] | null)[] | undefined,
): number[] {
	return starts.map((start, i) => charTimes?.[i]?.[0] ?? start);
}

export function sungCount(starts: number[], progressMs: number): number {
	return starts.filter((t) => t <= progressMs).length;
}

export function learnMessage(char: string, outcome: string): string {
	switch (outcome) {
		case "started":
			return `Now learning ${char} in Anki`;
		case "already":
			return `${char} is already in your reviews`;
		case "missing":
			return `${char} isn't in your deck`;
		case "no-card":
			return `${char} has no card to start`;
		default:
			return `Couldn't start ${char}`;
	}
}

export function syllables(word: WordInfo): string[] {
	const han = [...word.text].filter((c) => /[㐀-鿿]/.test(c));
	const split = word.pinyin.split(/\s+/).filter(Boolean);
	if (split.length === han.length) return split;
	return han.map((c) => word.chars.find((x) => x.char === c)?.pinyin ?? "");
}

const LONGEST_SUNG_LINE_MS = 8000;

/** Instrumental gaps between lines would make a song look slow. */
export function singingPace(lines: string[], starts: number[]): number {
	let chars = 0;
	let ms = 0;
	lines.forEach((line, i) => {
		const count = (line.match(/[㐀-鿿]/g) ?? []).length;
		const next = starts[i + 1];
		if (!count || next === undefined) return;
		chars += count;
		ms += Math.min(next - (starts[i] ?? next), LONGEST_SUNG_LINE_MS);
	});
	return ms > 0 ? Math.round((chars / ms) * 10000) / 10 : 0;
}

export interface Recall {
	state: string;
	recall: number | null;
}

export function canStartLearning(
	char: string,
	unknown: Set<string>,
	notInDeck: Set<string>,
): boolean {
	return unknown.has(char) && !notInDeck.has(char);
}

export function recallLabel(
	recall: Recall | undefined,
): [string, "good" | "unsure" | "bad" | ""] {
	if (!recall) return ["Not in your deck", ""];
	if (recall.recall !== null) {
		const pct = Math.round(recall.recall * 100);
		return [
			`Recall ${pct}%`,
			pct >= 85 ? "good" : pct >= 60 ? "unsure" : "bad",
		];
	}
	if (recall.state === "learning") return ["Learning", "unsure"];
	if (recall.state === "review") return ["Reviewing", ""];
	return ["Not started", ""];
}
