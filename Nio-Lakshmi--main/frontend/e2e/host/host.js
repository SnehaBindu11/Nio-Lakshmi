// Host-page behaviour the widget must not disturb.
window.hostState = { clicks: 0, menu: false, formMsg: "", hotkey: 0, docClicks: 0 };
document.getElementById("counter").addEventListener("click", (e) => { hostState.clicks++; e.target.textContent = "Clicked " + hostState.clicks + " times"; });
document.getElementById("menu-toggle").addEventListener("click", (e) => { const m = document.getElementById("menu"); m.hidden = !m.hidden; hostState.menu = !m.hidden; e.target.setAttribute("aria-expanded", String(hostState.menu)); });
document.getElementById("signup").addEventListener("submit", (e) => { e.preventDefault(); const v = document.getElementById("email").value; hostState.formMsg = /@/.test(v) ? "ok" : "invalid email"; document.getElementById("form-msg").textContent = hostState.formMsg; });
document.addEventListener("click", () => { hostState.docClicks++; });
document.addEventListener("keydown", (e) => { if (e.key === "c" && !/INPUT|TEXTAREA/.test(e.target.tagName || "")) hostState.hotkey++; });
window.addEventListener("keydown", (e) => { if (e.key === "c") hostState.hotkeyWindow = (hostState.hotkeyWindow || 0) + 1; });
