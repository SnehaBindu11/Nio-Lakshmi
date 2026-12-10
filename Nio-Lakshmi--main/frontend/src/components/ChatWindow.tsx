import { useEffect, useRef, type KeyboardEvent } from "react";
import { useChat } from "../hooks/useChat";
import { UI } from "../i18n/strings";
import type { Side } from "./Launcher";
import ChatHeader from "./ChatHeader";
import ErrorNotice from "./ErrorNotice";
import InputArea from "./InputArea";
import MessageList from "./Messages";

interface Props {
  chat: ReturnType<typeof useChat>;
  onClose: () => void;
  side?: Side;
}

/** Full screen on phones, a floating panel on larger screens. Never wider than the viewport. */
export default function ChatWindow({ chat, onClose, side = "right" }: Props) {
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { input.current?.focus(); }, []);

  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      onClose();
    }
  };

  return (
    <section
      role="dialog"
      aria-label={UI.windowLabel}
      aria-modal="false"
      onKeyDown={onKeyDown}
      data-testid="chat-window"
      className={`fixed inset-0 z-10 flex h-[100dvh] w-full max-w-full flex-col overflow-hidden bg-white shadow-2xl
                 sm:inset-auto sm:bottom-24 ${side === "left" ? "sm:left-4" : "sm:right-4"} sm:h-[34rem] sm:max-h-[calc(100dvh-7rem)] sm:w-[24rem] sm:rounded-2xl`}
    >
      <ChatHeader onNewConversation={chat.newConversation} onClose={onClose} />
      <MessageList messages={chat.messages} sending={chat.sending} />
      {chat.error && (
        <ErrorNotice error={chat.error} cooldown={chat.cooldown} language={chat.language} onRetry={chat.retry} onDismiss={chat.dismissError} />
      )}
      <InputArea ref={input} disabled={chat.sending || chat.cooldown > 0} onSend={chat.send} />
    </section>
  );
}
