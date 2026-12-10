import { createRoot, type Root } from "react-dom/client";
import NioLakshmiChat from "../components/NioLakshmiChat";
import { brandVariables } from "./brand";
import { applyHostIsolation, isolateKeyboard } from "./isolation";
import { TAG, type WidgetOptions } from "./options";

/** Put the stylesheet INSIDE the shadow root (never in the host document). Constructable stylesheets are preferred because
 *  they work under strict Content-Security-Policy style rules; a <style> element inside the shadow root is the fallback. */
export function attachStyles(shadow: ShadowRoot, css: string): void {
  try {
    if ("adoptedStyleSheets" in shadow && typeof CSSStyleSheet !== "undefined" && "replaceSync" in CSSStyleSheet.prototype) {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(css);
      shadow.adoptedStyleSheets = [sheet];
      return;
    }
  } catch {
    /* fall through to the <style> fallback */
  }
  const style = document.createElement("style");
  style.textContent = css;
  shadow.appendChild(style);
}

export class NioLakshmiChatElement extends HTMLElement {
  options: WidgetOptions | null = null;
  css = "";
  private root: Root | null = null;
  private removeKeyboardIsolation: (() => void) | null = null;

  connectedCallback(): void {
    if (this.root || !this.options) return;
    const shadow = this.shadowRoot ?? this.attachShadow({ mode: "open" });
    attachStyles(shadow, this.css);
    const container = document.createElement("div");
    container.className = "nio-root";
    if (this.options.color) {
      for (const [name, value] of Object.entries(brandVariables(this.options.color))) container.style.setProperty(name, value);
    }
    shadow.appendChild(container);
    this.removeKeyboardIsolation = isolateKeyboard(shadow);
    this.root = createRoot(container);
    this.root.render(<NioLakshmiChat side={this.options.side} />);
  }

  disconnectedCallback(): void {
    this.root?.unmount();
    this.root = null;
    this.removeKeyboardIsolation?.();
    this.removeKeyboardIsolation = null;
    this.shadowRoot?.replaceChildren();
  }
}

export interface Mounted {
  host: NioLakshmiChatElement;
  unmount: () => void;
}

/** Create the <nio-lakshmi-chat> element and attach it to the page. Returns null if a widget is already present. */
export function mountWidget(options: WidgetOptions, css: string, parent: HTMLElement = document.body): Mounted | null {
  if (!customElements.get(TAG)) customElements.define(TAG, NioLakshmiChatElement);
  if (document.querySelector(TAG)) return null;                    // loaded twice: keep the first widget
  const host = document.createElement(TAG) as NioLakshmiChatElement;
  host.options = options;
  host.css = css;
  applyHostIsolation(host, options.zIndex);
  parent.appendChild(host);
  return { host, unmount: () => host.remove() };
}
