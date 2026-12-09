import { useCallback, useRef, useState } from "react";
import { useChat } from "../hooks/useChat";
import ChatWindow from "./ChatWindow";
import Launcher from "./Launcher";

/** The whole chatbot: floating launcher plus chat window. Conversation state survives closing and reopening the window. */
export default function NioLakshmiChat() {
  const [open, setOpen] = useState(false);
  const chat = useChat();            // lives here, so closing the window does not lose the conversation
  const launcher = useRef<HTMLDivElement>(null);

  const close = useCallback(() => {
    setOpen(false);
    launcher.current?.querySelector("button")?.focus();   // hand focus back to the launcher
  }, []);

  return (
    <>
      {open && <ChatWindow chat={chat} onClose={close} />}
      <div ref={launcher} className="contents">
        <Launcher open={open} onClick={() => (open ? close() : setOpen(true))} />
      </div>
    </>
  );
}
