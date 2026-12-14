/** Page state, the API doors, and the accessors over the last /api/state. */
import {$, DASH, MINUS, cls, esc, fmtPct, isNum, sign} from "./util.js";
import {paintAlerts} from "./alerts.js";
import {paintDesk} from "./desk.js";
import {applyFlash, paintClock, paintLive} from "./feed.js";
import {paintLibrary} from "./library.js";
import {paintProfile} from "./profile.js";
import {STRAT, paintStrategy} from "./strategy.js";
import {paintBar, paintConnections, paintSetup, paintTrading, trading} from "./trading.js";

export const qs = new URLSearchParams(location.search);
if (qs.get("theme")) document.documentElement.dataset.theme = qs.get("theme");

export const S = {
  data: null, view: "desk", sel: null, sigOpen: null,
  bt: new Map(), busy: null, err: null, pending: null,
  sse: false, offset: 0, lastMsg: 0, flash: new Map(), flashId: new Map(), dtab: {}, dseen: {},
};
export const START_EQUITY = 10000;

/* ── formatting ─────────────────────────── */
export function fmtP(p){
  if (!isNum(p)) return DASH;
  const a = Math.abs(p);
  const d = a >= 100 ? 2 : a >= 1 ? 4 : 6;
  return p.toLocaleString("en-US", {minimumFractionDigits: a >= 100 ? 2 : 2, maximumFractionDigits: d});
}
export const pctHTML = (v, d = 2) => isNum(v) ? `<span class="${cls(v)}">${fmtPct(v, d)}</span>` : DASH;
export const fmtUsd = (v, d = 2) => isNum(v) ? `${v < 0 ? MINUS : ""}$${Math.abs(v).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d})}` : DASH;
export const fmtUsdS = (v, d = 2) => isNum(v) ? `${sign(v)}$${Math.abs(v).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d})}` : DASH;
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
  if (m < 60) return `${m} minute${m === 1 ? "" : "s"} ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} hour${h === 1 ? "" : "s"} ago`;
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
// .jar carries data-tip too; matching only .itip left every one of those tips unreachable
export const tipOf = e => e.target && e.target.closest ? e.target.closest(".itip,.jar,.tipterm") : null;
document.addEventListener("mouseover", e => { const t = tipOf(e); if (t && !TIP.pinned) showTip(t, false); });
document.addEventListener("mouseout", e => { if (tipOf(e)) hideTip(false); });
document.addEventListener("focusin", e => { const t = tipOf(e); if (t && !(TIP.pinned && TIP.el === t)) showTip(t, false); });
document.addEventListener("focusout", e => { if (tipOf(e)) hideTip(true); });
document.addEventListener("click", e => {
  const t = tipOf(e);
  if (!t){ hideTip(true); return; }
  e.preventDefault(); e.stopPropagation();
  if (TIP.el === t && TIP.pinned) hideTip(true); else showTip(t, true);
}, true);
document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip(true); });
addEventListener("scroll", () => hideTip(true), true);
addEventListener("resize", () => hideTip(true));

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
  document.querySelectorAll(".nav button").forEach(b => b.setAttribute("aria-current", String(b.dataset.view === S.view)));
  const TITLES = {desk: "Desk", library: "Library", trading: "Trading",
                  connections: "Connections", profile: "Your profile"};
  const title = $("#pageTitle");
  if (title) title.textContent = S.view === "strategy" ? (STRAT.name || "Strategy") : (TITLES[S.view] || "Desk");
  $("#n-library").textContent = "";
  $("#v-desk").hidden = S.view !== "desk";
  if (S.view === "desk") paintDesk();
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
  paintBar();
  paintSetup();
  paintAlerts();
  paintLive(); paintClock(); applyFlash();
}
export function normalize(){
  const ids = active().map(a => a.id);
  if (S.pending && (ids.includes(S.pending.id) || Date.now() > S.pending.until)) S.pending = null;
  if (!ids.includes(S.sel) && !(S.pending && S.pending.id === S.sel)) S.sel = ids[0] || null;
}
