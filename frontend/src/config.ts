/** Build-time settings. Everything here is visible in the browser: never put secrets in it. */
const env = import.meta.env as Record<string, string | undefined>;

function positiveInt(value: string | undefined, fallback: number): number {
  const n = Number(value);
  return Number.isInteger(n) && n > 0 ? n : fallback;
}

export interface RuntimeConfig {
  apiBaseUrl: string;
  maxMessageLength: number;
  requestTimeoutMs: number;
  maxCooldownSeconds: number;
  /** Optional suggested questions shown on the welcome screen (set by the host page through data-suggestions). */
  suggestions: string[];
}

export const config: RuntimeConfig = {
  /** Backend base URL (no trailing slash). The widget build (Phase 10) will make this configurable per host page. */
  apiBaseUrl: (env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/+$/, ""),
  /** Must match the backend MAX_MESSAGE_LENGTH (the backend enforces it; this only avoids a pointless round trip). */
  maxMessageLength: positiveInt(env.VITE_MAX_MESSAGE_LENGTH, 1000),
  /** The backend gives up after its 20 s deadline; the browser waits a little longer before treating it as lost. */
  requestTimeoutMs: positiveInt(env.VITE_REQUEST_TIMEOUT_MS, 30_000),
  /** Longest wait shown after a rate-limit answer. */
  maxCooldownSeconds: 60,
  suggestions: [],
};

/** Runtime override used by the embeddable widget (the backend URL comes from the script tag's data-api-url). */
export function configure(partial: Partial<RuntimeConfig>): void {
  Object.assign(config, partial);
  config.apiBaseUrl = config.apiBaseUrl.replace(/\/+$/, "");
}
