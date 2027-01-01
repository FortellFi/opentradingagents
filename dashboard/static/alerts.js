/** Desktop alerts and the sound. */
import {$, esc, isNum, setHTML, orderWords} from "./util.js";
import {setPane, writeHash} from "./app.js";
import {goDetail, openStrategy} from "./desk.js";
import {DV, EV_GLYPH} from "./desk-v3.js";
import {S, actCls, actWord, byId, fmtFeedTime, fmtP, idOf, itip, now, paint, sigKey, sigLog} from "./state.js";
import {connBy, exName, journal, pendingApprovals, sideOf, tsMs} from "./trading.js";
import {maFiredBody, maFiredTitle} from "./marketalerts.js";
import {assetMark} from "./assetmark.js";

/* ── alerts ─────────────────────────────── */
// readTs is the "last opened" boundary: anything newer than it is unread. shownAgainst keeps
// the boundary from before this opening, so the panel can still mark what is new while open.
// inpage: the in-page pop-up switch (on by default). confirmed: the user told us, on this computer,
// that a test desktop alert really appeared (macOS and others can block it where the page cannot see).
// askSeen/showSteps drive the "Did you see it?" prompt the test opens.
export const AL = {desktop: false, sound: false, inpage: true, open: false, msg: "", unread: 0, seen: [], ctx: null, readTs: 0, shownAgainst: 0,
  confirmed: false, askSeen: false, showSteps: false};
export const TITLE = document.title, PREF_KEY = "opentradingagents.alerts", SEEN_KEY = "opentradingagents.alerted", READ_KEY = "opentradingagents.alertsRead", CONFIRM_KEY = "opentradingagents.alertSeen";
export const hasNotif = typeof window.Notification === "function";
try { const p = JSON.parse(localStorage.getItem(PREF_KEY) || "{}") || {}; AL.desktop = p.desktop === true; AL.sound = p.sound === true; AL.inpage = p.inpage !== false; } catch (e){ /* storage unavailable: defaults */ }
try { const a = JSON.parse(sessionStorage.getItem(SEEN_KEY) || "[]"); if (Array.isArray(a)) AL.seen = a.map(String); } catch (e){ /* storage unavailable */ }
try { AL.readTs = +localStorage.getItem(READ_KEY) || 0; } catch (e){ /* storage unavailable */ }
try { AL.confirmed = localStorage.getItem(CONFIRM_KEY) === "1"; } catch (e){ /* storage unavailable */ }
AL.shownAgainst = AL.readTs;
export function savePrefs(){ try { localStorage.setItem(PREF_KEY, JSON.stringify({desktop: AL.desktop, sound: AL.sound, inpage: AL.inpage})); } catch (e){ /* not persisted */ } }
export function saveConfirmed(){ try { localStorage.setItem(CONFIRM_KEY, AL.confirmed ? "1" : "0"); } catch (e){ /* not persisted */ } }
export function saveRead(){ try { localStorage.setItem(READ_KEY, String(AL.readTs)); } catch (e){ /* not persisted */ } }
/* The panel's list is built from data the page already holds: the approvals waiting now, the
   trade journal, and the signal log. Nothing new is stored and no endpoint is added. */
const ALERTED = new Set(["opened", "closed", "approval_requested", "rejected", "failed", "close_failed", "open_unprotected", "nofill", "skipped", "kill_switch", "switched_off", "floor_reached", "missing_but_protected", "open_unknown", "closed_whole",
  "missing_no_close_shown", "closed_without_proof", "close_withdrawn", "closed_other_there", "closed_whole_position",
  "reduced_outside", "added_outside", "added_unprotected", "found_at_venue", "found_at_venue_skipped", "cleanup_skipped",
  "account_ended", "account_changed", "account_balance_rose", "account_position_check", "missing_account_unsure", "liquidation_before_stop"]);
/* Engine events left out of the panel on purpose: a setting changed on this page, a routine step,
   or a note shown in Activity. tests/test_event_lists.py fails on an engine event in neither set. */
const NOT_ALERTED = new Set(["approvals_cancelled", "cleanup_limited", "closed_after_missing", "connection_added", "connection_removed",
  "exit_caught_up", "floor_rebaselined", "floor_released", "foreign_positions", "journal_unreadable", "limits_set", "open_confirmed",
  "open_not_filled", "stop_moved", "switch_off_rule", "trade_settings",
  "account_seen", "account_started", "account_reopened", "account_kept", "account_position_kept", "account_other_trade_left"]);
/* The alert title with only its key word coloured (rejected red, EXIT in the signal colour);
   the rest stays calm. The plain title is kept for desktop notifications. */
function alKeyTitle(it){
  const t = esc(it.title || "");
  if (it.key && it.ktone){
    const k = esc(it.key), i = t.indexOf(k);
    if (i >= 0) return t.slice(0, i) + `<span class="ev-k ${esc(it.ktone)}">${k}</span>` + t.slice(i + k.length);
  }
  return t;
}
function tradeTitle(e){
  const side = e.side ? (sideOf(e.side) === "short" ? "SHORT" : "LONG") : "";
  const sideSym = [side, e.symbol || ""].filter(Boolean).join(" ");
  switch (e.event){
    case "opened": return `Opened ${sideSym} at the exchange`;
    case "closed": return `Closed ${sideSym} at the exchange`;
    case "approval_requested": return `Approval asked: ${sideSym}`;
    case "rejected": return `Order rejected: ${sideSym}`;
    case "failed": return e.held ? `Not closed: ${sideSym} waits for your answer` : e.action === "close" ? `Close failed: ${sideSym}, trying again` : `Order failed: ${sideSym}`;
    case "close_failed": return `Could not close: ${sideSym} is still open`;
    case "floor_reached": return `Loss floor reached: ${e.connection || ""}`;
    case "missing_but_protected": return `Not shown, but its stop is live: ${sideSym}`;
    case "open_unknown": return `Fill unknown: ${sideSym}, tracked as open`;
    case "liquidation_before_stop": return `Liquidation before stop: ${sideSym}, nothing closed`;
    case "closed_whole": return `Closed whole: ${sideSym}, with a part added by hand`;
    case "open_unprotected": return `Open without a stop: ${sideSym}, closing it`;
    case "nofill": return `No fill: ${sideSym}`;
    case "skipped": return `Skipped: ${sideSym}`;
    case "kill_switch": return e.on === false ? "Trading resumed" : "All trading stopped";
    case "switched_off": return `Switched off by your rule: ${e.symbol || ""}`;
    case "missing_no_close_shown": return `No close shown: ${sideSym}, kept open`;
    case "closed_without_proof": return `Booked closed at an estimate: ${sideSym}`;
    case "close_withdrawn": return `Close taken back: ${sideSym}`;
    case "closed_other_there": return `Closed, a position not yours is there: ${sideSym}`;
    case "closed_whole_position": return `Closed whole: ${sideSym}, a part added by hand too`;
    case "reduced_outside": return `Reduced outside your agent: ${sideSym}`;
    case "added_outside": return `Added by hand: ${sideSym}`;
    case "added_unprotected": return `Added by hand, no stop: ${sideSym}`;
    case "found_at_venue": return `Found at the venue: ${sideSym}, no record`;
    case "found_at_venue_skipped": return `Found at the venue: ${sideSym}, not taken on`;
    case "account_ended": return `Account ended: ${e.connection || ""}`;
    case "account_changed": return `New account: ${e.connection || ""}, waiting for you`;
    case "account_balance_rose": return `Balance rose, nothing booked: ${e.connection || ""}`;
    case "account_position_check": return `Is this trade yours?: ${sideSym}`;
    case "missing_account_unsure": return `Not shown, kept open: ${sideSym}`;
    case "cleanup_skipped": return `Nothing cancelled: ${sideSym}, it shows again`;
    default: return sideSym || String(e.event || "");
  }
}
/* Warnings about a position the venue shows otherwise than the books: shown in the warning tone. */
const RISKY = new Set(["missing_no_close_shown", "closed_without_proof", "close_withdrawn", "closed_other_there", "closed_whole_position",
  "reduced_outside", "added_outside", "added_unprotected", "found_at_venue", "found_at_venue_skipped", "cleanup_skipped"]);
export function recentAlerts(){
  const out = [];
  for (const a of pendingApprovals()){
    const sg = a.signal || {}, o = a.order || {}, c = connBy(a.connection);
    const side = sideOf(sg.action || o.side) === "short" ? "SHORT" : "LONG";
    const sym = sg.symbol || o.symbol || "";
    out.push({ts: tsMs(a.created_at) || tsMs(a.requested_at) || now(), title: `Waiting for you: ${side} ${sym}`,
      sub: [sg.strategy, c ? exName(c) : a.connection].filter(Boolean).join(", "), tone: "warn", id: idOf(sg.strategy, sym),
      kind: "approval", strategy: sg.strategy || "", symbol: sym, glyph: "risk", key: "Waiting", ktone: "k-risk"});
  }
  const pc = S.data && S.data.trading && S.data.trading.position_check;
  if (pc && pc.late) out.push({ts: (tsMs(pc.last_at) || now() - (pc.late_s || 0) * 1000) + 45000, title: "Position check late", sub: pc.says || "",
    tone: "down", id: "", kind: "trade", strategy: "", symbol: "", glyph: "risk", key: "late", ktone: "k-risk"});
  for (const e of journal()){
    if (!ALERTED.has(e.event)) continue;
    const tone = e.event === "closed" && isNum(e.pnl) ? (e.pnl >= 0 ? "up" : "down")
      : e.event === "rejected" || e.event === "failed" || e.event === "close_failed" || e.event === "open_unprotected" || e.event === "nofill" || e.event === "switched_off" || e.event === "floor_reached" || e.event === "missing_but_protected" || e.event === "open_unknown" || e.event === "liquidation_before_stop" || RISKY.has(e.event) ? "down"
      : e.event === "opened" ? "up" : "";
    // for a refusal/failure, add the plain reason (never the raw venue text) to the sub line
    const errish = ["rejected", "failed", "close_failed", "nofill", "skipped"].includes(e.event);
    const reason = errish && (e.reason || e.error) ? orderWords(e) : "";
    const kind = e.event === "closed" ? "close" : e.event === "opened" ? "trade" : errish ? "refusal" : "trade";
    // glyph type + the one word in the title to colour (the rest stays calm)
    const GK = {opened: ["fill", "Opened", "k-fill"], closed: ["close", "Closed", e.pnl >= 0 ? "k-up" : "k-down"],
                rejected: ["refused", "rejected", "k-down"], failed: ["refused", "failed", "k-down"],
                open_unprotected: ["refused", "Open without a stop", "k-down"],
                close_failed: ["refused", "close", "k-down"], nofill: ["refused", "No fill", "k-down"],
                skipped: ["skipped", "Skipped", "k-skip"], switched_off: ["risk", "Switched off", "k-down"], floor_reached: ["risk", "Loss floor reached", "k-down"], missing_but_protected: ["risk", "stop is live", "k-risk"], open_unknown: ["risk", "Fill unknown", "k-down"],
                missing_no_close_shown: ["risk", "No close", "k-risk"],
                closed_without_proof: ["risk", "estimate", "k-risk"], close_withdrawn: ["risk", "taken back", "k-risk"],
                closed_other_there: ["risk", "Closed", "k-risk"], closed_whole_position: ["risk", "Closed whole", "k-risk"],
                reduced_outside: ["risk", "Reduced", "k-risk"], added_outside: ["risk", "Added by hand", "k-risk"],
                added_unprotected: ["risk", "no stop", "k-down"], found_at_venue: ["risk", "Found", "k-risk"],
                found_at_venue_skipped: ["risk", "Found", "k-risk"], cleanup_skipped: ["risk", "Nothing cancelled", "k-risk"],
                account_ended: ["risk", "Account ended", "k-risk"], account_changed: ["risk", "New account", "k-risk"],
                account_balance_rose: ["risk", "Balance rose", "k-risk"], account_position_check: ["risk", "yours?", "k-risk"],
                missing_account_unsure: ["risk", "kept open", "k-risk"],
                liquidation_before_stop: ["risk", "Liquidation before stop", "k-down"]};
    const [glyph, key, ktone] = GK[e.event] || ["signal", "", ""];
    out.push({ts: tsMs(e.at) || 0, title: tradeTitle(e),
      sub: [e.strategy, e.connection, reason].filter(Boolean).join(", "),
      tone, id: e.strategy && e.symbol ? idOf(e.strategy, e.symbol) : "",
      kind, strategy: e.strategy || "", symbol: e.symbol || "", glyph, key, ktone});
  }
  for (const s of sigLog()){
    const word = actWord(s.action) || "SIGNAL";
    out.push({ts: s.logged_at ? s.logged_at * 1000 : s.bar_ts, title: `${word} ${s.symbol}`,
      sub: [s.strategy, s.timeframe].filter(Boolean).join(", "), tone: actCls(s.action), id: idOf(s.strategy, s.symbol),
      kind: "signal", strategy: s.strategy || "", symbol: s.symbol || "", glyph: "signal", key: word, ktone: "k-sig"});
  }
  // "tell me when" price watches that have fired: shown in the same bell feed as the rest, so the
  // count, the toast and the desktop/sound alerts treat them like any other notice.
  const mkt = (S.data && S.data.trading && S.data.trading.market_alerts) || null;
  for (const a of (mkt && mkt.alerts) || []){
    if (!isNum(a.fired_at) || !a.fired_count) continue;
    out.push({ts: a.fired_at * 1000, title: maFiredTitle(a),
      sub: [a.market, a.source].filter(Boolean).join(", "), tone: "up", id: "",
      kind: "market", strategy: "", symbol: a.market || "", glyph: "signal", key: "Told", ktone: "k-sig"});
  }
  return out.sort((a, b) => (b.ts || 0) - (a.ts || 0)).slice(0, 40);
}
export function newestTs(items){ return (items || []).reduce((m, it) => Math.max(m, it.ts || 0), 0); }
export function unreadCount(items){ return (items || []).filter(it => (it.ts || 0) > AL.readTs).length; }
export function markRead(){ AL.readTs = newestTs(recentAlerts()); AL.shownAgainst = AL.readTs; saveRead(); }
export function notifPerm(){ try { return hasNotif ? Notification.permission : "unsupported"; } catch (e){ return "unsupported"; } }
// none (API missing) | blocked (permission denied) | on | off
export function desktopState(){
  const p = notifPerm();
  return p === "unsupported" ? "none" : p === "denied" ? "blocked" : p === "granted" && AL.desktop ? "on" : "off";
}
/* ── reusable alert-settings rows (the bell panel and the Settings page share them) ── */
function blockedWhy(){
  return window.isSecureContext === false
    ? "Desktop alerts need this page to be opened on localhost or over HTTPS."
    : "Notifications are blocked for this site. To allow them, click the icon at the left of the address bar, open Site settings, set Notifications to Allow, then reload this page.";
}
// macOS and others can have notifications switched off for the browser where the page cannot see it,
// so a "Sent" is not proof. These are the per-platform steps, chosen from the running system.
function platformKey(){
  const p = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || "", ua = navigator.userAgent || "";
  if (/mac/i.test(p) || /mac os/i.test(ua)) return "mac";
  if (/win/i.test(p) || /windows/i.test(ua)) return "win";
  return "linux";
}
function platformSteps(){
  const k = platformKey();
  if (k === "mac") return "On a Mac: open System Settings, then Notifications, find your browser by name, turn on Allow notifications, and check that Focus or Do Not Disturb is off.";
  if (k === "win") return "On Windows: open Settings, System, Notifications, turn notifications on for your browser, and turn Focus assist off.";
  return "On Linux: open your desktop's Notifications settings and allow notifications for your browser.";
}
// the desktop row. `full` (Settings page) adds the "Not confirmed on this computer" amber state.
export function deskRowHTML(full){
  const ds = desktopState();
  if (ds === "none") return "";
  const confirmLine = full && ds === "on" && !AL.confirmed
    ? `<span class="d al-unconf">Not confirmed on this computer. Send a test alert below, then tell us if it appeared.</span>` : "";
  return `<div class="alrow">
      <span class="t" id="al-dl">Desktop alerts${itip("A notification from your browser whenever an active strategy signals, even while this tab is in the background.")}</span>
      <span class="c">${ds === "blocked" ? `<span class="stt blk">Blocked by browser</span>`
        : `<span class="stt ${ds === "on" ? (full && !AL.confirmed ? "warn" : "on") : ""}">${ds === "on" ? (full && !AL.confirmed ? "Not confirmed" : "On") : "Off"}</span><button class="sw" role="switch" data-al="desktop" aria-checked="${ds === "on"}" aria-labelledby="al-dl"></button>`}</span>
      ${ds === "blocked" ? `<span class="d">${esc(blockedWhy())}</span>` : confirmLine}
    </div>`;
}
export function soundRowHTML(){
  return `<div class="alrow"><span class="t" id="al-sl">Sound${itip("A short chime with each signal. Browsers only play sound after you have clicked on the page once.")}</span>
      <span class="c"><span class="stt ${AL.sound ? "on" : ""}">${AL.sound ? "On" : "Off"}</span><button class="sw" role="switch" data-al="sound" aria-checked="${AL.sound}" aria-labelledby="al-sl"></button></span></div>`;
}
export function inpageRowHTML(){
  return `<div class="alrow"><span class="t" id="al-il">In-page pop-ups${itip("A small pop-up at the top right of this page with every alert, so an alert is never only a sound. On whenever desktop alerts or sound are on.")}</span>
      <span class="c"><span class="stt ${AL.inpage ? "on" : ""}">${AL.inpage ? "On" : "Off"}</span><button class="sw" role="switch" data-al="inpage" aria-checked="${AL.inpage}" aria-labelledby="al-il"></button></span></div>`;
}
// the test button, the "Did you see it?" prompt and the per-platform steps.
export function testBlockHTML(){
  const ask = AL.askSeen ? `<div class="al-ask" role="group" aria-label="Did the alert appear"><span>Did you see the desktop alert?</span>
      <button class="btn sm" data-al="seen-yes">Yes</button><button class="btn sm" data-al="seen-no">No</button></div>` : "";
  const steps = AL.showSteps ? `<div class="al-steps"><b>If it did not appear</b><p>${esc(platformSteps())}</p></div>` : "";
  return `<div class="alfoot"><button class="btn" data-al="test">Send test alert</button>${AL.msg ? `<span class="msg" role="status">${esc(AL.msg)}</span>` : ""}</div>${ask}${steps}`;
}
/* The full Alerts settings body for the Settings page: desktop, sound, in-page pop-ups, then the
   test block. */
export function alertsSectionHTML(){
  const ds = desktopState();
  const none = ds === "none" ? `<p class="dnote">This browser does not support desktop notifications. Sound and in-page pop-ups still work.</p>` : "";
  return `<div class="alset alset-page">${none}${deskRowHTML(true)}${soundRowHTML()}${inpageRowHTML()}${testBlockHTML()}</div>`;
}
export function paintAlertsSection(){
  const el = document.getElementById("set-alerts-body");
  if (el) setHTML(el, alertsSectionHTML());
}

export function paintAlerts(){
  const el = $("#alerts"); if (!el) return;
  const ds = desktopState(), items = recentAlerts(), unread = unreadCount(items);
  let panel = "";
  if (AL.open){
    const desk = deskRowHTML(false);
    const list = items.length ? items.map(it => {
      const fresh = (it.ts || 0) > AL.shownAgainst;
      const g = it.glyph || "signal";
      return `<button class="alitem${fresh ? " is-new" : ""}" data-al="go" data-goid="${esc(it.id || "")}" data-gokind="${esc(it.kind || "")}" data-gostrat="${esc(it.strategy || "")}" data-gosym="${esc(it.symbol || "")}">
        <span class="al-ic ${esc(g)}" aria-hidden="true">${EV_GLYPH[g] || ""}</span>
        <span class="altm">${esc(fmtFeedTime(it.ts))}</span>
        <span class="albd"><span class="alti">${it.symbol ? assetMark(it.symbol) : ""}${alKeyTitle(it)}</span>${it.sub ? `<span class="alsub">${esc(it.sub)}</span>` : ""}</span></button>`;
    }).join("") : `<div class="alempty"><b>No alerts yet.</b><span>Signals and trades from your active strategies show up here.</span></div>`;
    panel = `<div class="alpanel" role="dialog" aria-label="Alerts">
      <div class="alhd"><b>Alerts</b>${unread ? `<span class="alnew">${unread} new</span>` : ""}
        <button class="allink" data-al="read"${items.length ? "" : " disabled"}>Mark all read</button></div>
      <div class="allist">${list}</div>
      <div class="alset"><div class="alsech">Alert settings</div>${desk}
        ${soundRowHTML()}
        <div class="alfoot"><button class="allink lg" data-al="settings">All alert settings<svg viewBox="0 0 24 24" aria-hidden="true" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 6l6 6-6 6"/></svg></button></div>
      </div></div>`;
  }
  const focus = document.activeElement && el.contains(document.activeElement) ? document.activeElement.dataset.al : null;
  const bell = `<button class="iconbtn albell" data-al="toggle" aria-haspopup="true" aria-expanded="${AL.open}" aria-label="Alerts${unread ? `, ${unread} unread` : ""}" title="Alerts">
      <svg viewBox="0 0 24 24"><path d="M6 8a6 6 0 0112 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M9.5 21a2.5 2.5 0 005 0"/></svg>
      ${unread ? `<span class="albadge">${unread > 9 ? "9+" : unread}</span>` : ""}</button>`;
  if (setHTML(el, bell + panel) && focus){
    const n = el.querySelector(`[data-al="${focus}"]`) || el.querySelector("[data-al=toggle]"); if (n) n.focus();
  }
}
export function askPermission(){
  return new Promise(res => {
    const done = () => res(notifPerm());
    try { const r = Notification.requestPermission(done); if (r && r.then) r.then(done, done); } catch (e){ done(); }
  });
}
export async function toggleDesktop(){
  const p = notifPerm();
  if (p === "granted") AL.desktop = !AL.desktop;
  else if (p === "default") AL.desktop = (await askPermission()) === "granted";   // only ever asked from this click
  else return;
  AL.msg = ""; AL.askSeen = false; AL.showSteps = false; savePrefs(); paintAlerts(); paintAlertsSection();
}
export function showNote(title, body, tag, id){
  try {
    const n = new Notification(title, {body, tag, renotify: true});
    n.onclick = () => {
      try { window.focus(); } catch (e){ /* not allowed: ignore */ }
      if (id && byId(id)){ S.sel = id; openStrategy(id); setPane("list"); paint(); writeHash(); }
      n.close();
    };
    return true;
  } catch (e){ return false; }   // e.g. browsers that only allow notifications from a service worker
}
export function audioCtx(){
  if (!AL.ctx){ const C = window.AudioContext || window.webkitAudioContext; if (!C) return null; AL.ctx = new C(); }
  return AL.ctx;
}
export function playChime(ctx){
  const t0 = ctx.currentTime + 0.02;
  [[659.25, 0], [880, 0.17]].forEach(([freq, at]) => {
    const o = ctx.createOscillator(), g = ctx.createGain(), t = t0 + at;
    o.type = "sine"; o.frequency.value = freq;
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.11, t + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.5);
    o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + 0.55);
  });
}
export function chime(){
  try {
    const ctx = audioCtx(); if (!ctx) return;
    if (ctx.state === "running"){ playChime(ctx); return; }
    // not unlocked yet: play only if the browser lets us start right away, never a stale chime later
    const asked = Date.now();
    ctx.resume().then(() => { if (Date.now() - asked < 1000) playChime(ctx); }).catch(() => {});
  } catch (e){ /* no audio: stay silent */ }
}
export function unlockAudio(){ if (!AL.sound) return; try { const c = audioCtx(); if (c && c.state === "suspended") c.resume().catch(() => {}); } catch (e){ /* ignore */ } }
export function paintTitle(){ const t = AL.unread ? `(${AL.unread}) ${TITLE}` : TITLE; if (document.title !== t) document.title = t; }
/* the base asset of a market symbol for a short, plain pop-up title (BTCUSDT -> BTC, ETH/USDT -> ETH) */
function symBase(sym){ const head = String(sym || "").split(/[-/:]/)[0]; return head.replace(/(USDT|USDC|USD|PERP|BUSD)$/i, "") || head || String(sym || ""); }
export function alertSignal(s){
  const id = idOf(s.strategy, s.symbol);
  const line = [s.strategy, s.timeframe, isNum(s.price) ? `price ${fmtP(s.price)}` : "", isNum(s.stop) ? `stop ${fmtP(s.stop)}` : ""].filter(Boolean).join(", ");
  const word = actWord(s.action) || "SIGNAL";
  const sideW = {LONG: "long", SHORT: "short", EXIT: "exit"}[word] || word.toLowerCase();
  // the pop-up says it in plain words (no " · "): "BTC long" with the strategy name under it
  const toast = {title: `${symBase(s.symbol)} ${sideW}`.trim(), sub: s.strategy || "", glyph: "signal", tone: actCls(s.action)};
  alertOnce(sigKey(s), `${word} ${s.symbol}`, line + (s.reason ? "\n" + s.reason : ""), id, id, toast);
}
// A "tell me when" watch fires server-side and arrives in the state snapshot. On the first snapshot
// of a page load we only note the newest fire so old ones are not replayed; after that, each new
// fire rings the bell once through the shared alert path (desktop, sound and a toast, per the
// user's own switches). alertOnce dedupes by the (id, count) key, so a repeat never tells twice.
let lastMarketAt = -1;
export function marketOnState(d){
  const mkt = d && d.trading && d.trading.market_alerts;
  const items = (mkt && mkt.alerts) || [];
  let max = 0;
  for (const a of items) if (isNum(a.fired_at) && a.fired_at > max) max = a.fired_at;
  if (lastMarketAt < 0){ lastMarketAt = max; return; }   // first snapshot: do not replay old tells
  if (max <= lastMarketAt) return;
  const before = lastMarketAt; lastMarketAt = max;
  for (const a of items){
    if (!isNum(a.fired_at) || !a.fired_count || a.fired_at <= before) continue;   // only what is new
    const key = `market:${a.id}:${a.fired_count}`, title = maFiredTitle(a);
    const pop = {title, sub: maFiredBody(a), glyph: "signal", tone: "up", kind: "market"}, seen = AL.seen.includes(key);
    alertOnce(key, title, maFiredBody(a), key, "", pop);
    // the user asked to be told this, so the pop-up shows even with Desktop alerts and Sound off
    if (!seen && !wantToast()) showToast(pop);
  }
}
/* ── in-page pop-ups (the top-right toasts) ─────────────────────────
   Every alert also shows here, so an alert is never only a sound. No markup comes from the server
   untouched: the title and one line are escaped (the title may carry one coloured key word). At most
   three stack; each closes itself after about 8 seconds, pauses while hovered, and opens its alert
   on click. A page repaint never clobbers them: they live in their own #altoasts node. */
function toastHost(){ return document.getElementById("altoasts"); }
export function showToast(opt){
  if (!AL.inpage) return;
  const host = toastHost(); if (!host || typeof document.createElement !== "function") return;
  while (host.children.length >= 3) host.removeChild(host.firstChild);
  const d = document.createElement("div");
  d.className = "altoast" + (opt.tone ? " " + opt.tone : "");
  d.setAttribute("role", "status");
  const g = opt.glyph || "signal";
  d.innerHTML = `<span class="al-ic ${esc(g)}" aria-hidden="true">${EV_GLYPH[g] || ""}</span>
    <span class="att-bd"><span class="att-ti">${opt.titleHTML || esc(opt.title || "")}</span>${opt.sub ? `<span class="att-sub">${esc(opt.sub)}</span>` : ""}</span>
    <button class="att-x" aria-label="Dismiss" type="button"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>`;
  host.appendChild(d);
  let timer = setTimeout(close, 8000);
  function close(){ clearTimeout(timer); if (d.parentNode) d.parentNode.removeChild(d); }
  d.addEventListener("mouseenter", () => clearTimeout(timer));
  d.addEventListener("mouseleave", () => { clearTimeout(timer); timer = setTimeout(close, 3000); });
  d.querySelector(".att-x").addEventListener("click", ev => { ev.stopPropagation(); close(); });
  d.addEventListener("click", () => { close(); if (opt.id) openAlert(opt.id, opt.kind || "", opt.strategy || "", opt.symbol || ""); });
}
/* Open where an alert points. Shared by the bell list and the in-page pop-ups. */
export function openAlert(id, kind, strat, sym){
  AL.open = false;
  if (kind === "refusal"){
    S.view = "activity";
    Object.assign(DV.ap, {type: "refused", strat: strat || "", mkt: sym || "", when: "all", from: "", to: ""});
    setPane("list"); writeHash(); paint();
  } else if ((kind === "trade" || kind === "close") && strat){
    DV.hilite = sym || "";
    S.view = "desk"; setPane("list"); paint();
    goDetail("live", strat, sym);
  } else {
    if (id && byId(id)){ S.sel = id; openStrategy(id); setPane("list"); }
    writeHash(); paint();
  }
  paintAlerts();
}
// show the in-page pop-up when pop-ups are on and anything else that alerts (desktop or sound) is on
function wantToast(){ return AL.inpage && (AL.sound || desktopState() === "on"); }
export function alertOnce(key, title, body, tag, id, toast){
  if (AL.seen.includes(key)) return;
  AL.seen.push(key); if (AL.seen.length > 300) AL.seen = AL.seen.slice(-300);
  try { sessionStorage.setItem(SEEN_KEY, JSON.stringify(AL.seen)); } catch (e){ /* dedupe lasts for this page load only */ }
  if (document.hidden){ AL.unread++; paintTitle(); }
  if (desktopState() === "on") showNote(title, body, tag, id);
  if (AL.sound) chime();
  if (wantToast()){
    const nav = {id, kind: "signal", strategy: id ? String(id).split(":")[0] : "", symbol: id ? String(id).split(":").slice(1).join(":") : ""};
    showToast(Object.assign({title, sub: String(body || "").split("\n")[0], glyph: "signal"}, toast || {}, nav));
  }
}
export function testAlert(){
  const ds = desktopState();
  let sent = false;
  if (ds === "on") sent = showNote("Open Trading Agents test alert", "Desktop alerts are working.\nA real one looks like: LONG BTCUSDT", "opentradingagents:test", null);
  if (AL.sound) chime();
  if (AL.inpage && (ds === "on" || AL.sound)) showToast({title: "Test alert", sub: "A real one looks like BTC long", glyph: "signal", tone: "up"});
  // the page cannot tell whether the system showed the desktop notification, so ask the person
  AL.askSeen = ds === "on"; AL.showSteps = false;
  AL.msg = ds === "on" ? (sent ? "Sent. Did it appear at the corner of your screen?" : "Your browser refused to show the notification.")
    : AL.sound ? "Chime played. Desktop alerts are not on."
    : ds === "blocked" ? "Desktop alerts are blocked and sound is off, so there is nothing to send."
    : ds === "none" ? "Turn on sound first." : "Turn on desktop alerts or sound first.";
  paintAlerts(); paintAlertsSection();
}
document.addEventListener("click", e => {
  const t = e.target.closest && e.target.closest("[data-al]");
  if (!t){ if (AL.open && !(e.target.closest && e.target.closest("#alerts"))){ AL.open = false; paintAlerts(); } return; }
  const a = t.dataset.al;
  if (a === "toggle"){
    AL.open = !AL.open; AL.msg = "";
    // opening marks everything read, but keeps the previous boundary so the just-arrived
    // lines are still flagged "new" in this view
    if (AL.open){ AL.shownAgainst = AL.readTs; AL.readTs = Math.max(AL.readTs, newestTs(recentAlerts())); saveRead(); }
    paintAlerts();
  }
  else if (a === "read"){ markRead(); paintAlerts(); }
  else if (a === "go"){ openAlert(t.dataset.goid, t.dataset.gokind, t.dataset.gostrat, t.dataset.gosym); }
  else if (a === "settings"){ AL.open = false; paintAlerts(); try { location.hash = "#settings/alerts"; } catch (err){ /* ignore */ } }
  else if (a === "desktop"){ toggleDesktop(); }
  else if (a === "sound"){ AL.sound = !AL.sound; AL.msg = ""; savePrefs(); if (AL.sound) chime(); paintAlerts(); paintAlertsSection(); }
  else if (a === "inpage"){ AL.inpage = !AL.inpage; savePrefs(); paintAlertsSection(); }
  else if (a === "test"){ testAlert(); }
  else if (a === "seen-yes"){ AL.confirmed = true; AL.askSeen = false; AL.showSteps = false; AL.msg = "Confirmed on this computer."; saveConfirmed(); paintAlerts(); paintAlertsSection(); }
  else if (a === "seen-no"){ AL.confirmed = false; AL.askSeen = false; AL.showSteps = true; AL.msg = ""; saveConfirmed(); paintAlerts(); paintAlertsSection(); }
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && AL.open){ AL.open = false; paintAlerts(); const b = $("#alerts [data-al=toggle]"); if (b) b.focus(); }
});
document.addEventListener("pointerdown", unlockAudio, true);
document.addEventListener("keydown", unlockAudio, true);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden){ AL.unread = 0; paintTitle(); paintAlerts(); }
});
