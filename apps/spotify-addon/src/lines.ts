export type Lang = "zh" | "de";

const HAN_CHAR = /[\u3400-\u4DBF\u4E00-\u9FFF]/;

// Common German words that English lyrics don't use (not die, so, was, in, an).
const GERMAN_WORDS = new Set(
	"ich du er wir ihr nicht und ist bin bist sind ein eine einen mich dich mir dir uns euch auf mit zu nur wenn auch kein keine sich hab habe hast wie der das den dem noch schon doch mein dein sein nach für über immer".split(
		" ",
	),
);

/** Chinese when a line has Han characters; German when enough words are common German ones. */
export function songLanguage(lines: string[]): Lang | null {
	const text = lines.join("\n");
	if (HAN_CHAR.test(text)) return "zh";
	const words = text.toLowerCase().match(/\p{L}+/gu) ?? [];
	const german = words.filter((w) => GERMAN_WORDS.has(w)).length;
	return words.length >= 8 && german / words.length >= 0.15 ? "de" : null;
}

/** Whether a line has anything to study: Han characters, or for German any letters. */
export function hasStudyText(line: string, lang: Lang): boolean {
	return lang === "de" ? /\p{L}/u.test(line) : HAN_CHAR.test(line);
}

/** What is highlighted one at a time as it is sung: characters, or German words. */
export function sungUnits(
	line: string,
	words: WordInfo[] | undefined,
	lang: Lang,
): number {
	if (lang === "de") return words?.length ?? 0;
	return (line.match(new RegExp(HAN_CHAR, "g")) ?? []).length;
}

/**
 * The text between German words (spaces and punctuation, which the word list leaves out):
 * entry i comes before word i, and the last entry after the last word.
 */
export function wordGaps(line: string, words: WordInfo[]): string[] {
	const gaps: string[] = [];
	let at = 0;
	for (const word of words) {
		const found = line.indexOf(word.text, at);
		if (found < 0) {
			gaps.push(" ");
			continue;
		}
		gaps.push(line.slice(at, found));
		at = found + word.text.length;
	}
	gaps.push(line.slice(at));
	return gaps;
}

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
 * The song line each of Spotify's rows shows, or -1 for its extra rows: the longest in-order match,
 * so a repeated chorus line keeps its own copy. Ties go to later rows and lines, since Spotify's extras sit above.
 */
export function alignRows(rows: string[], songLines: string[]): number[] {
	const a = rows.map((r) => r.trim());
	const b = songLines.map((l) => l.trim());
	const best = Array.from({ length: a.length + 1 }, () =>
		new Array<number>(b.length + 1).fill(0),
	);
	for (let i = 1; i <= a.length; i++) {
		for (let j = 1; j <= b.length; j++) {
			const row = best[i] as number[];
			const above = best[i - 1] as number[];
			row[j] =
				a[i - 1] === b[j - 1]
					? (above[j - 1] as number) + 1
					: Math.max(above[j] as number, row[j - 1] as number);
		}
	}
	const lines = new Array<number>(a.length).fill(-1);
	let i = a.length;
	let j = b.length;
	while (i > 0 && j > 0) {
		const here = (best[i] as number[])[j] as number;
		if (
			a[i - 1] === b[j - 1] &&
			here === ((best[i - 1] as number[])[j - 1] as number) + 1
		) {
			lines[i - 1] = j - 1;
			i--;
			j--;
		} else if (((best[i] as number[])[j - 1] as number) === here) j--;
		else i--;
	}
	return lines;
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
export function phraseGroups(
	line: string,
	words: WordInfo[],
	lang: Lang = "zh",
): number[][] {
	// German keeps "Hab's" or "Schritt-für-Schritt" whole; only spaces break it.
	const sizes = line
		.split(lang === "de" ? /\s+/u : /[\s\p{P}]+/u)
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
		case "added":
			return `Added a card for ${char} and started it in Anki`;
		case "no-sentence":
			return `No Tatoeba sentence uses ${char}, so there is no card to add`;
		default:
			return `Couldn't start ${char}`;
	}
}

export function syllables(word: WordInfo): string[] {
	const han = [...word.text].filter((c) =>
		/[\u3400-\u4DBF\u4E00-\u9FFF]/.test(c),
	);
	const split = word.pinyin.split(/\s+/).filter(Boolean);
	if (split.length === han.length) return split;
	return han.map((c) => word.chars.find((x) => x.char === c)?.pinyin ?? "");
}

const LONGEST_SUNG_LINE_MS = 8000;

/** Instrumental gaps between lines would make a song look slow. */
export function singingPace(
	lines: string[],
	starts: number[],
	lang: Lang = "zh",
): number {
	let chars = 0;
	let ms = 0;
	lines.forEach((line, i) => {
		const count =
			lang === "de"
				? (line.match(/\p{L}+(?:['’-]\p{L}+)*/gu) ?? []).length
				: (line.match(new RegExp(HAN_CHAR, "g")) ?? []).length;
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
