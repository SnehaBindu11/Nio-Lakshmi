import { configure } from "../config";
import css from "./widget.css?inline";
import { mountWidget } from "./mount";
import { parseOptions } from "./options";

const PREFIX = "[NioLakshmi]";

/** The <script> that loaded us. `document.currentScript` is set for classic (including defer) scripts; when the script was
 *  injected in another way, fall back to the last script tag that carries data-api-url and looks like widget.js. */
export function findScriptTag(doc: Document = document): HTMLScriptElement | null {
  const current = doc.currentScript;
  if (current instanceof HTMLScriptElement) return current;
  const candidates = [...doc.querySelectorAll<HTMLScriptElement>("script[data-api-url]")];
  return candidates.reverse().find((s) => /widget(\.min)?\.js(\?|#|$)/.test(s.src)) ?? candidates[0] ?? null;
}

export function start(script: HTMLScriptElement | null): boolean {
  if (!script) {
    console.error(`${PREFIX} could not find the <script> tag that loaded the widget; add data-api-url to it.`);
    return false;
  }
  const parsed = parseOptions((name) => script.getAttribute(name), window.location.protocol);
  if (!parsed.ok) {
    console.error(`${PREFIX} not started: ${parsed.error}`);
    return false;
  }
  for (const warning of parsed.warnings) console.warn(`${PREFIX} ${warning}`);
  configure({ apiBaseUrl: parsed.options.apiUrl, suggestions: parsed.options.suggestions });
  return mountWidget(parsed.options, css) !== null;
}

const script = findScriptTag();          // must be read while the script is executing
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => start(script), { once: true });
else start(script);
