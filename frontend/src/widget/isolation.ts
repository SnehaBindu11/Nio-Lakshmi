/**
 * Keeping the host page and the widget out of each other's way.
 *
 * Host -> widget: everything lives in a shadow root (host selectors cannot reach it); the host ELEMENT itself can still be
 * hit by broad host rules such as `* { ... }`, so its layout footprint is pinned with inline !important styles, which beat
 * author !important rules. Properties that inherit into the shadow tree are cut off in widget.css (`.nio-root { all: initial }`).
 * Widget -> host: no styles or scripts are added to the document; keystrokes typed in the widget are not delivered to host handlers.
 */
const PINNED: Record<string, string> = {
  position: "fixed", left: "0", bottom: "0", top: "auto", right: "auto", width: "0", height: "0", "min-width": "0", "min-height": "0",
  "max-width": "none", "max-height": "none", margin: "0", padding: "0", border: "0", outline: "0", overflow: "visible", display: "block",
  visibility: "visible", opacity: "1", float: "none", transform: "none", translate: "none", rotate: "none", scale: "none", filter: "none",
  "backdrop-filter": "none", perspective: "none", contain: "none", "clip-path": "none", clip: "auto", mask: "none", "box-shadow": "none",
  background: "none", "pointer-events": "auto", "mix-blend-mode": "normal", isolation: "auto", "will-change": "auto", animation: "none", transition: "none",
};

export function applyHostIsolation(host: HTMLElement, zIndex: number): void {
  for (const [property, value] of Object.entries(PINNED)) host.style.setProperty(property, value, "important");
  host.style.setProperty("z-index", String(zIndex), "important");
}

const KEY_EVENTS = ["keydown", "keyup", "keypress"] as const;

/** Stop key events typed inside the widget at its shadow root, so host hotkeys (e.g. "press c to ...") never see them.
 *  React already handled them at its own container below this point. */
export function isolateKeyboard(shadow: ShadowRoot): () => void {
  const stop = (event: Event) => event.stopPropagation();
  for (const type of KEY_EVENTS) shadow.addEventListener(type, stop);
  return () => { for (const type of KEY_EVENTS) shadow.removeEventListener(type, stop); };
}
