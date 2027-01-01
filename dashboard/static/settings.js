/** The Settings page (#settings): one place for the things that used to sit in a corner of
 *  Connections, Your profile and the bell menu. Full width, a small section menu on the left
 *  (chips on a phone), each section a titled card with its own small coloured icon in the style of
 *  the Data page tiles. Deep links open at a section (#settings/alerts, #settings/appearance, ...).
 *
 *  Security: this page MOVES controls, it does not weaken them. The Safety figures are read-only and
 *  link to the one editor on Connections. */
import {$, esc, isNum, setHTML} from "./util.js";
import {S, fmtUsd} from "./state.js";
import {paintAlertsSection} from "./alerts.js";
import {paintMarket} from "./marketalerts.js";
import {floorFor} from "./trading.js";
import {motionSetting, setMotion} from "./motion.js";

export const SET = {section: "alerts"};
export const SET_SECTIONS = ["alerts", "appearance", "safety", "about"];

/* each section: id, label, a one-word hint for the menu, an icon and its colour class */
const SECTIONS = [
  ["alerts", "Alerts", "Desktop and sound", "set-ic-alerts",
    '<svg viewBox="0 0 24 24"><path d="M6 8a6 6 0 0112 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M9.5 21a2.5 2.5 0 005 0"/></svg>'],
  ["appearance", "Appearance", "Theme and motion", "set-ic-appear",
    '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4"/></svg>'],
  ["safety", "Safety", "Your limits and pauses", "set-ic-safety",
    '<svg viewBox="0 0 24 24"><path d="M12 3l8 4v5c0 4.5-3.2 7.6-8 9-4.8-1.4-8-4.5-8-9V7l8-4z"/><path d="M8.5 12l2.2 2.2L15.5 9.5"/></svg>'],
  ["about", "About", "Version, data and privacy", "set-ic-about",
    '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>'],
];

function themeIsLight(){
  const el = typeof document !== "undefined" && document.documentElement;
  return !!(el && el.getAttribute && el.getAttribute("data-theme") === "light");
}

/* one section card header with its small coloured icon */
function sectionHead(id, title, note){
  const s = SECTIONS.find(x => x[0] === id) || ["", title, "", "", ""];
  return `<div class="set-chead"><span class="set-ic ${s[3]}" aria-hidden="true">${s[4]}</span>
      <div class="set-chlab"><h2>${esc(title)}</h2>${note ? `<small>${esc(note)}</small>` : ""}</div></div>`;
}

/* ── Alerts ── */
function alertsBody(){
  return `<div class="dcard set-card">${sectionHead("alerts", "Alerts", "What this computer tells you")}
      <div class="set-cbody"><div id="set-alerts-body"></div></div></div>
    <div id="set-market"></div>`;
}

/* ── Appearance (reuses the switch styles the controls had on Your profile) ── */
function apSwitch(attr, on, onTxt, offTxt, lab, note){
  return `<div class="prof-aprow"><div class="prof-aplab"><b>${esc(lab)}</b><small>${esc(note)}</small></div>
      <button class="prof-sw" ${attr} role="switch" aria-checked="${on}" aria-label="${esc(lab)}">
        <span class="prof-knob"></span><span class="prof-swtx">${on ? onTxt : offTxt}</span></button></div>`;
}
function appearanceBody(){
  return `<div class="dcard set-card">${sectionHead("appearance", "Appearance", "How the dashboard looks and moves on this computer")}
      <div class="prof-aprows">
        ${apSwitch("data-themetoggle", themeIsLight(), "Light", "Dark", "Theme", "Dark is the design; light is remembered on this computer.")}
        ${apSwitch("data-motiontoggle", motionSetting() !== "off", "On", "Off", "Motion", "Numbers and charts move on a change; off when your system asks for reduced motion.")}
      </div></div>`;
}

/* ── Safety (read-only figures; the editors stay on Connections) ──
   The names and meaning match Connections exactly: the hard limits (loss floor, daily loss, biggest
   position, per-trade, open positions) and the two optional entry pauses ("After stops", "After a
   loss", on when their field is set). When an account sets its own floor, the floor that really
   applies there is shown (floorFor: the tighter of the account's own floor and the shared one). */
function safetyBody(){
  const tr = (S.data && S.data.trading) || {};
  const L = tr.limits || {};
  const row = (k, v, tone) => `<div class="set-sfrow"><span class="set-sfk">${esc(k)}</span><span class="set-sfv ${tone || ""}">${v}</span></div>`;
  const money = v => isNum(v) ? esc(fmtUsd(v, v % 1 ? 2 : 0)) : `<span class="set-sfns">not set</span>`;
  const num = v => isNum(v) ? esc(String(v)) : `<span class="set-sfns">not set</span>`;
  const limits = `<div class="set-sfgrid">
      ${row("Loss floor (stops everything)", money(L.max_total_loss_usd))}
      ${row("Daily loss limit", money(L.max_daily_loss_usd))}
      ${row("Biggest position", money(L.max_notional_usd))}
      ${row("Most one trade may lose", money(L.max_risk_per_trade_usd))}
      ${row("Most open positions", num(L.max_open_positions))}</div>`;
  const stopsOn = L.pause_after_stops != null, lossOn = L.pause_after_loss_candles != null;
  const pauses = `<div class="set-sfgrid">
      ${row("After stops", stopsOn ? "On" : "Off", stopsOn ? "on" : "")}
      ${row("After a loss", lossOn ? "On" : "Off", lossOn ? "on" : "")}</div>`;
  const accs = (tr.connections || []).filter(c => c && (c.floor != null || c.max_total_loss_usd != null));
  const perAcc = accs.length
    ? `<div class="set-sfgroup"><div class="set-sfh"><b>Floor that applies per account</b></div>
        <div class="set-sfgrid">${accs.map(c => row(esc(c.name), money(floorFor(c, tr)))).join("")}</div></div>`
    : "";
  return `<div class="dcard set-card">${sectionHead("safety", "Safety", "The limits and pauses that protect your money. You change them on Connections.")}
      <div class="set-cbody">
        <div class="set-sfgroup"><div class="set-sfh"><b>Your limits</b><a class="dbtn profrow-chg" href="#connections" role="button">Edit on Connections →</a></div>${limits}</div>
        ${perAcc}
        <div class="set-sfgroup"><div class="set-sfh"><b>Entry pauses</b><a class="dbtn profrow-chg" href="#connections" role="button">Edit on Connections →</a></div>${pauses}</div>
      </div></div>`;
}

/* ── About ── */
function aboutBody(){
  const ver = (S.data && S.data.version) ? esc(String(S.data.version)) : "";
  const keyStore = (S.data && S.data.trading && S.data.trading.keys_stored_in) || "a private store";
  const row = (k, v) => `<div class="set-sfrow"><span class="set-sfk">${esc(k)}</span><span class="set-sfv">${v}</span></div>`;
  return `<div class="dcard set-card">${sectionHead("about", "About", "This copy of Open Trading Agents")}
      <div class="set-cbody"><div class="set-sfgrid">
        ${row("Version", ver ? `Open Trading Agents v${ver}` : "unknown")}
        ${row("Runs on", "this computer")}
        ${row("Your keys are in", esc(keyStore))}
      </div>
      <p class="dnote">Your profile is saved on this computer. Your keys are in ${esc(keyStore)}, and your agent never sees them.</p>
      <p class="dnote">What goes out: orders and reads to the venues you connect, and the price and data sources in use. Your agent's AI service sees what your agent reads, such as your profile.</p>
      <div class="set-ract"><a class="dbtn" href="https://github.com/FortellFi/opentradingagents/blob/main/CHANGELOG.md" target="_blank" rel="noopener noreferrer">Changelog on GitHub →</a></div>
      </div></div>`;
}

const BODY = {alerts: alertsBody, appearance: appearanceBody, safety: safetyBody, about: aboutBody};

export function paintSettings(){
  const el = $("#settings"); if (!el) return;
  const sec = SET_SECTIONS.includes(SET.section) ? SET.section : "alerts";
  const menu = SECTIONS.map(([id, label, hint, icCls, icon]) =>
    `<a class="set-menu-item${id === sec ? " on" : ""}" href="#settings/${id}" aria-current="${id === sec}">
      <span class="set-ic ${icCls}" aria-hidden="true">${icon}</span>
      <span class="set-menu-tx"><b>${esc(label)}</b><small>${esc(hint)}</small></span></a>`).join("");
  const body = (BODY[sec] || alertsBody)();
  const html = `<p class="lsay set-intro">Settings are saved on this computer.</p>
    <div class="set-layout">
      <nav class="set-menu" aria-label="Settings sections">${menu}</nav>
      <div class="set-panel">${body}</div>
    </div>`;
  setHTML(el, html);
  // fill the sections that other modules own
  if (sec === "alerts"){ paintAlertsSection(); paintMarket(); }
}

/* ── Appearance controls (moved here from Your profile) ──
   Dark is the design; light is remembered on this computer, applied on load. The handlers live here
   now because the Theme and Motion switches do. */
(function theme(){
  const KEY = "opentradingagents-theme";
  let t = null;
  try { t = localStorage.getItem(KEY); } catch (e){ /* private window */ }
  if (t && typeof document !== "undefined" && document.documentElement) document.documentElement.setAttribute("data-theme", t);
  if (typeof document === "undefined" || !document.addEventListener) return;
  document.addEventListener("click", e => {
    if (!e.target.closest || !e.target.closest("[data-themetoggle]")) return;
    const now = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", now);
    try { localStorage.setItem(KEY, now); } catch (e2){ /* not remembered */ }
    refreshIfOpen();
  });
})();
document.addEventListener("click", e => {
  if (!e.target.closest || !e.target.closest("[data-motiontoggle]")) return;
  setMotion(motionSetting() === "off");               // off -> on, on -> off
  refreshIfOpen();
});
function refreshIfOpen(){ const el = document.getElementById("settings"); if (el && !el.closest("[hidden]") && S.view === "settings") paintSettings(); }
