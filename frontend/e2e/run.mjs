// Real-browser checks for the chat UI (Chromium via Playwright). NOT a project dependency: run with a global Playwright install.
//   node frontend/e2e/run.mjs            (needs: Vite dev server on :5173; backend on :8000 for the "real backend" part)
// Layout / error-state checks use mocked network responses (no API calls). The real-backend part sends one greeting
// (no model) and one out-of-scope question (one Flash-Lite call, no FAQ content).
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium, devices } = require("playwright");

const OUT = process.env.E2E_OUT || "/tmp";
const APP = "http://localhost:5173/";
const SESSION = "S".repeat(32);
const ok = (b) => ({ status: 200, headers: { "Access-Control-Allow-Origin": "http://localhost:5173" }, contentType: "application/json", body: JSON.stringify(b) });
// A faithful mock of the backend: cross-origin responses must expose Retry-After for the browser to read it.
const CORS = { "Access-Control-Allow-Origin": "http://localhost:5173", "Access-Control-Expose-Headers": "X-Request-ID, Retry-After" };
const err = (status, code, message, retryable, headers = {}) => ({ status, headers: { ...CORS, ...headers }, contentType: "application/json", body: JSON.stringify({ status: "error", error_code: code, message, retryable }) });
const reply = (answer, extra = {}) => ok({ session_id: SESSION, answer, detected_language: "English", status: "answered", faq_ids: ["S01"], session_expired: false, ...extra });

let failures = 0;
const check = (name, cond, detail = "") => { console.log(`${cond ? "PASS" : "FAIL"}  ${name}${detail ? "  | " + detail : ""}`); if (!cond) failures++; };

async function geometry(page) {
  return page.evaluate(() => {
    const r = (el) => { if (!el) return null; const b = el.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height, right: b.right, bottom: b.bottom }; };
    return {
      vw: innerWidth, vh: innerHeight, scrollW: document.documentElement.scrollWidth, bodyScrollW: document.body.scrollWidth,
      launcher: r(document.querySelector("[data-testid=launcher]")), win: r(document.querySelector("[data-testid=chat-window]")),
      listOverflowX: (() => { const l = document.querySelector("[role=log]")?.parentElement; return l ? l.scrollWidth > l.clientWidth : null; })(),
    };
  });
}

async function newPage(browser, opts, route) {
  const context = await browser.newContext(opts);
  const page = await context.newPage();
  const consoleErrors = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(String(e)));
  if (route) await page.route("**/api/v1/**", route);
  await page.goto(APP);
  await page.waitForSelector("[data-testid=launcher]");
  return { context, page, consoleErrors };
}

const browser = await chromium.launch();
// The launcher bobs gently (motion-safe only), which Playwright treats as "not stable" when clicking: run these checks with
// reduced motion, which also exercises that path. Motion itself is checked separately.
const _newContext = browser.newContext.bind(browser);
browser.newContext = (options = {}) => _newContext({ reducedMotion: "reduce", ...options });

// ---------------- layout on three screen sizes ----------------
for (const [label, opts] of [
  ["desktop 1280x800", { viewport: { width: 1280, height: 800 } }],
  ["tablet 768x1024", { viewport: { width: 768, height: 1024 } }],
  ["phone 390x844", { ...devices["iPhone 13"] }],
  ["small phone 320x568", { viewport: { width: 320, height: 568 }, hasTouch: true, isMobile: true }],
]) {
  const { context, page, consoleErrors } = await newPage(browser, opts, (r) => r.fulfill(reply("x".repeat(300) + " https://example.test/" + "a".repeat(200))));
  const before = await geometry(page);
  check(`${label}: launcher visible bottom-right, inside the viewport`, before.launcher && before.launcher.right <= before.vw && before.launcher.bottom <= before.vh && before.launcher.x > before.vw / 2 && before.launcher.y > before.vh / 2);
  check(`${label}: launcher is touch-friendly (>=44px)`, before.launcher.w >= 44 && before.launcher.h >= 44, `${before.launcher.w}x${before.launcher.h}`);
  await page.click("[data-testid=launcher]");
  await page.waitForSelector("[data-testid=chat-window]");
  await page.fill("#nio-input", "y".repeat(250) + " long message");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelectorAll("[data-testid=assistant-message]").length === 2);
  const g = await geometry(page);
  check(`${label}: no horizontal page overflow (long text and URL)`, g.scrollW <= g.vw && g.bodyScrollW <= g.vw, `scrollW=${g.scrollW} vw=${g.vw}`);
  check(`${label}: no horizontal scroll inside the message list`, g.listOverflowX === false);
  check(`${label}: window fits inside the viewport`, g.win.x >= 0 && g.win.y >= 0 && g.win.right <= g.vw + 0.5 && g.win.bottom <= g.vh + 0.5, `win ${Math.round(g.win.w)}x${Math.round(g.win.h)}`);
  if (g.vw < 640) check(`${label}: window is full screen on phones`, Math.abs(g.win.w - g.vw) < 1 && Math.abs(g.win.h - g.vh) < 2);
  else check(`${label}: window is a floating panel on larger screens`, g.win.w >= 370 && g.win.w <= 400 && g.win.right <= g.vw - 8);
  check(`${label}: launcher still in the page while the chat is open`, g.launcher !== null);
  const header = await page.evaluate(() => {
    const t = document.querySelector("[data-testid=chat-window] h2"); const nb = document.querySelector("[data-testid=new-conversation]");
    const visibleLabel = [...nb.querySelectorAll("span")].find((s) => getComputedStyle(s).display !== "none" && s.getAttribute("aria-hidden") !== "true");
    return { titleTruncated: t.scrollWidth > t.clientWidth, label: visibleLabel ? visibleLabel.textContent : "" };
  });
  check(`${label}: the header title is not truncated`, !header.titleTruncated);
  if (g.vw >= 360) check(`${label}: the full "New conversation" label is shown`, header.label === "New conversation", header.label);
  const sizes = await page.evaluate(() => ({
    input: parseFloat(getComputedStyle(document.querySelector("#nio-input")).fontSize),
    buttons: [...document.querySelectorAll("[data-testid=chat-window] button")].map((b) => { const r = b.getBoundingClientRect(); return Math.min(r.width, r.height); }),
  }));
  check(`${label}: input text is at least 16px (no iOS zoom)`, sizes.input >= 16, `${sizes.input}px`);
  check(`${label}: every button is at least 44px in its smaller dimension`, sizes.buttons.every((s) => s >= 44), sizes.buttons.map(Math.round).join(","));
  await page.screenshot({ path: `${OUT}/ui-${label.split(" ")[0]}-${label.split(" ")[1]}.png` });
  await page.click("[data-testid=close]");
  check(`${label}: closing the window leaves the launcher`, (await page.locator("[data-testid=launcher]").isVisible()) && (await page.locator("[data-testid=chat-window]").count()) === 0);
  check(`${label}: no console errors`, consoleErrors.length === 0, consoleErrors.join(" | ").slice(0, 160));
  await context.close();
}

// ---------------- friendly errors (mocked network) ----------------
async function errorScenario(name, response, expectText, extra) {
  const { context, page } = await newPage(browser, { viewport: { width: 1280, height: 800 } }, (r) => r.fulfill(response));
  await page.click("[data-testid=launcher]");
  await page.fill("#nio-input", "hello question");
  await page.keyboard.press("Enter");
  const alert = page.getByRole("alert");
  await alert.waitFor();
  const text = await alert.innerText();
  check(`${name}: friendly message shown`, text.includes(expectText), JSON.stringify(text.slice(0, 120)));
  check(`${name}: no technical wording`, !/gemini|exception|traceback|quota|HTTP \d|api key/i.test(text));
  if (extra) await extra(page, alert);
  await page.screenshot({ path: `${OUT}/ui-error-${name.replace(/\W+/g, "-")}.png` });
  await context.close();
}
await errorScenario("timeout", err(504, "ai_timeout", "Sorry, this is taking longer than expected. Please try again in a moment.", true), "taking longer than expected",
  async (page, alert) => check("timeout: Try again button is offered", await alert.getByRole("button", { name: "Try again" }).isVisible()));
await errorScenario("daily limit", err(503, "ai_quota_exceeded", "Sorry, I've reached my daily limit for answering questions. Please try again tomorrow.", false), "daily limit",
  async (page, alert) => check("daily limit: no Try again button", (await alert.getByRole("button", { name: "Try again" }).count()) === 0));
await errorScenario("rate limit", err(429, "rate_limited", "You're sending messages too quickly. Please wait a moment and try again.", true, { "Retry-After": "3" }), "too quickly",
  async (page) => {
    check("rate limit: countdown is shown", (await page.getByTestId("cooldown").innerText()).includes("You can send again in"));
    await page.fill("#nio-input", "another");
    check("rate limit: send button disabled during the countdown", await page.getByRole("button", { name: "Send" }).isDisabled());
    await page.getByTestId("cooldown").waitFor({ state: "detached", timeout: 6000 });
    check("rate limit: sending is possible again after the countdown", await page.getByRole("button", { name: "Send" }).isEnabled());
  });
{
  const { context, page } = await newPage(browser, { viewport: { width: 1280, height: 800 } }, (r) => r.abort("failed"));
  await page.click("[data-testid=launcher]"); await page.fill("#nio-input", "offline test"); await page.keyboard.press("Enter");
  const text = await page.getByRole("alert").innerText();
  check("backend offline: friendly message shown", text.includes("can't reach the server"), JSON.stringify(text.slice(0, 80)));
  await context.close();
}

// ---------------- New conversation + storage (mocked) ----------------
{
  const bodies = [];
  const { context, page } = await newPage(browser, { viewport: { width: 1280, height: 800 } }, (r) => {
    const url = r.request().url(); bodies.push({ url: url.split("/api/v1")[1], body: r.request().postDataJSON() });
    if (url.endsWith("/sessions/reset")) return r.fulfill(ok({ status: "reset", session_id: "N".repeat(32), previous_session_found: true }));
    return r.fulfill(reply(`answer to ${r.request().postDataJSON().message}`, { session_id: bodies.length > 2 ? "N".repeat(32) : SESSION }));
  });
  await page.click("[data-testid=launcher]");
  await page.fill("#nio-input", "first question"); await page.keyboard.press("Enter");
  await page.getByText("answer to first question").waitFor();
  const storage = await page.evaluate(() => ({ local: localStorage.length, session: Object.fromEntries(Object.entries(sessionStorage)) }));
  check("storage: only the session id is kept, in sessionStorage", storage.local === 0 && JSON.stringify(storage.session) === JSON.stringify({ "nio-lakshmi.session": SESSION }), JSON.stringify(storage));
  await page.reload(); await page.click("[data-testid=launcher]");
  check("reload: the conversation text is not restored from the browser (only the backend holds it)", (await page.getByText("first question").count()) === 0);
  await page.fill("#nio-input", "second question"); await page.keyboard.press("Enter");
  await page.getByText("answer to second question").waitFor();
  check("reload: the stored session id is reused", bodies.at(-1).body.session_id === SESSION, JSON.stringify(bodies.at(-1).body));
  await page.click("[data-testid=new-conversation]");
  await page.waitForSelector("[data-testid=welcome]");
  check("New conversation: the conversation is cleared and the welcome screen is shown", (await page.getByTestId("welcome-greeting").innerText()).includes("NioLakshmi") && (await page.locator("[data-testid=assistant-message]").count()) === 0);
  check("New conversation: the reset endpoint was called with the old session id", bodies.some((b) => b.url === "/sessions/reset" && b.body.session_id === SESSION));
  await page.fill("#nio-input", "third question"); await page.keyboard.press("Enter");
  await page.getByText("answer to third question").waitFor();
  check("New conversation: the next message uses the NEW session id", bodies.at(-1).body.session_id === "N".repeat(32), JSON.stringify(bodies.at(-1).body));
  await context.close();
}

// ---------------- real backend: greeting (no model) + one out-of-scope question (one Flash-Lite call) ----------------
if (process.env.E2E_REAL_BACKEND !== "0") {
  const { context, page, consoleErrors } = await newPage(browser, { viewport: { width: 1280, height: 800 } }, null);
  const calls = [];
  page.on("request", (r) => r.url().includes("/api/v1/") && calls.push(r.url().split("/api/v1")[1]));
  await page.click("[data-testid=launcher]");
  await page.fill("#nio-input", "hello"); await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelectorAll("[data-testid=assistant-message]").length === 2, null, { timeout: 15000 });
  const greeting = await page.locator("[data-testid=assistant-message]").nth(1);
  check("real backend: greeting gets the fixed reply", (await greeting.getAttribute("data-status")) === "smalltalk" && (await greeting.innerText()).includes("Nio Lakshmi"), JSON.stringify((await greeting.innerText()).slice(0, 70)));
  await page.fill("#nio-input", "What is the weather in Hyderabad today?"); await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelectorAll("[data-testid=assistant-message]").length === 3, null, { timeout: 30000 });
  const third = page.locator("[data-testid=assistant-message]").nth(2);
  check("real backend: an out-of-scope question gets the safe fallback", (await third.getAttribute("data-status")) === "fallback" && (await third.innerText()).includes("couldn't find a confirmed answer"), JSON.stringify((await third.innerText()).slice(0, 70)));
  const sid = await page.evaluate(() => sessionStorage.getItem("nio-lakshmi.session"));
  check("real backend: a real session id was stored", /^[A-Za-z0-9_-]{20,64}$/.test(sid || ""));
  await page.screenshot({ path: `${OUT}/ui-real-backend.png` });
  await page.click("[data-testid=new-conversation]");
  await page.waitForFunction((old) => sessionStorage.getItem("nio-lakshmi.session") && sessionStorage.getItem("nio-lakshmi.session") !== old, sid, { timeout: 10000 });
  check("real backend: New conversation obtained a different session id from the server", (await page.evaluate(() => sessionStorage.getItem("nio-lakshmi.session"))) !== sid);
  check("real backend: CORS worked (no console errors)", consoleErrors.length === 0, consoleErrors.join(" | ").slice(0, 200));
  check("real backend: requests went to the chat and reset endpoints only", calls.every((c) => c === "/chat" || c === "/sessions/reset"), calls.join(","));
  await context.close();
}

await browser.close();
console.log(failures === 0 ? "\nALL BROWSER CHECKS PASSED" : `\n${failures} BROWSER CHECK(S) FAILED`);
process.exit(failures === 0 ? 0 : 1);
