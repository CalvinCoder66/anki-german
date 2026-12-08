import { guarded, post, RETRY_MS, report } from "./helper-api";
import {
	type Lang,
	type LineTranslation,
	songLanguage,
	type WordInfo,
} from "./lines";
import { toSimplified } from "./page";
import { closePanel, fillPanel } from "./panel";
import { refreshEnglish, renderAll } from "./render";
import { type Song, setSong, song } from "./song";

interface LyricsResponse {
	lyrics?: { lines?: { words?: string; startTimeMs?: string }[] };
}

let warnedHelper = false;

interface SongLyrics {
	lang: Lang;
	lines: string[];
	starts: number[];
}

class LyricsUnavailable extends Error {}

const LYRICS_TIMEOUT_MS = 10000;

const lyricsCache = new Map<string, SongLyrics | null>();

/** Null when the song has no Chinese or German lyrics; throws when Spotify refused, so a failure is never mistaken for "no lyrics". */
async function fetchLyrics(uri: string): Promise<SongLyrics | null> {
	if (!uri.startsWith("spotify:track:")) return null;
	const cached = lyricsCache.get(uri);
	if (cached !== undefined) return cached;
	let res: LyricsResponse & { code?: number; error?: unknown };
	try {
		res = (await Promise.race([
			Spicetify.CosmosAsync.get(
				`https://spclient.wg.spotify.com/color-lyrics/v2/track/${uri.split(":")[2]}?format=json&vocalRemoval=false&market=from_token`,
			),
			// Right after Spotify starts, this request can hang without ever answering.
			new Promise((_, reject) =>
				setTimeout(
					() => reject({ message: "no answer in 10 s" }),
					LYRICS_TIMEOUT_MS,
				),
			),
		])) as LyricsResponse;
	} catch (error) {
		const detail = error as { status?: number; message?: string };
		// Spotify answers 404 for a song without lyrics.
		if (detail?.status === 404) {
			lyricsCache.set(uri, null);
			return null;
		}
		throw new LyricsUnavailable(
			`Spotify lyrics request failed: ${detail?.status ?? ""} ${detail?.message ?? String(error)}`,
		);
	}
	const lines = res?.lyrics?.lines ?? [];
	const texts = lines.map((l) => l.words ?? "");
	const lang = songLanguage(texts);
	const lyrics = lang
		? {
				lang,
				lines: lang === "zh" ? texts.map(toSimplified) : texts,
				starts: lines.map((l) => Math.round(Number(l.startTimeMs ?? 0))),
			}
		: null;
	lyricsCache.set(uri, lyrics);
	return lyrics;
}

function trackMeta(item: Spicetify.TrackItem | undefined): {
	title: string;
	artist: string;
	durationMs: number;
} {
	return {
		title: toSimplified(item?.name ?? item?.metadata?.title ?? ""),
		artist: item?.artists?.[0]?.name ?? item?.metadata?.artist_name ?? "",
		durationMs: Math.round(
			item?.duration?.milliseconds ?? Number(item?.metadata?.duration ?? 0),
		),
	};
}

/** Chinese sends characters as one string, German a list of dictionary forms. */
interface Summary {
	unknown: string | string[];
	notInDeck: string | string[];
	total: number;
}

interface SongData extends Summary {
	key: string;
	lines: WordInfo[][];
	translated: boolean;
}

function applySummary(current: Song, data: Summary): void {
	current.unknown = new Set(data.unknown);
	current.notInDeck = new Set(data.notInDeck);
	current.total = data.total;
}

function sendSong(lyrics: SongLyrics, item: Spicetify.TrackItem | undefined) {
	return post<SongData>("/api/song", {
		lang: lyrics.lang,
		lines: lyrics.lines,
		starts: lyrics.starts,
		...trackMeta(item),
	});
}

let seenUri: string | null = null;

// Spotify's songchange event is not reliable after a restart, so the playing track is polled;
// on a timer rather than per frame, since a hidden window draws no frames.
export function watchTrack(): void {
	const uri = Spicetify.Player.data?.item?.uri ?? "";
	if (uri !== seenUri) {
		seenUri = uri;
		void guarded(loadSong).then((ok) => {
			if (!ok)
				setTimeout(() => {
					if (seenUri === uri) seenUri = null;
				}, RETRY_MS);
		});
	}
}

async function loadTiming(current: Song): Promise<void> {
	try {
		const data = await post<{
			source: string | null;
			lines?: (number[] | null)[];
		}>("/api/timing", { key: current.key });
		if (data.source && data.lines) {
			current.charTimes = data.lines;
			current.timedLines = data.lines.filter(Boolean).length;
		}
	} catch {
		// Without NetEase timing only the line is highlighted.
	}
}

const CHECKED_PREFIX = "sl-playlist-checked-v5:";

/** Timing and English for every song in the playing playlist, once a day; Claude runs only for songs not yet translated. */
async function checkPlaylist(): Promise<void> {
	const context = Spicetify.Player.data?.context?.uri ?? "";
	const api = Spicetify.Platform?.PlaylistAPI;
	if (!context.startsWith("spotify:playlist:") || !api) return;
	const last = Date.parse(localStorage.getItem(CHECKED_PREFIX + context) ?? "");
	if (checking || Date.now() - last < CHECK_AGAIN_MS) return;
	checking = true;
	try {
		const { items = [] } = await api.getContents(context);
		report(`playlist check: ${items.length} songs`);
		// Marked first, so a check Spotify cuts short waits a day rather than restarting on every song.
		localStorage.setItem(CHECKED_PREFIX + context, new Date().toISOString());
		for (const item of items) {
			const uri = item.uri ?? "";
			if (!uri.startsWith("spotify:track:")) continue;
			// Spotify stops serving lyrics after a burst of requests.
			if (!lyricsCache.has(uri))
				await new Promise((r) => setTimeout(r, CHECK_PACE_MS));
			let lyrics: SongLyrics | null;
			try {
				lyrics = await fetchLyrics(uri);
			} catch (error) {
				report(`playlist check stopped: ${(error as Error).message}`);
				return;
			}
			if (!lyrics) continue;
			try {
				const { key, translated } = await sendSong(lyrics, item);
				await post("/api/timing", { key });
				if (!translated) {
					await post("/api/translation", { key });
					if (song?.key === key && !song.translation) void translate(song);
				}
			} catch (error) {
				report(`playlist check: ${(error as Error).message}`);
			}
		}
		report("playlist check: done");
	} finally {
		checking = false;
	}
}

let checking = false;

const CHECK_PACE_MS = 6000;

const CHECK_AGAIN_MS = 24 * 60 * 60 * 1000;

async function loadSong(): Promise<void> {
	const item = Spicetify.Player.data?.item;
	const uri = item?.uri ?? "";
	if (song?.uri === uri) return;
	setSong(null);
	closePanel();
	renderAll();
	void guarded(checkPlaylist);
	const lyrics = await fetchLyrics(uri);
	report(
		lyrics
			? `song ${uri}: ${lyrics.lines.length} lines`
			: `song ${uri || "(none)"}: no Chinese or German lyrics`,
	);
	if (!lyrics) return;
	const current: Song = {
		uri,
		...lyrics,
		item,
		unknown: new Set(),
		notInDeck: new Set(),
		translationStatus: "not-asked",
	};
	setSong(current);
	let translated = false;
	try {
		const data = await sendSong(lyrics, item);
		if (song !== current) return;
		current.key = data.key;
		current.words = data.lines;
		applySummary(current, data);
		translated = data.translated;
		void loadTiming(current);
	} catch (error) {
		if (song === current) setSong(null);
		if (!warnedHelper) {
			warnedHelper = true;
			Spicetify.showNotification(
				`Lyrics study helper: ${(error as Error).message}. Is anki spotify serve running?`,
			);
		}
		// Thrown so the track is tried again once the helper is up.
		throw error;
	}
	warnedHelper = false;
	renderAll();
	if (translated) await translate(current);
}

export async function translate(current: Song): Promise<void> {
	if (current.translation || current.translationStatus === "translating")
		return;
	current.translationStatus = "translating";
	refreshEnglish();
	try {
		// Re-sent, since a restarted helper forgets the songs it was sent.
		const { key } = await sendSong(current, current.item);
		const data = await post<
			{ lines: LineTranslation[]; words?: WordInfo[][] } & Partial<Summary>
		>("/api/translation", { key });
		current.translation = data.lines;
		// German dictionary forms the translation corrected, such as "Lass ... los".
		if (data.words && data.total !== undefined) {
			current.words = data.words;
			applySummary(current, data as Summary);
			if (song === current) renderAll();
		}
	} catch (error) {
		current.translationStatus = "failed";
		report(`translation: ${(error as Error).message}`);
	}
	if (song === current) {
		refreshEnglish();
		fillPanel();
	}
}
