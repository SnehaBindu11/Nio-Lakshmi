import { useEffect, useRef } from "react";
import type { ChatMessage } from "../hooks/useChat";
import { UI } from "../i18n/strings";
import RobotIcon from "./RobotIcon";

// Text is always rendered as plain text by React (never as HTML), so a reply can never inject markup or script.
const BUBBLE = "min-w-0 max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-base leading-snug [overflow-wrap:anywhere]";

export function UserMessage({ text }: { text: string }) {
  return (
    <li className="flex justify-end" data-testid="user-message">
      <p className={`${BUBBLE} rounded-br-md bg-indigo-700 text-white`}>{text}</p>
    </li>
  );
}

export function AssistantMessage({ message }: { message: ChatMessage }) {
  return (
    <li className="flex items-end gap-2" data-testid="assistant-message" data-status={message.status ?? "welcome"}>
      <span className="mb-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-indigo-700" aria-hidden="true">
        <RobotIcon className="h-5 w-5" />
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
    <li className="flex items-end gap-2" role="status" aria-label={UI.typing} data-testid="typing">
      <span className="mb-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-indigo-700" aria-hidden="true">
        <RobotIcon className="h-5 w-5" />
      </span>
      <span className="flex gap-1 rounded-2xl rounded-bl-md bg-white px-3 py-3 shadow-sm ring-1 ring-slate-200" aria-hidden="true">
        {[0, 150, 300].map((delay) => (
          <span key={delay} className="h-2 w-2 rounded-full bg-slate-400 motion-safe:animate-bounce" style={{ animationDelay: `${delay}ms` }} />
        ))}
      </span>
    </li>
  );
}

interface ListProps {
  messages: ChatMessage[];
  sending: boolean;
}

export default function MessageList({ messages, sending }: ListProps) {
  const end = useRef<HTMLLIElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, sending]);

  return (
    <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden bg-slate-50 px-3 py-3">
      <ul role="log" aria-live="polite" aria-label={UI.chatRegion} className="flex min-w-0 flex-col gap-3">
        {messages.map((m) =>
          m.role === "user" ? <UserMessage key={m.id} text={m.text} />
            : m.role === "notice" ? <Notice key={m.id} text={m.text} />
            : <AssistantMessage key={m.id} message={m} />,
        )}
        {sending && <TypingIndicator />}
        <li ref={end} aria-hidden="true" />
      </ul>
    </div>
  );
}
