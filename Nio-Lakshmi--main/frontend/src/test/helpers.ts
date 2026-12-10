import { vi } from "vitest";

export const SESSION = "S".repeat(32);

export function chatReply(overrides: Record<string, unknown> = {}) {
  return { session_id: SESSION, answer: "Use the reset link on the sign-in page.", detected_language: "English", status: "answered", faq_ids: ["S01"], session_expired: false, ...overrides };
}

export function errorBody(error_code: string, message: string, retryable: boolean) {
  return { status: "error", error_code, message, retryable };
}

export function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

export type FetchMock = ReturnType<typeof mockFetch>;

/** Replaces fetch with a mock; `responses` are consumed in order (a function is called with the parsed request body). */
export function mockFetch(...responses: Array<Response | Error | ((body: Record<string, unknown>) => Response | Promise<Response>)>) {
  const fn = vi.fn(async (_url: string, init?: RequestInit) => {
    const next = responses.length > 1 ? responses.shift()! : responses[0];
    if (next instanceof Error) throw next;
    if (typeof next === "function") return next(JSON.parse(String(init?.body ?? "{}")));
    return next.clone();
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

export function sentBodies(fn: FetchMock): Array<Record<string, unknown>> {
  return fn.mock.calls.map((call) => JSON.parse(String((call[1] as RequestInit).body)));
}
