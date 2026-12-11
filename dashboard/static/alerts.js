/** Desktop alerts and the sound, plus the repository's ideas. */
import {$, esc, isNum, setHTML} from "./util.js";
import {setPane, writeHash} from "./app.js";
import {S, actWord, byId, fmtP, idOf, itip, paint, sigKey} from "./state.js";

/* ── alerts ─────────────────────────────── */
export const AL = {desktop: false, sound: false, open: false, msg: "", unread: 0, seen: [], ctx: null};
export const TITLE = document.title, PREF_KEY = "opentradingagents.alerts", SEEN_KEY = "opentradingagents.alerted";
export const hasNotif = typeof window.Notification === "function";
try { const p = JSON.parse(localStorage.getItem(PREF_KEY) || "{}") || {}; AL.desktop = p.desktop === true; AL.sound = p.sound === true; } catch (e){ /* storage unavailable: defaults */ }
try { const a = JSON.parse(sessionStorage.getItem(SEEN_KEY) || "[]"); if (Array.isArray(a)) AL.seen = a.map(String); } catch (e){ /* storage unavailable */ }
export function savePrefs(){ try { localStorage.setItem(PREF_KEY, JSON.stringify({desktop: AL.desktop, sound: AL.sound})); } catch (e){ /* not persisted */ } }
export function notifPerm(){ try { return hasNotif ? Notification.permission : "unsupported"; } catch (e){ return "unsupported"; } }
// none (API missing) | blocked (permission denied) | on | off
export function desktopState(){
  const p = notifPerm();
  return p === "unsupported" ? "none" : p === "denied" ? "blocked" : p === "granted" && AL.desktop ? "on" : "off";
}
export function paintAlerts(){
  const el = $("#alerts"), ds = desktopState();
  const sum = ds === "on" ? "On" : AL.sound ? "Sound only" : ds === "blocked" ? "Blocked" : "Off";
  let menu = "";
  if (AL.open){
    const blockedWhy = window.isSecureContext === false
      ? "Desktop alerts need this page to be opened on localhost or over HTTPS."
      : "Notifications are blocked for this site. To allow them, click the icon at the left of the address bar, open Site settings, set Notifications to Allow, then reload this page.";
    const desk = ds === "none" ? "" : `<div class="alrow">
        <span class="t" id="al-dl">Desktop alerts${itip("A notification from your browser whenever an active strategy signals, even while this tab is in the background.")}</span>
        <span class="c">${ds === "blocked" ? `<span class="stt blk">Blocked by browser</span>`
          : `<span class="stt ${ds === "on" ? "on" : ""}">${ds === "on" ? "On" : "Off"}</span><button class="sw" role="switch" data-al="desktop" aria-checked="${ds === "on"}" aria-labelledby="al-dl"></button>`}</span>
        ${ds === "blocked" ? `<span class="d">${blockedWhy}</span>` : ""}
      </div>`;
    menu = `<div class="almenu" role="group" aria-label="Alert settings">${desk}
      <div class="alrow">
        <span class="t" id="al-sl">Sound${itip("A short chime with each signal. Browsers only play sound after you have clicked on the page once.")}</span>
        <span class="c"><span class="stt ${AL.sound ? "on" : ""}">${AL.sound ? "On" : "Off"}</span><button class="sw" role="switch" data-al="sound" aria-checked="${AL.sound}" aria-labelledby="al-sl"></button></span>
      </div>
      <div class="alfoot"><button class="btn" data-al="test">Send test alert</button>${AL.msg ? `<span class="msg" role="status">${esc(AL.msg)}</span>` : ""}</div>
    </div>`;
  }
  const focus = document.activeElement && el.contains(document.activeElement) ? document.activeElement.dataset.al : null;
  if (setHTML(el, `<button class="albtn" data-al="toggle" aria-haspopup="true" aria-expanded="${AL.open}" title="Get told when a strategy signals">Alerts<span class="s ${ds === "blocked" && !AL.sound ? "blk" : ""}">${sum}</span></button>${menu}`) && focus){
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
  AL.msg = ""; savePrefs(); paintAlerts();
}
export function showNote(title, body, tag, id){
  try {
    const n = new Notification(title, {body, tag, renotify: true});
    n.onclick = () => {
      try { window.focus(); } catch (e){ /* not allowed: ignore */ }
      if (id && byId(id)){ S.view = "active"; S.sel = id; setPane("detail"); paint(); writeHash(); }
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
export function alertSignal(s){
  const id = idOf(s.strategy, s.symbol);
  const line = [s.strategy, s.timeframe, isNum(s.price) ? `price ${fmtP(s.price)}` : "", isNum(s.stop) ? `stop ${fmtP(s.stop)}` : ""].filter(Boolean).join(" · ");
  alertOnce(sigKey(s), `${actWord(s.action) || "SIGNAL"} · ${s.symbol}`, line + (s.reason ? "\n" + s.reason : ""), id, id);
}
export function alertOnce(key, title, body, tag, id){
  if (AL.seen.includes(key)) return;
  AL.seen.push(key); if (AL.seen.length > 300) AL.seen = AL.seen.slice(-300);
  try { sessionStorage.setItem(SEEN_KEY, JSON.stringify(AL.seen)); } catch (e){ /* dedupe lasts for this page load only */ }
  if (document.hidden){ AL.unread++; paintTitle(); }
  if (desktopState() === "on") showNote(title, body, tag, id);
  if (AL.sound) chime();
}
export function testAlert(){
  const ds = desktopState();
  let sent = false;
  if (ds === "on") sent = showNote("Test alert · opentradingagents", "Desktop alerts are working.\nA real one looks like: LONG · BTCUSDT", "opentradingagents:test", null);
  if (AL.sound) chime();
  AL.msg = ds === "on" ? (sent ? "Sent. Nothing appeared? Check your system's notification settings and Do Not Disturb." : "Your browser refused to show the notification.")
    : AL.sound ? "Chime played. Desktop alerts are not on."
    : ds === "blocked" ? "Desktop alerts are blocked and sound is off, so there is nothing to send."
    : ds === "none" ? "Turn on sound first." : "Turn on desktop alerts or sound first.";
  paintAlerts();
}
document.addEventListener("click", e => {
  const t = e.target.closest && e.target.closest("[data-al]");
  if (!t){ if (AL.open && !(e.target.closest && e.target.closest("#alerts"))){ AL.open = false; paintAlerts(); } return; }
  const a = t.dataset.al;
  if (a === "toggle"){ AL.open = !AL.open; AL.msg = ""; paintAlerts(); }
  else if (a === "desktop") toggleDesktop();
  else if (a === "sound"){ AL.sound = !AL.sound; AL.msg = ""; savePrefs(); if (AL.sound) chime(); paintAlerts(); }
  else if (a === "test") testAlert();
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && AL.open){ AL.open = false; paintAlerts(); const b = $("#alerts [data-al=toggle]"); if (b) b.focus(); }
});
document.addEventListener("pointerdown", unlockAudio, true);
document.addEventListener("keydown", unlockAudio, true);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden){ AL.unread = 0; paintTitle(); paintAlerts(); }
});

/* ── ideas ──────────────────────────────── */
export async function loadIdeas(){
  if (S.ideas || S.ideasBusy) return;
  S.ideasBusy = true;
  try { const r = await fetch("/api/ideas", {cache: "no-store"}); if (r.ok) S.ideas = (await r.json()).ideas; }
  catch (e){ /* the empty state explains it */ }
  S.ideasBusy = false; paint();
}
// the prose is written by hand in strategy.md: headings, bold labels, paragraphs
