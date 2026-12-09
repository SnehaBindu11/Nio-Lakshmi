import { useCallback, useEffect, useRef, useState } from "react";
import { resetConversation, sendChatMessage } from "../api/client";
import { ApiError, NetworkError, type ChatStatus } from "../api/types";
import { config } from "../config";
import { ERROR_TEXT, SESSION_EXPIRED_TEXT, WELCOME_TEXT, toLanguage, type Language } from "../i18n/strings";
import { clearSessionId, getSessionId, setSessionId } from "../session/sessionStore";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "notice";
  text: string;
  status?: ChatStatus;
}

export interface ChatError {
  message: string;
  code: string;
  retryable: boolean;
  /** The text that failed, so "Try again" can resend it without adding a second bubble. */
  failedText?: string;
}

let counter = 0;
const nextId = () => `m${Date.now().toString(36)}${(counter++).toString(36)}`;
const welcome = (): ChatMessage => ({ id: nextId(), role: "assistant", text: WELCOME_TEXT });

/** Text for a failure: the backend's own friendly message when there is one, otherwise a local one in the user's language. */
export function describeFailure(error: unknown, language: Language): ChatError {
  if (error instanceof ApiError) {
    const message = error.message.trim() || ERROR_TEXT.unexpected[language];
    return { message, code: error.code, retryable: error.retryable };
  }
  if (error instanceof NetworkError) {
    return { message: ERROR_TEXT[error.reason][language], code: `network_${error.reason}`, retryable: true };
  }
  return { message: ERROR_TEXT.unexpected[language], code: "unexpected_error", retryable: true };
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>(() => [welcome()]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<ChatError | null>(null);
  const [cooldown, setCooldown] = useState(0);
  const [language, setLanguage] = useState<Language>("English");

  const sessionId = useRef<string | null>(getSessionId());
  const generation = useRef(0);        // bumped by "New conversation": replies that belong to an older generation are ignored
  const busy = useRef(false);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const submit = useCallback(async (text: string, isRetry: boolean) => {
    const clean = text.trim();
    if (!clean || clean.length > config.maxMessageLength || busy.current) return;
    busy.current = true;
    const myGeneration = generation.current;
    setError(null);
    setSending(true);
    if (!isRetry) setMessages((m) => [...m, { id: nextId(), role: "user", text: clean }]);
    try {
      const reply = await sendChatMessage(clean, sessionId.current);
      if (myGeneration !== generation.current) return;            // the user started a new conversation meanwhile
      sessionId.current = reply.session_id;
      setSessionId(reply.session_id);
      const lang = toLanguage(reply.detected_language);
      setLanguage(lang);
      setMessages((m) => [
        ...m,
        ...(reply.session_expired ? [{ id: nextId(), role: "notice" as const, text: SESSION_EXPIRED_TEXT[lang] }] : []),
        { id: nextId(), role: "assistant", text: reply.answer, status: reply.status },
      ]);
    } catch (failure) {
      if (myGeneration !== generation.current) return;
      const described = describeFailure(failure, language);
      setError({ ...described, failedText: described.retryable ? clean : undefined });
      if (failure instanceof ApiError && failure.code === "rate_limited") setCooldown(failure.retryAfterSeconds ?? 10);
    } finally {
      if (myGeneration === generation.current) {      // a stale request must not release the lock of a newer one
        setSending(false);
        busy.current = false;
      }
    }
  }, [language]);

  const send = useCallback((text: string) => submit(text, false), [submit]);
  const retry = useCallback(() => (error?.failedText ? submit(error.failedText, true) : Promise.resolve()), [error, submit]);
  const dismissError = useCallback(() => setError(null), []);

  /** "New conversation": clear everything now, then ask the backend for a fresh session id (best effort). */
  const newConversation = useCallback(async () => {
    generation.current += 1;
    const myGeneration = generation.current;
    const old = sessionId.current;
    busy.current = false;
    sessionId.current = null;
    clearSessionId();
    setMessages([welcome()]);
    setError(null);
    setCooldown(0);
    setSending(false);
    try {
      const fresh = await resetConversation(old);
      if (myGeneration === generation.current) {
        sessionId.current = fresh.session_id;
        setSessionId(fresh.session_id);
      }
    } catch {
      // The old conversation is cleared locally either way; the next message simply starts a new session on the backend.
    }
  }, []);

  return { messages, sending, error, cooldown, language, send, retry, dismissError, newConversation };
}
