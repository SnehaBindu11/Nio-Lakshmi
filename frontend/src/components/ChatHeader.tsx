import { UI } from "../i18n/strings";
import RobotIcon from "./RobotIcon";

interface Props {
  onNewConversation: () => void;
  onClose: () => void;
  /** False after the browser could not reach the server (the dot and the line under the name then say so). */
  online?: boolean;
}

export default function ChatHeader({ onNewConversation, onClose, online = true }: Props) {
  return (
    <header className="flex items-center gap-2 border-b-4 border-accent bg-brand px-3 py-2 text-white">
      <span className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-white ring-2 ring-accent">
        <RobotIcon className="h-10 w-10" />
        <span
          className={`absolute -bottom-0.5 -right-0.5 h-3.5 w-3.5 rounded-full border-2 border-brand ${online ? "bg-emerald-400" : "bg-slate-400"}`}
          aria-hidden="true"
        />
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="truncate text-base font-semibold leading-tight">{UI.title}</h2>
        <p className="truncate text-xs text-brand-light" data-testid="status">{online ? UI.subtitle : UI.subtitleOffline}</p>
      </div>
      <button
        type="button"
        onClick={onNewConversation}
        aria-label={UI.newConversation}
        data-testid="new-conversation"
        className="flex min-h-11 shrink-0 items-center rounded-lg border border-brand-ring px-2.5 text-sm font-medium transition-colors hover:bg-brand-hover
                   focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        <span className="hidden min-[360px]:inline">{UI.newConversation}</span>
        <span className="min-[360px]:hidden" aria-hidden="true">{UI.newConversationShort}</span>
      </button>
      <button
        type="button"
        onClick={onClose}
        aria-label={UI.closeLabel}
        data-testid="close"
        className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-2xl leading-none transition-colors hover:bg-brand-hover
                   focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        <span aria-hidden="true">×</span>
      </button>
    </header>
  );
}
