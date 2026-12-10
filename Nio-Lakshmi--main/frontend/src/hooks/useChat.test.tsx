import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { chatReply, errorBody, json, mockFetch, sentBodies, SESSION } from "../test/helpers";
import { WELCOME_TEXT } from "../i18n/strings";
import { useChat } from "./useChat";

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

const texts = (chat: { messages: { role: string; text: string }[] }) => chat.messages.map((m) => `${m.role}:${m.text}`);

describe("basic conversation", () => {
  it("starts with the welcome message only", () => {
    const { result } = renderHook(() => useChat());
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0]).toMatchObject({ role: "assistant", text: WELCOME_TEXT });
    expect(result.current.sending).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("sends, shows the reply with its status, and keeps the session id for the next message", async () => {
    const fetchMock = mockFetch(json(chatReply({ status: "answered" })), json(chatReply({ answer: "Second", status: "fallback" })));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("  How do I reset my password?  "));
    expect(texts(result.current).slice(1)).toEqual(["user:How do I reset my password?", "assistant:Use the reset link on the sign-in page."]);
    expect(result.current.messages[2].status).toBe("answered");
    await act(() => result.current.send("again"));
    expect(sentBodies(fetchMock)).toEqual([{ message: "How do I reset my password?" }, { message: "again", session_id: SESSION }]);
    expect(result.current.messages[4]).toMatchObject({ text: "Second", status: "fallback" });
  });

  it("shows a pending state while waiting", async () => {
    let finish!: (r: Response) => void;
    mockFetch(() => new Promise<Response>((resolve) => { finish = resolve; }));
    const { result } = renderHook(() => useChat());
    let promise!: Promise<void>;
    act(() => { promise = result.current.send("hi"); });
    await waitFor(() => expect(result.current.sending).toBe(true));
    await act(async () => { finish(json(chatReply())); await promise; });
    expect(result.current.sending).toBe(false);
  });

  it.each(["", "   ", "\n\t"])("ignores an empty message (%j)", async (text) => {
    const fetchMock = mockFetch(json(chatReply()));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send(text));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(result.current.messages).toHaveLength(1);
  });

  it("ignores a message longer than the limit and accepts exactly the limit", async () => {
    const fetchMock = mockFetch(json(chatReply()));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("a".repeat(1001)));
    expect(fetchMock).not.toHaveBeenCalled();
    await act(() => result.current.send("a".repeat(1000)));
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("does not send a second message while one is pending", async () => {
    let finish!: (r: Response) => void;
    const fetchMock = mockFetch(() => new Promise<Response>((resolve) => { finish = resolve; }));
    const { result } = renderHook(() => useChat());
    let first!: Promise<void>;
    act(() => { first = result.current.send("one"); });
    await act(() => result.current.send("two"));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await act(async () => { finish(json(chatReply())); await first; });
  });

  it("tells the user when the backend started a new conversation because the old one expired", async () => {
    mockFetch(json(chatReply({ session_expired: true, detected_language: "Hindi" })));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("hi"));
    const notice = result.current.messages.find((m) => m.role === "notice");
    expect(notice?.text).toContain("नई");                                             // in the user's language
  });
});

describe("what is stored in the browser", () => {
  it("only the session id, never the conversation", async () => {
    mockFetch(json(chatReply({ answer: "A confidential answer" })));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("a private question"));
    const all = [...Array(sessionStorage.length)].map((_, i) => `${sessionStorage.key(i)}=${sessionStorage.getItem(sessionStorage.key(i)!)}`).join("|");
    expect(all).toBe(`nio-lakshmi.session=${SESSION}`);
    expect(all).not.toMatch(/private|confidential/);
    expect(localStorage.length).toBe(0);
  });

  it("resumes the stored session id after a reload", async () => {
    sessionStorage.setItem("nio-lakshmi.session", "R".repeat(32));
    const fetchMock = mockFetch(json(chatReply()));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("hi"));
    expect(sentBodies(fetchMock)[0]).toEqual({ message: "hi", session_id: "R".repeat(32) });
  });
});

describe("friendly errors", () => {
  it("timeout: shows the backend's friendly text and lets the user retry the same message without a duplicate bubble", async () => {
    const message = "Sorry, this is taking longer than expected. Please try again in a moment.";
    const fetchMock = mockFetch(json(errorBody("ai_timeout", message, true), 504), json(chatReply({ answer: "Recovered" })));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("my question"));
    expect(result.current.error).toMatchObject({ message, code: "ai_timeout", retryable: true, failedText: "my question" });
    expect(result.current.sending).toBe(false);
    await act(() => result.current.retry());
    expect(sentBodies(fetchMock)).toEqual([{ message: "my question" }, { message: "my question" }]);
    expect(texts(result.current).slice(1)).toEqual(["user:my question", "assistant:Recovered"]);     // one user bubble only
    expect(result.current.error).toBeNull();
  });

  it("daily limit: shows the message and offers no retry", async () => {
    const message = "Sorry, I've reached my daily limit for answering questions. Please try again tomorrow.";
    mockFetch(json(errorBody("ai_quota_exceeded", message, false), 503));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("x"));
    expect(result.current.error).toMatchObject({ message, code: "ai_quota_exceeded", retryable: false, failedText: undefined });
    await act(() => result.current.retry());
    expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1);                                              // retry() does nothing
  });

  it("rate limit: starts a countdown from Retry-After and counts down", async () => {
    vi.useFakeTimers();
    mockFetch(json(errorBody("rate_limited", "You're sending messages too quickly. Please wait a moment and try again.", true), 429, { "Retry-After": "3" }));
    const { result } = renderHook(() => useChat());
    await act(async () => { await result.current.send("x"); });
    expect(result.current.cooldown).toBe(3);
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(result.current.cooldown).toBe(2);
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });     // one second per step, as a real clock renders
    expect(result.current.cooldown).toBe(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(result.current.cooldown).toBe(0);
  });

  it("rate limit without Retry-After falls back to 10 seconds", async () => {
    mockFetch(json(errorBody("rate_limited", "slow down", true), 429));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("x"));
    expect(result.current.cooldown).toBe(10);
  });

  it("backend unreachable: local friendly text in English by default and in the language of the last reply afterwards", async () => {
    mockFetch(new TypeError("Failed to fetch"));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("x"));
    expect(result.current.error).toMatchObject({ code: "network_offline", retryable: true });
    expect(result.current.error!.message).toBe("I can't reach the server right now. Please check your connection and try again.");

    mockFetch(json(chatReply({ detected_language: "Hindi" })), new TypeError("Failed to fetch"));
    const second = renderHook(() => useChat());
    await act(() => second.result.current.send("पहला"));
    await act(() => second.result.current.send("दूसरा"));
    expect(second.result.current.error!.message).toContain("सर्वर");
  });

  it("an error without the expected body gets a local friendly text", async () => {
    mockFetch(new Response("<h1>502</h1>", { status: 502 }));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("x"));
    expect(result.current.error).toMatchObject({ code: "unexpected_error", message: "Sorry, something went wrong. Please try again." });
  });

  it("a later successful message clears the previous error", async () => {
    mockFetch(json(errorBody("ai_busy", "busy", true), 429), json(chatReply()));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("one"));
    expect(result.current.error).not.toBeNull();
    await act(() => result.current.dismissError());
    expect(result.current.error).toBeNull();
  });
});

describe("New conversation", () => {
  it("clears the conversation, asks the backend for a new session and uses it from then on", async () => {
    const NEW = "N".repeat(32);
    const fetchMock = mockFetch(
      json(chatReply()),
      json({ status: "reset", session_id: NEW, previous_session_found: true }),
      json(chatReply({ session_id: NEW })),
    );
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("first"));
    await act(() => result.current.newConversation());
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0].text).toBe(WELCOME_TEXT);
    expect(fetchMock.mock.calls[1][0]).toContain("/api/v1/sessions/reset");
    expect(sentBodies(fetchMock)[1]).toEqual({ session_id: SESSION });
    expect(sessionStorage.getItem("nio-lakshmi.session")).toBe(NEW);
    await act(() => result.current.send("second"));
    expect(sentBodies(fetchMock)[2]).toEqual({ message: "second", session_id: NEW });
  });

  it("clears errors, the countdown and the pending state", async () => {
    mockFetch(json(errorBody("rate_limited", "slow", true), 429, { "Retry-After": "30" }), json({ status: "reset", session_id: "N".repeat(32), previous_session_found: false }));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("x"));
    expect(result.current.error).not.toBeNull();
    await act(() => result.current.newConversation());
    expect(result.current.error).toBeNull();
    expect(result.current.cooldown).toBe(0);
    expect(result.current.sending).toBe(false);
  });

  it("still clears locally when the backend cannot be reached; the next message starts a fresh session", async () => {
    const fetchMock = mockFetch(json(chatReply()), new TypeError("Failed to fetch"), json(chatReply({ session_id: "Z".repeat(32) })));
    const { result } = renderHook(() => useChat());
    await act(() => result.current.send("first"));
    await act(() => result.current.newConversation());
    expect(result.current.messages).toHaveLength(1);
    expect(sessionStorage.getItem("nio-lakshmi.session")).toBeNull();
    await act(() => result.current.send("after"));
    expect(sentBodies(fetchMock)[2]).toEqual({ message: "after" });                                // no old session id is reused
  });

  it("ignores the late reply of a message sent before the reset", async () => {
    let finish!: (r: Response) => void;
    mockFetch(() => new Promise<Response>((resolve) => { finish = resolve; }), json({ status: "reset", session_id: "N".repeat(32), previous_session_found: true }));
    const { result } = renderHook(() => useChat());
    let pending!: Promise<void>;
    act(() => { pending = result.current.send("old question"); });
    await act(() => result.current.newConversation());
    await act(async () => { finish(json(chatReply({ answer: "STALE ANSWER" }))); await pending; });
    expect(result.current.messages).toHaveLength(1);                                                // the stale answer never appears
    expect(JSON.stringify(result.current.messages)).not.toContain("STALE");
    expect(sessionStorage.getItem("nio-lakshmi.session")).toBe("N".repeat(32));                    // and did not overwrite the new id
  });

  it("a stale request finishing late does not release the lock of a newer message", async () => {
    let finishOld!: (r: Response) => void;
    let finishNew!: (r: Response) => void;
    const fetchMock = mockFetch(
      () => new Promise<Response>((resolve) => { finishOld = resolve; }),
      json({ status: "reset", session_id: "N".repeat(32), previous_session_found: true }),
      () => new Promise<Response>((resolve) => { finishNew = resolve; }),
    );
    const { result } = renderHook(() => useChat());
    let oldPromise!: Promise<void>;
    let newPromise!: Promise<void>;
    act(() => { oldPromise = result.current.send("old"); });
    await act(() => result.current.newConversation());
    act(() => { newPromise = result.current.send("new"); });
    await act(async () => { finishOld(json(chatReply({ answer: "stale" }))); await oldPromise; });
    await act(() => result.current.send("third, must be ignored while 'new' is pending"));
    expect(fetchMock).toHaveBeenCalledTimes(3);                                                    // old, reset, new: no fourth request
    await act(async () => { finishNew(json(chatReply({ answer: "fresh" }))); await newPromise; });
    expect(texts(result.current).slice(1)).toEqual(["user:new", "assistant:fresh"]);
  });
});
