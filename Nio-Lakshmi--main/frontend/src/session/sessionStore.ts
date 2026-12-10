/**
 * The ONLY thing kept in the browser is the session id, in sessionStorage (lives as long as the tab).
 * The conversation itself is held by the backend; it is never written to browser storage.
 */
const KEY = "nio-lakshmi.session";

export function getSessionId(): string | null {
  try {
    return window.sessionStorage.getItem(KEY);
  } catch {
    return null; // storage blocked (private mode, sandboxed iframe): the conversation just will not survive a reload
  }
}

export function setSessionId(id: string): void {
  try {
    window.sessionStorage.setItem(KEY, id);
  } catch {
    /* storage unavailable: keep working without persistence */
  }
}

export function clearSessionId(): void {
  try {
    window.sessionStorage.removeItem(KEY);
  } catch {
    /* nothing to clear */
  }
}
