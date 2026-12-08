import type { WordInfo } from "./lines";
import { LINE_TEXT } from "./page";
import { type Song, setSong } from "./song";

/** Spotify's lyric rows as the add-on finds them: a scroller, then one wrapper per row around the text. */
export function fakeLyricsPage(rows: string[]): HTMLElement[] {
	document.body.replaceChildren();
	const scroller = document.createElement("div");
	const list = document.createElement("div");
	scroller.appendChild(list);
	document.body.appendChild(scroller);
	return rows.map((row) => {
		const wrapper = document.createElement("div");
		const text = document.createElement("div");
		text.className = LINE_TEXT.slice(1);
		text.textContent = row;
		wrapper.appendChild(text);
		list.appendChild(wrapper);
		return text;
	});
}

function charWords(line: string): WordInfo[] {
	return [...line].map((char) => ({
		text: char,
		pinyin: "x",
		chars: [{ char, pinyin: "x", gloss: "" }],
	}));
}

export function loadSong(lines: string[], unknown = "", notInDeck = ""): Song {
	const song: Song = {
		uri: "spotify:track:test",
		lang: "zh",
		lines,
		starts: lines.map((_, i) => i * 1000),
		words: lines.map(charWords),
		unknown: new Set(unknown),
		notInDeck: new Set(notInDeck),
		translation: lines.map((_, i) => ({
			en: `line ${i}`,
			note: "",
			meanings: [],
		})),
		translationStatus: "translating",
	};
	setSong(song);
	return song;
}
