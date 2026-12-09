import { config } from "../config";
import {
  ApiError, NetworkError,
  type ApiErrorBody, type ChatResponse, type ResetResponse,
} from "./types";

const STATUSES = new Set(["answered", "partial", "fallback", "conflict", "clarification", "smalltalk"]);

function isChatResponse(v: unknown): v is ChatResponse {
  const o = v as Record<string, unknown> | null;
  return !!o && typeof o.session_id === "string" && typeof o.answer === "string" && typeof o.detected_language === "string"
    && typeof o.status === "string" && STATUSES.has(o.status) && Array.isArray(o.faq_ids) && typeof o.session_expired === "boolean";
}

function isResetResponse(v: unknown): v is ResetResponse {
  const o = v as Record<string, unknown> | null;
  return !!o && o.status === "reset" && typeof o.session_id === "string" && typeof o.previous_session_found === "boolean";
}

function isErrorBody(v: unknown): v is ApiErrorBody {
  const o = v as Record<string, unknown> | null;
  return !!o && o.status === "error" && typeof o.error_code === "string" && typeof o.message === "string" && typeof o.retryable === "boolean";
}

function parseRetryAfter(header: string | null): number | undefined {
  if (!header || !/^\d+$/.test(header.trim())) return undefined;
  return Math.min(Number(header), config.maxCooldownSeconds);
}

/** POST JSON to the backend. Resolves with the parsed body or rejects with ApiError / NetworkError, never anything raw. */
async function postJson<T>(path: string, body: unknown, guard: (v: unknown) => v is T): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), config.requestTimeoutMs);
  let response: Response;
  try {
    response = await fetch(`${config.apiBaseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      credentials: "omit",            // the API uses no cookies; never send any
      mode: "cors",
      signal: controller.signal,
    });
  } catch (error) {
    throw new NetworkError(error instanceof DOMException && error.name === "AbortError" ? "timeout" : "offline");
  } finally {
    clearTimeout(timer);
  }

  let data: unknown;
  try {
    data = await response.json();
  } catch {
    data = undefined;
  }

  if (!response.ok) {
    if (isErrorBody(data)) {
      throw new ApiError(data.message, data.error_code, response.status, data.retryable, parseRetryAfter(response.headers.get("Retry-After")));
    }
    // An error without our JSON body (proxy page, crash): the UI shows its own friendly text for this code.
    throw new ApiError("", "unexpected_error", response.status, response.status >= 500, parseRetryAfter(response.headers.get("Retry-After")));
  }
  if (!guard(data)) throw new NetworkError("bad_response");
  return data;
}

export function sendChatMessage(message: string, sessionId: string | null): Promise<ChatResponse> {
  return postJson("/api/v1/chat", sessionId ? { message, session_id: sessionId } : { message }, isChatResponse);
}

export function resetConversation(sessionId: string | null): Promise<ResetResponse> {
  return postJson("/api/v1/sessions/reset", sessionId ? { session_id: sessionId } : {}, isResetResponse);
}
