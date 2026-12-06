export const HELPER = "http://127.0.0.1:8791";

export async function post<T>(path: string, body: unknown): Promise<T> {
	const res = await fetch(HELPER + path, {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(body),
	});
	const data = await res.json();
	if (!res.ok) throw new Error(data?.error ?? `helper returned ${res.status}`);
	return data as T;
}

export function report(message: string): void {
	void fetch(`${HELPER}/api/log`, {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ message }),
	}).catch(() => {});
}

export const RETRY_MS = 15000;

export async function guarded(run: () => Promise<void>): Promise<boolean> {
	try {
		await run();
		return true;
	} catch (error) {
		report(`error: ${(error as Error)?.stack ?? String(error)}`);
		return false;
	}
}
