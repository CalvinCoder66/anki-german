export function addStyles(): void {
	const style = document.createElement("style");
	style.textContent = `
@font-face {
  font-family: "SimplifiedLyricsHan";
  src: local("Microsoft YaHei UI"), local("Microsoft YaHei");
  font-weight: 100 900;
  unicode-range: U+3000-303F, U+3400-9FFF, U+FF00-FFEF;
}
@property --sl-fs { syntax: "<length>"; inherits: true; initial-value: 16px; }
/* Spotify animates every style change on the line text, so the size comes from its unanimated wrapper. */
:has(> .sl-hidden-text) { --sl-fs: 1em; }
.sl-hidden-text { font-size: 0 !important; }
.sl-line { font-size: var(--sl-fs); text-wrap: balance; line-height: 1.2; }
.sl-pinyin-on .sl-line { padding-top: 0.45em; line-height: 1.65; }
.sl-pinyin-on .sl-c { position: relative; }
.sl-pinyin-on .sl-c::before { content: attr(data-py); position: absolute; left: 50%; bottom: 100%;
  transform: translateX(-50%); font-size: 0.34em; font-weight: 400; line-height: 1; white-space: nowrap; opacity: 0.8; }
.sl-word { cursor: pointer; border-radius: 4px; display: inline-block; white-space: nowrap; margin-right: 0.22em; }
.sl-phrase { display: inline-block; margin-right: 0.6em; }
.sl-de .sl-phrase { margin-right: 0.28em; }
.sl-de .sl-word { margin-right: 0; }
.sl-word:hover { background: rgba(255, 255, 255, 0.14); }
.sl-new { box-shadow: inset 0 -0.09em 0 #f5a623; }
.sl-c { transition: color 0.1s; }
.sl-line.sl-active .sl-c.sl-sung { color: #1ed760; }
.sl-eye { cursor: pointer; font-size: 0.4em; font-weight: 500; vertical-align: middle; opacity: 0.45;
  border: 1px solid currentColor; border-radius: 4px; padding: 0 0.3em; margin-left: 0.3em; }
.sl-eye:hover { opacity: 0.9; }
.sl-en { font-size: 0.5em; font-weight: 400; opacity: 0.85; margin-top: 0.15em; }
.sl-note { font-size: 0.85em; opacity: 0.75; }
.sl-panel { position: fixed; z-index: 10000; max-width: 320px; background: #282828; color: #fff;
  border-radius: 8px; padding: 12px 14px; font: 14px/1.5 Arial, "Liberation Sans", sans-serif; box-shadow: 0 8px 24px rgba(0,0,0,.5); }
.sl-panel-word { font-size: 24px; font-weight: 600; font-family: "SimplifiedLyricsHan", sans-serif; }
.sl-panel-pinyin { color: #b3b3b3; margin-left: 8px; font-size: 15px; }
.sl-panel-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; margin-top: 8px; }
.sl-panel-row > .sl-panel-muted { flex: 1 1 9em; }
.sl-panel-char { font-size: 18px; font-family: "SimplifiedLyricsHan", sans-serif; }
.sl-panel-muted { color: #b3b3b3; }
.sl-panel .sl-play { all: unset; box-sizing: border-box; display: inline-flex; align-items: center;
  justify-content: center; flex: none; width: 22px; height: 22px; margin-left: 6px; color: #fff;
  border: 1px solid #727272; border-radius: 50%; cursor: pointer; vertical-align: middle; }
.sl-panel .sl-play svg { display: block; width: 10px; height: 10px; }
.sl-panel .sl-play:hover { border-color: #fff; }
.sl-panel .sl-play:focus-visible { outline: 2px solid #fff; outline-offset: 1px; }
.sl-panel-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.sl-panel-head .sl-panel-word { font-family: Arial, "Liberation Sans", sans-serif; font-size: 20px; min-width: 0; overflow-wrap: anywhere; }
.sl-panel-level { margin-left: auto; padding-left: 12px; color: #b3b3b3; font-size: 12px; white-space: nowrap; }
.sl-panel-gloss { margin-top: 6px; }
.sl-panel-foot { display: flex; align-items: center; gap: 8px; margin-top: 10px; }
.sl-recall { font: 12px ui-monospace, Consolas, monospace; white-space: nowrap; }
.sl-panel button[data-action=learn] { all: unset; box-sizing: border-box; flex: none; margin-left: auto;
  background: #f5a623; color: #000; border-radius: 12px; padding: 2px 10px; font: 600 12px/1.5 sans-serif;
  white-space: nowrap; cursor: pointer; }
.sl-panel button[data-action=learn]:focus-visible { outline: 2px solid #fff; outline-offset: 1px; }
.sl-info { position: fixed; z-index: 9999; width: 200px; padding: 10px 12px; border-radius: 8px;
  background: rgba(0, 0, 0, 0.55); color: #fff; font: 12px/1.4 sans-serif; pointer-events: none;
  transition: opacity 0.15s; }
.sl-info[hidden] { display: block; opacity: 0; }
.sl-info-compact:not(:hover) { width: 24px; height: 24px; padding: 0; border-radius: 50%;
  display: grid; place-items: center; font-weight: 700; }
.sl-info-compact:not(:hover)::before { content: "i"; }
.sl-info-compact:not(:hover) > * { display: none; }
.sl-info-compact { pointer-events: auto; }
.sl-info-row { display: flex; justify-content: space-between; gap: 8px; }
.sl-info-row + .sl-info-row { margin-top: 4px; }
.sl-info-label { color: #b3b3b3; }
.sl-info-value { font-family: ui-monospace, Consolas, monospace; text-align: right; }
.sl-translate { pointer-events: auto; background: #1ed760; color: #000; border: 0; border-radius: 10px;
  padding: 0 8px; font: 600 11px sans-serif; cursor: pointer; }
.sl-info-hints { margin-top: 8px; padding-top: 6px; border-top: 1px solid rgba(255,255,255,0.15); color: #b3b3b3; }
.sl-good { color: #1ed760; }
.sl-unsure { color: #f5a623; }
.sl-bad { color: #ff6b6b; }
@media (prefers-reduced-motion: reduce) { .sl-info, .sl-c { transition: none; } }`;
	document.head.appendChild(style);
}
