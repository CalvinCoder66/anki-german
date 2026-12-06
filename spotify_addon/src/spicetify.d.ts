declare namespace Spicetify {
	interface TrackItem {
		uri?: string;
		name?: string;
		artists?: { name?: string }[];
		duration?: { milliseconds?: number };
		metadata?: { title?: string; artist_name?: string; duration?: string };
	}
	const Player: {
		data?: { item?: TrackItem; context?: { uri?: string } };
		getProgress(): number;
		seek(positionMs: number): void;
		playUri(uri: string): Promise<void>;
		pause(): void;
		getVolume(): number;
		setVolume(level: number): void;
		play(): void;
		addEventListener(event: "songchange", callback: () => void): void;
	};
	const CosmosAsync: {
		get(url: string): Promise<unknown>;
	};
	const Platform:
		| {
				History?: {
					push(path: string): void;
					location?: { pathname?: string };
				};
				PlaylistAPI?: {
					getContents(uri: string): Promise<{ items?: TrackItem[] }>;
				};
		  }
		| undefined;
	function showNotification(text: string): void;
}
