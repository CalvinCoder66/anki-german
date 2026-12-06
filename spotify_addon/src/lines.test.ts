import { describe, expect, it } from "vitest";
import {
	canStartLearning,
	charSpans,
	charStartTimes,
	currentLineIndex,
	learnMessage,
	lineIndexFor,
	lineStarts,
	phraseGroups,
	recallLabel,
	singingPace,
	sungCount,
	syllables,
} from "./lines";

const song = ["夜里的风", "吹过安静的街", "夜里的风", "回到原地"];

describe("currentLineIndex", () => {
	it("picks the last line that has started", () => {
		expect(currentLineIndex([0, 1000, 2000], 1500)).toBe(1);
		expect(currentLineIndex([500, 1000], 100)).toBe(-1);
		expect(currentLineIndex([0, 1000], 9999)).toBe(1);
	});
});

describe("lineIndexFor", () => {
	it("trusts position when every line is shown", () => {
		expect(lineIndexFor("夜里的风", 2, 4, song)).toBe(2);
	});

	it("picks the repeated line nearest the element's position", () => {
		expect(lineIndexFor("夜里的风", 3, 5, song)).toBe(2);
		expect(lineIndexFor("夜里的风", 0, 5, song)).toBe(0);
	});

	it("takes the line after the one drawn above it, wherever extra rows shift the count", () => {
		const chorus = [...song, "夜里的风"];
		expect(lineIndexFor("夜里的风", 4, 7, chorus, 1)).toBe(2);
	});

	it("returns -1 for text that is not a song line", () => {
		expect(lineIndexFor("别的", 0, 4, song)).toBe(-1);
	});
});

describe("charSpans", () => {
	it("marks characters not yet known", () => {
		const word = { text: "安静", pinyin: "ān jìng", chars: [] };
		expect(charSpans(word, new Set(["静"]))).toEqual([
			{ char: "安", isNew: false },
			{ char: "静", isNew: true },
		]);
	});
});

describe("charStartTimes", () => {
	it("uses NetEase times when they cover the line", () => {
		expect(charStartTimes([10, 20], 0, 1000, 2)).toEqual([10, 20]);
	});

	it("spreads characters over most of the gap when untimed", () => {
		expect(charStartTimes(null, 1000, 2000, 2)).toEqual([1000, 1425]);
	});

	it("keeps a typical pace when the gap to the next line is long", () => {
		expect(charStartTimes(null, 0, 60000, 2)).toEqual([0, 450]);
		expect(charStartTimes([5], 0, undefined, 2)).toEqual([0, 450]);
	});
});

describe("lineStarts", () => {
	it("prefers NetEase's first character time", () => {
		expect(lineStarts([0, 1000, 2000], [null, [1200, 1400], []])).toEqual([
			0, 1200, 2000,
		]);
		expect(lineStarts([0, 1000], undefined)).toEqual([0, 1000]);
	});
});

describe("sungCount", () => {
	it("counts characters already started", () => {
		expect(sungCount([0, 450, 900], 500)).toBe(2);
	});
});

describe("learnMessage", () => {
	it("says what happened in Anki", () => {
		expect(learnMessage("静", "started")).toBe("Now learning 静 in Anki");
		expect(learnMessage("静", "missing")).toBe("静 isn't in your deck");
	});
});

describe("phraseGroups", () => {
	const w = (text: string) => ({ text, pinyin: "", chars: [] });

	it("groups words by the phrases spaces mark", () => {
		const words = [w("夜里"), w("的"), w("风"), w("吹过"), w("街")];
		expect(phraseGroups("夜里的风 吹过街", words)).toEqual([
			[0, 1, 2],
			[3, 4],
		]);
	});

	it("treats punctuation as a phrase break and keeps a line without one whole", () => {
		expect(phraseGroups("夜风，回家", [w("夜风"), w("回家")])).toEqual([
			[0],
			[1],
		]);
		expect(phraseGroups("夜里的风", [w("夜里"), w("的风")])).toEqual([[0, 1]]);
	});

	it("keeps going when a word straddles two phrases", () => {
		expect(phraseGroups("夜 里的风", [w("夜里"), w("的风")])).toEqual([
			[0],
			[1],
		]);
	});
});

describe("syllables", () => {
	it("splits the word reading per character, or falls back to each character's", () => {
		expect(syllables({ text: "安静", pinyin: "ān jìng", chars: [] })).toEqual([
			"ān",
			"jìng",
		]);
		const odd = {
			text: "安静",
			pinyin: "ānjìng",
			chars: [
				{ char: "安", pinyin: "ān", gloss: "" },
				{ char: "静", pinyin: "jìng", gloss: "" },
			],
		};
		expect(syllables(odd)).toEqual(["ān", "jìng"]);
	});
});

describe("singingPace", () => {
	it("counts sung characters per second and skips long gaps", () => {
		expect(singingPace(["夜里的风", "", "回家"], [0, 2000, 30000])).toBe(2);
		expect(singingPace(["夜里", "回家"], [0, 60000])).toBe(0.3);
	});
});

describe("canStartLearning", () => {
	it("offers only characters the deck has and you have not started", () => {
		const unknown = new Set(["风", "妳"]);
		const notInDeck = new Set(["妳"]);
		expect(canStartLearning("风", unknown, notInDeck)).toBe(true);
		expect(canStartLearning("妳", unknown, notInDeck)).toBe(false);
		expect(canStartLearning("夜", unknown, notInDeck)).toBe(false);
	});
});

describe("recallLabel", () => {
	it("says how likely you are to remember a character", () => {
		expect(recallLabel({ state: "review", recall: 0.93 })).toEqual([
			"Recall 93%",
			"good",
		]);
		expect(recallLabel({ state: "review", recall: 0.4 })).toEqual([
			"Recall 40%",
			"bad",
		]);
		expect(recallLabel({ state: "suspended", recall: null })).toEqual([
			"Not started",
			"",
		]);
		expect(recallLabel(undefined)).toEqual(["Not in your deck", ""]);
		expect(recallLabel({ state: "review", recall: null })).toEqual([
			"Reviewing",
			"",
		]);
	});
});
