import { UI } from "../i18n/strings";
import RobotIcon from "./RobotIcon";

interface Props {
  open: boolean;
  onClick: () => void;
}

/** The floating mascot button. It stays on the page whether the chat window is open or closed. */
export default function Launcher({ open, onClick }: Props) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={open ? UI.minimizeLabel : UI.launcherLabel}
      aria-expanded={open}
      aria-haspopup="dialog"
      data-testid="launcher"
      className="fixed bottom-4 right-4 flex h-16 w-16 items-center justify-center rounded-full bg-indigo-700 text-white shadow-lg
                 transition-transform hover:scale-105 focus:outline-none focus-visible:ring-4 focus-visible:ring-indigo-300 motion-reduce:transition-none"
    >
      <RobotIcon className="h-10 w-10" />
    </button>
  );
}
