// The "What if" view on the Overview: how the signals that were NOT traded would have ended.
// Reads /api/whatif (read-only; the server fills a price cache in the background) and paints
// the headline, the by-rule table, the signal list, a running-R curve against the real
// account, and the honest "if you had taken every one" block. Every string put in HTML is
// escaped. Top-level names are unique (wi*/WI) so the render test can inline this in one scope.
import {esc, isNum, numHTML, setHTML} from "./util.js";
import {S, fmtUsd, fmtUsdS, info, render} from "./state.js";
import {acctBar, acctScope} from "./accounts.js";
import {getJSON, writeHash} from "./app.js";
import {DV, gvBar} from "./desk-v3.js";
import {D, loadPaper} from "./desk.js";
import {PA, ensurePaperAccounts, paperAccountsSection} from "./paperaccounts.js";

// module state: the last payload, the load flag, the active rule filter and the list filters.
export const WI = {data: null, loading: false, err: null, rule: null, q: "",
  fstrat: "", fmkt: "", fsince: "", scope: null, _plot: null};

const R_HOVER = "1 R = what one trade risked";

function wiR(v, plus){
  if (v == null || isNaN(v)) return "0 R";
  const n = Math.round(v * 100) / 100;
  return (plus && n > 0 ? "+" : "") + n + " R";
}
// a drawdown is always read as a loss; it arrives as a positive magnitude.
function wiLoss(v){
  if (v == null || isNaN(v) || v === 0) return "0 R";
  return "-" + (Math.round(Math.abs(v) * 100) / 100) + " R";
}
function wiTone(v){ return v == null || isNaN(v) ? "flat" : v > 0 ? "up" : v < 0 ? "down" : "flat"; }
const WI_ENDED = {target: "hit target", stop: "hit stop", trailing_stop: "trailing stop",
  stop_gap: "gapped through stop", exit_rule: "exit rule", time_limit: "time limit",
  open: "still open", unclear: "unclear", no_history: "no prices that far back"};
const WI_VERDICT = {"helped": ["helped", "up"], "cost you": ["cost you", "down"],
  "about even": ["about even", "flat"], "too few to tell": ["too few to tell", "mut"],
  "mostly one day": ["mostly one day", "mut"], "mostly a few trades": ["mostly a few trades", "mut"],
  "orders failed": ["orders failed", "mut"]};

// the venue scope comes from the shared Desk selector: a connection name, or null for All.
function wiScope(){ return DV && DV.gv && DV.gv !== "all" ? DV.gv : null; }

// Fetch the report for the current filters. Called when the mode is switched to What if and
// when a server-side filter changes; never on a page poll. On completion it re-renders Desk.
export async function ensureWhatif(force){
  // the page follows the Account menu; the line on the Desk is always about the accounts trading now
  const scope = wiScope(), acct = S.view === "whatif" && S.data ? acctScope() : "current";
  const same = WI.scope === scope && WI._acct === acct;
  if (!force && (WI.data || WI.loading) && same && WI._rule === WI.rule) return;
  if (!same) WI.data = null;   // never one account's numbers under another's name while it loads
  const ask = WI._ask = (WI._ask || 0) + 1;
  WI.loading = true; WI.err = null; WI.scope = scope; WI._rule = WI.rule; WI._acct = acct;
  let data = null, err = null;
  try {
    const qs = ["account=" + encodeURIComponent(acct)];
    if (scope) qs.push("connection=" + encodeURIComponent(scope));
    if (WI.rule) qs.push("rule=" + encodeURIComponent(WI.rule));
    data = await getJSON("/api/whatif?" + qs.join("&"));
  } catch (e){ err = e.message || "could not load"; }
  if (ask !== WI._ask) return;   // asked again since, for another account or filter: that answer counts
  WI.data = data; WI.err = err; WI.loading = false;
  render();
}

// one delegated handler set, installed once, for the What-if controls.
let wiWired = false;
export function wireWhatif(){
  if (wiWired || typeof document === "undefined") return;
  wiWired = true;
  document.addEventListener("click", e => {
    const t = e.target.closest ? e.target.closest("[data-wirule],[data-wiclear]") : null;
    if (!t) return;
    if (t.dataset.wiclear !== undefined){ WI.rule = null; }
    else if (t.dataset.wirule !== undefined){ WI.rule = WI.rule === t.dataset.wirule ? null : t.dataset.wirule; }
    // the rule filter is part of the page's address, so a direct link and the Back button carry it
    if (typeof writeHash === "function") writeHash();
    ensureWhatif();
  });
  document.addEventListener("input", e => {
    const t = e.target, d = t && t.dataset;
    if (!d) return;
    if (d.wisearch !== undefined){ WI.q = t.value || ""; render(); }
  });
  document.addEventListener("change", e => {
    const t = e.target, d = t && t.dataset;
    if (!d) return;
    if (d.wifstrat !== undefined){ WI.fstrat = t.value || ""; render(); }
    else if (d.wifmkt !== undefined){ WI.fmkt = t.value || ""; render(); }
    else if (d.wifsince !== undefined){ WI.fsince = t.value || ""; render(); }
  });
}

// ---- pure render: whatifSection(data) returns the whole What-if HTML (no fetch, no DOM) ----

export function whatifSection(data, state){
  state = state || WI;
  if (state.loading && !data) return wiShell(wiNote("Working out what if ..."));
  if (state.err) return wiShell(wiNote("Could not load the what-if view: " + esc(state.err)));
  if (!data) return wiShell(wiNote("Working out what if ..."));
  const h = data.headline || {};
  // parked ideas show even when nothing was left on the table, so the list is never lost
  if (!h.signals) return wiShell(wiEmpty(h, data) + wiParked(data.parked_ideas));
  return wiShell(
    wiHeadline(h, data) +
    wiRuleTable(data.by_rule || [], state.rule) +
    wiCurveCard(data) +
    wiHonesty(data) +
    wiList(data.signals || [], state) +
    wiParked(data.parked_ideas) +
    wiFootnote(data));
}
/* Parked Auto ideas and how they would have done since they were parked. Added below everything
 * that is already here; nothing is removed, and shown only when there are some. The numbers follow new prices with no limits and
 * decide nothing, which the note says. */
function wiParked(pk){
  if (!pk || !Array.isArray(pk.rows) || !pk.rows.length) return "";
  const row = r => {
    const mkts = Array.isArray(r.markets) ? r.markets.join(", ") : "";
    const result = isNum(r.trades) && r.trades
      ? `<span class="wi-pkr ${wiTone(r.r)}">${wiR(r.r, true)}</span><span class="wi-pktr">${r.trades} trade${r.trades === 1 ? "" : "s"}</span>`
      : r.open ? `<span class="wi-pkwait">running</span>` : `<span class="wi-pkwait">no trade yet</span>`;
    return `<div class="wi-pkrow"><div class="wi-pkmain"><span class="wi-pknm">${esc(r.name || "An idea")}</span>
        ${mkts ? `<span class="wi-pkmkt">${esc(mkts)}</span>` : ""}
        ${r.change ? `<span class="wi-pkchg">Comes back when: ${esc(r.change)}</span>` : ""}</div>
      <div class="wi-pkres">${result}</div></div>`;
  };
  return `<div class="wi-parked"><div class="wi-pkhd"><span>Parked ideas</span>${pk.says ? `<span class="wi-pksays">${esc(pk.says)}</span>` : ""}</div>
    <div class="wi-pklist">${pk.rows.map(row).join("")}</div>
    ${pk.note ? `<div class="wi-pknote">${esc(pk.note)}</div>` : ""}</div>`;
}

function wiShell(inner){
  return `<div id="wi-root" class="wi" aria-label="What if">${inner}</div>`;
}
function wiNote(txt){ return `<div class="wi-note">${txt}</div>`; }

function wiEmpty(h, data){
  const f = (data && data.filters) || {}, narrowed = f.account_scope && f.account_scope !== "all";
  const msg = (h && h.catching_up)
    ? "Prices are catching up on the signals you did not trade. Check back in a moment."
    : narrowed ? "Every signal was traded, or there are no signals yet, on the account in view."
    : "Every signal was traded, or there are no signals yet. Nothing was left on the table.";
  return `<div class="wi-empty"><div class="wi-empty-t">What if</div>
    <div class="wi-empty-l">${esc(msg)}</div></div>`;
}

// a short date like "12 Dec" from epoch seconds.
function wiDay(ts){
  if (!ts) return "";
  try {
    const d = new Date(ts * 1000);
    return d.getUTCDate() + " " + ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct",
      "Nov","Dec"][d.getUTCMonth()];
  } catch (e){ return ""; }
}

// where the dollars come from (one size, or each account's own), and what to say when an account has
// none yet. Plain text: the first goes in the hover, the second stays on the card.
function wiSizes(h){
  const label = h.risk_label || "what your real trades risked";
  const by = h.risk_by_account || [], known = by.filter(a => a.risk_usd != null), none = by.filter(a => a.risk_usd == null);
  const name = a => a.name || a.connection || "unnamed account";
  if (!known.length && h.risk_per_trade_usd == null) return {use: "", missing: `No dollars: ${label}.`};
  const sizes = by.length > 1 ? ": " + known.map(a => `${name(a)} ${fmtUsd(a.risk_usd, 2)}`).join(", ") : ` (${fmtUsd(h.risk_per_trade_usd, 2)})`;
  return {use: `Dollars use ${label}${sizes}.`,
    missing: none.length ? `No dollars for ${none.map(name).join(", ")}: no real trade there yet.` : ""};
}

function wiHeadline(h, data, toggle){
  const sayRaw = (data.says && data.says[0]) ? String(data.says[0]) : "";
  const p = data.period || {};
  const period = p.from ? `<span class="wi-period">since ${esc(wiDay(p.from))}</span>` : "";
  const num = (k, lab, v, tone, title) =>
    `<div class="wi-n"${title ? ` title="${esc(title)}"` : ""}><span class="k">${lab}</span><span class="v ${tone || ""}">${v}</span></div>`;
  const resTone = h.verdict === "about even" ? "flat" : wiTone(h.net_r);
  const nums =
    num("result", "Result", wiR(h.net_r, true), resTone, R_HOVER) +
    (h.net_usd == null ? "" : num("usd", "In dollars", fmtUsdS(h.net_usd, 2),
      h.verdict === "about even" ? "flat" : wiTone(h.net_usd))) +   // its own sign: accounts differ in size
    num("w", "Wins", h.wins, "up") +
    num("l", "Losses", h.losses, "down") +
    num("o", "Still open", h.open, "mut") +
    num("u", "Unclear", h.unclear, "mut");
  const catch_ = h.catching_up ? `<span class="wi-catch">${h.catching_up} catching up on prices</span>` : "";
  // item 2: the six numbers stay; the long sentence and the "R is ..." explanation move behind a small
  // info button next to the title, so the card reads at a glance.
  const sizes = wiSizes(h);
  const riskLine = [`R is the result divided by what each trade risked (${R_HOVER}).`, sizes.use].filter(Boolean).join(" ");
  const explain = [sayRaw, riskLine].filter(Boolean).join("  ");
  const infoBtn = info(explain, "What these numbers mean");
  return `<div class="wi-hero">
    <div class="wi-herohd"><span class="wi-ttl">What if you had taken them</span>${infoBtn}${period}${catch_}${toggle || ""}</div>
    <div class="wi-nums">${nums}</div>${sizes.missing ? `
    <div class="wi-risk wi-nosize">${esc(sizes.missing)}</div>` : ""}
  </div>`;
}

function wiRuleTable(rows, active){
  if (!rows.length) return "";
  const head = `<div class="wi-rh"><span>By rule</span>${active
    ? `<button class="wi-clear" data-wiclear>show all rules</button>` : ""}</div>`;
  const body = rows.map(r => {
    const [vlab, vtone] = WI_VERDICT[r.verdict] || [esc(r.verdict || ""), "flat"];
    const on = active === r.rule ? " on" : "";
    const detail = wiRuleDetail(r);
    return `<button class="wi-rrow${on}" data-wirule="${esc(r.rule)}" aria-pressed="${active === r.rule}"${
      detail ? ` title="${esc(detail)}"` : ""}>
      <span class="wi-rlabel">${esc(r.label)}</span>
      <span class="wi-rcount">${r.count}</span>
      <span class="wi-rwl"><span class="up">${r.wins}W</span> <span class="down">${r.losses}L</span></span>
      <span class="wi-rr ${wiTone(r.net_r)}">${wiR(r.net_r, true)}</span>
      <span class="wi-rv tone-${vtone}">${vlab}</span>
    </button>`;
  }).join("");
  return `<div class="wi-rules">${head}<div class="wi-rtable">${body}</div></div>`;
}

// the hover that explains how trusted a rule's verdict is, and lists unnamed reasons.
function wiRuleDetail(r){
  const bits = [];
  if (r.finished != null) bits.push(r.finished + " finished over " + (r.days || 0) + " day" + (r.days === 1 ? "" : "s"));
  if (r.best_day_share != null) bits.push("best day " + Math.round(Math.abs(r.best_day_share) * 100) + "% of the result");
  if (r.net_without_best3_r != null) bits.push("without the best 3: " + wiR(r.net_without_best3_r, true));
  if (r.reasons && r.reasons.length) bits.push("reasons: " + r.reasons.join("; "));
  return bits.join(" | ");
}

function wiCurveCard(data){
  const w = data.curve || [], real = data.real_curve || [];
  const leg = (w.length ? `<span class="wi-dot wi-dw"></span>what if` : "") +
    (real.length ? `<span class="wi-dot wi-dr"></span>real` : "");
  return `<div class="wi-curve">
    <div class="wi-ch"><span>Running result (R)</span>
      ${leg ? `<span class="wi-leg">${leg}</span>` : ""}</div>
    ${wiCurve(w, real, data.curve_meta || [])}</div>`;
}

// A round step for the y axis: 1, 2, 2.5 or 5 times a power of ten, so the grid lands on whole
// R levels (…, -1, 0, 1, 2 …) instead of raw data edges like -0.27 R or 4.87 R.
function wiNiceStep(range){
  const raw = (range || 1) / 3;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
  return step * mag;
}
// The axis domain: rounded out to whole steps and always spanning zero, so the zero line shows and
// every tick is a round R value.
function wiDomain(lo, hi){
  lo = Math.min(lo, 0); hi = Math.max(hi, 0);
  if (hi === lo) hi = lo + 1;
  const step = wiNiceStep(hi - lo);
  return {lo: Math.floor(lo / step) * step, hi: Math.ceil(hi / step) * step, step};
}
// Evenly spaced round R levels for the grid and the y axis, from a nice domain.
function wiTicks(lo, hi, step){
  const out = [];
  // Push the R VALUE of each level, snapped to a whole number of steps so float noise does not drift
  // a tick off its round level. (The earlier code pushed v/step, the step COUNT, so the labels and grid
  // lines landed at the wrong R values whenever the step was not 1.)
  for (let v = lo; v <= hi + step * 1e-6; v += step) out.push(Math.round(v / step) * step);
  return out;
}
// The step value of a series at x: the last point on or before x (null for an empty series).
function wiStepAt(arr, x){
  if (!arr || !arr.length) return null;
  let v = null;
  for (const p of arr){ if (p[0] <= x) v = p[1]; else break; }
  return v == null ? arr[0][1] : v;
}

// The running what-if R (accent) and the real account's R (muted) over the same period. The
// SVG draws only the lines, on a 0..100 box with a non-scaling stroke, so stretching the box to
// the card fills its full height without distorting the stroke. The axis values and dates are
// plain HTML around the plot. A pointer (mouse or touch) over the plot shows a crosshair, both
// values, the date and the signal behind the what-if step (see the handlers below). No chart
// library. The plot data is stashed on WI._plot for the handler (one chart on screen at a time).
function wiCurve(whatif, real, meta){
  const pts = whatif.concat(real);
  if (!pts.length){ WI._plot = null; return `<div class="wi-note">No finished signals to chart yet.</div>`; }
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  // Headroom so the line never sits on, and so gets clipped by, the top or bottom edge. The data range
  // is padded 6% before it is rounded to round R levels. A peak that lands exactly on a round level
  // (for example +10 R) then gets a clear level above it instead of hugging the top gridline.
  const loY = Math.min(...ys), hiY = Math.max(...ys), spanY = (hiY - loY) || 1;
  const dom = wiDomain(loY - spanY * 0.06, hiY + spanY * 0.06), y0 = dom.lo, y1 = dom.hi;
  const sx = t => x1 === x0 ? 50 : (t - x0) / (x1 - x0) * 100;
  const sy = v => y1 === y0 ? 50 : 100 - (v - y0) / (y1 - y0) * 100;
  const path = arr => arr.length ? "M" + arr.map(p => sx(p[0]).toFixed(2) + "," + sy(p[1]).toFixed(2)).join(" L") : "";
  const hasZero = y0 <= 0 && y1 >= 0, zTop = sy(0);
  const vfx = `vector-effect="non-scaling-stroke"`;
  const ticks = wiTicks(y0, y1, dom.step);
  const grid = ticks.map(t => `<line x1="0" x2="100" y1="${sy(t).toFixed(2)}" y2="${sy(t).toFixed(2)}" class="wi-grid" ${vfx}/>`).join("");
  const zline = hasZero ? `<line x1="0" y1="${zTop.toFixed(2)}" x2="100" y2="${zTop.toFixed(2)}" class="wi-zero" ${vfx}/>` : "";
  const rp = real.length ? `<path d="${path(real)}" class="wi-lr" fill="none" ${vfx}/>` : "";
  const wp = whatif.length ? `<path d="${path(whatif)}" class="wi-lw" fill="none" ${vfx}/>` : "";
  const ylabs = ticks.map(t => `<span class="wi-yl" style="top:${sy(t).toFixed(2)}%">${esc(wiR(t))}</span>`).join("");
  WI._plot = {whatif, real, meta: meta || [], x0, x1, y0, y1};
  return `<div class="wi-plot" data-wiplot>
    <div class="wi-yax">${ylabs}</div>
    <svg class="wi-svg" viewBox="0 0 100 100" preserveAspectRatio="none" role="img"
      aria-label="Running result in R, what if versus real">${grid}${zline}${rp}${wp}</svg>
    <div class="wi-overlay"><div class="wi-cx" hidden><span class="wi-cxline"></span>
      <span class="wi-cxdot wi-cxw" hidden></span><span class="wi-cxdot wi-cxr" hidden></span></div></div>
    <div class="wi-read" role="status" hidden></div>
    <div class="wi-xax"><span>${esc(wiDay(x0))}</span><span>${esc(wiDay(x1))}</span></div>
  </div>`;
}

// ---- hover tracking on the running-result chart (mouse and touch) ----
function wiHideCross(){
  if (typeof document === "undefined") return;
  document.querySelectorAll(".wi-cx,.wi-read").forEach(el => { el.hidden = true; });
}
function wiHover(e){
  const plot = e.target && e.target.closest ? e.target.closest(".wi-plot") : null;
  if (!plot){ wiHideCross(); return; }
  const P = WI._plot; if (!P) return;
  const svg = plot.querySelector(".wi-svg"); if (!svg) return;
  const rect = svg.getBoundingClientRect();
  if (!rect.width) return;
  let frac = (e.clientX - rect.left) / rect.width;
  frac = Math.max(0, Math.min(1, frac));
  const dataX = P.x0 + frac * (P.x1 - P.x0);
  const base = P.whatif.length ? P.whatif : P.real;
  if (!base.length){ wiHideCross(); return; }
  let bi = 0, bd = Infinity;
  base.forEach((p, i) => { const d = Math.abs(p[0] - dataX); if (d < bd){ bd = d; bi = i; } });
  const bx = base[bi][0];
  const wVal = wiStepAt(P.whatif, bx), rVal = wiStepAt(P.real, bx);
  const sx = v => P.x1 === P.x0 ? 50 : (v - P.x0) / (P.x1 - P.x0) * 100;
  const sy = v => P.y1 === P.y0 ? 50 : 100 - (v - P.y0) / (P.y1 - P.y0) * 100;
  const cx = plot.querySelector(".wi-cx"), line = cx.querySelector(".wi-cxline");
  const wd = cx.querySelector(".wi-cxw"), rd = cx.querySelector(".wi-cxr");
  cx.hidden = false; line.style.left = sx(bx).toFixed(2) + "%";
  if (wVal != null){ wd.hidden = false; wd.style.left = sx(bx).toFixed(2) + "%"; wd.style.top = sy(wVal).toFixed(2) + "%"; } else wd.hidden = true;
  if (rVal != null){ rd.hidden = false; rd.style.left = sx(bx).toFixed(2) + "%"; rd.style.top = sy(rVal).toFixed(2) + "%"; } else rd.hidden = true;
  const m = P.whatif.length ? (P.meta[bi] || null) : null;
  const read = plot.querySelector(".wi-read");
  read.hidden = false;
  read.innerHTML = `<div class="wi-rd-dt">${esc(wiDay(bx))}</div>`
    + (wVal != null ? `<div class="wi-rd-l"><span class="wi-dot wi-dw"></span>what if <b class="${wiTone(wVal)}">${esc(wiR(wVal, true))}</b></div>` : "")
    + (rVal != null ? `<div class="wi-rd-l"><span class="wi-dot wi-dr"></span>real <b class="${wiTone(rVal)}">${esc(wiR(rVal, true))}</b></div>` : "")
    + (m ? `<div class="wi-rd-s">${esc(m.strategy || "")} <span class="mut">${esc(wiShort(m.symbol || ""))}</span></div>
      <div class="wi-rd-s2"><span class="${wiTone(m.r)}">${esc(wiR(m.r, true))}</span> <span class="mut">${esc(WI_ENDED[m.ended] || m.ended || "")}</span></div>` : "");
  const pr = plot.getBoundingClientRect();
  let rx = e.clientX - pr.left + 14;
  const rw = read.offsetWidth;
  if (rx + rw > pr.width - 4) rx = e.clientX - pr.left - rw - 14;
  read.style.left = Math.max(2, rx) + "px";
}
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("pointermove", wiHover, {passive: true});
  document.addEventListener("pointerdown", wiHover, {passive: true});
  document.addEventListener("pointerleave", e => { if (e.target && e.target.closest && e.target.closest(".wi-plot")) wiHideCross(); }, true);
  document.addEventListener("pointercancel", wiHideCross, true);
}

function wiHonesty(data){
  const a = data.all_at_once || {};
  if (!a.trades) return "";
  const several = a.accounts > 1, unjudged = (a.accounts_not_judged || []).map(esc).join(", ");
  const noFloor = (a.accounts_without_floor || []).map(esc).join(", ");
  let floor;
  if (a.floor_known){
    // the worst-case low in dollars against the floor, so "(worst case)" can be understood:
    // e.g. "-$905 of $1,500". worst_case_low_usd is already negative; fall back to the drop.
    const low = a.worst_case_low_usd != null ? a.worst_case_low_usd
      : (a.worst_drawdown_usd != null ? -a.worst_drawdown_usd : null);
    const amt = (low != null && a.floor_usd != null)
      ? `<span class="wi-floornum">${low >= 0 ? `never below your start, limit ${fmtUsd(a.floor_usd, 0)}`
        : `${fmtUsd(low, 0)} of ${fmtUsd(a.floor_usd, 0)}`}</span>` : "";
    floor = (a.floor_breached
      ? `<span class="wi-flag down">would breach your loss floor${several && (a.accounts_breached || []).length
        ? " on " + a.accounts_breached.map(esc).join(", ") : ""} (worst case)</span>`
      : `<span class="wi-flag up">inside your loss floor (worst case)</span>`) + amt
      + (unjudged ? `<span class="wi-floornum">not judged: ${unjudged}</span>` : "");
  } else {
    floor = `<span class="wi-flag mut">${a.floor_usd == null
      ? "no loss floor set" : several && noFloor && !unjudged ? "no loss floor set for " + noFloor : `cannot be judged${several && unjudged ? " for " + unjudged : ""}: no real trade ${
        several ? "there " : ""}to size it by`}</span>`;
  }
  const slots = (data.extra_slots && data.extra_slots.rows || []).map(r => {
    const lab = r.baseline ? `Your current max (${r.limit})` : `+${r.extra} slot${r.extra === 1 ? "" : "s"} (max ${r.limit})`;
    return `<div class="wi-slot${r.baseline ? " wi-slot-base" : ""}"><span class="k">${lab}</span>
      <span class="v">${r.taken} taken</span>
      <span class="v ${wiTone(r.net_r)}">${wiR(r.net_r, true)}</span></div>`;
  }).join("");
  const base = data.extra_slots ? data.extra_slots.max_open_positions : null;
  const earlier = (data.extra_slots && data.extra_slots.earlier_limits) || [];
  const openLine = (a.open_now || a.real_open)
    ? `<div class="wi-n"><span class="k">Open now</span><span class="v mut">${
        a.open_now} what if, ${a.real_open} real</span></div>` : "";
  const worstLine = a.floor_known && a.worst_case_open
    ? `<div class="wi-n" title="Real and what-if trades open together when it would have been worst">
        <span class="k">At the worst moment${several && a.worst_case_connection ? ", " + esc(a.worst_case_connection) : ""}</span><span class="v mut">${a.worst_case_open} open, ${
        fmtUsd(a.worst_case_stop_usd, 0)} at their stops</span></div>` : "";
  const out = a.floor_known && a.not_counted
    ? `${a.not_counted} trade${a.not_counted === 1 ? "" : "s"} with no known price or risk ${
        a.not_counted === 1 ? "is" : "are"} not in the worst case. ` : "";
  return `<div class="wi-honest">
    <div class="wi-hh">If you had taken every one, on top of your real trades</div>
    <div class="wi-hgrid">
      <div class="wi-n"><span class="k">Most what-if open at once</span><span class="v">${a.max_concurrent}</span></div>
      <div class="wi-n"><span class="k">Worst running drop</span><span class="v down">${wiLoss(a.worst_drawdown_r)}</span></div>
      <div class="wi-n"><span class="k">Loss floor</span><span class="v">${floor}</span></div>
      ${worstLine}
      ${openLine}
      ${data.open_stop ? `<div class="wi-n" title="${esc(data.open_stop.says || "")}"><span class="k">Cost of stops at the US open</span><span class="v">${
        data.open_stop.r ? wiLoss(data.open_stop.r) : "0 R"}</span>${data.open_stop.not_charged ? `<span class="wi-floornum">${data.open_stop.not_charged} older not charged</span>` : ""}</div>` : ""}
    </div>
    ${slots ? `<div class="wi-slots"><div class="wi-sl-h">With more slots${base != null
        ? ` (your max is ${base})` : ""}</div>${slots}${earlier.length ? `<div class="wi-est">Your max was ${earlier.map(esc).join(" or ")} for some of these. Extra slots are counted from the max in force then.</div>` : ""}</div>` : ""}
    <div class="wi-est">${out}An estimate from past prices, not advice. These trades could not all have
      been taken, and nothing here suggests changing a limit.</div>
  </div>`;
}

function wiList(rows, state){
  const q = (state.q || "").trim().toLowerCase();
  const strats = Array.from(new Set(rows.map(x => x.strategy))).sort();
  const mkts = Array.from(new Set(rows.map(x => x.symbol))).sort();
  let r = rows;
  if (state.fstrat) r = r.filter(x => x.strategy === state.fstrat);
  if (state.fmkt) r = r.filter(x => x.symbol === state.fmkt);
  if (state.fsince){
    const t = Date.parse(state.fsince + "T00:00:00Z") / 1000;
    if (!isNaN(t)) r = r.filter(x => (x.at || 0) >= t);
  }
  if (q) r = r.filter(x => (x.strategy + " " + x.symbol + " " + (x.reason || "")).toLowerCase().includes(q));
  const opt = (v, cur, label) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(label || v)}</option>`;
  const filters = `<div class="wi-filters">
    <select class="wi-sel" data-wifstrat aria-label="filter by strategy">
      ${opt("", state.fstrat, "all strategies")}${strats.map(s => opt(s, state.fstrat)).join("")}</select>
    <select class="wi-sel" data-wifmkt aria-label="filter by market">
      ${opt("", state.fmkt, "all markets")}${mkts.map(s => opt(s, state.fmkt)).join("")}</select>
    <input class="wi-date" type="date" data-wifsince value="${esc(state.fsince || "")}" aria-label="only on or after this date">
    <input class="wi-search" type="search" placeholder="search strategy, market, reason"
      data-wisearch value="${esc(state.q || "")}" aria-label="search the signals"></div>`;
  const head = `<div class="wi-lh"><span>Signals not traded</span>${filters}</div>`;
  if (!r.length) return `<div class="wi-listc">${head}<div class="wi-note">No signals match.</div></div>`;
  const body = r.slice(0, 300).map(x => {
    const ended = WI_ENDED[x.ended] || esc(x.ended || "");
    const est = x.estimated ? ` <span class="wi-est-mk" title="the strategy was removed or changed; judged on stop and target only">estimate</span>` : "";
    const os = x.open_stop_missing ? ` <span class="wi-est-mk" title="saved before a stop at the US open was charged its extra loss, and kept as it was">older</span>`
      : x.open_stop_r ? ` <span class="wi-est-mk" title="the stop was hit as the US market opened: ${esc(String(x.open_stop_r))} R more than planned">US open</span>` : "";
    const res = x.r == null ? "" : wiR(x.r, true);   // unclear / no result: leave blank, not 0 R
    return `<div class="wi-row">
      <span class="wi-c-t">${esc(wiDT(x.at))}</span>
      <span class="wi-c-s">${esc(x.strategy)} <span class="mut">${esc(wiShort(x.symbol))}</span></span>
      <span class="wi-c-side ${x.side === "long" ? "up" : "down"}">${esc(x.side)}</span>
      <span class="wi-c-px wi-c-en" title="Entry">${wiPx(x.entry)}</span>
      <span class="wi-c-px wi-c-st down" title="Stop">${wiPx(x.stop)}</span>
      <span class="wi-c-px wi-c-tg up" title="Target">${wiPx(x.target)}</span>
      <span class="wi-c-r">${esc(x.reason || "")}</span>
      <span class="wi-c-end">${ended}${est}${os}</span>
      <span class="wi-c-res ${wiTone(x.r)}" title="${esc(R_HOVER)}">${res}</span>
    </div>`;
  }).join("");
  return `<div class="wi-listc">${head}<div class="wi-rows">${body}</div></div>`;
}

function wiFootnote(data){
  return `<div class="wi-foot">${esc(data.disclaimer || "")}</div>`;
}

// A price by the one number rule (2/3 significant decimals), with the full value on hover when
// rounding hides digits. null prices read "n/a".
function wiPx(v){ return (v == null || isNaN(v)) ? "n/a" : numHTML(Number(v)); }
// the app's own date-and-time read, like "23 Dec, 09:00" (UTC, so a screenshot is stable).
function wiDT(ts){
  if (!ts) return "";
  try {
    const d = new Date(ts * 1000), p = n => (n < 10 ? "0" : "") + n;
    return `${wiDay(ts)}, ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
  } catch (e){ return ""; }
}
// the market without its quote suffix, as the rest of the app shows it (ZEPHUSDT -> ZEPH).
function wiShort(s){ return String(s || "").replace(/(USDT|USDC|USD|PERP)$/i, "") || String(s || ""); }

// a compact line for the Desk control bar: "N signals not traded: +X R". Clicking it opens the
// What-if view (via the shared Real | Paper | What if toggle). The first Desk render kicks one
// background load so the chip can appear; after that it reads the cached payload, never polling.
let wiKicked = false;
export function whatifChip(data){
  // the page was last on an ended account, or on all of them: ask again for the ones trading now
  if (data && data === WI.data && WI._acct && WI._acct !== "current"){ ensureWhatif(); return ""; }
  if (!wiKicked && !data && typeof ensureWhatif === "function"){ wiKicked = true; ensureWhatif(); }
  const h = (data && data.headline) || {};
  if (!h.signals) return "";
  const tone = h.verdict === "about even" ? "flat" : wiTone(h.net_r);
  return `<a class="wi-chip" href="#whatif" title="see what they would have made or lost, on its own page">
    ${h.signals} signal${h.signals === 1 ? "" : "s"} not traded:
    <span class="${tone}">${wiR(h.net_r, true)}</span></a>`;
}

// ---- the What-if page: the same section with a top bar (venue menu + the Real | Paper | What if
// switch, What if selected) and a wide, two-column layout. paintWhatif() fills #v-whatif. ----

export function whatifPage(data, state){
  state = state || WI;
  let bar = "";
  try { bar = gvBar(); } catch (e){ /* venue menu not ready */ }
  // item 2: the Real | Paper | What if switch is removed from the What if PAGE (approved for this page
  // only). The venue and account menus stay alone in the bar, as on the Overview.
  let menu = "";
  try { menu = acctBar(DV.gv === "all" ? null : [DV.gv]); } catch (e){ /* accounts not ready */ }
  const top = `<div class="d3-bar"><span class="d3-meta"></span>
    <div class="d3-topctl">${bar}${menu}</div></div>`;
  let inner;
  if (state.err) inner = wiNote("Could not load the what-if view: " + esc(state.err));
  else if (!data && state.loading) inner = wiNote("Working out what if ...");
  else if (!data) inner = wiNote("Working out what if ...");
  else {
    const h = data.headline || {};
    if (!h.signals) inner = wiEmpty(h, data) + wiParked(data.parked_ideas);
    else inner = wiHeadline(h, data)
      + `<div class="wi-cols">${wiRuleTable(data.by_rule || [], state.rule)}${wiCurveCard(data)}</div>`
      + wiHonesty(data)
      + wiList(data.signals || [], state)
      + wiParked(data.parked_ideas)
      + wiFootnote(data);
  }
  return `<div class="pagepad wi-page">${top}<div id="wi-root" class="wi" aria-label="What if">${inner}</div>${
    typeof paperAccountsSection === "function" ? paperAccountsSection(PA.data) : ""}</div>`;
}

// fill the #v-whatif container: install the handlers once, load the report for the current scope
// and rule (a no-op when already loaded), then paint. ensureWhatif re-renders on completion.
export function paintWhatif(){
  wireWhatif();
  // the page can be opened by a direct link, before the Overview loaded the paper tracks; load
  // them here too so the Real | Paper | What if switch offers Paper when a paper track exists.
  try { if (D && D.paper === null && typeof loadPaper === "function") loadPaper(); } catch (e){ /* desk not ready */ }
  ensureWhatif();
  ensurePaperAccounts();
  const el = typeof document !== "undefined" ? document.getElementById("v-whatif") : null;
  if (el) setHTML(el, whatifPage(WI.data, WI));   // only when it changed: an open list or a pointer on a chart stays
}
