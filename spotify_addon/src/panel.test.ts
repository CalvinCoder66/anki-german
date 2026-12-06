// @vitest-environment happy-dom
import { describe, expect, it } from "vitest";
import { fakeLyricsPage, loadSong } from "./lyrics-page.fixture";
import { closePanel, openPanel, panel } from "./panel";
import { renderAll } from "./render";

function learnButtons(line: number, word: number): string[] {
	openPanel(line, word, new DOMRect(), false);
	const chars = [
		...(panel?.querySelectorAll<HTMLElement>("[data-action=learn]") ?? []),
	].map((b) => b.dataset.char ?? "");
	closePanel();
	return chars;
}

describe("word panel", () => {
	it("offers Start learning only for characters the deck has", () => {
		const lines = ["妳在风里"];
		loadSong(lines, "妳风", "妳");
		fakeLyricsPage(lines);
		renderAll();
		expect(learnButtons(0, 0)).toEqual([]);
		expect(learnButtons(0, 2)).toEqual(["风"]);
	});
});
