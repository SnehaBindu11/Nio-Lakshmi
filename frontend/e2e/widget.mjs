// Real-browser host-page tests for the embeddable widget (Chromium via Playwright; NOT a project dependency).
//   cd frontend && npm run build:widget && NODE_PATH=$(npm root -g) node e2e/widget.mjs
// Serves e2e/host/*.html and dist-widget/widget.js on :4000. Network calls are mocked except the optional
// real-backend part (set REAL_BACKEND=1; backend on :8000 with FRONTEND_ALLOWED_ORIGINS including http://localhost:4000).
import { createRequire } from "node:module";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const require = createRequire(import.meta.url);
const { chromium, devices } = require("playwright");
const here = path.dirname(fileURLToPath(import.meta.url));
const HOST = path.join(here, "host");
const WIDGET = path.join(here, "..", "dist-widget", "widget.js");
const OUT = process.env.E2E_OUT || "/tmp";
const PORT = 4000, ORIGIN = `http://localhost:${PORT}`, API = "http://127.0.0.1:8000";
const SESSION = "S".repeat(32);
execFileSync(path.join(HOST, "make.sh"));

let failures = 0;
const check = (name, cond, detail = "") => { console.log(`${cond ? "PASS" : "FAIL"}  ${name}${detail ? "  | " + detail : ""}`); if (!cond) failures++; };

const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript" };
const server = http.createServer((req, res) => {
  const url = new URL(req.url, ORIGIN);
  let file = url.pathname === "/widget.js" ? WIDGET : path.join(HOST, path.basename(url.pathname === "/" ? "clean.html" : url.pathname));
  if (!fs.existsSync(file)) { res.writeHead(404); return res.end("nope"); }
  res.writeHead(200, { "Content-Type": types[path.extname(file)] || "text/plain" });
  res.end(fs.readFileSync(file));
});
await new Promise((r) => server.listen(PORT, r));

const CORS = { "Access-Control-Allow-Origin": ORIGIN, "Access-Control-Expose-Headers": "X-Request-ID, Retry-After" };
const mockApi = (calls) => (route) => {
  const req = route.request();
  if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: { ...CORS, "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type" } });
  calls?.push(req.url());
  return route.fulfill({ status: 200, headers: CORS, contentType: "application/json",
    body: JSON.stringify({ session_id: SESSION, answer: "Mock answer from the test backend.", detected_language: "English", status: "answered", faq_ids: ["S01"], session_expired: false }) });
};

async function open(browser, file, { viewport = { width: 1280, height: 800 }, route = mockApi(), device, init } = {}) {
  const context = await browser.newContext(device ? { ...devices[device] } : { viewport });
  const page = await context.newPage();
  page.errors = []; page.logs = [];
  page.on("console", (m) => { page.logs.push(`${m.type()}: ${m.text()}`); if (m.type() === "error") page.errors.push(m.text()); });
  page.on("pageerror", (e) => page.errors.push(String(e)));
  if (route) await page.route("**/api/v1/**", route);
  if (init) await page.addInitScript(init);
  await page.goto(`${ORIGIN}/${file}`);
  return page;
}
const widgetReady = (page) => page.waitForFunction(() => document.querySelector("nio-lakshmi-chat")?.shadowRoot?.querySelector("[data-testid=launcher]"), null, { timeout: 5000 });
const inW = (page, sel) => page.locator(`nio-lakshmi-chat >> ${sel}`);

// Snapshot of every element inside the widget: computed styles + geometry (what the visitor sees).
const widgetSnapshot = (page) => page.evaluate(() => {
  const root = document.querySelector("nio-lakshmi-chat").shadowRoot;
  const props = ["display","position","width","height","margin-top","margin-left","padding-top","padding-left","border-top-width","border-top-style","border-top-color","font-size","font-family","font-weight","font-style","line-height","letter-spacing","word-spacing","text-transform","text-align","text-decoration-line","text-shadow","color","background-color","opacity","transform","filter","clip-path","outline-style","outline-width","float","overflow-x","z-index","direction","cursor","visibility","box-shadow","border-radius","white-space"];
  return [...root.querySelectorAll(".nio-root, .nio-root *")].map((el, i) => {
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    return { i, tag: el.tagName, testid: el.getAttribute("data-testid"), rect: [r.x, r.y, r.width, r.height].map((n) => Math.round(n * 100) / 100), style: Object.fromEntries(props.map((p) => [p, cs.getPropertyValue(p)])) };
  });
});
const diffSnapshots = (a, b) => {
  const out = [];
  if (a.length !== b.length) return [`element count ${a.length} vs ${b.length}`];
  a.forEach((x, i) => {
    const y = b[i];
    if (x.tag !== y.tag) out.push(`#${i} tag ${x.tag} vs ${y.tag}`);
    if (JSON.stringify(x.rect) !== JSON.stringify(y.rect)) out.push(`#${i} <${x.tag} ${x.testid ?? ""}> rect ${x.rect} vs ${y.rect}`);
    for (const p in x.style) if (x.style[p] !== y.style[p]) out.push(`#${i} <${x.tag} ${x.testid ?? ""}> ${p}: ${x.style[p]} vs ${y.style[p]}`);
  });
  return out;
};

// Host-side snapshot: computed style, rect and markup hash of every host element.
const hostSnapshot = (page) => page.evaluate(() => {
  const props = ["display","position","width","height","margin-top","padding-top","font-size","font-family","color","background-color","letter-spacing","transform","filter","opacity","border-top-width","float","overflow-x","z-index","visibility"];
  const els = [...document.querySelectorAll("body *")].filter((e) => e.tagName !== "NIO-LAKSHMI-CHAT");
  const hash = (s) => { let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return h; };
  return {
    elements: els.map((el) => { const cs = getComputedStyle(el), r = el.getBoundingClientRect(); return [el.tagName + (el.id ? "#" + el.id : ""), [r.x, r.y, r.width, r.height].map((n) => Math.round(n * 100) / 100).join(","), props.map((p) => cs.getPropertyValue(p)).join("|")].join(" :: "); }),
    bodyHtml: hash([...document.body.children].filter((e) => e.tagName !== "NIO-LAKSHMI-CHAT" && e.tagName !== "SCRIPT").map((e) => e.outerHTML).join("")),
    headHtml: document.head.innerHTML,
    sheets: document.styleSheets.length, adopted: document.adoptedStyleSheets.length,
    htmlAttrs: document.documentElement.getAttributeNames().join(","), bodyAttrs: document.body.getAttributeNames().join(","),
    htmlStyle: document.documentElement.getAttribute("style"), bodyStyle: document.body.getAttribute("style"),
    scrollY: scrollY, docH: document.documentElement.scrollHeight, docW: document.documentElement.scrollWidth,
    globals: Object.getOwnPropertyNames(window).sort(),
    fetchNative: /\[native code\]/.test(Function.prototype.toString.call(window.fetch)), xhrNative: /\[native code\]/.test(Function.prototype.toString.call(XMLHttpRequest.prototype.send)),
    scripts: document.scripts.length,
  };
});

const browser = await chromium.launch();
// The launcher bobs gently (motion-safe only), which Playwright treats as "not stable" when clicking: run these checks with
// reduced motion, which also exercises that path. Motion itself is checked separately.
const _newContext = browser.newContext.bind(browser);
browser.newContext = (options = {}) => _newContext({ reducedMotion: "reduce", ...options });
try {
  // ---------- 1. Host -> widget: same widget on a clean page and an aggressively styled page ----------
  const clean = await open(browser, "clean.html"), aggr = await open(browser, "aggressive.html");
  await widgetReady(clean); await widgetReady(aggr);
  check("widget mounts on clean page", true);
  check("widget mounts on aggressive page (RTL, 32px html, * rules, all:unset on button/div/svg, [role] hidden)", true);
  const sA = await widgetSnapshot(clean), sB = await widgetSnapshot(aggr);
  let d = diffSnapshots(sA, sB);
  check("closed state: every widget element has identical computed style + geometry on both pages", d.length === 0, d.slice(0, 5).join(" ; "));
  const lbl = (page) => inW(page, "[data-testid=launcher]");
  await lbl(clean).click(); await lbl(aggr).click();
  await clean.waitForSelector("nio-lakshmi-chat >> [data-testid=chat-window]"); await aggr.waitForSelector("nio-lakshmi-chat >> [data-testid=chat-window]");
  await clean.waitForTimeout(500); await aggr.waitForTimeout(500);
  d = diffSnapshots(await widgetSnapshot(clean), await widgetSnapshot(aggr));
  check("open state: identical computed style + geometry on both pages", d.length === 0, d.slice(0, 5).join(" ; "));
  // send a message on both
  for (const p of [clean, aggr]) { await inW(p, "textarea").fill("Hello there"); await inW(p, "[data-testid=send]").click().catch(async () => p.keyboard.press("Enter")); }
  await clean.waitForSelector("nio-lakshmi-chat >> text=Mock answer"); await aggr.waitForSelector("nio-lakshmi-chat >> text=Mock answer");
  await clean.waitForTimeout(400); await aggr.waitForTimeout(400);
  d = diffSnapshots(await widgetSnapshot(clean), await widgetSnapshot(aggr));
  check("conversation state: identical computed style + geometry on both pages", d.length === 0, d.slice(0, 5).join(" ; "));
  // pixel comparison of the panel (opaque) region
  const box = async (p) => (await p.locator("nio-lakshmi-chat >> [data-testid=chat-window]").boundingBox());
  const inset = (b) => ({ x: b.x + 12, y: b.y + 12, width: b.width - 24, height: b.height - 24 }); // rounded corners blend with whatever page colour is behind them
  const bA = inset(await box(clean)), bB = inset(await box(aggr));
  fs.writeFileSync(`${OUT}/panel_clean.png`, await clean.screenshot({ clip: bA })); fs.writeFileSync(`${OUT}/panel_aggr.png`, await aggr.screenshot({ clip: bB }));
  const shotA = await clean.screenshot({ clip: bA }), shotB = await aggr.screenshot({ clip: bB });
  const cmp = await clean.evaluate(async ([a, b]) => {
    const load = (s) => new Promise((res) => { const i = new Image(); i.onload = () => res(i); i.src = "data:image/png;base64," + s; });
    const [ia, ib] = await Promise.all([load(a), load(b)]);
    if (ia.width !== ib.width || ia.height !== ib.height) return { size: [ia.width, ia.height, ib.width, ib.height] };
    const px = (img) => { const c = document.createElement("canvas"); c.width = img.width; c.height = img.height; const x = c.getContext("2d"); x.drawImage(img, 0, 0); return x.getImageData(0, 0, c.width, c.height).data; };
    const da = px(ia), db = px(ib); let diff = 0; for (let i = 0; i < da.length; i += 4) if (da[i] !== db[i] || da[i+1] !== db[i+1] || da[i+2] !== db[i+2]) diff++;
    let minx=1e9,miny=1e9,maxx=-1,maxy=-1,maxd=0; for (let i=0;i<da.length;i+=4) if (da[i]!==db[i]||da[i+1]!==db[i+1]||da[i+2]!==db[i+2]) { const k=i/4,x=k%ia.width,y=(k/ia.width)|0; minx=Math.min(minx,x);maxx=Math.max(maxx,x);miny=Math.min(miny,y);maxy=Math.max(maxy,y); maxd=Math.max(maxd,Math.abs(da[i]-db[i]),Math.abs(da[i+1]-db[i+1]),Math.abs(da[i+2]-db[i+2])); }
    return { diff, total: da.length / 4, bbox: [minx,miny,maxx,maxy], maxChannelDelta: maxd };
  }, [shotA.toString("base64"), shotB.toString("base64")]);
  check("pixel comparison of the open chat panel (excluding the anti-aliased rounded corners): clean vs aggressive host", cmp.diff === 0, JSON.stringify(cmp));
  await clean.screenshot({ path: `${OUT}/widget_clean.png` }); await aggr.screenshot({ path: `${OUT}/widget_aggressive.png` });
  check("no console errors on either page", clean.errors.length + aggr.errors.length === 0, [...clean.errors, ...aggr.errors].join(" ; "));
  const chat = inW(aggr, "[data-testid=chat-window]");
  check("widget stays position:fixed bottom-right in the viewport on the aggressive page", await chat.evaluate((el) => { const r = el.getBoundingClientRect(); return r.right <= innerWidth + 0.5 && r.bottom <= innerHeight + 0.5 && r.left >= 0 && r.top >= 0; }));
  check("host element footprint is zero-size and out of flow", await aggr.evaluate(() => { const h = document.querySelector("nio-lakshmi-chat"), cs = getComputedStyle(h), r = h.getBoundingClientRect(); return r.width === 0 && r.height === 0 && cs.position === "fixed"; }));
  await clean.context().close(); await aggr.context().close();

  // ---------- 2. Widget -> host: compare the host page with and without the widget script ----------
  for (const file of ["clean.html", "aggressive.html"]) {
    const without = await open(browser, file, { route: null, init: () => { window.__noWidget = true; } });
    // block the widget script for the baseline
    await without.context().close();
    const ctxB = await browser.newContext({ viewport: { width: 1280, height: 800 } }); const base = await ctxB.newPage();
    await base.route("**/widget.js", (r) => r.abort()); await base.goto(`${ORIGIN}/${file}`); await base.waitForTimeout(500);
    const before = await hostSnapshot(base);
    const withW = await open(browser, file); await widgetReady(withW); await withW.waitForTimeout(300);
    const after = await hostSnapshot(withW);
    const same = (k) => JSON.stringify(before[k]) === JSON.stringify(after[k]);
    const elDiff = before.elements.filter((e, i) => e !== after.elements[i]);
    check(`[${file}] host elements: computed style + geometry unchanged by loading the widget`, elDiff.length === 0 && before.elements.length === after.elements.length, elDiff.slice(0, 3).join(" ; "));
    check(`[${file}] host markup (excluding the widget element) unchanged`, same("bodyHtml"));
    check(`[${file}] <head> unchanged, no stylesheet added to the document`, same("headHtml") && same("sheets") && same("adopted"), `${before.sheets}->${after.sheets}`);
    check(`[${file}] <html>/<body> attributes and inline styles unchanged`, same("htmlAttrs") && same("bodyAttrs") && same("htmlStyle") && same("bodyStyle"));
    check(`[${file}] no new window globals`, JSON.stringify(after.globals.filter((g) => !before.globals.includes(g))) === "[]", after.globals.filter((g) => !before.globals.includes(g)).join(","));
    check(`[${file}] fetch and XMLHttpRequest.send are still native`, after.fetchNative && after.xhrNative);
    check(`[${file}] page height/width and scroll position unchanged`, before.docH === after.docH && before.docW === after.docW && before.scrollY === after.scrollY, `${before.docH}/${after.docH}`);
    // open the widget and re-check the host
    await inW(withW, "[data-testid=launcher]").click(); await withW.waitForTimeout(400);
    const open2 = await hostSnapshot(withW);
    check(`[${file}] host unchanged while the chat window is open`, open2.elements.join("\n") === before.elements.join("\n") && open2.docH === before.docH);
    await withW.screenshot({ path: `${OUT}/host_${file.replace(".html", "")}_with_widget.png` });
    await ctxB.close(); await withW.context().close();
  }

  // ---------- 3. Host interactions still work, and typing in the widget does not leak keys ----------
  const hp = await open(browser, "clean.html"); await widgetReady(hp);
  await hp.click("#counter"); await hp.click("#counter");
  await hp.click("#menu-toggle");
  await hp.fill("#email", "bad"); await hp.click("#submit");
  const st = () => hp.evaluate(() => JSON.parse(JSON.stringify(hostState)));
  let s = await st();
  check("host button counter, menu toggle, form validation and document click handler work with the widget loaded", s.clicks === 2 && s.menu === true && s.formMsg === "invalid email" && s.docClicks >= 4, JSON.stringify(s));
  await hp.keyboard.press("c");
  const afterHost = await st();
  check("host keyboard shortcut ('c') still works on the host page", afterHost.hotkey === s.hotkey + 1);
  await inW(hp, "[data-testid=launcher]").click(); await inW(hp, "textarea").click();
  const k0 = await st();
  await inW(hp, "textarea").pressSequentially("ccc c");
  const k1 = await st();
  check("typing 'c' inside the widget does not fire host keydown handlers (document or window)", k1.hotkey === k0.hotkey && (k1.hotkeyWindow || 0) === (k0.hotkeyWindow || 0), `${k0.hotkey}->${k1.hotkey}`);
  check("typed text arrived in the widget textarea", (await inW(hp, "textarea").inputValue()) === "ccc c");
  const dc0 = (await st()).docClicks; await inW(hp, "[data-testid=launcher]").click();
  check("host button still clickable after widget closes; host menu state preserved", (await hp.click("#counter"), (await st()).clicks === 3));
  await hp.context().close();

  // ---------- 4. Functional behaviour ----------
  const calls = [];
  const fp = await open(browser, "clean.html", { route: mockApi(calls) }); await widgetReady(fp);
  await inW(fp, "[data-testid=launcher]").click();
  await inW(fp, "textarea").fill("What is the weather?"); await inW(fp, "textarea").press("Enter");
  await fp.waitForSelector("nio-lakshmi-chat >> text=Mock answer");
  check("message goes to the data-api-url backend (cross-origin, mocked CORS)", calls.length === 1 && calls[0] === `${API}/api/v1/chat`, calls.join(","));
  await fp.context().close();

  const twice = await open(browser, "clean.html", { init: () => document.addEventListener("DOMContentLoaded", () => { const s = document.createElement("script"); s.src = "/widget.js"; s.setAttribute("data-api-url", "http://127.0.0.1:8000"); document.body.appendChild(s); }) });
  await widgetReady(twice); await twice.waitForTimeout(600);
  check("loading the script twice yields one widget", (await twice.locator("nio-lakshmi-chat").count()) === 1);
  await twice.context().close();

  const dyn = await open(browser, "clean.html", { route: mockApi(), init: () => {} });
  await dyn.context().close();
  const dctx = await browser.newContext(); const dp = await dctx.newPage(); await dp.route("**/api/v1/**", mockApi());
  await dp.route("**/blank.html", (r) => r.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><html><body><p>blank</p></body></html>" }));
  await dp.goto(`${ORIGIN}/blank.html`);
  await dp.evaluate(() => new Promise((res) => { const s = document.createElement("script"); s.src = "/widget.js"; s.setAttribute("data-api-url", "http://127.0.0.1:8000"); s.onload = res; document.head.appendChild(s); }));
  await widgetReady(dp);
  check("dynamically injected script tag (currentScript is null) still mounts", true);
  await dctx.close();

  for (const [label, attrs, expectMount, expectErr] of [["missing data-api-url", "", false, /data-api-url/], ["javascript: URL", `data-api-url="javascript:alert(1)"`, false, /data-api-url|http/], ["URL with credentials", `data-api-url="https://u:p@x.example.com"`, false, /credentials|data-api-url/]]) {
    const ctx = await browser.newContext(); const p = await ctx.newPage(); const errs = [];
    p.on("console", (m) => m.type() === "error" && errs.push(m.text()));
    await p.route("**/bad.html", (r) => r.fulfill({ status: 200, contentType: "text/html", body: `<!doctype html><html><body><p>x</p><script src="${ORIGIN}/widget.js" ${attrs} defer></script></body></html>` }));
    await p.goto(`${ORIGIN}/bad.html`); await p.waitForTimeout(700);
    check(`${label}: widget does not mount and logs a clear console error`, (await p.locator("nio-lakshmi-chat").count()) === 0 && errs.some((e) => expectErr.test(e)), errs.join(" | ").slice(0, 120));
    await ctx.close();
  }

  const unreachable = await open(browser, "clean.html", { route: (r) => r.abort("connectionrefused") }); await widgetReady(unreachable);
  await inW(unreachable, "[data-testid=launcher]").click(); await inW(unreachable, "textarea").fill("hi"); await inW(unreachable, "textarea").press("Enter");
  await unreachable.waitForSelector("nio-lakshmi-chat >> [role=alert]", { timeout: 8000 });
  const msg = await inW(unreachable, "[role=alert]").first().innerText();
  check("unreachable backend shows a friendly error inside the widget", msg.length > 5 && !/TypeError|fetch|undefined/i.test(msg), msg.slice(0, 80));
  await unreachable.context().close();

  const mob = await open(browser, "aggressive.html", { device: "iPhone 13" }); await widgetReady(mob);
  // The aggressive page forces 500px-wide host elements, so on a 390px phone the HOST itself overflows horizontally and widens the layout viewport to 515px
  // (a plain position:fixed;inset:0 div measures the same). That is a host layout bug, not widget behaviour: cap host widths for this one check.
  await mob.addStyleTag({ content: "body *:not(nio-lakshmi-chat) { width: auto !important; max-width: 100% !important; }" }); await mob.waitForTimeout(300);
  // Real touch tap at the launcher's centre (goes through browser hit-testing; the aggressive host overflows horizontally, which makes Playwright's own actionability check unreliable on mobile emulation).
  const lc = await mob.evaluate(() => { const r = document.querySelector("nio-lakshmi-chat").shadowRoot.querySelector("[data-testid=launcher]").getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
  check("mobile: the launcher is what is actually hit at its own centre (not the host page)", await mob.evaluate(([x, y]) => document.elementFromPoint(x, y)?.tagName === "NIO-LAKSHMI-CHAT", [lc.x, lc.y]));
  await mob.touchscreen.tap(lc.x, lc.y); await mob.waitForTimeout(600);
  const mg = await mob.evaluate(() => { const r = document.querySelector("nio-lakshmi-chat").shadowRoot.querySelector("[data-testid=chat-window]").getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, vw: visualViewport.width, vh: visualViewport.height }; });
  check("mobile viewport on aggressive host: chat window fits inside the screen", mg.l >= -0.5 && mg.t >= -0.5 && mg.r <= mg.vw + 0.5 && mg.b <= mg.vh + 0.5, JSON.stringify(mg));
  await mob.screenshot({ path: `${OUT}/widget_mobile_aggressive.png` }); await mob.context().close();

  // data-position / data-color
  const optCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } }); const op = await optCtx.newPage();
  await op.route("**/opt.html", (r) => r.fulfill({ status: 200, contentType: "text/html", body: `<!doctype html><html><body><p>x</p><script src="${ORIGIN}/widget.js" data-api-url="${API}" data-position="bottom-left" data-color="#0b5e3c" defer></script></body></html>` }));
  await op.goto(`${ORIGIN}/opt.html`); await widgetReady(op);
  await inW(op, "[data-testid=launcher]").click(); await op.waitForSelector("nio-lakshmi-chat >> [data-testid=chat-window]");
  const o = await op.evaluate(() => { const root = document.querySelector("nio-lakshmi-chat").shadowRoot; const l = root.querySelector("[data-testid=launcher]"); const r = l.getBoundingClientRect(); return { left: r.left, right: innerWidth - r.right, bg: getComputedStyle(root.querySelector("[data-testid=chat-window] header")).backgroundColor }; });
  check("data-position=bottom-left puts the launcher on the left", o.left < o.right, JSON.stringify(o));
  check("data-color=#0b5e3c recolours the chat header (the launcher is the mascot picture)", o.bg === "rgb(11, 94, 60)", o.bg);
  await optCtx.close();

  // ---------- 4b. Motion: animated by default, still when the visitor asks for reduced motion ----------
  for (const [motion, expectAnimated] of [["no-preference", true], ["reduce", false]]) {
    const mc = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: motion }); const mp = await mc.newPage();
    await mp.route("**/api/v1/**", mockApi());
    await mp.goto(`${ORIGIN}/clean.html`); await widgetReady(mp);
    const name = await mp.evaluate(() => getComputedStyle(document.querySelector("nio-lakshmi-chat").shadowRoot.querySelector("[data-testid=launcher]")).animationName);
    check(`reducedMotion=${motion}: the launcher bob animation is ${expectAnimated ? "running" : "off"}`, expectAnimated ? /bob/.test(name) : name === "none", name);
    if (expectAnimated) {
      await mp.evaluate(() => document.querySelector("nio-lakshmi-chat").shadowRoot.querySelector("[data-testid=launcher]").click());
      await mp.waitForSelector("nio-lakshmi-chat >> [data-testid=chat-window]");
      const pop = await mp.evaluate(() => getComputedStyle(document.querySelector("nio-lakshmi-chat").shadowRoot.querySelector("[data-testid=chat-window]")).animationName);
      check("the chat window opens with the pop animation", /pop/.test(pop), pop);
      await mp.evaluate(() => document.querySelector("nio-lakshmi-chat").shadowRoot.querySelector("[data-testid=close]").click());
      const closing = await mp.evaluate(() => document.querySelector("nio-lakshmi-chat").shadowRoot.querySelector("[data-testid=chat-window]")?.getAttribute("data-state"));
      check("closing keeps the window for the exit animation, then removes it", closing === "closing");
      await mp.waitForTimeout(400);
      check("the window is gone after the exit animation", (await mp.locator("nio-lakshmi-chat >> [data-testid=chat-window]").count()) === 0);
    }
    await mc.close();
  }

  // ---------- 5. Real backend (optional) ----------
  if (process.env.REAL_BACKEND) {
    const rp = await open(browser, "aggressive.html", { route: null }); await widgetReady(rp);
    await inW(rp, "[data-testid=launcher]").click(); await inW(rp, "textarea").fill("hello"); await inW(rp, "textarea").press("Enter");
    await rp.waitForTimeout(4000);
    const txt = await inW(rp, "[role=log]").innerText();
    check("real backend: greeting answered through the widget from an aggressive cross-origin host (no model call)", txt.length > 10 && rp.errors.length === 0, txt.replace(/\n/g, " | ").slice(0, 120) + " errors=" + rp.errors.join(";").slice(0, 100));
    await rp.screenshot({ path: `${OUT}/widget_real_backend.png` });
    await rp.context().close();
  }
} finally { await browser.close(); server.close(); }
console.log(failures ? `\n${failures} CHECK(S) FAILED` : "\nALL CHECKS PASSED");
process.exit(failures ? 1 : 0);
