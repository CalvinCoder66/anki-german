import {
	currentLineIndex,
	hasStudyText,
	lineStarts,
	singingPace,
} from "./lines";
import { div, fullViewLines, lyricsView } from "./page";
import { type Song, song } from "./song";

export let info: HTMLDivElement | null = null;

function infoRow(label: string, value: string, verdict = ""): HTMLDivElement {
	const row = div("sl-info-row");
	const v = div(`sl-info-value ${verdict}`, value);
	row.append(div("sl-info-label", label), v);
	return row;
}

function englishRow(current: Song): HTMLDivElement {
	if (current.translation) return infoRow("English", "Ready", "sl-good");
	if (current.translationStatus === "translating")
		return infoRow("English", "Translating", "sl-unsure");
	const row = infoRow("English", "");
	const button = document.createElement("button");
	button.className = "sl-translate";
	button.dataset.action = "translate";
	button.textContent =
		current.translationStatus === "failed" ? "Retry" : "Translate";
	row.lastElementChild?.replaceChildren(button);
	return row;
}

const INFO_WIDTH = 224;

const INFO_MARGIN = 24;

function placeInfo(box: HTMLDivElement, view: HTMLElement): void {
	const viewRect = view.getBoundingClientRect();
	let left = Number.POSITIVE_INFINITY;
	let right = Number.NEGATIVE_INFINITY;
	for (const line of fullViewLines()) {
		for (const w of line.querySelectorAll(".sl-word, .sl-eye")) {
			const r = w.getBoundingClientRect();
			left = Math.min(left, r.left);
			right = Math.max(right, r.right);
		}
	}
	const needed = INFO_WIDTH + 2 * INFO_MARGIN;
	let x = viewRect.right - INFO_MARGIN;
	let compact = false;
	if (viewRect.right - right >= needed) x = right + INFO_MARGIN;
	else if (left - viewRect.left >= needed) x = viewRect.left + INFO_MARGIN;
	else compact = true;
	box.classList.toggle("sl-info-compact", compact);
	box.style.left = compact ? "" : `${x}px`;
	box.style.right = compact ? `${innerWidth - x}px` : "";
	box.style.top = `${viewRect.top + 16}px`;
}

export function updateInfo(): void {
	const current = song;
	const view = current?.words ? lyricsView() : null;
	if (!info) {
		info = div("sl-info");
		document.body.appendChild(info);
	}
	if (!current || !view) {
		info.hidden = true;
		return;
	}
	placeInfo(info, view);
	const german = current.lang === "de";
	const han = current.lines.filter((l) => hasStudyText(l, current.lang)).length;
	const timed = current.timedLines ?? 0;
	const starts = lineStarts(current.starts, current.charTimes);
	const line = currentLineIndex(starts, Spicetify.Player.getProgress());
	const rows = [
		current.charTimes
			? infoRow("Timing", `Word-exact ${timed}/${han}`, "sl-good")
			: infoRow("Timing", "Line only", "sl-unsure"),
		englishRow(current),
		infoRow(
			"Known",
			current.total
				? `${Math.round((1 - current.unknown.size / current.total) * 100)}%`
				: "-",
		),
		infoRow(
			"Pace",
			`${singingPace(current.lines, starts, current.lang).toFixed(1)} ${german ? "words" : "chars"}/s`,
		),
		infoRow("Line", `${Math.max(line + 1, 0)}/${current.lines.length}`),
	];
	const hints = div("sl-info-hints");
	hints.append(
		infoRow("Click a word", "meaning"),
		infoRow("Double-click", "play line"),
		infoRow("E", "English"),
		infoRow("P", german ? "base form" : "pinyin"),
	);
	info.replaceChildren(...rows, hints);
	info.hidden = false;
}
