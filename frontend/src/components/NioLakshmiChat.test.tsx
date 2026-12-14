import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { chatReply, errorBody, json, mockFetch, sentBodies } from "../test/helpers";
import { configure } from "../config";
import NioLakshmiChat from "./NioLakshmiChat";

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

const launcher = () => screen.getByTestId("launcher");
const dialog = () => screen.queryByRole("dialog", { name: "NioLakshmi chat" });
const box = () => screen.getByLabelText("Your message") as HTMLTextAreaElement;
const sendButton = () => screen.getByRole("button", { name: "Send" });

async function open(user = userEvent.setup()) {
  render(<NioLakshmiChat />);
  await user.click(launcher());
  return user;
}

describe("launcher and window", () => {
  it("shows only the launcher at first; clicking it opens the chat with the welcome message", async () => {
    render(<NioLakshmiChat />);
    expect(launcher()).toBeVisible();
    expect(dialog()).toBeNull();
    await userEvent.click(launcher());
    expect(dialog()).toBeInTheDocument();
    expect(screen.getByTestId("welcome-greeting")).toHaveTextContent("I'm NioLakshmi");
    expect(screen.getByTestId("welcome")).toHaveTextContent("తెలుగు");
    expect(screen.queryByTestId("assistant-message")).toBeNull();          // the welcome screen replaces the first bubble until the visitor writes
  });

  it("the close button closes the window and the launcher stays", async () => {
    const user = await open();
    await user.click(screen.getByTestId("close"));
    expect(dialog()).toBeNull();
    expect(launcher()).toBeInTheDocument();
    expect(launcher()).toHaveAttribute("aria-expanded", "false");
  });

  it("the launcher toggles the window; Escape closes it and returns focus to the launcher", async () => {
    const user = await open();
    expect(launcher()).toHaveAttribute("aria-expanded", "true");
    await user.keyboard("{Escape}");
    expect(dialog()).toBeNull();
    expect(launcher()).toHaveFocus();
    await user.click(launcher());
    await user.click(launcher());
    expect(dialog()).toBeNull();
  });

  it("focuses the message box when the window opens", async () => {
    await open();
    expect(box()).toHaveFocus();
  });

  it("keeps the conversation when the window is closed and reopened", async () => {
    mockFetch(json(chatReply({ answer: "Remember me" })));
    const user = await open();
    await user.type(box(), "hello{Enter}");
    await screen.findByText("Remember me");
    await user.click(screen.getByTestId("close"));
    await user.click(launcher());
    expect(screen.getByText("Remember me")).toBeInTheDocument();
    expect(screen.getByText("hello")).toBeInTheDocument();
  });

  it("has the expected accessible structure", async () => {
    await open();
    expect(screen.getByRole("log", { name: "Conversation" })).toHaveAttribute("aria-live", "polite");
    for (const name of ["Send", "Close chat", "New conversation", "Minimize the NioLakshmi chat"]) expect(screen.getByRole("button", { name })).toBeInTheDocument();
    const names = screen.getAllByRole("button").map((b) => b.getAttribute("aria-label"));
    expect(new Set(names).size).toBe(names.length);                                                 // no two buttons share an accessible name
    expect(screen.queryAllByRole("img")).toHaveLength(0);                                            // decorative artwork is hidden from assistive tech
    expect(document.querySelectorAll("svg[aria-hidden='true']").length).toBeGreaterThan(0);
  });

  it("uses a full-screen layout on phones and a bounded panel on larger screens (class contract; real layout is checked in a browser)", async () => {
    await open();
    const cls = screen.getByTestId("chat-window").className;
    for (const token of ["inset-0", "h-[100dvh]", "w-full", "max-w-full", "overflow-hidden", "sm:w-[24rem]", "sm:h-[34rem]", "sm:bottom-24", "sm:right-4"]) {
      expect(cls).toContain(token);
    }
  });
});

describe("sending messages", () => {
  it("Enter sends, the user's message and the reply appear, and the box is cleared", async () => {
    const fetchMock = mockFetch(json(chatReply({ answer: "Here is the answer." })));
    const user = await open();
    await user.type(box(), "How do I reset my password?{Enter}");
    expect(await screen.findByText("Here is the answer.")).toBeInTheDocument();
    expect(screen.getAllByTestId("user-message")[0]).toHaveTextContent("How do I reset my password?");
    expect(box()).toHaveValue("");
    expect(sentBodies(fetchMock)).toEqual([{ message: "How do I reset my password?" }]);
  });

  it("Shift+Enter adds a newline and does not send", async () => {
    const fetchMock = mockFetch(json(chatReply()));
    const user = await open();
    await user.type(box(), "line one{Shift>}{Enter}{/Shift}line two");
    expect(box()).toHaveValue("line one\nline two");
    expect(fetchMock).not.toHaveBeenCalled();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(sentBodies(fetchMock)[0]).toEqual({ message: "line one\nline two" });
  });

  it("does not send while an input method is composing (Telugu/Hindi keyboards)", async () => {
    const fetchMock = mockFetch(json(chatReply()));
    await open();
    fireEvent.change(box(), { target: { value: "నమస" } });
    fireEvent.keyDown(box(), { key: "Enter", isComposing: true });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(box()).toHaveValue("నమస");
  });

  it("the send button is disabled for empty or blank text and works with a click", async () => {
    const fetchMock = mockFetch(json(chatReply()));
    const user = await open();
    expect(sendButton()).toBeDisabled();
    await user.type(box(), "   ");
    expect(sendButton()).toBeDisabled();
    await user.type(box(), "real question");
    expect(sendButton()).toBeEnabled();
    await user.click(sendButton());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
  });

  it("shows the typing indicator while waiting and removes it afterwards; sending is blocked meanwhile", async () => {
    let finish!: (r: Response) => void;
    mockFetch(() => new Promise<Response>((resolve) => { finish = resolve; }));
    const user = await open();
    await user.type(box(), "slow one{Enter}");
    expect(await screen.findByTestId("typing")).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "NioLakshmi is typing" })).toBeInTheDocument();
    await user.type(box(), "second");
    expect(sendButton()).toBeDisabled();
    await act(async () => { finish(json(chatReply({ answer: "Done." }))); });
    await screen.findByText("Done.");
    expect(screen.queryByTestId("typing")).toBeNull();
  });

  it("shows a character counter near the limit and blocks sending over it", async () => {
    mockFetch(json(chatReply()));
    await open();
    expect(screen.queryByTestId("counter")).toBeNull();
    fireEvent.change(box(), { target: { value: "a".repeat(850) } });
    expect(screen.getByTestId("counter")).toHaveTextContent("850 / 1000");
    expect(sendButton()).toBeEnabled();
    fireEvent.change(box(), { target: { value: "a".repeat(1020) } });
    expect(screen.getByTestId("counter")).toHaveTextContent("1020 / 1000");
    expect(box()).toHaveAttribute("aria-invalid", "true");
    expect(sendButton()).toBeDisabled();
  });

  it("renders replies as plain text: markup in an answer is never interpreted", async () => {
    mockFetch(json(chatReply({ answer: "<img src=x onerror=alert(1)><b>bold</b> <script>window.hacked=1</script>" })));
    const user = await open();
    await user.type(box(), "x{Enter}");
    const reply = await screen.findByText(/<img src=x/);
    expect(reply.textContent).toContain("<b>bold</b>");
    expect(document.querySelector("img[src='x']")).toBeNull();
    expect(document.querySelector("b")).toBeNull();
    expect((window as unknown as { hacked?: number }).hacked).toBeUndefined();
  });

  it("shows Telugu, Hindi and multi-line text exactly", async () => {
    mockFetch(json(chatReply({ answer: "Brewmate K200 కు 2 సంవత్సరాల వారంటీ ఉంది.\nదీనికి ₹1,499 ఖర్చవుతుంది." })));
    const user = await open();
    await user.type(box(), "वारंटी कितनी है?{Enter}");
    expect(await screen.findByText(/సంవత్సరాల వారంటీ/)).toHaveTextContent("₹1,499");
    expect(screen.getAllByTestId("user-message")[0]).toHaveTextContent("वारंटी कितनी है?");
  });

  it("long unbroken text wraps instead of overflowing", async () => {
    mockFetch(json(chatReply({ answer: "x".repeat(400) })));
    const user = await open();
    await user.type(box(), "y".repeat(300) + "{Enter}");
    await screen.findByText("x".repeat(400));
    for (const bubble of document.querySelectorAll("[data-testid$='-message'] p")) {
      expect(bubble.className).toContain("[overflow-wrap:anywhere]");
      expect(bubble.className).toContain("max-w-[85%]");
    }
  });

  it("marks each assistant reply with its status", async () => {
    mockFetch(json(chatReply({ status: "fallback", answer: "No answer found." })), json(chatReply({ status: "clarification", answer: "Which one?" })));
    const user = await open();
    await user.type(box(), "one{Enter}");
    await screen.findByText("No answer found.");
    await user.type(box(), "two{Enter}");
    await screen.findByText("Which one?");
    const statuses = screen.getAllByTestId("assistant-message").map((el) => el.getAttribute("data-status"));
    expect(statuses).toEqual(["welcome", "fallback", "clarification"]);
  });
});

describe("friendly errors", () => {
  it("timeout: shows the friendly message with a Try again button that resends", async () => {
    const message = "Sorry, this is taking longer than expected. Please try again in a moment.";
    const fetchMock = mockFetch(json(errorBody("ai_timeout", message, true), 504), json(chatReply({ answer: "It worked." })));
    const user = await open();
    await user.type(box(), "my question{Enter}");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(alert).not.toHaveTextContent(/error|exception|504|gemini/i);
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("It worked.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getAllByTestId("user-message")).toHaveLength(1);                                  // no duplicate bubble
    expect(sentBodies(fetchMock)).toEqual([{ message: "my question" }, { message: "my question" }]);
  });

  it("daily limit: shows the friendly message and no Try again button", async () => {
    const message = "Sorry, I've reached my daily limit for answering questions. Please try again tomorrow.";
    mockFetch(json(errorBody("ai_quota_exceeded", message, false), 503));
    const user = await open();
    await user.type(box(), "x{Enter}");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(within(alert).queryByRole("button", { name: "Try again" })).toBeNull();
    expect(within(alert).getByRole("button", { name: "Dismiss" })).toBeInTheDocument();
    expect(alert).not.toHaveTextContent(/free tier|20 requests|quota/i);
  });

  it("rate limit: shows the message and a countdown, blocks sending until it ends, then allows it again", async () => {
    vi.useFakeTimers();
    // Testing Library only advances fake timers when it detects Jest's; this shim points it at Vitest's clock.
    vi.stubGlobal("jest", { advanceTimersByTime: vi.advanceTimersByTime });
    const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
    const user = userEvent.setup({ delay: null });                                                   // no timers inside user-event under fake clocks
    const message = "You're sending messages too quickly. Please wait a moment and try again.";
    mockFetch(json(errorBody("rate_limited", message, true), 429, { "Retry-After": "2" }), json(chatReply({ answer: "Back again." })));
    render(<NioLakshmiChat />);
    await user.click(launcher());
    await user.type(box(), "first{Enter}");
    await flush();
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(screen.getByTestId("cooldown")).toHaveTextContent("You can send again in 2 s.");
    fireEvent.change(box(), { target: { value: "second" } });
    expect(sendButton()).toBeDisabled();
    expect(within(alert).queryByRole("button", { name: "Try again" })).toBeNull();                 // not while waiting
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.getByTestId("cooldown")).toHaveTextContent("1 s");
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.queryByTestId("cooldown")).toBeNull();
    expect(sendButton()).toBeEnabled();
    const retry = within(screen.getByRole("alert")).getByRole("button", { name: "Try again" });    // now retryable
    await user.click(retry);
    await flush();
    expect(screen.getByText("Back again.")).toBeInTheDocument();
  });

  it("backend unreachable: friendly local message with Try again", async () => {
    mockFetch(new TypeError("Failed to fetch"));
    const user = await open();
    await user.type(box(), "x{Enter}");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("I can't reach the server right now.");
    expect(within(alert).getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("the error can be dismissed", async () => {
    mockFetch(json(errorBody("ai_busy", "Busy right now.", true), 429));
    const user = await open();
    await user.type(box(), "x{Enter}");
    await user.click(await screen.findByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("New conversation button", () => {
  it("clears the conversation, shows the welcome message again and uses a new session", async () => {
    const NEW = "N".repeat(32);
    const fetchMock = mockFetch(json(chatReply({ answer: "First answer" })), json({ status: "reset", session_id: NEW, previous_session_found: true }), json(chatReply({ session_id: NEW, answer: "Second answer" })));
    const user = await open();
    await user.type(box(), "question one{Enter}");
    await screen.findByText("First answer");
    await user.click(screen.getByTestId("new-conversation"));
    await waitFor(() => expect(screen.queryByText("First answer")).toBeNull());
    expect(screen.queryByText("question one")).toBeNull();
    expect(screen.queryAllByTestId("assistant-message")).toHaveLength(0);
    expect(screen.getByTestId("welcome-greeting")).toHaveTextContent("I'm NioLakshmi");
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    await user.type(box(), "question two{Enter}");
    await screen.findByText("Second answer");
    expect(sentBodies(fetchMock)[2]).toEqual({ message: "question two", session_id: NEW });
  });

  it("also clears a visible error", async () => {
    mockFetch(json(errorBody("ai_timeout", "Timed out.", true), 504), json({ status: "reset", session_id: "N".repeat(32), previous_session_found: false }));
    const user = await open();
    await user.type(box(), "x{Enter}");
    await screen.findByRole("alert");
    await user.click(screen.getByTestId("new-conversation"));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });

  it("is available even while a reply is pending", async () => {
    mockFetch(() => new Promise<Response>(() => {}), json({ status: "reset", session_id: "N".repeat(32), previous_session_found: true }));
    const user = await open();
    await user.type(box(), "never answered{Enter}");
    await screen.findByTestId("typing");
    await user.click(screen.getByTestId("new-conversation"));
    await waitFor(() => expect(screen.queryByTestId("typing")).toBeNull());
    expect(screen.queryByText("never answered")).toBeNull();
  });
});


describe("NioLoans design: mascot, welcome screen, status, animation", () => {
  afterEach(() => { configure({ suggestions: [] }); });

  it("the header shows the NioLakshmi name, the online status and the mascot (decorative)", async () => {
    await open();
    expect(screen.getByRole("heading", { name: "NioLakshmi" })).toBeInTheDocument();
    expect(screen.getByTestId("status")).toHaveTextContent("Online assistant");
    const images = screen.getByTestId("chat-window").querySelectorAll("img");
    expect(images.length).toBeGreaterThan(0);
    for (const img of images) { expect(img.getAttribute("alt")).toBe(""); expect(img.getAttribute("aria-hidden")).toBe("true"); expect(img.getAttribute("src")).toMatch(/^data:image\/webp;base64,/); }
  });

  it("the placeholder reads 'Type your message...'", async () => {
    await open();
    expect(box()).toHaveAttribute("placeholder", "Type your message...");
  });

  it("shows no suggestion buttons unless the host page configured some", async () => {
    await open();
    expect(screen.queryByTestId("suggestions")).toBeNull();
  });

  it("shows configured suggestions as buttons; clicking one sends it as a normal message and the welcome screen goes away", async () => {
    configure({ suggestions: ["First suggested question", "Second one"] });
    const fetchMock = mockFetch(json(chatReply({ answer: "An answer." })));
    const user = await open();
    const list = screen.getByRole("list", { name: "Suggested questions" });
    expect(within(list).getAllByRole("button").map((b) => b.textContent)).toEqual(["First suggested question", "Second one"]);
    await user.click(within(list).getByRole("button", { name: "Second one" }));
    await screen.findByText("An answer.");
    expect(sentBodies(fetchMock)[0]).toMatchObject({ message: "Second one" });
    expect(screen.queryByTestId("welcome")).toBeNull();
    expect(screen.getAllByTestId("user-message")).toHaveLength(1);
    expect(screen.getAllByTestId("assistant-message").map((el) => el.getAttribute("data-status"))).toEqual(["welcome", "answered"]);
  });

  it("suggestions are plain text (markup in them is shown as text, never run)", async () => {
    configure({ suggestions: ["<img src=x onerror=alert(1)>"] });
    await open();
    expect(screen.getByRole("button", { name: "<img src=x onerror=alert(1)>" })).toBeInTheDocument();
    expect(screen.getByTestId("welcome").querySelectorAll("img[src='x']")).toHaveLength(0);
  });

  it("the status line says so when the server cannot be reached, and recovers after a good reply", async () => {
    mockFetch(() => Promise.reject(new TypeError("Failed to fetch")), json(chatReply({ answer: "Back again." })));
    const user = await open();
    await user.type(box(), "hello there{Enter}");
    await screen.findByRole("alert");
    expect(screen.getByTestId("status")).toHaveTextContent("Offline");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText("Back again.");
    expect(screen.getByTestId("status")).toHaveTextContent("Online assistant");
  });

  it("closing plays a short exit animation before the window is removed (unless reduced motion is requested)", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} }));
    render(<NioLakshmiChat />);
    fireEvent.click(launcher());
    expect(dialog()).toBeInTheDocument();
    expect(screen.getByTestId("chat-window")).toHaveAttribute("data-state", "open");
    fireEvent.click(screen.getByTestId("close"));
    expect(dialog()).toBeInTheDocument();
    expect(screen.getByTestId("chat-window")).toHaveAttribute("data-state", "closing");
    expect(launcher()).toHaveAttribute("aria-expanded", "false");
    act(() => { vi.advanceTimersByTime(200); });
    expect(dialog()).toBeNull();
    fireEvent.click(launcher());                                      // reopening works, and re-opening while closing cancels the removal
    fireEvent.click(screen.getByTestId("close"));
    fireEvent.click(launcher());
    act(() => { vi.advanceTimersByTime(500); });
    expect(dialog()).toBeInTheDocument();
    expect(screen.getByTestId("chat-window")).toHaveAttribute("data-state", "open");
  });

  it("with 'prefers-reduced-motion' the window is removed immediately", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: true, media: query, addEventListener() {}, removeEventListener() {} }));
    render(<NioLakshmiChat />);
    fireEvent.click(launcher());
    fireEvent.click(screen.getByTestId("close"));
    expect(dialog()).toBeNull();
  });

  it("the launcher bobs only while the chat is closed", async () => {
    const user = userEvent.setup();
    render(<NioLakshmiChat />);
    expect(launcher().className).toContain("animate-nio-bob");
    await user.click(launcher());
    expect(launcher().className).not.toContain("animate-nio-bob");
  });
});
