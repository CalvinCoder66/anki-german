import { guarded, report } from "./helper-api";
import { translate } from "./loading";
import { closePanel, learn, openPanel, panel, playSound } from "./panel";
import { toggleEnglish, togglePinyin } from "./render";
import { song } from "./song";

export const CAPTURED = [
	"pointerdown",
	"pointerup",
	"mousedown",
	"mouseup",
	"click",
	"dblclick",
];

const DOUBLE_CLICK_MS = 250;

let panelTimer = 0;

export function jumpTo(line: number): void {
	const start = song?.starts[line];
	if (start === undefined) return;
	Spicetify.Player.seek(start);
	report(`jumped to line ${line}`);
}

export function onCapturedEvent(event: Event): void {
	const target = event.target instanceof Element ? event.target : null;
	if (target?.closest("[data-action=translate]")) {
		event.stopImmediatePropagation();
		// The info box is redrawn twice a second, which can swallow a click, so a press counts.
		if (event.type === "pointerdown" && song) void translate(song);
		return;
	}
	const hit = target?.closest<HTMLElement>(".sl-word, .sl-eye, .sl-panel");
	if (!hit) {
		if (event.type === "click" && panel) closePanel();
		return;
	}
	// Spotify jumps to a lyric line on click; words, the English toggle and the panel must not.
	event.stopImmediatePropagation();
	if (event.type === "dblclick" && hit.classList.contains("sl-word")) {
		clearTimeout(panelTimer);
		closePanel();
		jumpTo(Number(hit.dataset.line));
		return;
	}
	if (event.type !== "click") return;
	event.preventDefault();
	if (hit.classList.contains("sl-eye")) {
		toggleEnglish();
	} else if (hit.classList.contains("sl-word")) {
		if ((event as MouseEvent).detail > 1) return;
		const anchor = hit.getBoundingClientRect();
		clearTimeout(panelTimer);
		// Wait out a possible second click, which jumps to the line instead.
		panelTimer = window.setTimeout(
			() =>
				openPanel(Number(hit.dataset.line), Number(hit.dataset.word), anchor),
			DOUBLE_CLICK_MS,
		);
	} else {
		const play = target?.closest<HTMLElement>("[data-action=play]");
		if (play?.dataset.text) {
			void guarded(() =>
				playSound(play.dataset.text ?? "", play.dataset.pinyin ?? ""),
			);
			return;
		}
		const button = target?.closest<HTMLElement>("[data-action=learn]");
		if (button?.dataset.char) void learn(button.dataset.char);
	}
}

export function onKey(event: KeyboardEvent): void {
	if (event.key === "Escape") {
		closePanel();
		return;
	}
	const key = event.key.toLowerCase();
	if (
		(key !== "e" && key !== "p") ||
		event.ctrlKey ||
		event.altKey ||
		event.metaKey
	)
		return;
	const t = event.target;
	if (
		t instanceof HTMLElement &&
		(t.isContentEditable || /^(INPUT|TEXTAREA)$/.test(t.tagName))
	) {
		return;
	}
	if (key === "p") togglePinyin();
	else toggleEnglish();
}
