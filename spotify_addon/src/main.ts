import { reportStatus } from "./checks";
import { takeCommands } from "./control";
import { report } from "./helper-api";
import { updateInfo } from "./info";
import { CAPTURED, onCapturedEvent, onKey } from "./input";
import { watchTrack } from "./loading";
import { convertTree } from "./page";
import { drawMissing, highlightSung, onMutations } from "./render";
import { addStyles } from "./styles";

function tick(): void {
	requestAnimationFrame(tick);
	highlightSung();
}

function start(): void {
	if (
		!document.body ||
		typeof Spicetify === "undefined" ||
		!Spicetify.Player?.addEventListener ||
		!Spicetify.CosmosAsync?.get
	) {
		setTimeout(start, 300);
		return;
	}
	addStyles();
	new MutationObserver(onMutations).observe(document.body, {
		childList: true,
		subtree: true,
		characterData: true,
	});
	convertTree(document.body);
	for (const type of CAPTURED)
		window.addEventListener(type, onCapturedEvent, true);
	window.addEventListener("keydown", onKey, true);
	requestAnimationFrame(tick);
	setInterval(reportStatus, 3000);
	setInterval(updateInfo, 500);
	setInterval(drawMissing, 1000);
	setInterval(watchTrack, 500);
	void takeCommands();
	report("started");
}

window.addEventListener("error", (event) => {
	if (String(event.filename).includes("simplified-lyrics")) {
		report(`error: ${event.message} at ${event.lineno}:${event.colno}`);
	}
});

try {
	start();
} catch (error) {
	report(`start failed: ${(error as Error)?.stack ?? String(error)}`);
}
