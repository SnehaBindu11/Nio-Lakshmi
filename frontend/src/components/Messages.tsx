import { useEffect, useRef } from "react";
import type { ChatMessage } from "../hooks/useChat";
import welcomeMascot from "../assets/nio-welcome.webp?inline";
import { UI, WELCOME_GREETING, WELCOME_HINT } from "../i18n/strings";
import RobotIcon from "./RobotIcon";

// Text is always rendered as plain text by React (never as HTML), so a reply can never inject markup or script.
const BUBBLE = "min-w-0 max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-base leading-snug [overflow-wrap:anywhere]";

export function UserMessage({ text }: { text: string }) {
  return (
    <li className="flex justify-end motion-safe:animate-nio-in" data-testid="user-message">
      <p className={`${BUBBLE} rounded-br-md bg-brand text-white`}>{text}</p>
    </li>
  );
}

export function AssistantMessage({ message }: { message: ChatMessage }) {
  return (
    <li className="flex items-end gap-2 motion-safe:animate-nio-in" data-testid="assistant-message" data-status={message.status ?? "welcome"}>
      <span className="mb-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-light" aria-hidden="true">
        <RobotIcon className="h-8 w-8" expression="happy" />
      </span>
      <p className={`${BUBBLE} rounded-bl-md bg-white text-slate-900 shadow-sm ring-1 ring-slate-200`}>{message.text}</p>
    </li>
  );
}

export function Notice({ text }: { text: string }) {
  return (
    <li className="flex justify-center" data-testid="notice">
      <p className="max-w-[90%] rounded-full bg-slate-200 px-3 py-1 text-center text-xs text-slate-700 [overflow-wrap:anywhere]">{text}</p>
    </li>
  );
}

export function TypingIndicator() {
  return (
    <li className="flex items-end gap-2 motion-safe:animate-nio-in" role="status" aria-label={UI.typing} data-testid="typing">
      <span className="mb-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-light motion-safe:animate-pulse" aria-hidden="true">
        <RobotIcon className="h-8 w-8" expression="thinking" />
      </span>
      <span className="flex gap-1 rounded-2xl rounded-bl-md bg-white px-3 py-3 shadow-sm ring-1 ring-slate-200" aria-hidden="true">
        {[0, 150, 300].map((delay) => (
          <span key={delay} className="h-2 w-2 rounded-full bg-accent motion-safe:animate-bounce" style={{ animationDelay: `${delay}ms` }} />
        ))}
      </span>
    </li>
  );
}

/** The empty state: the mascot welcoming the visitor, the greeting, and (when the host page configured any) suggested questions. */
export function WelcomePanel({ suggestions, disabled, onSuggest }: { suggestions: string[]; disabled: boolean; onSuggest: (text: string) => void }) {
  return (
    <li className="flex flex-col items-center gap-2 px-1 pb-1 pt-2 text-center motion-safe:animate-nio-in" data-testid="welcome">
      <img src={welcomeMascot} alt="" aria-hidden="true" draggable={false} className="h-28 w-auto select-none motion-safe:animate-nio-bob" />
      <p className="text-base font-medium leading-snug text-brand [overflow-wrap:anywhere]" data-testid="welcome-greeting">{WELCOME_GREETING}</p>
      <p className="text-xs leading-snug text-slate-600 [overflow-wrap:anywhere]">{WELCOME_HINT}</p>
      {suggestions.length > 0 && (
        <ul aria-label={UI.suggestionsLabel} className="mt-1 flex w-full flex-col gap-2" data-testid="suggestions">
          {suggestions.map((text) => (
            <li key={text}>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onSuggest(text)}
                className="min-h-11 w-full rounded-xl border border-brand-ring bg-white px-3 py-2 text-left text-sm font-medium text-brand transition-colors
                           hover:border-accent hover:bg-accent-light focus:outline-none focus-visible:ring-2 focus-visible:ring-accent
                           disabled:cursor-not-allowed disabled:opacity-60 [overflow-wrap:anywhere]"
              >
                {text}
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

interface ListProps {
  messages: ChatMessage[];
  sending: boolean;
  suggestions?: string[];
  onSuggest?: (text: string) => void;
}

export default function MessageList({ messages, sending, suggestions = [], onSuggest = () => undefined }: ListProps) {
  const started = messages.some((m) => m.role === "user");
  const end = useRef<HTMLLIElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, sending]);

  return (
    <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden bg-slate-50 px-3 py-3">
      <ul role="log" aria-live="polite" aria-label={UI.chatRegion} className="flex min-w-0 flex-col gap-3">
        {messages.map((m, index) =>
          m.role === "user" ? <UserMessage key={m.id} text={m.text} />
            : m.role === "notice" ? <Notice key={m.id} text={m.text} />
            : !started && index === 0 ? <WelcomePanel key={m.id} suggestions={suggestions} disabled={sending} onSuggest={onSuggest} />
            : <AssistantMessage key={m.id} message={m} />,
        )}
        {sending && <TypingIndicator />}
        <li ref={end} aria-hidden="true" />
      </ul>
    </div>
  );
}
