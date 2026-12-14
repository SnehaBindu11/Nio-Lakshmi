import type { Side } from "../components/Launcher";
import { contrastWithWhite } from "./brand";

export const TAG = "nio-lakshmi-chat";
export const DEFAULT_Z_INDEX = 2_147_483_000;
const MIN_CONTRAST = 4.5; // WCAG AA for the white text on the brand colour
export const MAX_SUGGESTIONS = 4;
export const MAX_SUGGESTION_LENGTH = 120;

export interface WidgetOptions {
  /** Backend base URL from data-api-url: origin + optional path prefix, no trailing slash. */
  apiUrl: string;
  side: Side;
  /** Brand colour as #rgb / #rrggbb, or null for the default theme. */
  color: string | null;
  zIndex: number;
  /** Suggested questions for the welcome screen (data-suggestions, separated by |), at most MAX_SUGGESTIONS. */
  suggestions: string[];
}

export type ParseResult =
  | { ok: true; options: WidgetOptions; warnings: string[] }
  | { ok: false; error: string };

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

/**
 * Validate the script tag's attributes. Anything unsafe or malformed is rejected (data-api-url) or ignored with a warning
 * (the optional visual settings); nothing from the tag is ever used as HTML.
 *   data-api-url   required  backend base URL (http or https)
 *   data-position  optional  bottom-right (default) | bottom-left
 *   data-color     optional  #rgb or #rrggbb brand colour (needs enough contrast with white text)
 *   data-z-index   optional  stacking order of the widget (default 2147483000)
 *   data-suggestions optional  up to 4 suggested questions for the welcome screen, separated by | (plain text only)
 */
export function parseOptions(read: (name: string) => string | null, pageProtocol: string = "https:"): ParseResult {
  const warnings: string[] = [];
  const rawUrl = (read("data-api-url") ?? "").trim();
  if (!rawUrl) return { ok: false, error: 'the script tag needs a data-api-url attribute, e.g. data-api-url="https://chat-api.example.com"' };
  if (rawUrl.length > 2048 || /\s/.test(rawUrl)) return { ok: false, error: "data-api-url is not a valid URL" };

  let url: URL;
  try {
    url = new URL(rawUrl);
  } catch {
    return { ok: false, error: "data-api-url is not a valid absolute URL" };
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return { ok: false, error: "data-api-url must start with https:// or http://" };
  if (url.username || url.password) return { ok: false, error: "data-api-url must not contain credentials" };
  if (url.search || url.hash) warnings.push("data-api-url: the query string and fragment were ignored");
  if (pageProtocol === "https:" && url.protocol === "http:" && !LOCAL_HOSTS.has(url.hostname)) {
    warnings.push("data-api-url uses http:// on an https:// page; browsers will block these requests (mixed content)");
  }
  const apiUrl = `${url.origin}${url.pathname.replace(/\/+$/, "")}`;

  let side: Side = "right";
  const position = read("data-position");
  if (position !== null) {
    const normalized = position.trim().toLowerCase();
    if (normalized === "bottom-left") side = "left";
    else if (normalized !== "bottom-right") warnings.push(`data-position "${position}" is not supported (use bottom-right or bottom-left); using bottom-right`);
  }

  let color: string | null = null;
  const rawColor = read("data-color");
  if (rawColor !== null) {
    const candidate = rawColor.trim();
    if (!/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(candidate)) warnings.push(`data-color "${rawColor}" is not a #rgb or #rrggbb colour; using the default`);
    else if (contrastWithWhite(candidate) < MIN_CONTRAST) warnings.push(`data-color ${candidate} has too little contrast with white text (needs ${MIN_CONTRAST}:1); using the default`);
    else color = candidate.toLowerCase();
  }

  let zIndex = DEFAULT_Z_INDEX;
  const rawZ = read("data-z-index");
  if (rawZ !== null) {
    const n = Number(rawZ.trim());
    if (/^\d{1,10}$/.test(rawZ.trim()) && n >= 1 && n <= 2_147_483_647) zIndex = n;
    else warnings.push(`data-z-index "${rawZ}" is not a whole number between 1 and 2147483647; using the default`);
  }

  const suggestions: string[] = [];
  const rawSuggestions = read("data-suggestions");
  if (rawSuggestions !== null) {
    for (const item of rawSuggestions.split("|").map((s) => s.trim()).filter(Boolean)) {
      if (item.length > MAX_SUGGESTION_LENGTH) warnings.push(`a data-suggestions entry is longer than ${MAX_SUGGESTION_LENGTH} characters and was ignored`);
      else if (!suggestions.includes(item)) suggestions.push(item);
    }
    if (suggestions.length > MAX_SUGGESTIONS) {
      warnings.push(`data-suggestions: only the first ${MAX_SUGGESTIONS} entries are used`);
      suggestions.length = MAX_SUGGESTIONS;
    }
  }

  return { ok: true, options: { apiUrl, side, color, zIndex, suggestions }, warnings };
}
