import { UI } from "../i18n/strings";
import RobotIcon from "./RobotIcon";

interface Props {
  onNewConversation: () => void;
  onClose: () => void;
}

export default function ChatHeader({ onNewConversation, onClose }: Props) {
  return (
    <header className="flex items-center gap-2 bg-indigo-700 px-3 py-2 text-white">
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-800">
        <RobotIcon className="h-7 w-7" />
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="truncate text-base font-semibold leading-tight">{UI.title}</h2>
        <p className="truncate text-xs text-indigo-100">{UI.subtitle}</p>
      </div>
      <button
        type="button"
        onClick={onNewConversation}
        aria-label={UI.newConversation}
        data-testid="new-conversation"
        className="flex min-h-11 shrink-0 items-center rounded-lg border border-indigo-300 px-2.5 text-sm font-medium hover:bg-indigo-600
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
        className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-2xl leading-none hover:bg-indigo-600
                   focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        <span aria-hidden="true">×</span>
      </button>
    </header>
  );
}
