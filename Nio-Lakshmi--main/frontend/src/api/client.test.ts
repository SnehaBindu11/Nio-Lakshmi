import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { chatReply, errorBody, json, mockFetch, SESSION } from "../test/helpers";
import { resetConversation, sendChatMessage } from "./client";
import { ApiError, NetworkError } from "./types";

beforeEach(() => vi.useRealTimers());
afterEach(() => vi.unstubAllGlobals());

describe("request shape", () => {
  it("posts JSON to the chat endpoint without credentials, cookies or secrets", async () => {
    const fetchMock = mockFetch(json(chatReply()));
    await sendChatMessage("hello there", SESSION);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/v1/chat");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("omit");
    expect(init.headers).toEqual({ "Content-Type": "application/json" });          // no Authorization, no API key
    expect(JSON.parse(String(init.body))).toEqual({ message: "hello there", session_id: SESSION });
    expect(url).not.toMatch(/key|token|secret/i);
  });

  it("omits session_id for a new conversation", async () => {
    const fetchMock = mockFetch(json(chatReply()));
    await sendChatMessage("hi", null);
    expect(JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body))).toEqual({ message: "hi" });
  });

  it("resets through the reset endpoint", async () => {
    const fetchMock = mockFetch(json({ status: "reset", session_id: "N".repeat(32), previous_session_found: true }));
    const result = await resetConversation(SESSION);
    expect(fetchMock.mock.calls[0][0]).toBe("http://localhost:8000/api/v1/sessions/reset");
    expect(result.session_id).toBe("N".repeat(32));
    mockFetch(json({ status: "reset", session_id: "N".repeat(32), previous_session_found: false }));
    await resetConversation(null);
  });
});

describe("successful replies", () => {
  it("returns the parsed reply", async () => {
    mockFetch(json(chatReply({ status: "fallback", faq_ids: [] })));
    const reply = await sendChatMessage("x", null);
    expect(reply).toMatchObject({ session_id: SESSION, status: "fallback", faq_ids: [] });
  });

  it.each([{ status: "weird" }, { answer: 5 }, { session_id: null }, { faq_ids: "S01" }, { session_expired: "no" }])(
    "rejects a reply with an unexpected shape %j",
    async (bad) => {
      mockFetch(json({ ...chatReply(), ...bad }));
      await expect(sendChatMessage("x", null)).rejects.toMatchObject({ kind: "network", reason: "bad_response" });
    },
  );

  it("rejects a 200 whose body is not JSON", async () => {
    mockFetch(new Response("<html>oops</html>", { status: 200 }));
    await expect(sendChatMessage("x", null)).rejects.toBeInstanceOf(NetworkError);
  });
});

describe("friendly backend errors are passed through", () => {
  it("timeout (504): keeps the backend's message and marks it retryable", async () => {
    mockFetch(json(errorBody("ai_timeout", "Sorry, this is taking longer than expected. Please try again in a moment.", true), 504));
    const error = await sendChatMessage("x", null).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ code: "ai_timeout", httpStatus: 504, retryable: true, message: "Sorry, this is taking longer than expected. Please try again in a moment." });
  });

  it("daily limit (503): not retryable", async () => {
    mockFetch(json(errorBody("ai_quota_exceeded", "Sorry, I've reached my daily limit for answering questions. Please try again tomorrow.", false), 503));
    await expect(sendChatMessage("x", null)).rejects.toMatchObject({ code: "ai_quota_exceeded", retryable: false });
  });

  it("rate limit (429): reads Retry-After and caps it", async () => {
    mockFetch(json(errorBody("rate_limited", "You're sending messages too quickly. Please wait a moment and try again.", true), 429, { "Retry-After": "7" }));
    await expect(sendChatMessage("x", null)).rejects.toMatchObject({ code: "rate_limited", retryAfterSeconds: 7 });
    mockFetch(json(errorBody("rate_limited", "slow down", true), 429, { "Retry-After": "86400" }));
    await expect(sendChatMessage("x", null)).rejects.toMatchObject({ retryAfterSeconds: 60 });
    mockFetch(json(errorBody("rate_limited", "slow down", true), 429, { "Retry-After": "soon" }));
    await expect(sendChatMessage("x", null)).rejects.toMatchObject({ retryAfterSeconds: undefined });
  });

  it("validation errors (422) are not retryable", async () => {
    mockFetch(json(errorBody("message_too_long", "Your message is too long. Please keep it under 1000 characters.", false), 422));
    await expect(sendChatMessage("x", null)).rejects.toMatchObject({ code: "message_too_long", httpStatus: 422, retryable: false });
  });

  it("an error response without the expected JSON body becomes a generic ApiError (the UI supplies the text)", async () => {
    mockFetch(new Response("<h1>Bad gateway</h1>", { status: 502 }));
    const error = await sendChatMessage("x", null).catch((e) => e);
    expect(error).toMatchObject({ kind: "api", code: "unexpected_error", httpStatus: 502, retryable: true, message: "" });
    mockFetch(json({ detail: "something" }, 400));
    await expect(sendChatMessage("x", null)).rejects.toMatchObject({ code: "unexpected_error", retryable: false });
  });
});

describe("network failures", () => {
  it("backend unreachable", async () => {
    mockFetch(new TypeError("Failed to fetch"));
    await expect(sendChatMessage("x", null)).rejects.toMatchObject({ kind: "network", reason: "offline" });
  });

  it("gives up after the configured timeout", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn((_u: string, init: RequestInit) => new Promise((_, reject) => {
      init.signal!.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
    })));
    const pending = sendChatMessage("x", null).catch((e) => e);
    await vi.advanceTimersByTimeAsync(30_001);
    expect(await pending).toMatchObject({ kind: "network", reason: "timeout" });
  });
});
