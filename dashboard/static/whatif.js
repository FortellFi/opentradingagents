// The "What if" view on the Overview: how the signals that were NOT traded would have ended.
// Reads /api/whatif (read-only; the server fills a price cache in the background) and paints
// the headline, the by-rule table, the signal list, a running-R curve against the real
// account, and the honest "if you had taken every one" block. Every string put in HTML is
// escaped. Top-level names are unique (wi*/WI) so the render test can inline this in one scope.
import {esc, numHTML, joinParts, PART_SEP} from "./util.js";
import {fmtUsd, fmtUsdS, info, now, render} from "./state.js";
import {getJSON, writeHash} from "./app.js";
import {DV, gvBar} from "./desk-v3.js";
import {D, loadPaper} from "./desk.js";
import {acctBar, acctScope} from "./accounts.js";

// module state: the last payload, the load flag, the active rule filter and the list filters.
export const WI = {data: null, loading: false, err: null, rule: null, q: "",
  fstrat: "", fmkt: "", fsince: "", scope: null, _plot: null};

// Paper accounts (pretend money) shown below the What-if view. Its own payload from
// /api/paper-account (read-only files; a background thread recomputes them). _plots holds one
// chart's data per account so several charts can share one hover handler.
export const PA = {data: null, loading: false, err: null, _at: 0, _plots: {}};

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
  const scope = wiScope(), acct = acctScope();   // and the account in view (the Account menu)
  if (!force && WI.data && WI.scope === scope && WI._rule === WI.rule && WI._acct === acct) return;
  WI.loading = true; WI.err = null; WI.scope = scope; WI._rule = WI.rule; WI._acct = acct;
  try {
    const qs = [];
    if (scope) qs.push("connection=" + encodeURIComponent(scope));
    if (acct && acct !== "current") qs.push("account=" + encodeURIComponent(acct));
    if (WI.rule) qs.push("rule=" + encodeURIComponent(WI.rule));
    WI.data = await getJSON("/api/whatif" + (qs.length ? "?" + qs.join("&") : ""));
  } catch (e){ WI.err = e.message || "could not load"; WI.data = null; }
  WI.loading = false;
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

// a short date like "12 Dec" from epoch seconds.
function wiDay(ts){
  if (!ts) return "";
  try {
    const d = new Date(ts * 1000);
    return d.getUTCDate() + " " + ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct",
      "Nov","Dec"][d.getUTCMonth()];
  } catch (e){ return ""; }
}

function wiHeadline(h, data, toggle){
  const sayRaw = (data.says && data.says[0]) ? String(data.says[0]) : "";
  const p = data.period || {};
  const period = p.from ? `<span class="wi-period">since ${esc(wiDay(p.from))}</span>` : "";
  const num = (k, lab, v, tone, title) =>
    `<div class="wi-n"${title ? ` title="${esc(title)}"` : ""}><span class="k">${lab}</span><span class="v ${tone || ""}">${v}</span></div>`;
  const usd = h.net_usd == null ? "n/a" : fmtUsdS(h.net_usd, 2);
  const resTone = h.verdict === "about even" ? "flat" : wiTone(h.net_r);
  const nums =
    num("result", "Result", wiR(h.net_r, true), resTone, R_HOVER) +
    num("usd", "In dollars", usd, resTone) +
    num("w", "Wins", h.wins, "up") +
    num("l", "Losses", h.losses, "down") +
    num("o", "Still open", h.open, "mut") +
    num("u", "Unclear", h.unclear, "mut");
  const catch_ = h.catching_up ? `<span class="wi-catch">${h.catching_up} catching up on prices</span>` : "";
  // item 2: the six numbers stay; the long sentence and the "R is ..." explanation move behind a small
  // info button next to the title, so the card reads at a glance.
  const riskLine = `R is the result divided by what each trade risked (${R_HOVER}). Dollars are at ${
    h.risk_label || "your current risk per trade"}${h.risk_per_trade_usd != null ? " (" + fmtUsd(h.risk_per_trade_usd, 2) + ")" : ""}.`;
  const explain = [sayRaw, riskLine].filter(Boolean).join("  ");
  const infoBtn = info(explain, "What these numbers mean");
  return `<div class="wi-hero">
    <div class="wi-herohd"><span class="wi-ttl">What if you had taken them</span>${infoBtn}${period}${catch_}${toggle || ""}</div>
    <div class="wi-nums">${nums}</div>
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
  let floor;
  if (a.floor_known){
    // the worst-case low in dollars against the floor, so "(worst case)" can be understood:
    // e.g. "-$905 of $1,500". worst_case_low_usd is already negative; fall back to the drop.
    const low = a.worst_case_low_usd != null ? a.worst_case_low_usd
      : (a.worst_drawdown_usd != null ? -a.worst_drawdown_usd : null);
    const amt = (low != null && a.floor_usd != null)
      ? `<span class="wi-floornum">${fmtUsd(low, 0)} of ${fmtUsd(a.floor_usd, 0)}</span>` : "";
    floor = (a.floor_breached
      ? `<span class="wi-flag down">would breach your loss floor (worst case)</span>`
      : `<span class="wi-flag up">inside your loss floor (worst case)</span>`) + amt;
  } else {
    floor = `<span class="wi-flag mut">${a.floor_usd == null
      ? "no loss floor set" : "balance before this period not known"}</span>`;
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
    ? `<div class="wi-n"><span class="k">Open now, worst case at stops</span><span class="v mut">${
        a.open_now} what if, ${a.real_open} real</span></div>` : "";
  return `<div class="wi-honest">
    <div class="wi-hh">If you had taken every one, on top of your real trades</div>
    <div class="wi-hgrid">
      <div class="wi-n"><span class="k">Most what-if open at once</span><span class="v">${a.max_concurrent}</span></div>
      <div class="wi-n"><span class="k">Worst running drop</span><span class="v down">${wiLoss(a.worst_drawdown_r)}</span></div>
      <div class="wi-n"><span class="k">Loss floor</span><span class="v">${floor}</span></div>
      ${openLine}
    </div>
    ${slots ? `<div class="wi-slots"><div class="wi-sl-h">With more slots${base != null
        ? ` (your max is ${base})` : ""}</div>${slots}${earlier.length ? `<div class="wi-est">Your max was ${earlier.map(esc).join(" or ")} for some of these. Extra slots are counted from the max in force then.</div>` : ""}</div>` : ""}
    <div class="wi-est">An estimate from past prices, not advice. These trades could not all have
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
    const res = x.r == null ? "" : wiR(x.r, true);   // unclear / no result: leave blank, not 0 R
    return `<div class="wi-row">
      <span class="wi-c-t">${esc(wiDT(x.at))}</span>
      <span class="wi-c-s">${esc(x.strategy)} <span class="mut">${esc(wiShort(x.symbol))}</span></span>
      <span class="wi-c-side ${x.side === "long" ? "up" : "down"}">${esc(x.side)}</span>
      <span class="wi-c-px wi-c-en" title="Entry">${wiPx(x.entry)}</span>
      <span class="wi-c-px wi-c-st down" title="Stop">${wiPx(x.stop)}</span>
      <span class="wi-c-px wi-c-tg up" title="Target">${wiPx(x.target)}</span>
      <span class="wi-c-r">${esc(x.reason || "")}</span>
      <span class="wi-c-end">${ended}${est}</span>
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
  // only). The venue menu stays alone in the bar, as on the Overview; the way to Real/Paper is the
  // Overview page's own switch. The switch stays on the Overview card and on Positions.
  const top = `<div class="d3-bar"><span class="d3-meta"></span>
    <div class="d3-topctl">${bar}${acctBar()}</div></div>`;
  let inner;
  if (state.err) inner = wiNote("Could not load the what-if view: " + esc(state.err));
  else if (!data && state.loading) inner = wiNote("Working out what if ...");
  else if (!data) inner = wiNote("Working out what if ...");
  else {
    const h = data.headline || {};
    if (!h.signals) inner = wiEmpty(h);
    else inner = wiHeadline(h, data)
      + `<div class="wi-cols">${wiRuleTable(data.by_rule || [], state.rule)}${wiCurveCard(data)}</div>`
      + wiHonesty(data)
      + wiList(data.signals || [], state)
      + wiFootnote(data);
  }
  // The Paper accounts section is appended BELOW the whole What-if view and shows whatever the
  // What-if state is (loading, error, empty or full), so everything above it stays unchanged.
  return `<div class="pagepad wi-page">${top}<div id="wi-root" class="wi" aria-label="What if">${inner}</div>
    ${paperAccountsSection(PA.data, PA)}</div>`;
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
  // The paper strategy lab lives on the Desk Paper step. What-if shows only a one-line link to it
  // (paperLabLink), from PA.data.groups, and does not fetch or refresh the group here.
  const el = typeof document !== "undefined" ? document.getElementById("v-whatif") : null;
  if (el) el.innerHTML = whatifPage(WI.data, WI);
}

// ============================= Paper accounts (pretend money) =============================
// A section below the What-if view: a few shared paper accounts shown as big side-by-side cards,
// then the replay table. The page reads /api/paper-account, which only reads saved files; nothing
// here sends an order or touches the real account, Positions or Activity. A second kind of entry
// (one run of many solo accounts) will slot in between the cards and the replays as its own block,
// so the cards and the replays are each built on their own and composed in paperAccountsSection.

// Fetch the paper-account payload. Called from paintWhatif; refetches at most every 20s so an open
// page picks up a background refresh without polling. Read-only and cheap (the server reads files).
export async function ensurePaperAccounts(force){
  const stale = !PA._at || (now() - PA._at) > 20000;
  if (PA.loading || (!force && !stale)) return;
  PA.loading = true;
  try { PA.data = await getJSON("/api/paper-account"); PA.err = null; }
  catch (e){ if (!PA.data) PA.err = e.message || "could not load"; }
  PA._at = now(); PA.loading = false;
  render();
}

// epoch-millisecond date/time reads (the account files are in ms; wiDay/wiDT take seconds).
function paDay(ms){ return wiDay(Math.floor((ms || 0) / 1000)); }
function paDT(ms){ return wiDT(Math.floor((ms || 0) / 1000)); }
const PA_STATUS = {running: ["Running", "flat"], passed: ["Passed", "up"], failed: ["Failed", "down"]};
const PA_WHY = {max_loss: " at the max loss limit", daily_loss: " at the daily loss limit",
  profit_target: " at the profit target"};
const PA_SKIP = "A signal is skipped when it will not fit the account: no stop, the shared margin "
  + "is full, the position limit is reached, or it is under the venue minimum.";
// Plain words for a trade's exit reason. Reuses the What-if map and adds the paper-account ones.
const PA_REASON = Object.assign({}, WI_ENDED,
  {signal: "signal flip", breach: "limit breach", passed: "target reached"});
function paReason(r){ return r ? (PA_REASON[r] || String(r).replace(/_/g, " ")) : ""; }
// The market a leg trades, read from its "strategy:MARKET" label for the trade list.
function paMarket(leg){ const s = String(leg || ""); const i = s.lastIndexOf(":"); return i < 0 ? s : s.slice(i + 1); }

export function paperAccountsSection(data, state){
  state = state || PA;
  const accts = (data && data.accounts) || [];
  const replays = (data && data.replays) || [];
  let body;
  if (state.err && !data) body = `<div class="wi-note">Could not load the paper accounts: ${esc(state.err)}</div>`;
  else if (!data && state.loading) body = `<div class="wi-note">Loading the paper accounts ...</div>`;
  else if (!accts.length && !replays.length && !((data && data.groups) || []).length) body = paEmpty();
  else body = (accts.length ? `<div class="pa-cards">${accts.map(paCard).join("")}</div>` : "")
    + paReplays(replays)
    // the paper strategy lab lives on the Desk Paper step; here, only a one-line link to it
    + paperLabLink(data);
  const updated = (data && data.refreshed_at)
    ? `<span class="pa-updated">updated ${esc(paDT(data.refreshed_at))} UTC</span>` : "";
  const note = info("Paper accounts are pretend money. Each one replays your strategies on past "
    + "prices under a set of account rules. No order is ever sent, and none of this is added to your "
    + "real account, Positions or Activity.", "About paper accounts");
  return `<section class="pa" aria-label="Paper accounts">
    <div class="pa-head"><span class="pa-ttl">Paper accounts</span>${note}
      <span class="pa-tag">pretend money</span>${updated}</div>
    ${body}
  </section>`;
}

function paEmpty(){
  return `<div class="pa-empty"><div class="pa-empty-t">No paper accounts yet</div>
    <div class="pa-empty-l">A paper account replays your strategies on past prices under a set of
      account rules, to see what if. It is pretend money and sends no order. Start one from the
      command line with <code>paper-account start</code>.</div></div>`;
}

function paCard(a){
  const [word, tone] = PA_STATUS[a.status] || ["Running", "flat"];
  const why = (a.status !== "running" && PA_WHY[a.reason]) ? PA_WHY[a.reason] : "";
  const started = a.as_of != null && a.start_ts != null && a.as_of >= a.start_ts;
  const start = a.start_balance, profit = (a.final_equity != null && start != null) ? a.final_equity - start : null;
  const rules = a.rules || "rule set";
  const legsHtml = (a.legs || []).map(l =>
    `<span class="pa-leg">${esc(l.strategy)} <span class="mut">${esc(wiShort(l.symbol))}</span></span>`).join("");
  return `<article class="pa-card">
    <header class="pa-top">
      <div class="pa-name"><span class="pa-rules">${esc(rules)}</span>
        <span class="pa-id">${esc(a.id || "")}</span></div>
      <span class="pa-status tone-${tone}">${esc(word)}${esc(why)}</span>
    </header>
    <div class="pa-legs">${legsHtml}</div>
    <div class="pa-vals">
      <div class="pa-n"><span class="k">Value</span><span class="v">${a.final_equity == null ? "n/a" : fmtUsd(a.final_equity, 2)}</span></div>
      <div class="pa-n"><span class="k">Profit</span><span class="v tone-${wiTone(profit)}">${
        profit == null ? "n/a" : fmtUsdS(profit, 2)}${a.return_pct != null ? ` <span class="pa-sub">(${paPct(a.return_pct)})</span>` : ""}</span></div>
    </div>
    ${started ? paProgress(a) : `<div class="pa-wait">Starts at the next bar open (${esc(a.start || "")} UTC). Paper only.</div>`}
    ${started ? (a.status === "running" ? paRooms(a) : paEnded(a)) : ""}
    ${paChart(a)}
    <div class="pa-grid">
      ${paStat("Days", a.days == null ? "n/a" : numHTML(a.days))}
      ${paStat("Trades", a.trades == null ? "0" : String(a.trades))}
      ${paStat("Wins", (a.wins == null ? 0 : a.wins) + " / " + (a.trades == null ? 0 : a.trades))}
      ${paStat("Fees", fmtUsd((a.fees_usd || 0) + (a.funding_usd || 0), 2), "Trading fees " + fmtUsd(a.fees_usd || 0, 2) + " plus funding " + fmtUsd(a.funding_usd || 0, 2) + ".")}
      ${paStat("Most open", a.max_open == null ? "0" : String(a.max_open))}
      ${paStat("Worst drop", a.worst_drop_pct == null ? "n/a" : (Math.round(Math.abs(a.worst_drop_pct) * 100) / 100) + "%")}
    </div>
    ${paOpen(a.open_positions || [])}
    ${paSkipped(a.skipped || {})}
    ${paTrades(a.trade_list || [])}
  </article>`;
}

// A short closing line for an account that is no longer trading, in place of the room-to-limit
// values (which would read as if it were still live). No negative "room" is ever shown.
function paEnded(a){
  if (a.status === "failed"){
    const w = a.reason === "daily_loss" ? "Daily loss limit reached" : "Loss limit reached";
    return `<div class="pa-ended tone-down">${w}</div>`;
  }
  if (a.status === "passed") return `<div class="pa-ended tone-up">Profit target reached</div>`;
  return "";
}

function paStat(k, v, tip){
  return `<div class="pa-s"><span class="k">${esc(k)}${tip ? info(tip, k) : ""}</span><span class="v">${v}</span></div>`;
}
function paPct(v){ return (v == null || isNaN(v)) ? "n/a" : (v > 0 ? "+" : "") + (Math.round(v * 100) / 100) + "%"; }

// The progress line: the loss limit on the left, the start in the middle, the target on the right,
// with the account's value marked along it. Positions are a share of the span from limit to target.
function paProgress(a){
  const floor = a.floors ? a.floors.max_loss : null, target = a.target_equity, start = a.start_balance;
  if (floor == null || target == null || start == null || target <= floor) return "";
  const at = v => Math.max(0, Math.min(100, (v - floor) / (target - floor) * 100));
  const cur = a.final_equity == null ? start : a.final_equity;
  const tone = wiTone(cur - start);
  const tip = info("The account passes at the target and ends at the loss limit. The mark is its "
    + "value now. For a trailing limit this shows where the limit has risen to.", "Progress");
  return `<div class="pa-prog">
    <div class="pa-prog-h"><span>Loss limit to target</span>${tip}</div>
    <div class="pa-track">
      <div class="pa-fill tone-${tone}" style="width:${at(cur).toFixed(1)}%"></div>
      <span class="pa-tick pa-start" style="left:${at(start).toFixed(1)}%" title="Start ${fmtUsd(start, 0)}"></span>
      <span class="pa-mark tone-${tone}" style="left:${at(cur).toFixed(1)}%" title="Now ${fmtUsd(cur, 2)}"></span>
    </div>
    <div class="pa-ends"><span class="tone-down">${fmtUsd(floor, 0)}</span>
      <span class="mut">start ${fmtUsd(start, 0)}</span>
      <span class="tone-up">${fmtUsd(target, 0)}</span></div>
  </div>`;
}

function paRooms(a){
  const f = a.floors || {};
  const total = (a.final_equity != null && f.max_loss != null) ? a.final_equity - f.max_loss : null;
  const daily = (a.final_equity != null && f.daily_loss != null) ? a.final_equity - f.daily_loss : null;
  return `<div class="pa-rooms">
    <div class="pa-n"><span class="k">Room to loss limit</span><span class="v tone-${wiTone(total)}">${
      total == null ? "n/a" : fmtUsd(total, 2)}</span></div>
    <div class="pa-n"><span class="k">Room to today's limit</span><span class="v tone-${wiTone(daily)}">${
      daily == null ? "no daily limit" : fmtUsd(daily, 2)}</span></div>
  </div>`;
}

function paOpen(rows){
  if (!rows.length) return "";
  const body = rows.map(p => `<div class="pa-op">
    <span class="pa-op-s">${esc(p.leg || "")}</span>
    <span class="tone-${p.side === "long" ? "up" : "down"}">${esc(p.side || "")}</span>
    <span class="mut" title="entry">${wiPx(p.entry)}</span>
    <span class="tone-${wiTone(p.unrealized)}" title="unrealised">${p.unrealized == null ? "" : fmtUsdS(p.unrealized, 2)}</span>
  </div>`).join("");
  return `<details class="pa-det"><summary>Open now (${rows.length})</summary>
    <div class="pa-oplist">${body}</div></details>`;
}

function paSkipped(skipped){
  const keys = Object.keys(skipped || {});
  if (!keys.length) return "";
  const chips = keys.map(k => `<span class="pa-chip">${esc(k)} <b>${skipped[k]}</b></span>`).join("");
  return `<div class="pa-skip"><span class="pa-skip-h">Skipped entries${info(PA_SKIP, "Skipped entries")}</span>
    <div class="pa-chips">${chips}</div></div>`;
}

// The closed trades, each showing market, side, entry, exit, reason and profit under column names
// at both widths (a labelled grid; the header is hidden and each cell shows its own label when the
// card is narrow). Closed by default so cards of uneven height do not leave gaps.
function paTrades(rows){
  if (!rows.length) return `<div class="pa-notrades">No trades yet. Paper.</div>`;
  const head = `<div class="pa-tr pa-tr-head">
    <span class="pa-tc">Market</span><span class="pa-tc">Side</span><span class="pa-tc">Entry</span>
    <span class="pa-tc">Exit</span><span class="pa-tc">Reason</span><span class="pa-tc pa-tc-pnl">P&amp;L</span></div>`;
  const body = rows.slice(0, 200).map(t => `<div class="pa-tr">
    <span class="pa-tc" data-k="Market" title="${esc(t.leg || "")}">${esc(paMarket(t.leg))}</span>
    <span class="pa-tc tone-${t.side === "long" ? "up" : "down"}" data-k="Side">${esc(t.side || "")}</span>
    <span class="pa-tc" data-k="Entry">${wiPx(t.entry)}</span>
    <span class="pa-tc" data-k="Exit">${wiPx(t.exit)}</span>
    <span class="pa-tc" data-k="Reason" title="${esc(paReason(t.exit_reason))}">${esc(paReason(t.exit_reason))}</span>
    <span class="pa-tc pa-tc-pnl tone-${wiTone(t.pnl)}" data-k="P&amp;L">${t.pnl == null ? "" : fmtUsdS(t.pnl, 2)}</span>
  </div>`).join("");
  return `<details class="pa-det"><summary>Trades (${rows.length})</summary>
    <div class="pa-trlist">${head}${body}</div></details>`;
}

// The equity chart: the account's equity over time, with the target line (up) and the loss-limit
// line (down) across it, and a pointer hover that reads the date and equity. The same lines and
// axis values sit in HTML around the scaled SVG so no text is stretched (as the What-if chart does).
function paChart(a){
  const curve = (a.curve || []).filter(p => Array.isArray(p) && p.length >= 2);
  const id = a.id || "acct";
  if (curve.length < 2){ delete PA._plots[id]; return `<div class="pa-chart pa-note">No equity points yet.</div>`; }
  const target = a.target_equity, floor = a.floors ? a.floors.max_loss : null, start = a.start_balance;
  const refs = [target, floor, start].filter(v => v != null);
  const ys = curve.map(p => p[1]).concat(refs);
  const xs = curve.map(p => p[0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (hi === lo){ hi = lo + 1; }
  const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
  const sx = t => x1 === x0 ? 50 : (t - x0) / (x1 - x0) * 100;
  const sy = v => hi === lo ? 50 : 100 - (v - lo) / (hi - lo) * 100;
  const vfx = `vector-effect="non-scaling-stroke"`;
  const line = (v, cls) => v == null ? "" : `<line x1="0" x2="100" y1="${sy(v).toFixed(2)}" y2="${sy(v).toFixed(2)}" class="${cls}" ${vfx}/>`;
  const path = "M" + curve.map(p => sx(p[0]).toFixed(2) + "," + sy(p[1]).toFixed(2)).join(" L");
  const ylab = (v, cls, lab) => v == null ? "" :
    `<span class="pa-yl ${cls}" style="top:${sy(v).toFixed(2)}%">${esc(fmtUsd(v, 0))}<span class="pa-yk">${lab}</span></span>`;
  PA._plots[id] = {curve, x0, x1, lo, hi};
  return `<div class="pa-chart"><div class="pa-ch-h"><span>Equity</span>
      <span class="pa-cleg"><span class="pa-dot pa-de"></span>equity
        <span class="pa-dot pa-dt"></span>target <span class="pa-dot pa-dl"></span>loss limit</span></div>
    <div class="pa-plot" data-paplot data-paid="${esc(id)}">
      <div class="pa-yax">${ylab(target, "tone-up", "target")}${ylab(floor, "tone-down", "limit")}</div>
      <svg class="pa-svg" viewBox="0 0 100 100" preserveAspectRatio="none" role="img"
        aria-label="Paper account equity with target and loss-limit lines">
        ${line(target, "pa-ltar")}${line(floor, "pa-llim")}${line(start, "pa-lstart")}
        <path d="${path}" class="pa-leq" fill="none" ${vfx}/></svg>
      <div class="pa-overlay"><div class="pa-cx" hidden><span class="pa-cxline"></span>
        <span class="pa-cxdot" hidden></span></div></div>
      <div class="pa-read" role="status" hidden></div>
      <div class="pa-xax"><span>${esc(paDay(x0))}</span><span>${esc(paDay(x1))}</span></div>
    </div></div>`;
}

// pointer hover for every paper-account equity chart (several can be on the page at once): the
// chart under the pointer reads its own plot data by id. Mirrors the What-if chart's hover.
function paHideCross(){
  if (typeof document === "undefined") return;
  document.querySelectorAll(".pa-cx,.pa-read").forEach(el => { el.hidden = true; });
}
function paHover(e){
  const plot = e.target && e.target.closest ? e.target.closest(".pa-plot") : null;
  if (!plot){ paHideCross(); return; }
  const P = PA._plots[plot.dataset.paid]; if (!P) return;
  const svg = plot.querySelector(".pa-svg"); if (!svg) return;
  const rect = svg.getBoundingClientRect();
  if (!rect.width) return;
  let frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
  const dataX = P.x0 + frac * (P.x1 - P.x0);
  let bi = 0, bd = Infinity;
  P.curve.forEach((p, i) => { const d = Math.abs(p[0] - dataX); if (d < bd){ bd = d; bi = i; } });
  const bx = P.curve[bi][0], bv = P.curve[bi][1];
  const sx = v => P.x1 === P.x0 ? 50 : (v - P.x0) / (P.x1 - P.x0) * 100;
  const sy = v => P.hi === P.lo ? 50 : 100 - (v - P.lo) / (P.hi - P.lo) * 100;
  const cx = plot.querySelector(".pa-cx"), lineEl = cx.querySelector(".pa-cxline"), dot = cx.querySelector(".pa-cxdot");
  cx.hidden = false; lineEl.style.left = sx(bx).toFixed(2) + "%";
  dot.hidden = false; dot.style.left = sx(bx).toFixed(2) + "%"; dot.style.top = sy(bv).toFixed(2) + "%";
  const read = plot.querySelector(".pa-read");
  read.hidden = false;
  read.innerHTML = `<div class="pa-rd-dt">${esc(paDT(bx))}</div>
    <div class="pa-rd-v">${esc(fmtUsd(bv, 2))}</div>`;
  const pr = plot.getBoundingClientRect();
  let rx = e.clientX - pr.left + 14; const rw = read.offsetWidth;
  if (rx + rw > pr.width - 4) rx = e.clientX - pr.left - rw - 14;
  read.style.left = Math.max(2, rx) + "px";
}
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("pointermove", paHover, {passive: true});
  document.addEventListener("pointerdown", paHover, {passive: true});
  document.addEventListener("pointerleave", e => { if (e.target && e.target.closest && e.target.closest(".pa-plot")) paHideCross(); }, true);
  document.addEventListener("pointercancel", paHideCross, true);
}

// The replay table: for each rule set x risk x fee, how often it passed, failed or was still
// running, median days, and the same pass share with no edge beside it. One caution: the
// strategies were chosen on this same past, so these are hopeful.
function paReplays(reports){
  const rows = [];
  (reports || []).forEach(rep => (rep.results || []).forEach(r => rows.push(r)));
  if (!rows.length) return "";
  const f = v => (v == null || isNaN(v)) ? "n/a" : Math.round(100 * v) + "%";
  const body = rows.map(r => {
    const sh = r.share || {}, ne = r.no_edge || {};
    return `<div class="pa-rr">
      <span class="pa-rr-rules" data-k="Rule set">${esc(r.rules || "")}</span>
      <span data-k="Risk">${r.risk_pct == null ? "" : numHTML(r.risk_pct) + "%"}</span>
      <span data-k="Fee">${r.fee_bps == null ? "" : numHTML(r.fee_bps / 100) + "%"}</span>
      <span class="pa-rr-pfr" data-k="Pass / fail / running"><b class="tone-up">${f(sh.passed)}</b> / <b class="tone-down">${f(sh.failed)}</b> / <b class="mut">${f(sh.running)}</b></span>
      <span data-k="Median days">${(r.median_days && r.median_days.passed != null) ? numHTML(r.median_days.passed) : "n/a"}</span>
      <span class="mut" data-k="No edge">${f(ne.pass_no_edge)}</span>
    </div>`;
  }).join("");
  const caution = info("These are hopeful: the strategies were chosen on this same past, so a replay "
    + "flatters them. The no-edge column is the same pass share if the trades had no edge, for a check.",
    "Why the caution");
  return `<div class="pa-replays">
    <div class="pa-rep-h"><span>Replays</span>${caution}
      <span class="pa-rep-cap">chosen on this same past</span></div>
    <div class="pa-rr pa-rr-head">
      <span>Rule set</span><span>Risk</span><span>Fee</span>
      <span>Pass / fail / running</span><span>Median days</span><span>No edge</span></div>
    ${body}
  </div>`;
}

// ============================= Paper strategy lab (a group of solo accounts) =============================
// A group runs hundreds or over a thousand solo paper accounts, one strategy on one or more markets,
// under one set of challenge rules. The dashboard only READS the group's saved file: a separate
// process (`paper-group refresh ID --loop`) does the refreshing, so this page never recomputes it and
// says plainly when that process looks stopped. Nothing here can send an order or go live. The lab
// lives on the Desk's Paper step; What-if shows only a one-line link to it.

export const PG = {groups: null, gid: null, mode: "strategies", open: null,
                   q: "", f: {}, more: false, sort: "", order: "", page: 1, per: 50,
                   data: null, det: null, loading: false, err: null, _key: "", _gl: false};

const PG_STALE_MS = 20 * 60 * 1000;
const PG_LABEL = {
  "worth a closer look": ["worth a closer look", "up"], "no": ["no edge shown", "down"],
  "too early": ["too early", "mut"], "holds up": ["holds up", "up"],
  "does not hold up": ["does not hold up", "down"]};
function pgLabel(l){ return PG_LABEL[l] || [l || "unlabelled", "mut"]; }
// the engine writes "4 of 30 trade days" (4 effective days reached of 30 needed): say the meaning plainly
function pgWhy(w){ const m = /^(\d+) of (\d+) trade days$/.exec(w || ""); return m ? `${m[1]} of ${m[2]} days with a trade` : (w || ""); }
function pgFam(r){ return r.variation ? `variation of ${esc(r.family || "")}` : ""; }  // a core repeats its own name

function labQuery(){
  const p = []; const add = (k, v) => { if (v !== "" && v != null) p.push(k + "=" + encodeURIComponent(v)); };
  add("group", PG.gid);
  if (PG.open && PG.open.kind === "strategy"){ add("view", "strategy"); add("strategy", PG.open.name); return p.join("&"); }
  if (PG.open && PG.open.kind === "family"){ add("view", "family"); add("family", PG.open.name); }
  else if (PG.mode === "families") add("view", "families");
  add("q", PG.q);
  ["family", "timeframe", "asset_class", "status", "label", "kind", "origin", "variation"].forEach(k => add(k, PG.f[k]));
  add("sort", PG.sort); add("order", PG.order);
  if (PG.page > 1) add("page", PG.page);
  if (PG.per && PG.per !== 50) add("per_page", PG.per);
  return p.join("&");
}

// Load the group list once, then the current view. The group's own process keeps the file fresh;
// a repaint only re-reads it, throttled by the exact query.
export async function ensureLab(force){
  if (typeof getJSON !== "function") return;
  if (PG.groups === null && !PG._gl){
    PG._gl = true;
    try { const b = await getJSON("/api/paper-account"); PG.groups = b.groups || []; }
    catch (e){ PG.groups = []; }
    PG._gl = false;
    if (PG.groups.length && !PG.gid) PG.gid = PG.groups[0].id;
    render();
  }
  if (!PG.gid) return;
  const key = labQuery();
  const have = PG.open && PG.open.kind === "strategy" ? PG.det : PG.data;
  if (PG.loading || (!force && key === PG._key && have)) return;
  PG.loading = true; PG._key = key;
  try {
    const b = await getJSON("/api/paper-account?" + key);
    if (PG.open && PG.open.kind === "strategy") PG.det = b; else PG.data = b;
    PG.err = null;
  } catch (e){ PG.err = e.message || "could not load"; }
  PG.loading = false; render();
}
export function labHasGroups(){ return !!(PG.groups && PG.groups.length); }
export function labTotal(){ return (PG.groups || []).reduce((n, g) => n + (g.strategies || 0), 0); }
// The display name comes from the group's own rules/id (authored outside the core), never a word
// hard-coded names map a group id to its label. Falls back to "Paper test".
function labGroup(){ const gs = PG.groups || []; return gs.find(g => g.id === PG.gid) || gs[0] || null; }
export function labCaption(){
  const g = labGroup(); const r = String((g && (g.rules || g.id)) || "");
  const w = (r.split(/[-_ ]/)[0] || "").trim();
  return (w ? w[0].toUpperCase() + w.slice(1) : "Paper") + " paper test";
}
// The cost venue a test runs under, derived from the group's own rules/id,
// matching the cost-table venue name. Used so the Desk venue filter can scope the test.
function labVenueOfGroup(g){ const r = String((g && (g.rules || g.id)) || ""); return (r.split(/[-_ ]/)[0] || "").toLowerCase() || null; }
export function labVenues(){ return [...new Set((PG.groups || []).map(labVenueOfGroup).filter(Boolean))]; }
export function labVenueMatches(v){ return (PG.groups || []).some(g => labVenueOfGroup(g) === v); }

export function paperLabSection(){
  const groups = PG.groups || [];
  if (!groups.length) return "";
  const cap = labCaption();
  const note = info("A paper test runs hundreds of solo paper accounts, one strategy on one or more "
    + "markets, under one challenge's rules, to see how many hold up. It is pretend money and sends no "
    + "order. Its own process keeps it fresh; this page only reads the saved result.", "About the paper test");
  const tabs = groups.length > 1
    ? `<div class="pg-tabs" role="tablist">${groups.map(g => `<button class="pg-tab${g.id === PG.gid ? " on" : ""}"
        role="tab" aria-selected="${g.id === PG.gid}" data-pggroup="${esc(g.id)}">${esc(rulesWords(g.rules || g.id))}
        <span class="mut">${g.strategies || 0}</span></button>`).join("")}</div>`
    : "";
  return `<section class="pg" aria-label="${esc(cap)}">
    <div class="pg-head"><span class="pg-ttl">${esc(cap)}</span>${note}<span class="pa-tag">pretend money</span></div>
    ${tabs}${pgBody()}</section>`;
}

function pgBody(){
  if (PG.err && !PG.data && !PG.det) return `<div class="wi-note">Could not load the lab: ${esc(PG.err)}</div>`;
  if (PG.open) return pgDetailBody();
  if (!PG.data && PG.loading) return `<div class="wi-note">Loading the lab ...</div>`;
  if (!PG.data) return `<div class="wi-note">Pick a group above.</div>`;
  if (PG.data.error) return `<div class="wi-note">${esc(PG.data.error)}</div>`;
  const d = PG.data;
  return pgSummary(d.summary || {}) + pgControls(d)
    + (PG.mode === "families" ? pgFamilies(d) : pgTable(d)) + pgPaging(d);
}

/* A preset id as words: "sample-classic-5k" reads "Sample classic 5k". */
function rulesWords(id){ const w = String(id || "").replace(/[-_]+/g, " ").trim(); return w ? w[0].toUpperCase() + w.slice(1) : ""; }
function pgSummary(s){
  const ss = s.strategy_status || {};
  const passed = ss.passed || 0, failed = ss.failed || 0, running = ss.running || 0;
  const notStarted = ss["not started"] || 0;
  // before the start day nothing has run: show "Starts ... nothing yet", not a luck line or zeros as results
  const preStart = notStarted > 0 && (passed + failed + running) === 0 && (s.trades || 0) === 0;
  const luck = s.luck || {};
  const luckLine = !preStart && luck.expected != null
    ? `<span class="pg-luck" title="${esc(luck.says || "")}">about ${numHTML(luck.expected)} would pass by luck alone</span>` : "";
  const stat = (k, v, tip) => `<div class="pg-s"><span class="k">${esc(k)}${tip ? info(tip, k) : ""}</span><span class="v">${v}</span></div>`;
  const ref = s.refresh || {};
  const stale = !preStart && ref.at != null && (now() - ref.at) > PG_STALE_MS;
  const startTxt = s.start ? esc(s.start) + " 00:00 UTC" : "the start day";
  const when = preStart
    ? `<span class="pg-when">Starts ${startTxt}, nothing yet</span>`
    : ref.at != null
      ? `<span class="pg-when${stale || s.stopped_at ? " warn" : ""}">${
          s.stopped_at ? "stopped " + esc(paDT(s.stopped_at)) + " UTC; its refresh is not running"
          : "updated " + esc(paDT(ref.at)) + " UTC" + (stale
              ? ", not updating. Ask your agent to restart it" : "")}</span>` : "";
  const venue = s.rules ? `<span class="pg-venue" title="The rule set every account here follows: its target, loss limits, leverage caps, fees and prices.">Rules: ${esc(rulesWords(s.rules))}</span>` : "";
  // passed / failed / running always spelled out in words (not three bare numbers)
  const outcome = preStart
    ? `<div class="pg-s"><span class="k">Status</span><span class="v"><span class="mut">not started</span></span></div>`
    : `<div class="pg-s"><span class="k">Outcome</span><span class="v pg-pfr"><span class="tone-up">${passed}</span> passed,
        <span class="tone-down">${failed}</span> failed, <span class="mut">${running}</span> running</span></div>`;
  return `<div class="pg-sum">
    <div class="pg-stats">
      ${stat("Strategies", numHTML(s.strategies || 0))}
      ${stat("Families", numHTML(s.families || 0))}
      ${stat("Accounts", numHTML(s.pairs || 0), "One account is one strategy on one market.")}
      ${stat("Markets", numHTML(s.markets || 0))}
      ${stat("Trades", numHTML(s.trades || 0))}
      ${outcome}
    </div>
    <div class="pg-sum-r">${luckLine}${venue}${when}</div>
  </div>`;
}

// visible filters first, then the rest behind "More filters" (item 6)
const PG_MAIN = [["status", "Status"], ["label", "Label"], ["timeframe", "Timeframe"]];
const PG_MORE = [["asset_class", "Asset class"], ["kind", "Kind"], ["origin", "Origin"]];
function pgSelect(key, label, options, value){
  const opts = ['<option value="">' + esc(label) + ': all</option>']
    .concat(options.map(o => `<option value="${esc(o)}"${String(o) === String(value) ? " selected" : ""}>${esc(o)}</option>`));
  return `<label class="pg-sel"><span class="vis-hidden">${esc(label)}</span><select data-pgf="${esc(key)}">${opts.join("")}</select></label>`;
}
function pgControls(d){
  const facets = d.facets || {};
  const sel = pairs => pairs.filter(([k]) => (facets[k] || []).length).map(([k, lab]) => pgSelect(k, lab, facets[k], PG.f[k] || "")).join("");
  const varSel = `<label class="pg-sel"><span class="vis-hidden">Variations</span><select data-pgf="variation">
      <option value="">Variations: all</option>
      <option value="true"${PG.f.variation === "true" ? " selected" : ""}>variations only</option>
      <option value="false"${PG.f.variation === "false" ? " selected" : ""}>originals only</option></select></label>`;
  const moreBtn = `<button class="pg-morebtn${PG.more ? " on" : ""}" data-pgmore aria-expanded="${PG.more}">${PG.more ? "Fewer filters" : "More filters"}</button>`;
  const more = PG.more ? `<div class="pg-more">${sel(PG_MORE)}${varSel}</div>` : "";
  const view = `<div class="pg-view" role="tablist">
    <button class="pg-vb${PG.mode !== "families" ? " on" : ""}" data-pgmode="strategies">Strategies</button>
    <button class="pg-vb${PG.mode === "families" ? " on" : ""}" data-pgmode="families">Families</button></div>`;
  return `<div class="pg-ctl">
    <input class="pg-search" type="search" placeholder="Search strategy, family or market" aria-label="Search the lab" data-pgsearch value="${esc(PG.q)}">
    ${PG.mode === "families" ? "" : sel(PG_MAIN) + moreBtn}
    ${view}</div>${PG.mode === "families" ? "" : more}`;
}

function pgHead(cols){
  // header cells are spans, not buttons, so the info (itip) button can nest without the HTML parser
  // hoisting it out into its own grid cell. The sort click is handled by the delegated [data-pgsort].
  return `<div class="pg-row pg-row-head">${cols.map(([key, lab, cls, tip]) => {
    const inner = esc(lab) + (tip ? info(tip, lab) : "");
    if (!key) return `<span class="pg-h${cls ? " " + cls : ""}">${inner}</span>`;
    const on = PG.sort === key;
    const arrow = on ? (PG.order === "asc" ? " \u2191" : " \u2193") : "";
    return `<span class="pg-h${cls ? " " + cls : ""}${on ? " on" : ""}" role="button" tabindex="0" data-pgsort="${esc(key)}">${inner}${arrow}</span>`;
  }).join("")}</div>`;
}

function pgTable(d){
  const rows = d.rows || [];
  if (!rows.length) return `<div class="pg-none">No strategies match. Paper.</div>`;
  const head = pgHead([["strategy", "Strategy"], ["", "Family"], ["", "Markets"], ["status", "Status"],
    ["trades", "Trades", "num", "A count then its effective trade days in brackets: distinct days with a closed trade."],
    ["mean_r", "Mean R", "num", "Average R per trade after costs. R is profit divided by the risk taken."],
    ["return_pct", "Return", "num"], ["label", "Label"]]);
  const body = rows.map(r => {
    const [lw, tone] = pgLabel(r.label);
    const mkts = (r.markets || []).join(", ");
    const st = r.status || "";
    const stone = st === "passed" ? "up" : (st === "failed" || st === "error") ? "down" : "mut";
    return `<button class="pg-row" data-pgopen="${esc(r.strategy || "")}">
      <span class="pg-c pg-strat" data-k="Strategy" title="${esc(r.strategy || "")}">${esc(r.strategy || "")}</span>
      <span class="pg-c pg-fam mut" data-k="Family" title="${esc(r.family || "")}">${esc(pgFam(r))}</span>
      <span class="pg-c pg-mkt mut" data-k="Markets" title="${esc(mkts)}">${esc(mkts)}</span>
      <span class="pg-c pg-st tone-${stone}" data-k="Status">${esc(st)}</span>
      <span class="pg-c num pg-tr" data-k="Trades">${r.trades == null ? 0 : r.trades}<span class="pg-eff">(${r.effective_trades == null ? 0 : r.effective_trades})</span></span>
      <span class="pg-c num pg-mr tone-${wiTone(r.mean_r)}" data-k="Mean R">${r.mean_r == null ? "n/a" : numHTML(Math.round(r.mean_r * 100) / 100)}</span>
      <span class="pg-c num pg-ret tone-${wiTone(r.return_pct)}" data-k="Return">${r.return_pct == null ? "n/a" : paPct(r.return_pct)}</span>
      <span class="pg-c pg-lab" data-k="Label"><span class="tone-${tone}">${esc(lw)}</span>${r.label_why ? `<span class="pg-why">${esc(pgWhy(r.label_why))}</span>` : ""}</span>
    </button>`;
  }).join("");
  return `<div class="pg-table">${head}${body}</div>`;
}

function pgFamilies(d){
  const rows = d.rows || [];
  if (!rows.length) return `<div class="pg-none">No families match. Paper.</div>`;
  const head = pgHead([["family", "Family"], ["members", "Variations", "num"], ["with_trades", "With trades", "num"],
    ["positive", "Positive", "num"], ["median_mean_r", "Median R", "num"], ["passed", "Passed", "num"], ["label", "Holds up"]]);
  const body = rows.map(r => {
    const [lw, tone] = pgLabel(r.label);
    return `<button class="pg-row pg-frow" data-pgfam="${esc(r.family || "")}">
      <span class="pg-c pg-strat" data-k="Family" title="${esc(r.family || "")}">${esc(r.family || "")}</span>
      <span class="pg-c num" data-k="Variations">${r.members == null ? 0 : r.members}</span>
      <span class="pg-c num" data-k="With trades">${r.with_trades == null ? 0 : r.with_trades}</span>
      <span class="pg-c num" data-k="Positive">${r.positive == null ? 0 : r.positive}</span>
      <span class="pg-c num tone-${wiTone(r.median_mean_r)}" data-k="Median R">${r.median_mean_r == null ? "n/a" : numHTML(Math.round(r.median_mean_r * 100) / 100)}</span>
      <span class="pg-c num" data-k="Passed"><span class="tone-up">${r.passed == null ? 0 : r.passed}</span> / <span class="tone-down">${r.failed == null ? 0 : r.failed}</span></span>
      <span class="pg-c pg-lab" data-k="Holds up"><span class="tone-${tone}">${esc(lw)}</span></span>
    </button>`;
  }).join("");
  return `<div class="pg-table pg-ftable">${head}${body}</div>`;
}

function pgPaging(d){
  const total = d.total || 0, page = d.page || 1, pages = d.pages || 1;
  const btn = (to, lab, on) => `<button class="pg-pg" data-pgpage="${to}"${on ? "" : " disabled"}>${lab}</button>`;
  return `<div class="pg-foot">
    <span class="pg-count">${total} ${PG.mode === "families" ? "families" : "strategies"}</span>
    <div class="pg-pager">${btn(page - 1, "Prev", page > 1)}<span class="pg-pgn">Page ${page} of ${pages}</span>${btn(page + 1, "Next", page < pages)}</div>
  </div>`;
}

// ---- detail: one strategy in full (view=strategy) or one family's members (view=family) ----
function pgDetailBody(){
  if (PG.loading && !(PG.open.kind === "strategy" ? PG.det : PG.data)) return pgBack() + `<div class="wi-note">Loading ...</div>`;
  if (PG.open.kind === "family") return pgFamilyMembers();
  const d = PG.det;
  if (!d) return pgBack() + `<div class="wi-note">Loading ...</div>`;
  if (d.error) return pgBack() + `<div class="wi-note">${esc(d.error)}</div>`;
  const row = d.strategy || {}, [lw, tone] = pgLabel(row.label);
  const famLink = row.family ? `<button class="pg-link" data-pgfam="${esc(row.family)}">${esc(row.family)}${row.variation ? " (variation)" : ""}</button>` : "";
  const metaBits = joinParts([row.timeframe, row.kind]);   // no middle dots: joinParts uses the visual separator
  const head = `<div class="pg-dh">
    <div class="pg-dh-l"><div class="pg-dt" title="${esc(row.strategy || "")}">${esc(row.strategy || "")}</div>
      <div class="pg-dmeta">${famLink}${famLink && metaBits ? PART_SEP : ""}${metaBits}</div></div>
    <div class="pg-dh-r"><span class="pg-dlab tone-${tone}">${esc(lw)}</span>${row.label_why ? `<span class="pg-why">${esc(pgWhy(row.label_why))}</span>` : ""}</div></div>`;
  const idea = d.idea ? `<p class="pg-idea">${esc(d.idea)}</p>` : "";
  const markets = (d.pairs || []).map(p => pgMarket(p)).join("");
  return pgBack() + `<div class="pg-detail">${head}${idea}
    <div class="pg-mkts">${markets || '<div class="pg-none">No market has run yet. Paper.</div>'}</div></div>`;
}
function pgBack(){ return `<div class="pg-backbar"><button class="pg-back" data-pgback>&larr; All strategies</button></div>`; }

// one market of a strategy: its equity curve with target and loss-limit lines, rules progress, trades
function pgMarket(p){
  const pr = p.progress || {};
  const curve = (p.curve || []).filter(x => Array.isArray(x) && x.length >= 2);
  const trades = p.trades != null ? p.trades : (p.trade_list || []).length;
  // a market with no trades reads "No trades yet" once: no chart, no n/a, no red "failed"
  if (!trades && curve.length < 2){
    return `<div class="pg-mk"><div class="pg-mk-h"><span class="pg-mk-sym" title="${esc(p.symbol || "")}">${esc(paMarket(p.symbol))}</span>
      <span class="pg-mk-st mut">no trades yet</span></div></div>`;
  }
  const a = {id: p.id, curve, target_equity: pr.target_equity,
             floors: {max_loss: pr.max_loss_floor}, start_balance: curve.length ? curve[0][1] : null};
  const st = p.status || "", stone = st === "passed" ? "up" : (st === "failed" || st === "error") ? "down" : "mut";
  // the floor was hit when the account failed on the loss limit, or the room has gone to zero or below
  const reached = st === "failed" || st === "error"
    || (pr.room_to_floor_usd != null && pr.room_to_floor_usd <= 0)
    || /loss|floor|max_?loss/i.test(p.reason || "");
  const tdone = pr.target_done_pct, room = pr.room_to_floor_usd;
  const prog = reached
    ? `<div class="pg-prog"><span class="pg-pg1 tone-down"><b>Loss limit reached</b></span></div>`
    : `<div class="pg-prog">
        <span class="pg-pg1">Target <b class="tone-up">${tdone == null ? "n/a" : numHTML(Math.round(Math.max(0, tdone))) + "%"}</b> of the way</span>
        <span class="pg-pg1">Room to loss limit <b>${room == null ? "n/a" : fmtUsd(room, 0)}</b></span></div>`;
  return `<div class="pg-mk">
    <div class="pg-mk-h"><span class="pg-mk-sym" title="${esc(p.symbol || "")}">${esc(paMarket(p.symbol))}</span>
      <span class="pg-mk-st tone-${stone}">${esc(st)}</span>
      <span class="pg-mk-ret tone-${wiTone(p.return_pct)}">${p.return_pct == null ? "" : paPct(p.return_pct)}</span></div>
    ${paChart(a)}${prog}${pgTradeList(p.trade_list || [])}</div>`;
}
function pgTradeList(rows){
  if (!rows.length) return `<div class="pg-tnone">No trade yet.</div>`;
  const head = `<div class="pg-tr2 pg-tr2-h"><span>Side</span><span>Entry</span><span>Exit</span><span>R</span><span>Reason</span></div>`;
  const body = rows.slice(-12).map(t => {
    const r = t.r;
    return `<div class="pg-tr2">
      <span data-k="Side">${esc(t.side || "")}</span>
      <span data-k="Entry">${t.entry == null ? "" : numHTML(t.entry)}</span>
      <span data-k="Exit">${t.exit == null ? "" : numHTML(t.exit)}</span>
      <span data-k="R" class="tone-${wiTone(r)}">${r == null ? "" : numHTML(Math.round(r * 100) / 100)}</span>
      <span data-k="Reason">${esc(paReason(t.exit_reason))}</span></div>`;
  }).join("");
  return `<details class="pg-trades"><summary>${rows.length} trade${rows.length === 1 ? "" : "s"}</summary>${head}${body}</details>`;
}

function pgFamilyMembers(){
  const d = PG.data;
  if (!d || d.error) return pgBack() + `<div class="wi-note">${esc((d && d.error) || "Loading ...")}</div>`;
  const fam = d.family || {}, mem = d.members || {rows: []}, [lw, tone] = pgLabel(fam.label);
  const head = `<div class="pg-dh"><div class="pg-dh-l"><div class="pg-dt">${esc(fam.family || "")}</div>
    <div class="pg-dmeta">${fam.members || (mem.rows || []).length} variations</div></div>
    <div class="pg-dh-r"><span class="pg-dlab tone-${tone}">${esc(lw)}</span></div></div>`;
  const rows = (mem.rows || []).map(r => {
    const [l2, t2] = pgLabel(r.label), st = r.status || "", stone = st === "passed" ? "up" : (st === "failed" || st === "error") ? "down" : "mut";
    return `<button class="pg-row" data-pgopen="${esc(r.strategy || "")}">
      <span class="pg-c pg-strat" data-k="Strategy" title="${esc(r.strategy || "")}">${esc(r.strategy || "")}</span>
      <span class="pg-c pg-mkt mut" data-k="Markets">${esc((r.markets || []).join(", "))}</span>
      <span class="pg-c pg-st tone-${stone}" data-k="Status">${esc(st)}</span>
      <span class="pg-c num pg-tr" data-k="Trades">${r.trades == null ? 0 : r.trades}<span class="pg-eff">(${r.effective_trades == null ? 0 : r.effective_trades})</span></span>
      <span class="pg-c num pg-ret tone-${wiTone(r.return_pct)}" data-k="Return">${r.return_pct == null ? "n/a" : paPct(r.return_pct)}</span>
      <span class="pg-c pg-lab" data-k="Label"><span class="tone-${t2}">${esc(l2)}</span></span></button>`;
  }).join("");
  return pgBack() + `<div class="pg-detail">${head}<div class="pg-table pg-mtable">${rows || '<div class="pg-none">No members.</div>'}</div></div>`;
}

// one-line What-if link to the lab on the Desk (the lab itself lives on the Desk Paper step)
export function paperLabLink(paData){
  const groups = (paData && paData.groups) || [];
  if (!groups.length) return "";
  const n = groups.reduce((a, g) => a + (g.strategies || 0), 0);
  const g0 = groups[0] || {}; const r = String(g0.rules || g0.id || "");
  const w = (r.split(/[-_ ]/)[0] || "").trim();
  const cap = (w ? w[0].toUpperCase() + w.slice(1) : "Paper") + " paper test";
  return `<div class="pa-lablink"><a href="#desk" data-view="desk" data-stage="paper" role="button">${esc(cap)}: ${numHTML(n)} strategies on the Desk &rarr;</a></div>`;
}

let pgWired = false;
export function wirePaperGroup(){
  if (pgWired || typeof document === "undefined") return;
  pgWired = true;
  document.addEventListener("click", e => {
    const t = e.target && e.target.closest
      ? e.target.closest("[data-pggroup],[data-pgmode],[data-pgsort],[data-pgpage],[data-pgopen],[data-pgfam],[data-pgback],[data-pgmore]") : null;
    if (!t) return;
    const d = t.dataset;
    if (d.pggroup !== undefined){ PG.gid = d.pggroup; PG.page = 1; PG.open = null; PG.data = null; PG.det = null; }
    else if (d.pgmode !== undefined){ PG.mode = d.pgmode; PG.page = 1; PG.open = null; }
    else if (d.pgsort !== undefined){ if (PG.sort === d.pgsort) PG.order = PG.order === "asc" ? "desc" : "asc"; else { PG.sort = d.pgsort; PG.order = ""; } PG.page = 1; }
    else if (d.pgpage !== undefined){ const p = parseInt(d.pgpage, 10); if (!isNaN(p) && p >= 1) PG.page = p; }
    else if (d.pgopen !== undefined){ e.preventDefault(); PG.open = {kind: "strategy", name: d.pgopen}; PG.det = null; }
    else if (d.pgfam !== undefined){ e.preventDefault(); PG.open = {kind: "family", name: d.pgfam}; PG.data = null; }
    else if (d.pgback !== undefined){ PG.open = null; }
    else if (d.pgmore !== undefined){ PG.more = !PG.more; render(); return; }
    ensureLab(true);
  });
  document.addEventListener("change", e => {
    const t = e.target, d = t && t.dataset;
    if (!d || d.pgf === undefined) return;
    PG.f[d.pgf] = t.value || ""; PG.page = 1; ensureLab(true);
  });
  document.addEventListener("input", e => {
    const t = e.target, d = t && t.dataset;
    if (!d || d.pgsearch === undefined) return;
    PG.q = t.value || ""; PG.page = 1; ensureLab(true);
  });
}
if (typeof document !== "undefined" && document.addEventListener) wirePaperGroup();
