import type { Lang, LineTranslation, WordInfo } from "./lines";

export interface Song {
	uri: string;
	lang: Lang;
	lines: string[];
	starts: number[];
	key?: string;
	words?: WordInfo[][];
	unknown: Set<string>;
	notInDeck: Set<string>;
	translation?: LineTranslation[];
	translationFailed: boolean;
	charTimes?: (number[] | null)[];
	timedLines?: number;
	total?: number;
}

export let song: Song | null = null;

export function setSong(next: Song | null): void {
	song = next;
}
