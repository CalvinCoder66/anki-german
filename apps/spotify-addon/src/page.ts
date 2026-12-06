import * as OpenCC from "opencc-js/t2cn";

const LYRIC_SCOPE = '[data-testid*="lyric" i], [class*="lyric" i]';

export const LINE_TEXT = ".lyrics-lyricsContent-text";

export const OURS = ".sl-line, .sl-panel";

export const HAN = /[\u3400-\u4DBF\u4E00-\u9FFF]/;

export const toSimplified = OpenCC.Converter({ from: "tw", to: "cn" });

function useHanFont(el: HTMLElement): void {
	if (el.dataset.simplifiedFont) return;
	el.dataset.simplifiedFont = "1";
	el.lang = "zh-CN";
	el.style.fontFamily = `"SimplifiedLyricsHan", ${getComputedStyle(el).fontFamily}`;
}

export function convertNode(node: Node): void {
	const text = node.nodeValue;
	const parent = node.parentElement;
	if (!text || !HAN.test(text) || !parent || parent.closest(OURS)) return;
	if (!parent.closest(LYRIC_SCOPE)) return;
	useHanFont(parent);
	const simplified = toSimplified(text);
	if (simplified !== text) node.nodeValue = simplified;
}

export function convertTree(root: Node): void {
	if (root.nodeType === Node.TEXT_NODE) {
		convertNode(root);
		return;
	}
	if (!(root instanceof Element) || root.closest(OURS)) return;
	const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
	while (walker.nextNode()) convertNode(walker.currentNode);
}

export function reactText(el: HTMLElement): string {
	return [...el.childNodes]
		.filter((n) => n.nodeType === Node.TEXT_NODE)
		.map((n) => n.nodeValue ?? "")
		.join("");
}

export function lineTextFor(node: Node): HTMLElement | null {
	const el = node instanceof Element ? node : node.parentElement;
	if (!el || el.closest(OURS)) return null;
	return el.closest<HTMLElement>(LINE_TEXT);
}

export function div(className: string, text = ""): HTMLDivElement {
	const d = document.createElement("div");
	d.className = className;
	d.textContent = text;
	return d;
}

export function lyricsView(): HTMLElement | null {
	for (const el of document.querySelectorAll<HTMLElement>(".sl-line")) {
		if (el.closest('[data-testid="lyrics-npv-section"]')) continue;
		for (let a = el.parentElement; a; a = a.parentElement) {
			const overflow = getComputedStyle(a).overflowY;
			if (
				(overflow === "auto" || overflow === "scroll") &&
				a.scrollHeight > a.clientHeight + 1
			)
				return a;
		}
	}
	return null;
}

export function fullViewLines(): HTMLElement[] {
	return [...document.querySelectorAll<HTMLElement>(".sl-line")].filter(
		(b) => !b.closest('[data-testid="lyrics-npv-section"]'),
	);
}
