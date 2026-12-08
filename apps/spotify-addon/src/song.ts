import type { Lang, LineTranslation, WordInfo } from "./lines";

export interface Song {
	uri: string;
	lang: Lang;
	lines: string[];
	starts: number[];
	item?: Spicetify.TrackItem;
	key?: string;
	words?: WordInfo[][];
	unknown: Set<string>;
	notInDeck: Set<string>;
	translation?: LineTranslation[];
	/** Until `translation` arrives; Claude runs only for a playlist check or the Translate button. */
	translationStatus: "not-asked" | "translating" | "failed";
	charTimes?: (number[] | null)[];
	timedLines?: number;
	total?: number;
}

export let song: Song | null = null;

export function setSong(next: Song | null): void {
	song = next;
}
