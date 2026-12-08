import { beforeAll, describe, expect, it, vi } from "vitest";
import { page } from "vitest/browser";
import { panelLayoutProblems } from "./checks";
import type { WordInfo } from "./lines";
import { closePanel, openPanel, panel } from "./panel";
import { setSong } from "./song";
import { addStyles } from "./styles";

const GERMAN: WordInfo = {
	text: "Geschwindigkeitsbegrenzungen",
	pinyin: "Geschwindigkeitsbegrenzung",
	chars: [
		{
			char: "Geschwindigkeitsbegrenzung",
			pinyin: "die · B2",
			gloss: "speed limit; a legal maximum speed for vehicles on a road",
		},
	],
};
const SEPARABLE: WordInfo = {
	text: "rufe",
	pinyin: "anrufen",
	chars: [
		{ char: "anrufen", pinyin: "A1", gloss: "to call, to ring; to call on" },
	],
};
const FUNCTION_WORD: WordInfo = {
	text: "von",
	pinyin: "",
	chars: [],
	gloss: "from; of; by; about",
};
const CHINESE: WordInfo = {
	text: "街道",
	pinyin: "jiēdào",
	chars: [
		{ char: "街", pinyin: "jiē", gloss: "street" },
		{ char: "道", pinyin: "dào", gloss: "road; way; to say" },
	],
};

beforeAll(() => {
	vi.stubGlobal("Spicetify", { Player: { getProgress: () => 0 } });
	// Anki closed: recall comes back empty, so every row shows "Not in your deck".
	vi.stubGlobal("fetch", async () => new Response("{}"));
	// Spotify's own page styles buttons and text; the panel must look the same under them.
	const host = document.createElement("style");
	host.textContent = `body { font: 400 16px/1.7 serif; background: #121212; }
button { font: 700 18px/30px serif; padding: 6px 12px; letter-spacing: 0.2em;
  box-sizing: content-box; min-width: 32px; text-indent: 4px; }`;
	document.head.append(host);
	addStyles();
});

async function open(lang: "de" | "zh", word: WordInfo): Promise<HTMLElement> {
	const units = word.chars.map((c) => c.char);
	setSong({
		uri: `spotify:track:${lang}`,
		lang,
		lines: [word.text],
		starts: [0],
		words: [[word]],
		unknown: new Set(units),
		notInDeck: new Set(),
		translationStatus: "not-asked",
	});
	openPanel(0, 0, new DOMRect(40, 40, 120, 30));
	if (word.chars.length)
		await vi.waitFor(() =>
			expect(panel?.querySelector(".sl-recall")?.textContent).toBeTruthy(),
		);
	return panel as HTMLElement;
}

describe("word panel layout", () => {
	for (const [name, lang, word] of [
		["long German noun", "de", GERMAN],
		["German separable verb", "de", SEPARABLE],
		["German word no card teaches", "de", FUNCTION_WORD],
		["two-character Chinese word", "zh", CHINESE],
	] as const) {
		it(`fits a ${name}`, async () => {
			const box = await open(lang, word);
			// Saved under src/__screenshots__/ (gitignored) for a look at the panel.
			await page.screenshot({ element: box });
			expect(panelLayoutProblems(box)).toEqual([]);
			const meaning = word.gloss || word.chars[0]?.gloss || "";
			expect(box.textContent).toContain(meaning.split(";")[0]);
			closePanel();
		});
	}
});
