import { act } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { config } from "../config";
import { chatReply, json, mockFetch } from "../test/helpers";
import { brandVariables, contrastWithWhite, hexToRgb } from "./brand";
import { applyHostIsolation, isolateKeyboard } from "./isolation";
import { attachStyles, mountWidget } from "./mount";
import { DEFAULT_Z_INDEX, TAG, parseOptions, type WidgetOptions } from "./options";

const attrs = (o: Record<string, string>) => (name: string) => (name in o ? o[name] : null);
const OPTIONS: WidgetOptions = { apiUrl: "https://api.example.com", side: "right", color: null, zIndex: DEFAULT_Z_INDEX, suggestions: [] };
const widgetHost = () => document.querySelector(TAG) as HTMLElement | null;

afterEach(() => { document.querySelectorAll(TAG).forEach((el) => el.remove()); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe("data-api-url", () => {
  it.each([
    ["https://api.example.com", "https://api.example.com"],
    ["https://api.example.com/", "https://api.example.com"],
    ["https://api.example.com///", "https://api.example.com"],
    ["https://api.example.com/chat-api/", "https://api.example.com/chat-api"],
    ["  https://api.example.com  ", "https://api.example.com"],
    ["HTTPS://API.EXAMPLE.COM", "https://api.example.com"],
    ["https://api.example.com:8443", "https://api.example.com:8443"],
    ["http://localhost:8000", "http://localhost:8000"],
    ["http://127.0.0.1:8000/", "http://127.0.0.1:8000"],
    ["http://[::1]:8000", "http://[::1]:8000"],
  ])("accepts %j and normalises it to %j", (raw, expected) => {
    const r = parseOptions(attrs({ "data-api-url": raw }));
    expect(r.ok && r.options.apiUrl).toBe(expected);
  });

  it.each([
    [null, "needs a data-api-url"], ["", "needs a data-api-url"], ["   ", "needs a data-api-url"],
    ["not a url", "not a valid"], ["api.example.com", "valid absolute"], ["//api.example.com", "valid absolute"], ["/relative/path", "valid absolute"],
    ["javascript:alert(1)", "https:// or http://"], ["data:text/html,<script>1</script>", "https:// or http://"], ["file:///etc/passwd", "https:// or http://"],
    ["ftp://example.com", "https:// or http://"], ["ws://example.com", "https:// or http://"], ["blob:https://example.com/x", "https:// or http://"],
    ["https://user:pass@api.example.com", "credentials"], ["https://user@api.example.com", "credentials"],
    ["https://api.example.com/" + "a".repeat(3000), "not a valid"],
  ])("rejects %j", (raw, message) => {
    const r = parseOptions(attrs(raw === null ? {} : { "data-api-url": raw }));
    expect(r.ok).toBe(false);
    expect(!r.ok && r.error).toContain(message);
  });

  it("drops a query string and fragment with a warning", () => {
    const r = parseOptions(attrs({ "data-api-url": "https://api.example.com/v1?key=secret#frag" }));
    expect(r.ok && r.options.apiUrl).toBe("https://api.example.com/v1");
    expect(r.ok && r.warnings.join(" ")).toContain("query string");
  });

  it("warns about mixed content (http API on an https page) except for localhost", () => {
    const remote = parseOptions(attrs({ "data-api-url": "http://api.example.com" }), "https:");
    expect(remote.ok && remote.warnings.join(" ")).toContain("mixed content");
    const local = parseOptions(attrs({ "data-api-url": "http://localhost:8000" }), "https:");
    expect(local.ok && local.warnings).toEqual([]);
    const sameScheme = parseOptions(attrs({ "data-api-url": "http://api.example.com" }), "http:");
    expect(sameScheme.ok && sameScheme.warnings).toEqual([]);
  });
});

describe("optional visual settings", () => {
  const base = { "data-api-url": "https://api.example.com" };
  const ok = (o: Record<string, string>) => { const r = parseOptions(attrs({ ...base, ...o })); if (!r.ok) throw new Error(r.error); return r; };

  it("has safe defaults", () => {
    expect(ok({}).options).toEqual({ apiUrl: "https://api.example.com", side: "right", color: null, zIndex: DEFAULT_Z_INDEX, suggestions: [] });
    expect(ok({}).warnings).toEqual([]);
  });

  it("data-suggestions: split on |, trimmed, duplicates and empties dropped, at most 4, long entries ignored with a warning", () => {
    expect(ok({ "data-suggestions": " What is A? |What is B?|| What is A? " }).options.suggestions).toEqual(["What is A?", "What is B?"]);
    const many = ok({ "data-suggestions": "1|2|3|4|5|6" });
    expect(many.options.suggestions).toEqual(["1", "2", "3", "4"]);
    expect(many.warnings.join(" ")).toMatch(/only the first 4/);
    const long = ok({ "data-suggestions": `short|${"x".repeat(121)}` });
    expect(long.options.suggestions).toEqual(["short"]);
    expect(long.warnings.join(" ")).toMatch(/longer than 120/);
    expect(ok({ "data-suggestions": "" }).options.suggestions).toEqual([]);
    expect(ok({}).options.suggestions).toEqual([]);
  });

  it.each([["bottom-left", "left"], ["Bottom-Left", "left"], [" bottom-right ", "right"], ["BOTTOM-RIGHT", "right"]])("position %j", (raw, side) => {
    expect(ok({ "data-position": raw }).options.side).toBe(side);
  });
  it.each(["top-left", "left", "center", "", "bottom-left; z-index:1"])("an unsupported position %j falls back to bottom-right with a warning", (raw) => {
    const r = ok({ "data-position": raw });
    expect(r.options.side).toBe("right");
    expect(r.warnings.join(" ")).toContain("data-position");
  });

  it.each(["#4338ca", "#4338CA", "#333", "#000000", "#0b5e3c"])("accepts the colour %j", (raw) => {
    expect(ok({ "data-color": raw }).options.color).toBe(raw.toLowerCase());
  });
  it.each(["red", "rgb(1,2,3)", "#12", "#12345", "#1234567", "4338ca", "#gggggg", "url(x)", "#fff; background:url(x)", ""])("rejects the malformed colour %j", (raw) => {
    const r = ok({ "data-color": raw });
    expect(r.options.color).toBeNull();
    expect(r.warnings.join(" ")).toContain("data-color");
  });
  it.each(["#ffff00", "#ffffff", "#f0f0f0", "#00ff00"])("rejects the low-contrast colour %j (white text must stay readable)", (raw) => {
    const r = ok({ "data-color": raw });
    expect(r.options.color).toBeNull();
    expect(r.warnings.join(" ")).toContain("contrast");
  });

  it.each([["1", 1], ["999999", 999999], ["2147483647", 2147483647]])("z-index %j", (raw, n) => expect(ok({ "data-z-index": raw }).options.zIndex).toBe(n));
  it.each(["0", "-5", "1.5", "abc", "2147483648", "99999999999", "1e3", "", "10px"])("rejects z-index %j", (raw) => {
    const r = ok({ "data-z-index": raw });
    expect(r.options.zIndex).toBe(DEFAULT_Z_INDEX);
    expect(r.warnings.join(" ")).toContain("data-z-index");
  });
});

describe("brand colour maths", () => {
  it("converts hex to rgb (also the 3-digit form)", () => {
    expect(hexToRgb("#4338ca")).toEqual([67, 56, 202]);
    expect(hexToRgb("#fa0")).toEqual([255, 170, 0]);
  });
  it("computes WCAG contrast against white", () => {
    expect(contrastWithWhite("#000000")).toBeCloseTo(21, 0);
    expect(contrastWithWhite("#ffffff")).toBeCloseTo(1, 1);
    expect(contrastWithWhite("#4338ca")).toBeGreaterThan(4.5);
  });
  it("derives all five theme tokens as rgb triplets, ordered dark < base < hover < ring < light", () => {
    const v = brandVariables("#0b5e3c");
    expect(Object.keys(v)).toEqual(["--nio-brand", "--nio-brand-dark", "--nio-brand-hover", "--nio-brand-light", "--nio-brand-ring"]);
    for (const value of Object.values(v)) expect(value).toMatch(/^\d{1,3} \d{1,3} \d{1,3}$/);
    const sum = (t: string) => t.split(" ").reduce((a, b) => a + Number(b), 0);
    expect(sum(v["--nio-brand-dark"])).toBeLessThan(sum(v["--nio-brand"]));
    expect(sum(v["--nio-brand"])).toBeLessThan(sum(v["--nio-brand-hover"]));
    expect(sum(v["--nio-brand-hover"])).toBeLessThan(sum(v["--nio-brand-ring"]));
    expect(sum(v["--nio-brand-ring"])).toBeLessThan(sum(v["--nio-brand-light"]));
  });
});

describe("host element isolation", () => {
  it("pins the layout footprint with inline !important styles (they beat author !important rules)", () => {
    const host = document.createElement("div");
    applyHostIsolation(host, 1234);
    for (const prop of ["position", "width", "height", "margin", "padding", "border", "display", "transform", "filter", "clip-path", "overflow", "contain"]) {
      expect(host.style.getPropertyPriority(prop), prop).toBe("important");
    }
    expect(host.style.getPropertyValue("position")).toBe("fixed");
    expect(host.style.getPropertyValue("width")).toBe("0px");
    expect(host.style.getPropertyValue("z-index")).toBe("1234");
    expect(host.style.getPropertyPriority("z-index")).toBe("important");
  });

  it("stops key events at the shadow root so host hotkeys never see them, and can be undone", () => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const shadow = host.attachShadow({ mode: "open" });
    const input = document.createElement("textarea");
    shadow.appendChild(input);
    const seen: string[] = [];
    document.addEventListener("keydown", (e) => seen.push(e.key));
    const undo = isolateKeyboard(shadow);
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "c", bubbles: true, composed: true }));
    expect(seen).toEqual([]);
    undo();
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "c", bubbles: true, composed: true }));
    expect(seen).toEqual(["c"]);
    host.remove();
  });

  it("still lets non-keyboard events through (clicks reach the host page normally)", () => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const shadow = host.attachShadow({ mode: "open" });
    const button = document.createElement("button");
    shadow.appendChild(button);
    isolateKeyboard(shadow);
    const clicks = vi.fn();
    document.addEventListener("click", clicks);
    button.dispatchEvent(new MouseEvent("click", { bubbles: true, composed: true }));
    expect(clicks).toHaveBeenCalledTimes(1);
    host.remove();
  });
});

describe("styles are attached inside the shadow root only", () => {
  it("uses a constructable stylesheet when the browser supports it", () => {
    const replaceSync = vi.fn();
    vi.stubGlobal("CSSStyleSheet", class { replaceSync = replaceSync; });
    Object.defineProperty(CSSStyleSheet.prototype, "replaceSync", { value: replaceSync, configurable: true });
    const shadow = { adoptedStyleSheets: [] as unknown[], appendChild: vi.fn() } as unknown as ShadowRoot;
    attachStyles(shadow, ".a{color:red}");
    expect(replaceSync).toHaveBeenCalledWith(".a{color:red}");
    expect((shadow as unknown as { adoptedStyleSheets: unknown[] }).adoptedStyleSheets).toHaveLength(1);
    expect((shadow as unknown as { appendChild: ReturnType<typeof vi.fn> }).appendChild).not.toHaveBeenCalled();
  });

  it("falls back to a <style> element INSIDE the shadow root, never in the document head", () => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const shadow = host.attachShadow({ mode: "open" });
    const headBefore = document.head.innerHTML;
    vi.stubGlobal("CSSStyleSheet", undefined);                                     // a browser without constructable stylesheets
    attachStyles(shadow, ".a{color:red}");
    expect(shadow.querySelector("style")?.textContent).toBe(".a{color:red}");
    expect(document.head.innerHTML).toBe(headBefore);
    expect(document.querySelectorAll("style").length).toBe(0);
    host.remove();
  });
});

describe("mounting", () => {
  const mount = async (options: WidgetOptions = OPTIONS, css = ".x{}") => { let m: ReturnType<typeof mountWidget> = null; await act(async () => { m = mountWidget(options, css); }); return m; };

  it("creates one <nio-lakshmi-chat> element with an open shadow root, the launcher inside it, and nothing in the light DOM", async () => {
    const mounted = await mount();
    const host = widgetHost()!;
    expect(mounted && host).toBeTruthy();
    expect(host.shadowRoot).not.toBeNull();
    expect(host.children.length).toBe(0);                                         // the host page sees an empty element
    expect(host.shadowRoot!.querySelector("[data-testid=launcher]")).not.toBeNull();
    expect(document.querySelector("[data-testid=launcher]")).toBeNull();            // not reachable from the host document
    expect(host.shadowRoot!.querySelector(".nio-root")).not.toBeNull();
  });

  it("is applied to the host element with isolation styles and the configured z-index", () => {
    mountWidget({ ...OPTIONS, zIndex: 777 }, "");
    const host = widgetHost()!;
    expect(host.style.getPropertyValue("z-index")).toBe("777");
    expect(host.style.getPropertyValue("position")).toBe("fixed");
  });

  it("loading twice keeps the first widget only", () => {
    expect(mountWidget(OPTIONS, "")).not.toBeNull();
    expect(mountWidget(OPTIONS, "")).toBeNull();
    expect(document.querySelectorAll(TAG).length).toBe(1);
  });

  it("removing the element unmounts it cleanly", () => {
    const mounted = mountWidget(OPTIONS, "")!;
    const shadow = mounted.host.shadowRoot!;
    mounted.unmount();
    expect(widgetHost()).toBeNull();
    expect(shadow.childNodes.length).toBe(0);
  });

  it("applies data-color as CSS variables on the widget root only", async () => {
    await mount({ ...OPTIONS, color: "#0b5e3c" }, "");
    const root = widgetHost()!.shadowRoot!.querySelector<HTMLElement>(".nio-root")!;
    expect(root.style.getPropertyValue("--nio-brand")).toBe("11 94 60");
    expect(document.documentElement.style.getPropertyValue("--nio-brand")).toBe("");
    expect(document.body.style.length).toBe(0);
  });

  it("positions the launcher on the left when asked", async () => {
    await mount({ ...OPTIONS, side: "left" }, "");
    const launcher = widgetHost()!.shadowRoot!.querySelector("[data-testid=launcher]")!;
    expect(launcher.className).toContain("left-4");
    expect(launcher.className).not.toContain("right-4");
  });

  it("does not change the host document: no new styles, scripts, attributes or global variables", async () => {
    const before = { head: document.head.innerHTML, htmlAttrs: document.documentElement.getAttributeNames(), bodyAttrs: document.body.getAttributeNames(), globals: new Set(Object.getOwnPropertyNames(window)) };
    await mount(OPTIONS, ".x{}");
    expect(document.head.innerHTML).toBe(before.head);
    expect(document.body.getAttributeNames()).toEqual(before.bodyAttrs);
    expect(document.documentElement.getAttributeNames()).toEqual(before.htmlAttrs);
    const added = Object.getOwnPropertyNames(window).filter((n) => !before.globals.has(n));
    expect(added).toEqual([]);
    expect(document.styleSheets.length).toBe(0);
  });
});

describe("runtime configuration", () => {
  const original = config.apiBaseUrl;
  afterEach(() => { config.apiBaseUrl = original; });

  it("requests go to the URL from data-api-url", async () => {
    const { configure } = await import("../config");
    configure({ apiBaseUrl: "https://chat-api.example.com/v1/" });
    const fetchMock = mockFetch(json(chatReply()));
    const { sendChatMessage } = await import("../api/client");
    await sendChatMessage("hi", null);
    expect(fetchMock.mock.calls[0][0]).toBe("https://chat-api.example.com/v1/api/v1/chat");
  });
});

describe("bootstrap (main.ts)", () => {
  beforeEach(() => vi.resetModules());
  afterEach(() => { document.querySelectorAll("script[data-test]").forEach((s) => s.remove()); });

  const addScript = (attributes: { "data-api-url"?: string; [name: string]: string | undefined }) => {
    const s = document.createElement("script");
    s.setAttribute("data-test", "1");
    s.setAttribute("src", "https://cdn.example.com/widget.js");
    for (const [k, v] of Object.entries(attributes)) if (v !== undefined) s.setAttribute(k, v);
    document.body.appendChild(s);
    return s;
  };

  it("finds its own script tag even when document.currentScript is null (async or injected loading)", async () => {
    addScript({ "data-api-url": "https://api.example.com" });
    const other = document.createElement("script"); other.setAttribute("data-test", "1"); other.src = "https://cdn.example.com/analytics.js"; other.setAttribute("data-api-url", "https://other.example.com"); document.body.appendChild(other);
    const { findScriptTag } = await import("./main");
    expect(findScriptTag()?.src).toBe("https://cdn.example.com/widget.js");
  });

  it("starts the widget from the script tag and points the API client at data-api-url", async () => {
    addScript({ "data-api-url": "https://api.example.com/", "data-position": "bottom-left" });
    await act(async () => { await import("./main"); });
    expect(widgetHost()).not.toBeNull();
    expect((await import("../config")).config.apiBaseUrl).toBe("https://api.example.com");
    expect(widgetHost()!.shadowRoot!.querySelector("[data-testid=launcher]")!.className).toContain("left-4");
  });

  it.each([{}, { "data-api-url": "javascript:alert(1)" }, { "data-api-url": "https://u:p@x.example.com" }])("does NOT start without a valid data-api-url (%j) and says why", async (attrs) => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    addScript(attrs);
    await import("./main");
    expect(widgetHost()).toBeNull();
    expect(error).toHaveBeenCalledTimes(1);
    expect(error).toHaveBeenCalledWith(expect.stringMatching(/not started|data-api-url/));       // no attribute at all: the script cannot even be located
  });

  it("logs warnings for ignored optional settings but still starts", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    addScript({ "data-api-url": "https://api.example.com", "data-color": "#ffff00", "data-position": "top" });
    await act(async () => { await import("./main"); });
    expect(widgetHost()).not.toBeNull();
    expect(warn).toHaveBeenCalledTimes(2);
  });
});
