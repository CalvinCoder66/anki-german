import { report } from "./helper-api";
import { info } from "./info";
import { currentLineIndex, hasStudyText, lineStarts } from "./lines";
import { fullViewLines, LINE_TEXT, reactText } from "./page";
import { closePanel, openPanel, panel } from "./panel";
import { renderMisses, shownKey, toggleEnglish, togglePinyin } from "./render";
import { song } from "./song";

function layout(): string {
	const current = song;
	if (!current) return "layout=-";
	let outOfOrder = 0;
	let wrongText = 0;
	let splitWords = 0;
	let maxRows = 0;
	let previous = -1;
	for (const box of document.querySelectorAll<HTMLElement>(".sl-line")) {
		if (box.closest('[data-testid="lyrics-npv-section"]')) continue;
		const line = Number(box.dataset.line);
		if (line < previous) outOfOrder++;
		previous = line;
		const source = box.parentElement ? reactText(box.parentElement) : "";
		if (source.trim() !== (current.lines[line] ?? "").trim()) wrongText++;
		const tops = new Set<number>();
		for (const word of box.querySelectorAll<HTMLElement>(".sl-word")) {
			const rects = word.getClientRects();
			if (rects.length > 1) splitWords++;
			if (rects[0]) tops.add(Math.round(rects[0].top));
		}
		maxRows = Math.max(maxRows, tops.size);
	}
	const infoRect = info && !info.hidden ? info.getBoundingClientRect() : null;
	const covered = infoRect
		? fullViewLines()
				.flatMap((b) => [...b.querySelectorAll<HTMLElement>(".sl-word")])
				.filter((w) => {
					const r = w.getBoundingClientRect();
					return (
						r.left < infoRect.right &&
						r.right > infoRect.left &&
						r.top < infoRect.bottom &&
						r.bottom > infoRect.top
					);
				}).length
		: 0;
	return `outOfOrder=${outOfOrder} wrongText=${wrongText} splitWords=${splitWords} maxRows=${maxRows} infoShown=${infoRect ? `${Math.round(infoRect.left)},${Math.round(infoRect.top)}` : "no"} window=${innerWidth}x${innerHeight} wordsUnderInfo=${covered}`;
}

function onScreen(r: DOMRect): boolean {
	return (
		r.top >= 0 &&
		r.left >= 0 &&
		r.bottom <= innerHeight &&
		r.right <= innerWidth
	);
}

function textRows(el: Element): number {
	const range = document.createRange();
	range.selectNodeContents(el);
	return new Set([...range.getClientRects()].map((r) => Math.round(r.top)))
		.size;
}

/** What is wrong with the open word panel's layout, for selftest and the browser tests. */
export function panelLayoutProblems(box: HTMLElement): string[] {
	const problems: string[] = [];
	const outer = box.getBoundingClientRect();
	if (!onScreen(outer)) problems.push("panel off-screen");
	for (const el of box.querySelectorAll<HTMLElement>("*")) {
		const r = el.getBoundingClientRect();
		if (r.right > outer.right + 1 || r.bottom > outer.bottom + 1)
			problems.push(`${el.className || el.tagName} overflows`);
	}
	for (const b of box.querySelectorAll<HTMLElement>(".sl-play")) {
		const r = b.getBoundingClientRect();
		if (Math.abs(r.width - r.height) > 1 || r.width < 18)
			problems.push(
				`play button ${Math.round(r.width)}x${Math.round(r.height)}`,
			);
		const icon = b.querySelector("svg")?.getBoundingClientRect();
		const off = icon
			? Math.max(
					Math.abs(icon.x + icon.width / 2 - (r.x + r.width / 2)),
					Math.abs(icon.y + icon.height / 2 - (r.y + r.height / 2)),
				)
			: Number.POSITIVE_INFINITY;
		if (off > 1) problems.push(`play icon ${Math.round(off)}px off-centre`);
	}
	for (const el of box.querySelectorAll<HTMLElement>(
		"button[data-action=learn], .sl-recall, .sl-panel-level, .sl-panel-word, .sl-panel-char",
	))
		if (textRows(el) > 1)
			problems.push(`"${el.textContent}" wraps onto ${textRows(el)} rows`);
	for (const el of box.querySelectorAll<HTMLElement>(
		".sl-panel-muted, .sl-panel-gloss",
	))
		if (textRows(el) > 2)
			problems.push(`"${el.textContent}" squeezed onto ${textRows(el)} rows`);
	return problems;
}

/** Opens every drawn word's panel, without asking Anki for recall, and counts Start learning buttons for characters the deck lacks. */
function learnOffersForMissing(lines: HTMLElement[]): number {
	const notInDeck = song?.notInDeck ?? new Set<string>();
	let offered = 0;
	for (const w of lines.flatMap((b) => [
		...b.querySelectorAll<HTMLElement>(".sl-word"),
	])) {
		openPanel(
			Number(w.dataset.line),
			Number(w.dataset.word),
			w.getBoundingClientRect(),
			false,
		);
		for (const b of panel?.querySelectorAll<HTMLElement>(
			"[data-action=learn]",
		) ?? [])
			if (notInDeck.has(b.dataset.char ?? "")) offered++;
	}
	closePanel();
	return offered;
}

export async function selfTest(): Promise<Record<string, boolean | string>> {
	const lines = fullViewLines();
	const bare = [...document.querySelectorAll<HTMLElement>(LINE_TEXT)].filter(
		(el) =>
			!el.closest('[data-testid="lyrics-npv-section"]') &&
			hasStudyText(reactText(el), song?.lang ?? "zh") &&
			!el.querySelector(":scope > .sl-line"),
	);
	const sizes = new Set(lines.map((b) => getComputedStyle(b).fontSize));
	const lefts = lines.flatMap((b) => {
		const box = b.getBoundingClientRect().left;
		return [...b.querySelectorAll(".sl-word")]
			.map((w) => w.getBoundingClientRect().left - box)
			.filter((x) => x < 2);
	});
	const rowStarts = lines.every((b) => {
		const tops = new Map<number, number>();
		for (const w of b.querySelectorAll(".sl-word")) {
			const r = w.getBoundingClientRect();
			const top = Math.round(r.top);
			tops.set(top, Math.min(tops.get(top) ?? r.left, r.left));
		}
		const starts = [...tops.values()];
		return starts.every((x) => Math.abs(x - (starts[0] ?? x)) < 2);
	});
	const pinyinMoves = [togglePinyin(), togglePinyin()];
	const englishMoves = [toggleEnglish()];
	const allEnglish = lines.every(
		(b) => !b.querySelector<HTMLElement>(".sl-en")?.hidden,
	);
	englishMoves.push(toggleEnglish());
	const word = lines
		.flatMap((b) => [...b.querySelectorAll<HTMLElement>(".sl-word")])
		.find((w) => onScreen(w.getBoundingClientRect()));
	let panelOk: boolean | string = "no word on screen";
	if (word) {
		openPanel(
			Number(word.dataset.line),
			Number(word.dataset.word),
			word.getBoundingClientRect(),
		);
		await new Promise((r) => setTimeout(r, 1500));
		const problems = [
			!panel && "no panel",
			panel && !onScreen(panel.getBoundingClientRect()) && "off-screen",
			!panel?.querySelector("[data-action=play]") && "no play button",
			[...(panel?.querySelectorAll(".sl-recall") ?? [])].some(
				(e) => !e.textContent,
			) && "recall not loaded",
			...(panel ? panelLayoutProblems(panel) : []),
		].filter(Boolean);
		panelOk = problems.length === 0 || problems.join(", ");
		closePanel();
	}
	const offersMissing = learnOffersForMissing(lines);
	const infoRect = info && !info.hidden ? info.getBoundingClientRect() : null;
	const layoutText = layout();
	return {
		lyricsViewOpen: lines.length > 0 || "open the full lyrics view first",
		everyLineDrawn: bare.length === 0 || `${bare.length} bare`,
		linesInOrder: layoutText.includes("outOfOrder=0"),
		linesShowOwnText: layoutText.includes("wrongText=0"),
		noWordSplitAcrossRows: layoutText.includes("splitWords=0"),
		oneFontSize: sizes.size <= 1 || [...sizes].join(","),
		noIndentedRows:
			(rowStarts && lefts.length > 0) || "rows start at different x",
		infoBoxOnScreen:
			(!!infoRect && onScreen(infoRect)) || "missing or off-screen",
		infoCoversNoWords: layoutText.includes("wordsUnderInfo=0"),
		pinyinKeepsPlace:
			pinyinMoves.every((m) => Math.abs(m) <= 2) || pinyinMoves.join(","),
		englishKeepsPlace:
			englishMoves.every((m) => Math.abs(m) <= 2) || englishMoves.join(","),
		englishShowsOnEveryLine: allEnglish,
		learnOnlyForDeckCharacters:
			offersMissing === 0 || `${offersMissing} offered`,
		wordPanelWorks: panelOk,
	};
}

let lastStatus = "";

/** Without lyric text, since it lands in the helper's log. */
export function status(): string {
	const current = song;
	const boxes = [...document.querySelectorAll<HTMLElement>(".sl-line")];
	const english = boxes.filter((b) =>
		b.querySelector(".sl-en")?.textContent?.trim(),
	);
	const translation = current?.translation
		? `${current.translation.filter((t) => t.en).length} lines`
		: (current?.translationStatus ?? "-");
	return [
		`track=${Spicetify.Player.data?.item?.uri ?? "-"}`,
		`song=${current ? `${current.lines.length} lines` : "none"}`,
		`words=${current?.words ? "yes" : "no"}`,
		`notInDeck=${current?.notInDeck.size ?? "-"}`,
		`translation=${current ? translation : "-"}`,
		`timing=${current?.charTimes ? "netease" : "line"}`,
		`lyricLinesOnScreen=${document.querySelectorAll(LINE_TEXT).length}`,
		`drawn=${boxes.length}`,
		`withEnglish=${english.length}`,
		`active=${shownKey || "-"}`,
		layout(),
		`renders=${[...renderMisses].map(([k, v]) => `${k.replaceAll(" ", "-")}:${v}`).join(",")}`,
	].join(" ");
}

let lastClock = 0;

export function reportStatus(): void {
	const now = status();
	const clockDue = song !== null && Date.now() - lastClock > 10000;
	const same =
		now.replace(/active=\S+/, "") === lastStatus.replace(/active=\S+/, "");
	if (same && !clockDue) return;
	lastStatus = now;
	if (clockDue) lastClock = Date.now();
	const progress = Spicetify.Player.getProgress();
	const starts = song ? lineStarts(song.starts, song.charTimes) : [];
	report(
		`status ${now} progress=${Math.round(progress)} line=${currentLineIndex(starts, progress)} firstStart=${starts[0] ?? "-"} lastStart=${starts.at(-1) ?? "-"}`,
	);
}
