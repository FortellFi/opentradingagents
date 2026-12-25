// The "What if" view on the Overview: how the signals that were NOT traded would have ended.
// Reads /api/whatif (read-only; the server fills a price cache in the background) and paints
// the headline, the by-rule table, the signal list, a running-R curve against the real
// account, and the honest "if you had taken every one" block. Every string put in HTML is
// escaped. Top-level names are unique (wi*/WI) so the render test can inline this in one scope.
import {esc} from "./util.js";
import {fmtUsd, fmtUsdS, render} from "./state.js";
import {getJSON} from "./app.js";
import {DV} from "./desk-v3.js";

// module state: the last payload, the load flag, the active rule filter and the list search.
export const WI = {data: null, loading: false, err: null, rule: null, q: "", scope: null};

function wiR(v, plus){
  if (v == null || isNaN(v)) return "0 R";
  const n = Math.round(v * 100) / 100;
  return (plus && n > 0 ? "+" : "") + n + " R";
}
function wiTone(v){ return v == null || isNaN(v) ? "flat" : v > 0 ? "up" : v < 0 ? "down" : "flat"; }
const WI_ENDED = {target: "hit target", stop: "hit stop", trailing_stop: "trailing stop",
  stop_gap: "gapped through stop", exit_rule: "exit rule", time_limit: "time limit",
  open: "still open", unclear: "unclear"};
const WI_VERDICT = {"helped": ["helped", "up"], "cost you": ["cost you", "down"],
  "too few to tell": ["too few to tell", "mut"], "about even": ["about even", "flat"]};

// the venue scope comes from the shared Desk selector: a connection name, or null for All.
function wiScope(){ return DV && DV.gv && DV.gv !== "all" ? DV.gv : null; }

// Fetch the report for the current filters. Called when the mode is switched to What if and
// when a filter changes; never on a page poll. On completion it re-renders the Desk.
export async function ensureWhatif(force){
  const scope = wiScope();
  if (!force && WI.data && WI.scope === scope && WI._rule === WI.rule) return;
  WI.loading = true; WI.err = null; WI.scope = scope; WI._rule = WI.rule;
  try {
    const qs = [];
    if (scope) qs.push("connection=" + encodeURIComponent(scope));
    if (WI.rule) qs.push("rule=" + encodeURIComponent(WI.rule));
    WI.data = await getJSON("/api/whatif" + (qs.length ? "?" + qs.join("&") : ""));
  } catch (e){ WI.err = e.message || "could not load"; WI.data = null; }
  WI.loading = false;
  render();
}

// one delegated click handler, installed once, for the What-if controls.
let wiWired = false;
export function wireWhatif(){
  if (wiWired || typeof document === "undefined") return;
  wiWired = true;
  document.addEventListener("click", e => {
    const t = e.target.closest ? e.target.closest("[data-wirule],[data-wiclear]") : null;
    if (!t) return;
    if (t.dataset.wiclear !== undefined){ WI.rule = null; }
    else if (t.dataset.wirule !== undefined){ WI.rule = WI.rule === t.dataset.wirule ? null : t.dataset.wirule; }
    ensureWhatif();
  });
  document.addEventListener("input", e => {
    const t = e.target;
    if (t && t.dataset && t.dataset.wisearch !== undefined){ WI.q = t.value || ""; render(); }
  });
}

// ---- pure render: whatifSection(data) returns the whole What-if HTML (no fetch, no DOM) ----

export function whatifSection(data, state){
  state = state || WI;
  if (state.loading && !data) return wiShell(wiNote("Working out what if ..."));
  if (state.err) return wiShell(wiNote("Could not load the what-if view: " + esc(state.err)));
  if (!data) return wiShell(wiNote("Working out what if ..."));
  const h = data.headline || {};
  if (!h.signals) return wiShell(wiEmpty(h));
  return wiShell(
    wiHeadline(h, data) +
    wiRuleTable(data.by_rule || [], state.rule) +
    wiCurveCard(data) +
    wiHonesty(data) +
    wiList(data.signals || [], state) +
    wiFootnote(data));
}

function wiShell(inner){
  return `<div id="wi-root" class="wi" aria-label="What if">${inner}</div>`;
}
function wiNote(txt){ return `<div class="wi-note">${txt}</div>`; }

function wiEmpty(h){
  const msg = (h && h.catching_up)
    ? "Prices are catching up on the signals you did not trade. Check back in a moment."
    : "Every signal was traded, or there are no signals yet. Nothing was left on the table.";
  return `<div class="wi-empty"><div class="wi-empty-t">What if</div>
    <div class="wi-empty-l">${esc(msg)}</div></div>`;
}

function wiHeadline(h, data){
  const say = (data.says && data.says[0]) ? esc(data.says[0]) : "";
  const num = (k, lab, v, tone) =>
    `<div class="wi-n"><span class="k">${lab}</span><span class="v ${tone || ""}">${v}</span></div>`;
  const usd = h.net_usd == null ? "n/a" : fmtUsdS(h.net_usd, 2);
  const nums =
    num("result", "Result", wiR(h.net_r, true), wiTone(h.net_r)) +
    num("usd", "In dollars", usd, wiTone(h.net_r)) +
    num("w", "Wins", h.wins, "up") +
    num("l", "Losses", h.losses, "down") +
    num("o", "Still open", h.open, "mut") +
    num("u", "Unclear", h.unclear, "mut");
  const catch_ = h.catching_up ? `<span class="wi-catch">${h.catching_up} catching up on prices</span>` : "";
  return `<div class="wi-hero">
    <div class="wi-herohd"><span class="wi-ttl">What if you had taken them</span>${catch_}</div>
    <div class="wi-nums">${nums}</div>
    <div class="wi-say">${say}</div>
    <div class="wi-risk">R is the result divided by what each trade risked. Dollars are at
      ${esc(h.risk_label || "your current risk per trade")}${h.risk_per_trade_usd != null
        ? " (" + fmtUsd(h.risk_per_trade_usd, 2) + ")" : ""}.</div>
  </div>`;
}

function wiRuleTable(rows, active){
  if (!rows.length) return "";
  const head = `<div class="wi-rh"><span>By rule</span>${active
    ? `<button class="wi-clear" data-wiclear>show all rules</button>` : ""}</div>`;
  const body = rows.map(r => {
    const [vlab, vtone] = WI_VERDICT[r.verdict] || [esc(r.verdict || ""), "flat"];
    const on = active === r.rule ? " on" : "";
    return `<button class="wi-rrow${on}" data-wirule="${esc(r.rule)}" aria-pressed="${active === r.rule}">
      <span class="wi-rlabel">${esc(r.label)}</span>
      <span class="wi-rcount">${r.count}</span>
      <span class="wi-rwl"><span class="up">${r.wins}W</span> <span class="down">${r.losses}L</span></span>
      <span class="wi-rr ${wiTone(r.net_r)}">${wiR(r.net_r, true)}</span>
      <span class="wi-rv tone-${vtone}">${vlab}</span>
    </button>`;
  }).join("");
  return `<div class="wi-rules">${head}<div class="wi-rtable">${body}</div></div>`;
}

function wiCurveCard(data){
  const svg = wiCurve(data.curve || [], data.real_curve || []);
  return `<div class="wi-curve">
    <div class="wi-ch"><span>Running result</span>
      <span class="wi-leg"><span class="wi-dot wi-dw"></span>what if<span class="wi-dot wi-dr"></span>real</span></div>
    ${svg}</div>`;
}

// a small self-contained SVG: the running what-if R (accent) and the real account's R (muted)
// over the same period. Hand-rolled so it needs no chart library and no build step.
function wiCurve(whatif, real){
  const pts = whatif.concat(real);
  if (!pts.length) return `<div class="wi-note">No finished signals to chart yet.</div>`;
  const W = 640, H = 150, pad = 8;
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const sx = t => x1 === x0 ? W / 2 : pad + (t - x0) / (x1 - x0) * (W - 2 * pad);
  const sy = v => y1 === y0 ? H / 2 : H - pad - (v - y0) / (y1 - y0) * (H - 2 * pad);
  const path = arr => arr.length ? "M" + arr.map(p => sx(p[0]).toFixed(1) + "," + sy(p[1]).toFixed(1)).join(" L") : "";
  const zero = (y0 <= 0 && y1 >= 0) ? `<line x1="${pad}" y1="${sy(0).toFixed(1)}" x2="${W - pad}" y2="${sy(0).toFixed(1)}" class="wi-zero"/>` : "";
  const rp = real.length ? `<path d="${path(real)}" class="wi-lr" fill="none"/>` : "";
  const wp = whatif.length ? `<path d="${path(whatif)}" class="wi-lw" fill="none"/>` : "";
  return `<svg class="wi-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img"
    aria-label="Running result in R, what if versus real">${zero}${rp}${wp}</svg>`;
}

function wiHonesty(data){
  const a = data.all_at_once || {};
  if (!a.trades) return "";
  const floor = a.floor_usd == null ? "" :
    (a.floor_breached
      ? `<span class="wi-flag down">would have breached your loss floor</span>`
      : `<span class="wi-flag up">stayed inside your loss floor</span>`);
  const slots = (data.extra_slots && data.extra_slots.rows || []).map(r =>
    `<div class="wi-slot"><span class="k">+${r.extra} slot${r.extra === 1 ? "" : "s"} (max ${r.limit})</span>
      <span class="v">${r.taken} taken</span>
      <span class="v ${wiTone(r.net_r)}">${wiR(r.net_r, true)}</span></div>`).join("");
  const base = data.extra_slots ? data.extra_slots.max_open_positions : null;
  return `<div class="wi-honest">
    <div class="wi-hh">If you had taken every one</div>
    <div class="wi-hgrid">
      <div class="wi-n"><span class="k">Most open at once</span><span class="v">${a.max_concurrent}</span></div>
      <div class="wi-n"><span class="k">Worst running drop</span><span class="v down">${wiR(a.worst_drawdown_r)}</span></div>
      <div class="wi-n"><span class="k">Loss floor</span><span class="v">${floor || "n/a"}</span></div>
    </div>
    ${slots ? `<div class="wi-slots"><div class="wi-sl-h">With one more slot${base != null
        ? ` (your max is ${base})` : ""}</div>${slots}</div>` : ""}
    <div class="wi-est">An estimate from past prices, not advice. These trades could not all have
      been taken, and nothing here suggests changing a limit.</div>
  </div>`;
}

function wiList(rows, state){
  const q = (state.q || "").trim().toLowerCase();
  let r = rows;
  if (q) r = rows.filter(x => (x.strategy + " " + x.symbol + " " + (x.reason || "")).toLowerCase().includes(q));
  const search = `<div class="wi-lh"><span>Signals not traded</span>
    <input class="wi-search" type="search" placeholder="search strategy, market, reason"
      data-wisearch value="${esc(state.q || "")}" aria-label="search the signals"></div>`;
  if (!r.length) return `<div class="wi-listc">${search}<div class="wi-note">No signals match.</div></div>`;
  const body = r.slice(0, 300).map(x => {
    const ended = WI_ENDED[x.ended] || esc(x.ended || "");
    const est = x.estimated ? ` <span class="wi-est-mk" title="the strategy was removed or changed; stop and target only">estimate</span>` : "";
    return `<div class="wi-row">
      <span class="wi-c-t">${wiTime(x.at)}</span>
      <span class="wi-c-s">${esc(x.strategy)} <span class="mut">${esc(x.symbol)}</span></span>
      <span class="wi-c-side ${x.side === "long" ? "up" : "down"}">${esc(x.side)}</span>
      <span class="wi-c-px">${wiPx(x.entry)} &rarr; <span class="down">${wiPx(x.stop)}</span> / <span class="up">${wiPx(x.target)}</span></span>
      <span class="wi-c-r">${esc(x.reason || "")}</span>
      <span class="wi-c-end">${ended}${est}</span>
      <span class="wi-c-res ${wiTone(x.r)}">${wiR(x.r, true)}</span>
    </div>`;
  }).join("");
  return `<div class="wi-listc">${search}<div class="wi-rows">${body}</div></div>`;
}

function wiFootnote(data){
  return `<div class="wi-foot">${esc(data.disclaimer || "")}</div>`;
}

function wiPx(v){ return v == null ? "n/a" : String(v); }
function wiTime(ts){
  if (!ts) return "";
  try { return new Date(ts * 1000).toISOString().slice(0, 16).replace("T", " "); }
  catch (e){ return ""; }
}

// a compact line for the Desk control bar: "N signals not traded: +X R". Clicking it opens the
// What-if view (via the shared Real | Paper | What if toggle). The first Desk render kicks one
// background load so the chip can appear; after that it reads the cached payload, never polling.
let wiKicked = false;
export function whatifChip(data){
  if (!wiKicked && !data && typeof ensureWhatif === "function"){ wiKicked = true; ensureWhatif(); }
  const h = (data && data.headline) || {};
  if (!h.signals) return "";
  return `<button class="wi-chip" data-heromode="whatif" title="see what they would have made or lost">
    ${h.signals} signal${h.signals === 1 ? "" : "s"} not traded:
    <span class="${wiTone(h.net_r)}">${wiR(h.net_r, true)}</span></button>`;
}
