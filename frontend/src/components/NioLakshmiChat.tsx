import { useCallback, useEffect, useRef, useState } from "react";
import { useChat } from "../hooks/useChat";
import ChatWindow from "./ChatWindow";
import Launcher, { type Side } from "./Launcher";

const CLOSE_ANIMATION_MS = 160;

/** Without matchMedia (very old browsers, test environments) or with "reduce motion" the window is removed at once. */
function prefersReducedMotion(): boolean {
  return typeof window.matchMedia !== "function" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** The whole chatbot: floating launcher plus chat window. Conversation state survives closing and reopening the window. */
export default function NioLakshmiChat({ side = "right" }: { side?: Side }) {
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);   // stays true for the length of the closing animation
  const chat = useChat();            // lives here, so closing the window does not lose the conversation
  const launcher = useRef<HTMLDivElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => () => clearTimeout(timer.current), []);

  const show = useCallback(() => {
    clearTimeout(timer.current);
    setMounted(true);
    setOpen(true);
  }, []);

  const close = useCallback(() => {
    setOpen(false);
    launcher.current?.querySelector("button")?.focus();   // hand focus back to the launcher
    clearTimeout(timer.current);
    if (prefersReducedMotion()) setMounted(false);
    else timer.current = setTimeout(() => setMounted(false), CLOSE_ANIMATION_MS);
  }, []);

  return (
    <>
      {mounted && <ChatWindow chat={chat} onClose={close} side={side} closing={!open} />}
      <div ref={launcher} className="contents">
        <Launcher open={open} side={side} onClick={() => (open ? close() : show())} />
      </div>
    </>
  );
}
