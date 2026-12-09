/** PLACEHOLDER mascot artwork (simple robot face). Replace when official branding is supplied; do not invent brand assets.
 *  Purely decorative, so it is hidden from assistive technology (the buttons that contain it carry their own labels). */
export default function RobotIcon({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg">
      <line x1="32" y1="6" x2="32" y2="14" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      <circle cx="32" cy="5" r="3" fill="currentColor" />
      <rect x="10" y="14" width="44" height="34" rx="12" fill="currentColor" />
      <circle cx="23" cy="30" r="6" fill="#fff" />
      <circle cx="41" cy="30" r="6" fill="#fff" />
      <circle cx="24" cy="31" r="2.5" fill="#1e1b4b" />
      <circle cx="42" cy="31" r="2.5" fill="#1e1b4b" />
      <path d="M24 40 Q32 45 40 40" stroke="#fff" strokeWidth="2.5" fill="none" strokeLinecap="round" />
      <rect x="4" y="26" width="5" height="12" rx="2.5" fill="currentColor" />
      <rect x="55" y="26" width="5" height="12" rx="2.5" fill="currentColor" />
      <rect x="22" y="50" width="20" height="8" rx="4" fill="currentColor" />
    </svg>
  );
}
