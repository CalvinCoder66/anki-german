// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { translate, watchTrack } from "./loading";
import { song } from "./song";

const NIGHT_WIND = { lines: [{ en: "night wind", note: "", meanings: [] }] };

function playing(
	uri: string,
	translated: boolean,
	translation: object = NIGHT_WIND,
): string[] {
	const posted: string[] = [];
	vi.stubGlobal("Spicetify", {
		Player: { data: { item: { uri, name: "歌" } }, getProgress: () => 0 },
		CosmosAsync: {
			get: async () => ({
				lyrics: { lines: [{ words: "夜里的风", startTimeMs: "0" }] },
			}),
		},
		showNotification: () => {},
	});
	vi.stubGlobal("fetch", async (url: string) => {
		const path = new URL(url).pathname;
		if (path !== "/api/log") posted.push(path);
		const body =
			path === "/api/song"
				? {
						key: "k",
						lines: [[]],
						unknown: [],
						notInDeck: [],
						total: 4,
						translated,
					}
				: path === "/api/translation"
					? translation
					: { source: null };
		return new Response(JSON.stringify(body));
	});
	return posted;
}

async function settle(): Promise<void> {
	await vi.waitFor(() => expect(song?.words).toBeDefined());
	// Long enough that a delayed automatic translation would have started.
	await vi.advanceTimersByTimeAsync(60000);
}

beforeEach(() => vi.useFakeTimers());

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
});

describe("song English", () => {
	it("waits for the Translate button on a song not yet translated", async () => {
		const posted = playing("spotify:track:new", false);
		watchTrack();
		await settle();
		expect(posted).not.toContain("/api/translation");
		expect(song?.translationStatus).toBe("not-asked");

		posted.length = 0;
		if (song) await translate(song);
		// The song goes first, in case the helper restarted and forgot it.
		expect(posted).toEqual(["/api/song", "/api/translation"]);
		expect(song?.translation?.[0]?.en).toBe("night wind");
	});

	it("loads English at once when the helper has it cached", async () => {
		const posted = playing("spotify:track:cached", true);
		watchTrack();
		await settle();
		await vi.waitFor(() => expect(song?.translation).toBeDefined());
		expect(posted).toContain("/api/translation");
	});

	it("takes the dictionary forms a translation corrects", async () => {
		const corrected = [[{ text: "Lass", pinyin: "loslassen", chars: [] }]];
		playing("spotify:track:de", false, {
			...NIGHT_WIND,
			words: corrected,
			unknown: ["loslassen"],
			notInDeck: [],
			total: 1,
		});
		watchTrack();
		await settle();
		if (song) await translate(song);
		expect(song?.words).toEqual(corrected);
		expect([...(song?.unknown ?? [])]).toEqual(["loslassen"]);
	});
});
