/** Page state, the API doors, and the accessors over the last /api/state. */
import {$, DASH, MINUS, cls, esc, fmtPct, isNum, sign} from "./util.js";
import {paintAlerts} from "./alerts.js";
import {markScrollCards, paintDesk, paintNav} from "./desk.js";
import {DV, paintActivity, paintClaude, paintPositions} from "./desk-v3.js";
import {applyFlash, paintClock, paintLive} from "./feed.js";
import {motionAfterPaint} from "./motion.js";
import {paintLibrary} from "./library.js";
import {paintProfile} from "./profile.js";
import {STRAT, paintStrategy} from "./strategy.js";
import {paintBar, paintConnections, paintSetup, paintTrading, trading} from "./trading.js";
import {paintData} from "./data.js";
import {paintRemoteBanner, paintRemotePanel} from "./remote.js";
import {paintWhatif} from "./whatif.js";
import {paintScreen, scLoadSources} from "./screen.js";

export const qs = new URLSearchParams(location.search);
if (qs.get("theme")) document.documentElement.dataset.theme = qs.get("theme");

export const S = {
  data: null, view: "overview", sel: null, sigOpen: null,
  bt: new Map(), busy: null, err: null, pending: null,
  sse: false, offset: 0, lastMsg: 0, flash: new Map(), flashId: new Map(), dtab: {}, dseen: {},
  remote: readRemote(),
};
/* On the remote link the page says so: {access, allow_keys, says}. null on this computer's own page.
   The server decides every action; this only hides or explains what it would refuse. */
function readRemote(){
  try { const m = document.querySelector('meta[name="opentradingagents-remote"]'); return m ? JSON.parse(m.content) : null; }
  catch (e){ return null; }
}
export const remoteCan = need => !S.remote || (need === "here" ? false : need === "stop" ? S.remote.access !== "read" : need === "keys" ? !!S.remote.allow_keys : S.remote.access === "full");
/* What to do for a button that needs full control and is not here: follows "To allow them: ".
   "" on this computer's own page. */
export const remoteWhy = () => remoteCan("full") ? "" : S.remote.can_unlock
  ? "enter your passphrase under Manage." : "use the computer that runs the dashboard, or raise the link to full control.";
/* A setting that is changed only on this computer itself: the server refuses it over the link at every level
   ("never" in remote.POST_RIGHTS). Wrap the controls of such a card in this one call. On this computer they
   come back untouched. Over the link each one is off, and one line says where to change it. The (i) hovers
   and a control marked data-look (it only shows more) keep working. */
export const hereOnly = (html, to = "To change it") => remoteCan("here") || !html ? html : html.replace(/<(button|input|select|textarea)\b(?![^>]*\s(?:class="itip"|data-look|disabled)[\s>])/g, "<$1 disabled") + `<p class="dnote hereonly">${to}: use the computer that runs the dashboard.</p>`;
export const START_EQUITY = 10000;

/* ── formatting ─────────────────────────── */
export function fmtP(p){
  if (!isNum(p)) return DASH;
  const a = Math.abs(p);
  const d = a >= 100 ? 2 : a >= 1 ? 4 : 6;
  return p.toLocaleString("en-US", {minimumFractionDigits: a >= 100 ? 2 : 2, maximumFractionDigits: d});
}
export const pctHTML = (v, d = 2) => isNum(v) ? `<span class="${cls(v)}">${fmtPct(v, d)}</span>` : DASH;
/* Small non-zero amounts show cents, so a sub-dollar figure is never a rounded "$0": under
   $10 we use at least 2 decimals. A value that rounds to zero at the chosen precision carries
   no sign, so "-$0.00" / "+$0.00" both read "$0.00". Kept to one line each so the node render
   harness (which lifts these by name) still inlines them. */
export const fmtUsd = (v, d = 2) => !isNum(v) ? DASH : (dd => `${v < 0 && Number(Math.abs(v).toFixed(dd)) !== 0 ? MINUS : ""}$${Math.abs(v).toLocaleString("en-US", {minimumFractionDigits: dd, maximumFractionDigits: dd})}`)(v !== 0 && Math.abs(v) < 10 ? Math.max(d, 2) : d);
export const fmtUsdS = (v, d = 2) => !isNum(v) ? DASH : (dd => `${Number(Math.abs(v).toFixed(dd)) === 0 ? "" : sign(v)}$${Math.abs(v).toLocaleString("en-US", {minimumFractionDigits: dd, maximumFractionDigits: dd})}`)(v !== 0 && Math.abs(v) < 10 ? Math.max(d, 2) : d);
export const fmtN = (v, d = 2) => isNum(v) ? v.toFixed(d) : DASH;
export const p2 = n => String(n).padStart(2, "0");
export const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
export function fmtDay(ts, year){ if (!isNum(ts)) return DASH; const d = new Date(ts); return `${MON[d.getMonth()]} ${d.getDate()}${year ? ", " + d.getFullYear() : ""}`; }
export function fmtDT(ts){ if (!isNum(ts)) return DASH; const d = new Date(ts); return `${MON[d.getMonth()]} ${d.getDate()}, ${p2(d.getHours())}:${p2(d.getMinutes())}`; }
export function fmtClock(ts, secs){ const d = new Date(ts); return `${p2(d.getHours())}:${p2(d.getMinutes())}${secs ? ":" + p2(d.getSeconds()) : ""}`; }
export function fmtFeedTime(ts){ const d = new Date(ts), n = new Date(); return d.toDateString() === n.toDateString() ? fmtClock(ts) : `${MON[d.getMonth()]} ${d.getDate()}`; }
export const now = () => Date.now() + S.offset;
/** How long ago, in the coarsest unit that is still true. */
export function ago(ts){
  if (!isNum(ts)) return DASH;
  const m = Math.max(0, Math.round((now() - ts) / 60000));
  if (m < 1) return "just now";
  if (m < 60) return `${m} min${m === 1 ? "" : "s"} ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} hr${h === 1 ? "" : "s"} ago`;
  const d = Math.round(h / 24);
  return `${d} day${d === 1 ? "" : "s"} ago`;
}
export const human = k => String(k).replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
export const TF_WORD = {m: "minute", h: "hour", d: "day", w: "week"};
/* Restored. The pass that deleted the code behind the removed screens cut through these
   too: they sit between functions, and "the next line that is only a brace" is not where a
   function ends when it contains an object literal. */
export const actWord = a => a === "long" ? "LONG" : a === "short" ? "SHORT" : a === "flat" ? "EXIT" : "";
export const actCls = a => a === "long" ? "up" : a === "short" ? "down" : "";
export const sideHTML = s => `<span class="${s === "short" ? "down" : "up"}">${s === "short" ? "Short" : "Long"}</span>`;
export const itip = text => text ? `<button type="button" class="itip" aria-label="More information" aria-expanded="false" data-tip="${esc(text)}"></button>` : "";
export const TIP = {el: null, pinned: false};
export function showTip(el, pinned){
  const box = $("#tipbox");
  if (TIP.el && TIP.el !== el) hideTip(true);
  TIP.el = el; TIP.pinned = !!pinned;
  box.textContent = el.dataset.tip || ""; box.hidden = false;
  el.setAttribute("aria-describedby", "tipbox"); el.setAttribute("aria-expanded", "true");
  const r = el.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight, vw = document.documentElement.clientWidth, vh = innerHeight;
  const top = r.top - h - 8 >= 8 ? r.top - h - 8 : Math.min(r.bottom + 8, Math.max(8, vh - h - 8));   // above, else below: never over the icon's own row
  box.style.top = top + "px";
  box.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, vw - w - 8)) + "px";
}
export function hideTip(force){
  if (!TIP.el || (TIP.pinned && !force)) return;
  TIP.el.removeAttribute("aria-describedby"); TIP.el.setAttribute("aria-expanded", "false");
  TIP.el = null; TIP.pinned = false; $("#tipbox").hidden = true;
}
// .jar carries data-tip too; matching only .itip left every one of those tips unreachable.
// .jdelay (the signal-to-order line under a trade) carries the delay breakdown the same way.
export const tipOf = e => e.target && e.target.closest ? e.target.closest(".itip,.jar,.tipterm,.vc-nl,.jdelay") : null;
// hover/focus only reveal the tooltip on devices that actually hover with a fine pointer; on touch it
// shows only on a deliberate tap (the click handler below pins it) and dismisses when you tap away
const CAN_HOVER = window.matchMedia("(hover:hover) and (pointer:fine)").matches;
document.addEventListener("mouseover", e => { if (!CAN_HOVER) return; const t = tipOf(e); if (t && !TIP.pinned) showTip(t, false); });
document.addEventListener("mouseout", e => { if (!CAN_HOVER) return; if (tipOf(e)) hideTip(false); });
document.addEventListener("focusin", e => { if (!CAN_HOVER) return; const t = tipOf(e); if (t && !(TIP.pinned && TIP.el === t)) showTip(t, false); });
document.addEventListener("focusout", e => { if (!CAN_HOVER) return; if (tipOf(e)) hideTip(true); });
document.addEventListener("click", e => {
  const t = tipOf(e);
  if (!t){ hideTip(true); return; }
  e.preventDefault(); e.stopPropagation();
  if (TIP.el === t && TIP.pinned) hideTip(true); else showTip(t, true);
}, true);
document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip(true); });
addEventListener("scroll", () => hideTip(true), true);
addEventListener("resize", () => hideTip(true));
// On touch devices (no hover) a native title tooltip can appear on tap and linger. Strip title
// attributes as content renders so none shows; the hints duplicate visible, tappable controls, and
// the structured hovers above are already gated to hover-capable pointers.
if (!CAN_HOVER){
  const stripTitles = n => { if (!n || n.nodeType !== 1) return;
    if (n.hasAttribute("title")) n.removeAttribute("title");
    if (n.querySelectorAll) n.querySelectorAll("[title]").forEach(m => m.removeAttribute("title")); };
  if (document.body) stripTitles(document.body);
  new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(stripTitles))).observe(document.documentElement, {childList: true, subtree: true});
}

/* ── data helpers ───────────────────────── */
export const active = () => (S.data && S.data.active) || [];
export const sigLog = () => (S.data && S.data.signal_log) || [];
export const byId = id => active().find(a => a.id === id);
export const sigKey = s => `${s.strategy}|${s.symbol}|${s.bar_ts}|${s.action}`;
export const idOf = (strategy, symbol) => `${strategy}:${symbol}`;
export function upnl(it){
  const t = it.open_trade; if (!t) return null;
  if (!isNum(it.price) || !isNum(t.entry) || !t.entry) return isNum(t.unrealized_pct) ? t.unrealized_pct : null;
  return (t.side === "short" ? (t.entry - it.price) : (it.price - t.entry)) / t.entry * 100;
}

/* ── render plumbing ────────────────────── */
export let raf = 0;
export function render(){ if (raf) return; raf = requestAnimationFrame(() => { raf = 0; paint(); }); }
export function paint(){
  if (!S.data){ return; }
  if (TIP.el && !TIP.el.isConnected) setTimeout(() => { if (TIP.el && !TIP.el.isConnected) hideTip(true); }, 0);
  normalize();
  // the current view rides on <body> so chrome can follow it in CSS (the legal footer shows only where
  // hypothetical backtest numbers or real-money connections are read: Library, a strategy and Connections)
  if (document.body) document.body.setAttribute("data-page", S.view);
  document.querySelectorAll(".nav button").forEach(b => b.setAttribute("aria-current", String((b.dataset.view || b.dataset.goto) === S.view)));
  paintNav();
  const TITLES = {overview: "Overview", desk: "Desk", positions: "Positions", activity: "Activity", agents: "Agents", library: "Library",
                  trading: "Trading", connections: "Connections", data: "Data", profile: "Your profile", whatif: "What if", screen: "Screener"};
  const title = $("#pageTitle");
  if (title) title.textContent = S.view === "strategy" ? (STRAT.name || "Strategy") : (TITLES[S.view] || "Overview");
  // Overview and Desk are two nav pages that share the #v-desk container; the view sets which sub-view
  // renders (item 3), so there is no top-bar toggle.
  const onDesk = S.view === "overview" || S.view === "desk";
  $("#v-desk").hidden = !onDesk;
  if (onDesk){ DV.deskTab = S.view === "overview" ? "overview" : "pipeline"; paintDesk(true); }
  const pv = $("#v-positions");
  if (pv){ pv.hidden = S.view !== "positions"; if (S.view === "positions") paintPositions(); }
  const av = $("#v-activity");
  if (av){ av.hidden = S.view !== "activity"; if (S.view === "activity") paintActivity(); }
  const cv = $("#v-agents");
  if (cv){ cv.hidden = S.view !== "agents"; if (S.view === "agents") paintClaude(); }
  $("#v-strategy").hidden = S.view !== "strategy";
  if (S.view === "strategy") paintStrategy();
  $("#v-profile").hidden = S.view !== "profile";
  if (S.view === "profile") paintProfile();
  $("#v-library").hidden = S.view !== "library";
  if (S.view === "library") paintLibrary();
  $("#v-trading").hidden = S.view !== "trading";
  if (S.view === "trading") paintTrading();
  $("#v-connections").hidden = S.view !== "connections";
  if (S.view === "connections") paintConnections();
  const dv = $("#v-data");
  if (dv){ dv.hidden = S.view !== "data"; if (S.view === "data") paintData(); }
  const scv = $("#v-screen");
  if (scv){ scv.hidden = S.view !== "screen"; if (S.view === "screen"){ scLoadSources(); paintScreen(); } }
  const wv = $("#v-whatif");
  if (wv){ wv.hidden = S.view !== "whatif"; if (S.view === "whatif") paintWhatif(); }
  paintBar();
  paintSetup();
  paintAlerts();
  paintRemoteBanner();
  paintRemotePanel();
  paintLive(); paintClock(); applyFlash();
  // live motion: compare this fresh paint to the last one by stable key and start only the motion
  // for values that really changed (counts, row slides, card accents, meters, the live ring)
  motionAfterPaint();
  // after layout, flag any horizontally-scrolling table that overflows so it gets a full-screen button
  if (typeof requestAnimationFrame !== "undefined") requestAnimationFrame(() => markScrollCards());
}
export function normalize(){
  const ids = active().map(a => a.id);
  if (S.pending && (ids.includes(S.pending.id) || Date.now() > S.pending.until)) S.pending = null;
  if (!ids.includes(S.sel) && !(S.pending && S.pending.id === S.sel)) S.sel = ids[0] || null;
}
