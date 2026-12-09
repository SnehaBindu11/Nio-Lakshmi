import { describe, expect, it, vi } from "vitest";
import { clearSessionId, getSessionId, setSessionId } from "./sessionStore";

describe("session store", () => {
  it("stores, reads and clears only the session id, in sessionStorage", () => {
    expect(getSessionId()).toBeNull();
    setSessionId("abc");
    expect(getSessionId()).toBe("abc");
    expect(window.sessionStorage.length).toBe(1);
    expect(window.localStorage.length).toBe(0);           // never localStorage
    clearSessionId();
    expect(getSessionId()).toBeNull();
  });

  it("keeps working when storage is blocked", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new DOMException("blocked", "SecurityError"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new DOMException("blocked", "SecurityError"); });
    vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => { throw new DOMException("blocked", "SecurityError"); });
    expect(getSessionId()).toBeNull();
    expect(() => setSessionId("abc")).not.toThrow();
    expect(() => clearSessionId()).not.toThrow();
    vi.restoreAllMocks();
  });
});
