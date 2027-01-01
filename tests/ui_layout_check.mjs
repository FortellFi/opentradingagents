/* Measures the dashboard's layout against a running preview, with the Now panel open and closed,
 * at several widths, on every main page. It fails when a page scrolls sideways, when a control sits
 * outside the viewport, or when a marquee item wraps to a second line. This is the check behind the
 * promise that an open Now panel never clips a column or hides a control off-screen.
 *
 *   node tests/ui_layout_check.mjs [http://127.0.0.1:8821]
 *
 * Needs Google Chrome and a preview already serving the dashboard (see the preview script). It is a
 * measuring tool, run by hand against a live page, not part of the pytest suite (which has no browser).
 */
import {spawn} from "node:child_process";

const BASE = process.argv[2] || "http://127.0.0.1:8821";
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9413, UDD = "/tmp/ota-ui-check-prof";
const sleep = ms => new Promise(r => setTimeout(r, ms));

const PAGES = ["overview", "desk", "positions", "activity", "whatif", "agents", "library", "connections", "data", "profile"];
const WIDTHS = [1200, 1280, 1440, 1920];
const POS_TABS = ["open", "orders", "past", "history"];

const chrome = spawn(CHROME, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  `--user-data-dir=${UDD}`, `--remote-debugging-port=${PORT}`, "--disable-remote-fonts",
  "--host-resolver-rules=MAP fonts.googleapis.com 0.0.0.0,MAP fonts.gstatic.com 0.0.0.0", "about:blank"], {stdio: "ignore"});
async function wsurl(){ for (let i = 0; i < 60; i++){ try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); const j = await r.json(); if (j.webSocketDebuggerUrl) return j.webSocketDebuggerUrl; } catch (e){} await sleep(250); } throw new Error("no cdp"); }
const ws = new WebSocket(await wsurl());
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
let _id = 0; const pend = new Map(); let loaded = false;
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pend.has(m.id)){ const {res, rej} = pend.get(m.id); pend.delete(m.id); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); } else if (m.method === "Page.loadEventFired") loaded = true; };
const send = (method, params, sid) => new Promise((res, rej) => { const id = ++_id; pend.set(id, {res, rej}); ws.send(JSON.stringify({id, method, params: params || {}, sessionId: sid})); });
const {targetId} = await send("Target.createTarget", {url: "about:blank"});
const {sessionId} = await send("Target.attachToTarget", {targetId, flatten: true});
await send("Page.enable", {}, sessionId);
const evalIn = async expr => (await send("Runtime.evaluate", {expression: expr, returnByValue: true}, sessionId)).result.value;

// the measurement runs in the page: no horizontal page scroll, no visible control past the right
// edge, and every marquee item on a single line.
const MEASURE = `(() => {
  const W = window.innerWidth, out = [];
  const de = document.documentElement;
  if (de.scrollWidth > W + 1) out.push("page scrolls sideways by " + (de.scrollWidth - W) + "px");
  const sel = "button,select,input,a,.pos-tab,.ap-sel,.gv-cur,[role=tab]";
  document.querySelectorAll(sel).forEach(el => {
    if (el.closest(".topstrip,.ts-track")) return;           // the marquee is a ticker: it overflows and scrolls by design
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;              // hidden
    const cs = getComputedStyle(el); if (cs.visibility === "hidden" || cs.display === "none") return;
    if (r.right > W + 1) out.push("control past the right edge (" + Math.round(r.right - W) + "px): " + (el.id || el.className || el.tagName));
    if (r.left < -1) out.push("control off the left edge: " + (el.id || el.className || el.tagName));
  });
  document.querySelectorAll(".ts-item").forEach(el => {
    if (el.offsetHeight > 26) out.push("marquee item wraps (" + el.offsetHeight + "px): " + el.textContent.trim().slice(0, 40));
  });
  return out;
})()`;

let fails = 0, checks = 0;
for (const w of WIDTHS){
  for (const rail of ["open", "closed"]){
    await send("Emulation.setDeviceMetricsOverride", {width: w, height: 1000, deviceScaleFactor: 1, mobile: false}, sessionId);
    for (const page of PAGES){
      loaded = false;
      await send("Page.navigate", {url: `${BASE}/?rail=${rail}#${page}`}, sessionId);
      for (let i = 0; i < 40 && !loaded; i++) await sleep(100);
      await sleep(900);
      const tabs = page === "positions" ? POS_TABS : [null];
      for (const tab of tabs){
        if (tab){ await evalIn(`(document.querySelector('[data-postab=${JSON.stringify(tab)}]')||{}).click&&document.querySelector('[data-postab=${JSON.stringify(tab)}]').click()`); await sleep(500); }
        const problems = await evalIn(MEASURE);
        checks++;
        const where = `${page}${tab ? "/" + tab : ""} @ ${w} ${rail}`;
        if (problems && problems.length){ fails++; console.log("FAIL " + where + "\n   - " + problems.join("\n   - ")); }
      }
    }
  }
}
console.log(`\n${checks - fails}/${checks} layout checks passed`);
ws.close(); chrome.kill();
process.exit(fails ? 1 : 0);
