// @vitest-environment happy-dom
import { describe, expect, it } from "vitest";
import { fakeLyricsPage, loadSong } from "./lyrics-page.fixture";
import { englishOn, renderAll, toggleEnglish } from "./render";

const chorus = ["夜里的风", "吹过安静的街", "夜里的风", "回到原地", "夜里的风"];

function drawnLines(): number[] {
	return [...document.querySelectorAll<HTMLElement>(".sl-line")].map((b) =>
		Number(b.dataset.line),
	);
}

describe("renderAll", () => {
	it("draws a repeated chorus line as its own copy when Spotify adds rows above", () => {
		loadSong(chorus);
		fakeLyricsPage(["♪", "♪", ...chorus]);
		renderAll();
		expect(drawnLines()).toEqual([0, 1, 2, 3, 4]);
	});

	it("shows English on every line, not just one", () => {
		loadSong(chorus);
		fakeLyricsPage(chorus);
		renderAll();
		if (!englishOn) toggleEnglish();
		const hidden = [...document.querySelectorAll<HTMLElement>(".sl-en")].filter(
			(e) => e.hidden,
		);
		expect(hidden).toHaveLength(0);
		toggleEnglish();
	});
});
