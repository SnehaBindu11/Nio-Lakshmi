import { UI } from "../i18n/strings";
import RobotIcon from "./RobotIcon";

export type Side = "right" | "left";

interface Props {
  open: boolean;
  onClick: () => void;
  side?: Side;
}

/** The floating mascot button. It stays on the page whether the chat window is open or closed; while closed it bobs gently
 *  (motion-safe only) and it grows slightly on hover. */
export default function Launcher({ open, onClick, side = "right" }: Props) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={open ? UI.minimizeLabel : UI.launcherLabel}
      aria-expanded={open}
      aria-haspopup="dialog"
      data-testid="launcher"
      className={`fixed bottom-4 ${side === "left" ? "left-4" : "right-4"} flex h-16 w-16 items-center justify-center overflow-hidden rounded-full bg-white p-0
                 shadow-xl shadow-brand/30 ring-2 ring-white transition-transform duration-200 hover:scale-110 active:scale-95
                 focus:outline-none focus-visible:ring-4 focus-visible:ring-accent motion-reduce:transition-none ${open ? "" : "motion-safe:animate-nio-bob"}`}
    >
      <RobotIcon className="h-full w-full" />
    </button>
  );
}
