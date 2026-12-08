import { selfTest, status } from "./checks";
import { guarded, HELPER, post, RETRY_MS } from "./helper-api";
import { info } from "./info";
import { jumpTo } from "./input";
import { hasStudyText } from "./lines";
import { fullViewLines, LINE_TEXT, reactText } from "./page";
import { closePanel, openPanel, panel } from "./panel";
import {
	englishOn,
	lineIndexOf,
	renderAll,
	rendered,
	toggleEnglish,
	togglePinyin,
} from "./render";
import { song } from "./song";

function rect(el: Element | null | undefined) {
	if (!el) return null;
	const r = el.getBoundingClientRect();
	return [r.left, r.top, r.width, r.height].map(Math.round);
}

function wordEl(line: number, word: number): HTMLElement | null {
	return document.querySelector<HTMLElement>(
		`.sl-word[data-line="${line}"][data-word="${word}"]`,
	);
}

/** Answers carry shapes and states, never lyric text. */
const ACTIONS: Record<string, (a: Record<string, unknown>) => unknown> = {
	state: () => ({
		status: status(),
		view: Spicetify.Platform?.History?.location?.pathname,
		progress: Math.round(Spicetify.Player.getProgress()),
		info: rect(info && !info.hidden ? info : null),
		panel: rect(panel),
	}),
	dom: () => {
		const chain = [];
		for (let a = fullViewLines()[0] as Element | null; a; a = a.parentElement) {
			chain.push({
				tag: a.tagName,
				cls: String(a.className).slice(0, 80),
				testid: a.getAttribute("data-testid"),
				overflowY: getComputedStyle(a).overflowY,
				scroll: [a.scrollHeight, a.clientHeight],
				rect: rect(a),
			});
		}
		return chain;
	},
	lines: () =>
		fullViewLines().map((box) => ({
			line: Number(box.dataset.line),
			rect: rect(box),
			fontSize: [
				box,
				box.parentElement,
				box.parentElement?.parentElement,
				box.parentElement?.parentElement?.parentElement,
			].map((e) =>
				e
					? `${getComputedStyle(e).fontSize} ${getComputedStyle(e).transitionProperty}`
					: null,
			),
			lineHeight: getComputedStyle(box).lineHeight,
			phrases: [...box.querySelectorAll(".sl-phrase")].map(rect),
		})),
	undrawn: () => {
		const current = song;
		if (!current) return { error: "no song" };
		return [...document.querySelectorAll<HTMLElement>(LINE_TEXT)]
			.filter((el) => !el.closest('[data-testid="lyrics-npv-section"]'))
			.map((el) => ({
				index: lineIndexOf(el, current),
				ownText: hasStudyText(reactText(el), current.lang),
				hasBox: Boolean(el.querySelector(":scope > .sl-line")),
				tracked: rendered.has(el),
				connected: el.isConnected,
			}));
	},
	render: () => {
		renderAll();
		return { drawn: document.querySelectorAll(".sl-line").length };
	},
	lyrics: () => Spicetify.Platform?.History?.push("/lyrics"),
	play: (a) => Spicetify.Player.playUri(String(a.uri)),
	seek: (a) => Spicetify.Player.seek(Number(a.ms)),
	pause: () => Spicetify.Player.pause(),
	resume: () => Spicetify.Player.play(),
	word: (a) => {
		const el = wordEl(Number(a.line), Number(a.word));
		if (!el) return { error: "word not on screen" };
		openPanel(Number(a.line), Number(a.word), el.getBoundingClientRect());
		return {
			panel: rect(panel),
			learnButtons: panel?.querySelectorAll("[data-action=learn]").length,
		};
	},
	style: (a) =>
		[...document.querySelectorAll(String(a.selector))].slice(0, 5).map((el) => {
			const css = getComputedStyle(el);
			return {
				rect: rect(el),
				...Object.fromEntries(
					String(a.props ?? "")
						.split(",")
						.filter(Boolean)
						.map((p) => [p, css.getPropertyValue(p)]),
				),
			};
		}),
	panelInfo: () => ({
		recall: [...(panel?.querySelectorAll(".sl-recall") ?? [])].map(
			(e) => `${e.textContent} ${e.className}`,
		),
		playButtons: panel?.querySelectorAll("[data-action=play]").length,
		meaning: Boolean(panel?.querySelector(".sl-panel-gloss")),
		learnable: Boolean(panel?.querySelector(".sl-recall")),
		chars: [...(panel?.querySelector(".sl-panel-word")?.textContent ?? "")]
			.length,
	}),
	soundBytes: async (a) => {
		const res = await fetch(`${HELPER}/api/sound`, {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({
				text: a.text,
				pinyin: a.pinyin ?? "",
				lang: song?.lang ?? "zh",
			}),
		});
		return { status: res.status, bytes: (await res.blob()).size };
	},
	pinyin: () => {
		const moved = togglePinyin();
		const c = document.querySelector<HTMLElement>(".sl-line .sl-c");
		return {
			on: document.body.classList.contains("sl-pinyin-on"),
			moved,
			hasReading: Boolean(c?.dataset.py),
			above: c ? getComputedStyle(c, "::before").content !== "none" : false,
		};
	},
	selftest: () => selfTest(),
	close: () => closePanel(),
	reload: () => ({ reloading: true }),
	jump: (a) => jumpTo(Number(a.line)),
	english: () => ({ moved: toggleEnglish(), on: englishOn }),
};

async function takeCommand(): Promise<void> {
	const { command } = await post<{
		command: ({ id: string; action: string } & Record<string, unknown>) | null;
	}>("/api/control/next", {});
	if (!command) return;
	let result: unknown;
	try {
		const run = ACTIONS[command.action];
		result = run
			? ((await run(command)) ?? { ok: true })
			: { error: `unknown action ${command.action}` };
	} catch (error) {
		result = { error: String(error) };
	}
	await post("/api/control/answer", { id: command.id, result });
	// Only once answered, so the caller hears back before the page goes.
	if (command.action === "reload") location.reload();
}

export async function takeCommands(): Promise<void> {
	for (;;) {
		if (!(await guarded(takeCommand)))
			await new Promise((r) => setTimeout(r, RETRY_MS));
	}
}
