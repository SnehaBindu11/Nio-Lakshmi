import happy from "../assets/nio-happy.webp?inline";
import icon from "../assets/nio-icon.webp?inline";
import thinking from "../assets/nio-thinking.webp?inline";

/** The NioLakshmi mascot (artwork supplied by the owner, cropped from the official reference sheet without changing it).
 *  `?inline` embeds each image in the JavaScript as a data URI, so the single widget.js file needs no image hosting.
 *  Purely decorative, so it is hidden from assistive technology (the buttons that contain it carry their own labels). */
export type Expression = "icon" | "happy" | "thinking";
const SOURCES: Record<Expression, string> = { icon, happy, thinking };

export default function RobotIcon({ className = "h-8 w-8", expression = "icon" }: { className?: string; expression?: Expression }) {
  return <img src={SOURCES[expression]} alt="" aria-hidden="true" draggable={false} className={`${className} select-none rounded-full object-cover`} />;
}
