// The "What if" view on the Overview: how the signals that were NOT traded would have ended.
// Reads /api/whatif (read-only; the server fills a price cache in the background) and paints
// the headline, the by-rule table, the signal list, a running-R curve against the real
// account, and the honest "if you had taken every one" block. Every string put in HTML is
// escaped. Top-level names are unique (wi*/WI) so the render test can inline this in one scope.
import {esc, isNum, numHTML, joinParts, PART_SEP, setHTML} from "./util.js";
import {S, fmtUsd, fmtUsdS, info, now, render} from "./state.js";
import {getJSON, writeHash} from "./app.js";
import {DV, gvBar, gvScopeConnNames, positionOpenPnl, venueScopeNames} from "./desk-v3.js";
import {trading} from "./trading.js";
import {D, loadPaper} from "./desk.js";
import {PA, ensurePaperAccounts, paperAccountsSection} from "./paperaccounts.js";
import {acctBar, acctScope} from "./accounts.js";

// module state: the last payload, the load flag, the active rule filter and the list filters.
export const WI = {data: null, loading: false, err: null, rule: null, q: "",
  fstrat: "", fmkt: "", fsince: "", scope: null, _plot: null,
  // the five-choice page: which choice, the "Based on" basis, the trade-size slider, the
  // strategies turned off, the limit stepper, and the size-scenario payload (loss-limit chance).
  choice: "size", basis: null, sizeRisk: null, stratOff: {}, limitExtra: 1,
  size: {data: null, loading: false, _key: ""},
  // v3 face: the per-question Details open flags (so a repaint keeps an opened Details open), the
  // How-it-works modal flag, and the risk the greyed loss-limit chance on screen belongs to (so a
  // chance for another size is never shown as current).
  open: {}, how: false, chanceRisk: null};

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
// the What if server call takes ONE connection name. A venue scope with two connections resolves to
// neither (null), never to one of them silently; a single connection in scope is used as it is.
function wiScope(){ const names = gvScopeConnNames(); return Array.isArray(names) && names.length === 1 ? names[0] : null; }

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

// a quick number test
function isN(v){ return v != null && !isNaN(v); }
// the account's risk per trade now, from the size payload or the what-if headline. With the
// corrected whatif.py this is the median risk the real trades carried, and null when there is no
// real trade (then the page shows R only and does not judge the loss limit).
function wiNowRisk(){
  const s = WI.size.data;
  if (s && isN(s.now_risk_usd)) return s.now_risk_usd;
  const h = WI.data && WI.data.headline;
  return (h && isN(h.risk_per_trade_usd)) ? h.risk_per_trade_usd : null;
}
// the trade-size slider value: the user's pick, else half the risk now
function wiSizeRisk(){
  if (WI.sizeRisk != null) return WI.sizeRisk;
  const n = wiNowRisk();
  // half the current risk, kept to the cent for a round number but never below one cent
  return n != null ? Math.max(0.01, Math.round(n * 0.5 * 100) / 100) : 0.35;
}

// Fetch the "a different trade size" scenario: the basis pool sizes and the loss-limit chance at
// two risk sizes (floor_odds), computed on request off the trading loop. Dollars are scaled on the
// page from the real trades' R, so only the chance needs the server. Re-fetched when the slider,
// the basis or the venue scope changes; never on a page poll.
export async function ensureSize(force){
  if (typeof getJSON !== "function") return;
  const risk = wiSizeRisk(), basis = WI.basis || "", scope = wiScope() || "";
  const key = `${risk}|${basis}|${scope}|${acctScope() || ""}`;
  if (!force && WI.size.data && WI.size._key === key) return;
  if (WI.size.loading && WI.size._key === key) return;
  WI.size.loading = true; WI.size._key = key;
  try {
    const qs = ["risk=" + encodeURIComponent(risk)];
    if (basis) qs.push("basis=" + encodeURIComponent(basis));
    if (scope) qs.push("connection=" + encodeURIComponent(scope));
    const acct = acctScope();
    if (acct && acct !== "current") qs.push("account=" + encodeURIComponent(acct));
    const d = await getJSON("/api/whatif-size?" + qs.join("&"));
    // item 19: a newer size was asked for while this was in flight, so this answer is for an old size.
    // Drop it, or the page would show a chance that belongs to another size.
    if (WI.size._key !== key) return;
    if (d && d.loading){   // the paper trades are being replayed: ask again shortly, while the page is open
      WI.size.loading = false; WI.size._key = null;
      if (!WI.size.timer) WI.size.timer = setTimeout(() => { WI.size.timer = null;
        if (document.getElementById("wi-root")) ensureSize(true); }, 3000);
      return;
    }
    WI.size.data = d;
  } catch (e){ /* keep the last payload; the page shows a soft note */ }
  WI.size.loading = false; render();
}

// one delegated handler set, installed once, for the What-if controls.
let wiWired = false;
export function wireWhatif(){
  if (wiWired || typeof document === "undefined") return;
  wiWired = true;
  document.addEventListener("click", e => {
    const cl = e.target.closest ? e.target.closest.bind(e.target) : null;
    // the How it works window: open on the button, close on its X or a click on the backdrop itself.
    // On open, remember the opener and focus the box; on close, send focus back (item 18).
    const howEl = cl ? cl("[data-wihow],[data-wiclose]") : null;
    if (howEl){ if (howEl.dataset.wihow !== undefined){ WI._howReturn = document.activeElement; wiOpenHow(); } else wiCloseHow(); return; }
    if (e.target.classList && e.target.classList.contains("wi-howscrim")){ wiCloseHow(); return; }
    // Details: toggle in place so the repaint does not close it or lose the slider/search focus
    const detEl = cl ? cl("[data-widetails]") : null;
    if (detEl){ const choice = WI.choice; WI.open[choice] = !WI.open[choice];
      const body = detEl.parentElement && detEl.parentElement.querySelector(".wi-detbody");
      if (body){ const open = !!WI.open[choice]; body.hidden = !open;
        detEl.classList.toggle("on", open); detEl.setAttribute("aria-expanded", open ? "true" : "false"); }
      return; }
    // the five-choice controls (choice cards, Based-on tabs, the limit stepper, strategy toggles)
    const c = e.target.closest ? e.target.closest("[data-wichoice],[data-wibasis],[data-wilimitstep],[data-wistrat]") : null;
    if (c){
      if (c.dataset.wichoice !== undefined){ WI.choice = c.dataset.wichoice;
        if (["size", "strategies", "limit"].includes(WI.choice)) ensureSize(); render(); return; }
      if (c.dataset.wibasis !== undefined && !c.hasAttribute("disabled")){ WI.basis = c.dataset.wibasis; ensureSize(true); return; }
      if (c.dataset.wilimitstep !== undefined){ WI.limitExtra = Math.max(0, Math.min(9, (WI.limitExtra || 0) + Number(c.dataset.wilimitstep))); render(); return; }
      if (c.dataset.wistrat !== undefined){ WI.stratOff[c.dataset.wistrat] = !WI.stratOff[c.dataset.wistrat]; render(); return; }
    }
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
    if (d.wisearch !== undefined){ WI.q = t.value || ""; wiUpdateList(); }
    else if (d.wirisk !== undefined){ WI.sizeRisk = Math.round(parseFloat(t.value) * 1e4) / 1e4; wiUpdateSize();
      clearTimeout(WI._sizeT); WI._sizeT = setTimeout(() => ensureSize(true), 250); }
  });
  document.addEventListener("change", e => {
    const t = e.target, d = t && t.dataset;
    if (!d) return;
    if (d.wifstrat !== undefined){ WI.fstrat = t.value || ""; render(); }
    else if (d.wifmkt !== undefined){ WI.fmkt = t.value || ""; render(); }
    else if (d.wifsince !== undefined){ WI.fsince = t.value || ""; render(); }
  });
  // How it works window: Escape closes it, Tab is trapped inside, focus returns to the opener (item 18)
  document.addEventListener("keydown", ev => {
    if (!WI.how) return;
    if (ev.key === "Escape"){ ev.preventDefault(); wiCloseHow(); return; }
    if (ev.key !== "Tab") return;
    const host = document.getElementById("wi-how-host");
    const box = host && host.querySelector(".d3-modalbox"); if (!box) return;
    const f = box.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),[tabindex]:not([tabindex="-1"])');
    if (!f.length){ ev.preventDefault(); box.focus(); return; }
    const first = f[0], last = f[f.length - 1], a = document.activeElement;
    if (ev.shiftKey && (a === first || a === box)){ ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && a === last){ ev.preventDefault(); first.focus(); }
  });
  // leaving the page closes the window, so it does not hang over another view (item 18)
  if (typeof window !== "undefined" && window.addEventListener)
    window.addEventListener("hashchange", () => { if (WI.how) wiCloseHow(); });
}

// Update the Size answer in place while the slider is dragged, without a full repaint (so the drag,
// an open Details and the search field are never lost). The sentence, the figures, the chart and the
// Details table all come from the same wiSize* functions, so they can never drift apart. The loss-limit
// chance for the new size comes from the server; until it lands the figure shows the old one greyed.
function wiUpdateSize(){
  if (typeof document === "undefined") return;
  const sz = WI.size && WI.size.data; if (!sz) return;
  const panel = document.querySelector('.wi-panel[data-wipanel="size"]'); if (!panel) return;
  const risk = wiSizeRisk();
  const val = panel.querySelector(".wi-slider-val"); if (val) val.textContent = fmtUsd(risk);
  const say = panel.querySelector(".wi-say3"); if (say) say.outerHTML = wiSizeSentence(wiSizeNums(sz, risk));
  const figs = document.getElementById("wi-figs"); if (figs) figs.innerHTML = wiSizeFigs(sz, risk);
  const chart = document.getElementById("wi-chartbox"); if (chart) chart.innerHTML = wiSizeCurve(sz, risk);
  const body = panel.querySelector(".wi-detbody"); if (body) body.innerHTML = wiSizeTable(sz, risk);
}
// Re-filter the signal list in place: replace only the rows, leaving the filter controls (and the
// focused search box with its caret) untouched. A filter changes the list, never the sentence.
function wiUpdateList(){
  if (typeof document === "undefined") return;
  const c = document.querySelector('.wi-panel[data-wipanel="nottaken"] .wi-listc');
  if (!c || !WI.data) return;
  const tmp = document.createElement("div"); tmp.innerHTML = wiList(WI.data.signals || [], WI);
  const nw = tmp.querySelector(".wi-rows") || tmp.querySelector(".wi-note");
  const old = c.querySelector(".wi-rows") || c.querySelector(".wi-note");
  if (nw && old) old.replaceWith(nw);
}
// The How it works window: the very modal and timeline the user approved for Auto ideas, so the page
// reads as one system. The circles are solid (background var(--surface-3)) so the connecting line
// stops at them. It is a body-level overlay, kept in step by wiPaintHow (called from paintWhatif).
function wiHowModal(){
  const steps = WI_HOW.steps.map(([ic, tone, title, says], i) => `<div class="ai-hstep t-${tone}"><span class="ai-hnum">${WI_IC[ic]}</span>
    <div class="ai-hb"><b><span class="ai-hn">${i + 1}</span>${esc(title)}</b><span>${esc(says)}</span></div></div>`).join("");
  const notes = WI_HOW.notes.map(n => esc(n)).join(" ");
  return `<div class="d3-modal ai-modal wi-howscrim" role="dialog" aria-modal="true" aria-label="How What if works">
    <div class="d3-modalbox ai-modalbox" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${WI_IC.bolt}</span><h2>How What if works</h2>
        <button type="button" class="d3-modalx" data-wiclose aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody"><div class="ai-hsteps">${steps}</div>
        <p class="ai-hnotes"><b>Good to know.</b> ${notes}</p></div>
    </div></div>`;
}
function wiPaintHow(){
  if (typeof document === "undefined") return;
  let h = document.getElementById("wi-how-host");
  if (!WI.how){ if (h) h.innerHTML = ""; return; }
  if (!h){ h = document.createElement("div"); h.id = "wi-how-host"; document.body.appendChild(h); }
  h.innerHTML = wiHowModal();
  const box = h.querySelector(".d3-modalbox");
  if (box && box.focus) try { box.focus(); } catch (e){ /* gone in a repaint */ }
}
function wiOpenHow(){ WI.how = true; wiPaintHow(); }
function wiCloseHow(){
  WI.how = false; wiPaintHow();
  const r = WI._howReturn; WI._howReturn = null;
  if (r && r.focus) try { r.focus(); } catch (e){ /* gone in a repaint */ }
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
  return wiPlot(whatif, real, {meta: meta, labelA: "what if", labelB: "real",
    fmt: v => wiR(v, true), axisFmt: v => wiR(v), aria: "Running result in R, what if versus real",
    empty: "No finished signals to chart yet."});
}

// A reusable two-line chart with a y axis, dates and the same hover as the running-result curve.
// Series A (accent) and B (muted) are each [[x, value]]; either may be empty. ``opts.fmt`` formats
// a value for the readout, ``opts.axisFmt`` for the y axis, so the same chart serves R and dollars.
// One chart shows at a time, so the plot data lives on WI._plot for the shared hover handler.
function wiPlot(a, b, opts){
  a = a || []; b = b || [];
  const pts = a.concat(b);
  if (pts.length < 2){ WI._plot = null; return `<div class="wi-note">${esc(opts.empty || "Not enough to chart yet.")}</div>`; }
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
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
  const clsA = opts.clsA || "wi-lw", clsB = opts.clsB || "wi-lr";
  const bp = b.length ? `<path d="${path(b)}" class="${clsB}" fill="none" ${vfx}/>` : "";
  const ap = a.length ? `<path d="${path(a)}" class="${clsA}" fill="none" ${vfx}/>` : "";
  const ylabs = ticks.map(t => `<span class="wi-yl" style="top:${sy(t).toFixed(2)}%">${esc(opts.axisFmt(t))}</span>`).join("");
  WI._plot = {a, b, meta: opts.meta || [], x0, x1, y0, y1, fmt: opts.fmt,
    labelA: opts.labelA || "", labelB: opts.labelB || "", clsA, clsB};
  return `<div class="wi-plot" data-wiplot>
    <div class="wi-yax">${ylabs}</div>
    <svg class="wi-svg" viewBox="0 0 100 100" preserveAspectRatio="none" role="img"
      aria-label="${esc(opts.aria || "chart")}">${grid}${zline}${bp}${ap}</svg>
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
  const base = P.a.length ? P.a : P.b;
  if (!base.length){ wiHideCross(); return; }
  let bi = 0, bd = Infinity;
  base.forEach((p, i) => { const d = Math.abs(p[0] - dataX); if (d < bd){ bd = d; bi = i; } });
  const bx = base[bi][0];
  const wVal = wiStepAt(P.a, bx), rVal = wiStepAt(P.b, bx);
  const sx = v => P.x1 === P.x0 ? 50 : (v - P.x0) / (P.x1 - P.x0) * 100;
  const sy = v => P.y1 === P.y0 ? 50 : 100 - (v - P.y0) / (P.y1 - P.y0) * 100;
  const fmt = P.fmt || (v => wiR(v, true));
  const cx = plot.querySelector(".wi-cx"), line = cx.querySelector(".wi-cxline");
  const wd = cx.querySelector(".wi-cxw"), rd = cx.querySelector(".wi-cxr");
  cx.hidden = false; line.style.left = sx(bx).toFixed(2) + "%";
  if (wVal != null){ wd.hidden = false; wd.style.left = sx(bx).toFixed(2) + "%"; wd.style.top = sy(wVal).toFixed(2) + "%"; } else wd.hidden = true;
  if (rVal != null){ rd.hidden = false; rd.style.left = sx(bx).toFixed(2) + "%"; rd.style.top = sy(rVal).toFixed(2) + "%"; } else rd.hidden = true;
  const m = P.a.length ? (P.meta[bi] || null) : null;
  const read = plot.querySelector(".wi-read");
  read.hidden = false;
  read.innerHTML = `<div class="wi-rd-dt">${esc(wiDay(bx))}</div>`
    + (wVal != null && P.labelA ? `<div class="wi-rd-l"><span class="wi-dot wi-dw"></span>${esc(P.labelA)} <b class="${wiTone(wVal)}">${esc(fmt(wVal))}</b></div>` : "")
    + (rVal != null && P.labelB ? `<div class="wi-rd-l"><span class="wi-dot wi-dr"></span>${esc(P.labelB)} <b class="${wiTone(rVal)}">${esc(fmt(rVal))}</b></div>` : "")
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

// The five choices. Each maps to a panel below; every part of the old single view keeps a visible
// place inside one of them (headline numbers + rule table + running-result curve + signal list in
// "trades you did not take"; worst case in "everything went wrong"; the slots in "a different
// limit"). The Paper accounts section stays below the whole page.
const WI_CHOICES = [
  ["size", "A different trade size", "What if each trade risked more or less money?", "Size"],
  ["strategies", "Fewer or other strategies", "Turn strategies off and watch the result follow.", "Strategies"],
  ["nottaken", "The trades you did not take", "What the refused signals would have made, by rule.", "Missed trades"],
  ["limit", "A different limit", "What if more trades could be open at once?", "Limit"],
  ["worst", "If everything went wrong now", "Every open trade hits its stop. What is left?", "Worst case"]];

// a plain inline icon (same build as the Auto-ideas icons so the page reads as one system).
const wiSvg = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const WI_IC = {
  size: wiSvg('<path d="M12 2v20M6 8h8a3 3 0 010 6H9a3 3 0 000 6h9"/>'),
  strategies: wiSvg('<path d="M4 7h16M4 12h10M4 17h7"/>'),
  nottaken: wiSvg('<path d="M4 4v16h16"/><path d="M8 14l3.5-4 3 2.5L20 7"/>'),
  limit: wiSvg('<rect x="3" y="4" width="7" height="6" rx="1"/><rect x="14" y="4" width="7" height="6" rx="1"/><rect x="3" y="14" width="7" height="6" rx="1"/><path d="M14 17h7"/>'),
  worst: wiSvg('<path d="M12 3l9 16H3z"/><path d="M12 10v4M12 16.5v.5"/>'),
  info: wiSvg('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
  bolt: `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M13 3L5 13h6l-1 8 8-10h-6z"/></svg>`,
  pen: wiSvg('<path d="M14 4l6 6M4 20l1-4L16 5l3 3L8 19z"/>'),
  chart: wiSvg('<path d="M4 19V5M4 19h16M8 15l3-4 3 2 4-6"/>'),
  lock: wiSvg('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>'),
  shield: wiSvg('<path d="M12 3l7 3v5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/>')};

// The How it works window, built with the very same modal and timeline the user approved for Auto
// ideas (.d3-modal / .ai-hstep, solid circle icons so the connecting line stops at them). It explains
// what the page does, that it uses the user's own trades (real, else paper, else past tests, which is
// where paper trades feed in), and that nothing here changes a setting.
const WI_HOW = {
  steps: [
    ["size", "accent", "Pick one question", "Trade size, strategies, the trades you missed, a limit, or the worst case."],
    ["pen", "warn", "Change one thing", "Move the slider, turn a strategy off, or step the limit. Everything updates at once."],
    ["chart", "accent", "See it in dollars", "One plain sentence, a few figures and a chart. Open Details for the full working."],
    ["lock", "mut", "It uses your own trades", "Your real trades when there are enough, otherwise your paper trades or your past tests."],
    ["shield", "up", "Nothing changes", "This page never sends an order and never changes a setting. Every answer is an estimate from past prices."]],
  notes: ["Real trades are used once there are 20 of them; below that the page says so and shows no loss-limit chance.",
    "The loss-limit chance is a simulation of your next 50 trades.", "Costs and the smallest order a venue takes can differ at another size."]};

export function whatifPage(data, state){
  state = state || WI;
  let bar = "";
  try { bar = gvBar(); } catch (e){ /* venue menu not ready */ }
  let menu = "";
  try { menu = acctBar(venueScopeNames()); } catch (e){ /* accounts not ready */ }
  const top = `<div class="d3-bar"><span class="d3-meta"></span>
    <div class="d3-topctl">${bar}${menu}</div></div>`;
  let inner;
  if (state.err){
    inner = wiNote("Could not load the what-if view: " + esc(state.err));
  } else if (!data){
    inner = wiNote("Working out what if ...");
  } else {
    // parked Auto ideas stay at the end of the page, whichever question is open
    inner = wiQuestions(data, state) + wiPanel(data, state) + wiParked(data.parked_ideas);
  }
  return `<div class="pagepad wi-page">${top}
    <div id="wi-root" class="wi wi-v3" aria-label="What if">${inner}</div>${
    typeof paperAccountsSection === "function" ? paperAccountsSection(PA.data) : ""}</div>`;
}

// The five questions as one compact row of icon tabs at the top (not five full-width bars), then the
// meta row: the "Based on" pool selector on the two questions it changes (size, strategies), a quiet
// "from ..." note on the other three, and the How it works button on every one.
function wiQuestions(data, state){
  const choice = state.choice || "size";
  const tabs = WI_CHOICES.map(([k, t, d, short]) => `<button type="button" class="wi-q${choice === k ? " on" : ""}" data-wichoice="${k}" title="${esc(d)}" aria-pressed="${choice === k}">
    <span class="wi-q-ic">${WI_IC[k]}</span><span class="wi-q-l">${esc(short)}</span></button>`).join("");
  const showBasis = ["size", "strategies"].includes(choice);
  const left = showBasis ? wiBasedOn(state) : `<span class="wi-basis-note quiet">${esc(wiBasisLabel(choice, data))}</span>`;
  const meta = `<div class="wi-meta">${left}<span class="wi-meta-sp"></span>
    <button type="button" class="ai-hiw" data-wihow>${WI_IC.info}How it works</button></div>`;
  return `<section class="wi-questions"><div class="wi-qtabs" role="tablist" aria-label="pick one thing to try">${tabs}</div>${meta}</section>`;
}

// the quiet "from ..." note, per question, so the basis of each answer is named without reading as a
// control that changes it (item 9 from the mockup review).
function wiBasisLabel(choice, data){
  const h = (data && data.headline) || {};
  if (choice === "nottaken") return h.signals ? `from ${h.signals} refused signal${h.signals === 1 ? "" : "s"}` : "from the signals you did not trade";
  if (choice === "limit"){ const n = (data && data.extra_slots && data.extra_slots.candidates);
    return isN(n) ? `from ${n} signal${n === 1 ? "" : "s"} this limit refused` : "from your refused signals"; }
  if (choice === "worst"){ const n = ((data && data.open_positions) || []).length;
    return n ? `from your ${n} open trade${n === 1 ? "" : "s"}` : "from your open trades"; }
  return "";
}

// The "Based on" selector for the size and strategies choices. Everything in those two panels, not
// only the chance, comes from the pool chosen here (the result, the drop, the curve, the per-strategy
// rows and the count). Counts and the default come from the size payload.
function wiBasedOn(state){
  const sz = state.size && state.size.data;
  const b = (sz && sz.bases) || {};
  const def = (sz && sz.default) || null;
  const chosen = (sz && sz.basis) || def;
  const tab = (key, lab, n) => `<button class="wi-basis${chosen === key ? " on" : ""}" data-wibasis="${key}"${n ? "" : " disabled"} aria-pressed="${chosen === key}">${lab} <span class="mut">${n || 0}</span></button>`;
  const tabs = tab("live", "Real trades", b.live) + tab("paper", "Paper trades", b.paper) + tab("backtest", "Past tests", b.backtest);
  // Item 8: real under 20 and paper 20 or more starts on paper, said in one line.
  let note = "";
  if (sz && def && def !== "live"){
    const liveN = b.live || 0;
    const where = def === "paper" ? `paper trades (${b.paper || 0})` : `past tests (${b.backtest || 0})`;
    note = (chosen === "live")
      ? `Only ${liveN} real trade${liveN === 1 ? "" : "s"} behind this, too few to trust yet.`
      : `Your real trades (${liveN}) are too few to trust yet, so we start on ${where}.`;
  }
  return `<div class="wi-basedon"><span class="wi-basedon-l">Based on</span>
    <div class="wi-basis-tabs" role="group" aria-label="what to base the estimate on">${tabs}</div>
    ${note ? `<div class="wi-basis-note">${esc(note)}</div>` : ""}</div>`;
}

function wiPanel(data, state){
  switch (state.choice || "size"){
    case "strategies": return wiStrategiesPanel(data, state);
    case "nottaken": return wiNotTakenPanel(data, state);
    case "limit": return wiLimitPanel(data, state);
    case "worst": return wiWorstPanel(data, state);
    default: return wiSizePanel(data, state);
  }
}

// The new face of a question: one plain sentence (with its control), a summary (figures and a
// chart), then Details, closed by default, that holds the full working. Details is opened by a
// quiet button; its open flag lives in WI.open[choice] so a repaint keeps it open. The sentence and
// the Details are built from the same values, so a closed Details is never "computed but wrong".
function wiPanelShell(choice, sentence, summary, details, state){
  const open = !!(state && state.open && state.open[choice]);
  const det = details ? `<div class="wi-det">
    <button type="button" class="wi-detbtn${open ? " on" : ""}" data-widetails aria-expanded="${open}">Details<span class="wi-car" aria-hidden="true"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M6 9l6 6 6-6"/></svg></span></button>
    <div class="wi-detbody"${open ? "" : " hidden"}>${details}</div></div>` : "";
  const ask = `<div class="wi-foot">
    <span class="wi-est mut">An estimate from past prices, not advice. Nothing here changes a setting.</span></div>`;
  return `<section class="wi-panel" data-wipanel="${choice}">${sentence || ""}${summary || ""}${det}${ask}</section>`;
}
function wiSay(html){ return `<p class="wi-say3">${html}</p>`; }
function wiSub(txt){ return `<p class="wi-sub3">${esc(txt)}</p>`; }
// A plain warning that stands on the face (never only in Details) whenever fewer than 20 trades or
// signals are behind a number: a small pool cannot be trusted. ``noun`` is "trade" or "signal".
function wiFewWarn(n, noun){
  return (isN(n) && n > 0 && n < 20)
    ? `<p class="wi-warn">Only ${n} ${esc(noun)}${n === 1 ? "" : "s"} behind this. Too few to trust.</p>` : "";
}
// a horizontal bar: the width is the magnitude against the row group's max, 3% to 100%, so a bar is
// never a misleading stub but zero reads as no bar. The "now" bar is dimmed; the "what if" bar solid.
function wiFBar(side, num, max, disp, fill, isWi, tone){
  const m = Math.abs(Number(max)) || 1;
  const pct = num === 0 ? 0 : Math.max(3, Math.min(100, Math.abs(Number(num)) / m * 100));
  return `<div class="wi-fbar"><span class="wi-fside${isWi ? " wi" : ""}">${esc(side)}</span>
    <span class="wi-ftrack">${pct ? `<span class="wi-ffill ${fill}${isWi ? "" : " now"}" style="width:${pct.toFixed(1)}%"></span>` : ""}</span>
    <span class="wi-fval ${tone || ""}">${disp}</span></div>`;
}
// the inner of a list row's track. When a set of rows holds both gains and losses, the bars grow from
// a centre line (a gain to the right, a loss to the left); when every row is one sign, they grow from
// the left (item 16). Zero draws no bar.
function wiRowBar(v, max, mixed){
  const m = Math.max(0.01, Math.abs(Number(max)));
  if (!v) return mixed ? `<span class="wi-stmid"></span>` : "";
  const span = mixed ? 50 : 100;
  const pct = Math.max(3, Math.min(span, Math.abs(v) / m * span));
  if (mixed)
    return `<span class="wi-stmid"></span><span class="${v >= 0 ? "wi-stpos" : "wi-stneg"}" style="width:${pct.toFixed(1)}%"></span>`;
  return `<span class="wi-ffill ${v >= 0 ? "wi-bf-up" : "wi-bf-down"}" style="width:${pct.toFixed(1)}%"></span>`;
}
function wiFig(label, bars){ return `<div class="wi-fig"><div class="wi-figl">${esc(label)}</div>${bars}</div>`; }
function wiFigs(cards){ return `<div class="wi-figs">${cards.join("")}</div>`; }

// ---- small shared maths for the panels (all on the real trades' R, scaled by planned risk) ----
function wiTone3(v){ return v > 0 ? "up" : v < 0 ? "down" : "flat"; }
function wiCell(v, t){ return `<span class="v ${t || ""}">${v}</span>`; }
function wiNowWiRow(k, a, b){ return `<div class="wi-nowwi-r"><span class="k">${esc(k)}</span>${a}${b}</div>`; }
function wiSortTrips(trips){ return (trips || []).slice().sort((a, b) => (a.at || 0) - (b.at || 0)); }
function wiTotalR(trips){ return (trips || []).reduce((s, t) => s + (t.r || 0), 0); }
function wiWorstDrawR(trips){
  let cum = 0, peak = 0, dd = 0;
  wiSortTrips(trips).forEach(t => { cum += t.r || 0; peak = Math.max(peak, cum); dd = Math.max(dd, peak - cum); });
  return dd;
}
function wiCumUsd(trips, risk){
  let c = 0;
  return wiSortTrips(trips).map(t => { c += (t.r || 0) * risk; return [t.at, Math.round(c * 1e4) / 1e4]; });
}

// A two-line dollar curve for the size and strategies panels, with the same y axis, dates and hover
// as the running-result curve (wiPlot). Series A is the pick/what-if (accent), B the reference
// (muted). Values are dollars.
// Both lines start at $0 at the first trade, and a line that ends before the other is carried flat to
// the last date (item 12), so neither hangs in the air. The y-axis shows a negative as "-$10.00", not
// "$-10.00" (item 11).
function wiCurveZero(a, b){
  const starts = [a, b].filter(s => s.length).map(s => s[0][0]);
  const ends = [a, b].filter(s => s.length).map(s => s[s.length - 1][0]);
  if (!starts.length) return [a, b];
  const s0 = Math.min(...starts), e0 = Math.max(...ends);
  const fix = s => {
    if (!s.length) return s;
    const out = [[s0, 0]].concat(s);
    if (out[out.length - 1][0] < e0) out.push([e0, out[out.length - 1][1]]);
    return out;
  };
  return [fix(a), fix(b)];
}
function wiDollarCurve(a, b, legend){
  const [aa, bb] = wiCurveZero(a, b);
  return `<div class="wi-curve"><div class="wi-ch">${legend || ""}<span class="mut">your closed trades</span></div>
    ${wiPlot(aa, bb, {fmt: v => fmtUsdS(v), axisFmt: v => fmtUsd(v).replace(/^\$-/, "-$"), labelA: "", labelB: "",
      aria: "your closed trades in dollars", empty: "Not enough closed trades to chart yet."})}</div>`;
}
// Item 7: a chance is never shown as 0% or 100%. Below 1% reads "under 1%", above 99% "over 99%".
// null (too few trades, or only wins or only losses) has no number.
function wiChanceText(v){
  if (v == null) return null;
  if (v < 0.01) return "under 1%";   // 0 too: none of the simulated runs got there, which is not never
  if (v > 0.99) return "over 99%";
  return Math.round(v * 100) + "%";
}

// the real positions open now, from the what-if payload (whatif.build open_positions): the same
// open join the worst case uses, each with its stop loss in dollars. Used by "if everything went
// wrong now" to total the stops of what is open now.
function wiOpenPositions(data){
  return (data && data.open_positions) || [];
}
function wiStopLoss(p){
  return isN(p.stop_loss_usd) ? Number(p.stop_loss_usd) : null;
}

// the basis name as a plain phrase for a sentence
function wiBasisWord(b){ return {live: "real trades", paper: "paper trades", backtest: "past tests"}[b] || "trades"; }

// ---- the five panels ----

// the size numbers, all from the chosen pool's R scaled by planned risk, in one place so the
// sentence, the figures, the chart and the Details table are built from exactly the same values.
function wiSizeNums(sz, risk){
  const nowRisk = isN(sz.now_risk_usd) ? sz.now_risk_usd : null;
  const trips = sz.trips || [];
  const totalR = wiTotalR(trips), ddR = wiWorstDrawR(trips);
  return {nowRisk, risk, trips, totalR, ddR,
    madeNow: totalR * nowRisk, madeWi: totalR * risk, dropNow: ddR * nowRisk, dropWi: ddR * risk,
    dir: totalR > 0 ? "made" : totalR < 0 ? "lost" : "even", tone: wiTone3(totalR),
    basisWord: wiBasisWord(sz.basis)};
}
function wiSizeSentence(n){
  if (n.totalR === 0) return wiSay(`At any trade size my ${esc(n.basisWord)} came out <b>exactly even</b>: ${esc(fmtUsd(0))}.`);
  const made = `<b class="${n.tone}">${n.dir} ${esc(fmtUsd(Math.abs(n.madeWi)))}</b>`;
  if (Math.abs(n.risk - n.nowRisk) < 0.005)
    return wiSay(`At <span class="wi-ctl">${esc(fmtUsd(n.risk))}</span> a trade, the same as now, nothing changes: I ${made.replace(n.dir, "still " + n.dir)}.`);
  const nowPhrase = n.madeNow > 0 ? "making " + fmtUsd(n.madeNow) : n.madeNow < 0 ? "losing " + fmtUsd(Math.abs(n.madeNow)) : "breaking even";
  return wiSay(`If each trade risked <span class="wi-ctl">${esc(fmtUsd(n.risk))}</span> instead of ${esc(fmtUsd(n.nowRisk))}, I would have ${made} instead of ${esc(nowPhrase)}.`);
}
// the three figure cards. ``whPending`` greys the what-if loss-limit chance while the server value
// for this exact size is still on its way, so a chance that belongs to another size is never shown.
function wiSizeFigs(sz, risk){
  const n = wiSizeNums(sz, risk);
  const noChance = sz.room_known ? (sz.enough ? "no chance for this pool" : "not enough trades") : "loss limit not known";
  const whPending = isN(sz.risk_usd) && Math.abs(sz.risk_usd - risk) > 0.0005;
  const chTxt = v => { const t = wiChanceText(v); return t == null ? `<span class="mut">${esc(noChance)}</span>` : t; };
  const chVal = v => (v == null ? 0 : v * 100);
  const resMax = Math.max(Math.abs(n.madeNow), Math.abs(n.madeWi));
  const dropMax = Math.max(n.dropNow, n.dropWi);
  const resTone = n.tone;
  const result = wiFig("Result",
    wiFBar("Now", n.madeNow, resMax, fmtUsdS(n.madeNow), resTone === "up" ? "wi-bf-up" : "wi-bf-down", false, resTone) +
    wiFBar("What if", n.madeWi, resMax, fmtUsdS(n.madeWi), resTone === "up" ? "wi-bf-up" : "wi-bf-down", true, resTone));
  const drop = wiFig("Worst drop",
    wiFBar("Now", n.dropNow, dropMax, "-" + fmtUsd(n.dropNow), "wi-bf-down", false, "down") +
    wiFBar("What if", n.dropWi, dropMax, "-" + fmtUsd(n.dropWi), "wi-bf-down", true, "down"));
  const chance = wiFig("Chance to hit the loss limit",
    wiFBar("Now", chVal(sz.chance_now), 100, chTxt(sz.chance_now), "wi-bf-ac", false, "ac") +
    wiFBar("What if", chVal(sz.chance_whatif), 100,
      `<span class="${whPending ? "pending" : ""}"${whPending ? ' title="updating for this size"' : ""}>${chTxt(sz.chance_whatif)}</span>`,
      "wi-bf-ac" + (whPending ? " pending" : ""), true, "ac"));
  return wiFigs([result, drop, chance]);
}
function wiSizeCurve(sz, risk){
  const n = wiSizeNums(sz, risk);
  return wiDollarCurve(wiCumUsd(n.trips, risk), wiCumUsd(n.trips, n.nowRisk),
    `<span class="wi-leg"><span class="wi-lk"><span class="wi-dot wi-dw"></span>what if (${esc(fmtUsd(risk))}) ends ${esc(fmtUsdS(n.totalR * risk))}</span><span class="wi-lk"><span class="wi-dot wi-dr"></span>now (${esc(fmtUsd(n.nowRisk))}) ends ${esc(fmtUsdS(n.madeNow))}</span></span>`);
}
function wiSizeTable(sz, risk){
  const n = wiSizeNums(sz, risk);
  const noChance = sz.room_known ? (sz.enough ? "no chance for this pool" : "not enough trades") : "loss limit not known";
  const chance = v => { const t = wiChanceText(v); return t == null ? `<span class="mut">${esc(noChance)}</span>` : t; };
  const whPending = isN(sz.risk_usd) && Math.abs(sz.risk_usd - risk) > 0.0005;
  const chanceWi = whPending ? `<span class="pending" title="updating for this size">${chance(sz.chance_whatif)}</span>` : chance(sz.chance_whatif);
  const nowLabel = sz.now_risk_is_cap ? `NOW, ${fmtUsd(n.nowRisk)} (your limit)` : `NOW, ${fmtUsd(n.nowRisk)}`;
  return `<div class="wi-nowwi"><div class="wi-nowwi-h"><span></span><span>${esc(nowLabel)}</span><span>WHAT IF, ${esc(fmtUsd(risk))}</span></div>
    ${wiNowWiRow("Your trades would have made", wiCell(fmtUsdS(n.madeNow), n.tone), wiCell(fmtUsdS(n.madeWi)))}
    ${wiNowWiRow("Worst drop", wiCell("-" + fmtUsd(n.dropNow), "down"), wiCell("-" + fmtUsd(n.dropWi)))}
    ${wiNowWiRow("Chance to reach the loss limit", wiCell(chance(sz.chance_now)), wiCell(chanceWi))}
    </div>${sz.note ? `<div class="wi-est">${esc(sz.note)}</div>` : ""}`;
}
function wiSizePanel(data, state){
  const sz = state.size.data;
  if (!sz) return wiPanelShell("size", wiSay("Working out the sizes ..."), "", "", state);
  const nowRisk = isN(sz.now_risk_usd) ? sz.now_risk_usd : null;
  if (nowRisk == null || !(sz.trips || []).length)
    return wiPanelShell("size", wiSay(esc(sz.note || "No trades to base a size on yet.")), "", "", state);
  const risk = wiSizeRisk();
  const mn = Math.max(0.01, Math.round(nowRisk * 0.3 * 100) / 100);
  const mx = Math.round(nowRisk * 2.2 * 100) / 100;
  const step = Math.max(0.01, Math.round(nowRisk / 20 * 100) / 100);
  const slider = `<div class="wi-slider"><div class="wi-slider-top"><span class="wi-slider-val">${fmtUsd(risk)}</span><span class="mut">risk per trade</span></div>
    <input type="range" data-wirisk min="${mn}" max="${mx}" step="${step}" value="${risk}" aria-label="risk per trade">
    <div class="wi-slider-ends"><span>${fmtUsd(mn)} a trade</span><span>${fmtUsd(mx)} a trade</span></div></div>`;
  const poolN = isN(sz.used) ? sz.used : (sz.trips || []).length;
  const summary = wiFewWarn(poolN, "trade") + slider + `<div id="wi-figs">${wiSizeFigs(sz, risk)}</div><div id="wi-chartbox">${wiSizeCurve(sz, risk)}</div>`;
  return wiPanelShell("size", wiSizeSentence(wiSizeNums(sz, risk)), summary, wiSizeTable(sz, risk), state);
}

function wiStrategiesPanel(data, state){
  const sz = state.size.data;
  if (!sz) return wiPanelShell("strategies", wiSay("Working it out ..."), "", "", state);
  const nowRisk = isN(sz.now_risk_usd) ? sz.now_risk_usd : null;
  const trips = sz.trips || [];
  if (nowRisk == null || !trips.length)
    return wiPanelShell("strategies", wiSay(esc(sz.note || "No trades to turn on or off yet.")), "", "", state);
  if (!sz.per_strategy)
    return wiPanelShell("strategies", wiSay(`${esc(wiBasisWord(sz.basis))} have no per-strategy split, so this cannot turn one off. Switch "Based on" to real trades to use it.`), "", "", state);
  const strats = Array.from(new Set(trips.map(t => t.strategy))).sort();
  const off = state.stratOff || {};
  const netOf = n => wiTotalR(trips.filter(t => t.strategy === n)) * nowRisk;
  const kept = trips.filter(t => !off[t.strategy]);
  const total = wiTotalR(kept) * nowRisk, worst = wiWorstDrawR(kept) * nowRisk;
  const allTotal = wiTotalR(trips) * nowRisk, allWorst = wiWorstDrawR(trips) * nowRisk;
  const offNames = strats.filter(n => off[n]);
  // a plain-English result for a dollar figure. Nobody "makes" a smaller loss, so when both totals
  // are losses the change reads "lost $X less" (or "more"); a cross-sign change states both sides.
  const rw = v => v > 0 ? `made ${fmtUsd(v)}` : v < 0 ? `lost ${fmtUsd(Math.abs(v))}` : "broke even";
  const rwIng = v => v > 0 ? `making ${fmtUsd(v)}` : v < 0 ? `losing ${fmtUsd(Math.abs(v))}` : "breaking even";
  const changePhrase = (now, all) => {
    const d = now - all;
    if (Math.abs(d) < 0.005) return now >= 0 ? "made the same" : "lost the same";
    if (now >= 0 && all >= 0) return `made <b class="${d > 0 ? "up" : "down"}">${fmtUsd(Math.abs(d))} ${d > 0 ? "more" : "less"}</b>`;
    if (now <= 0 && all <= 0) return `lost <b class="${d > 0 ? "up" : "down"}">${fmtUsd(Math.abs(d))} ${d > 0 ? "less" : "more"}</b>`;
    return null;   // the two straddle zero
  };
  let sentence;
  if (!offNames.length){
    sentence = wiSay(`With all my strategies on, my ${esc(wiBasisWord(sz.basis))} <b class="${wiTone3(allTotal)}">${rw(allTotal)}</b>.`);
  } else {
    const who = offNames.length === 1 ? `<span class="wi-ctl">${esc(offNames[0])}</span>` : `${offNames.length} strategies`;
    const ph = changePhrase(total, allTotal);
    sentence = ph
      ? wiSay(`Without ${who}, I would have ${ph}: ${rw(total)} instead of ${rwIng(allTotal)}.`)
      : wiSay(`Without ${who}, I would have <b class="${wiTone3(total)}">${rw(total)}</b> instead of ${rwIng(allTotal)}.`);
  }
  // the toggles, listed best to worst; a centred bar (a gain to the right, a loss to the left). The
  // per-strategy nets sum to the all-on result, so the rows add up to the sentence.
  const sorted = strats.slice().sort((a, b) => netOf(b) - netOf(a));
  const maxAbs = Math.max(0.01, ...sorted.map(n => Math.abs(netOf(n))));
  const toggles = sorted.map(n => {
    const on = !off[n], net = netOf(n), pct = Math.min(50, Math.abs(net) / maxAbs * 50);
    const bar = net >= 0 ? `<span class="wi-stpos" style="width:${pct.toFixed(1)}%"></span>`
      : `<span class="wi-stneg" style="width:${pct.toFixed(1)}%"></span>`;
    return `<div class="wi-strat${on ? "" : " off"}"><button type="button" class="wi-toggle${on ? " on" : ""}" data-wistrat="${esc(n)}" role="switch" aria-checked="${on}" aria-label="${esc(n)}"><span class="wi-toggle-k"></span></button>
      <span class="wi-strat-n">${esc(n)}</span><span class="wi-stbar"><span class="wi-stmid"></span>${bar}</span>
      <span class="wi-strat-net ${wiTone3(net)}">${fmtUsdS(net)}</span></div>`;
  }).join("");
  const curve = wiDollarCurve(wiCumUsd(kept, nowRisk), wiCumUsd(trips, nowRisk),
    `<span class="wi-leg"><span class="wi-lk"><span class="wi-dot wi-dw"></span>your pick ends ${esc(fmtUsdS(total))}</span><span class="wi-lk"><span class="wi-dot wi-dr"></span>all on ends ${esc(fmtUsdS(allTotal))}</span></span>`);
  const sub = wiSub("Turn a strategy off to see the result without it. Listed best to worst; the rows add up to the result with all on.");
  const details = `<div class="wi-box"><div class="wi-box-hd">With the strategies you left on, your ${esc(wiBasisWord(sz.basis))} would have made</div>
    <div class="wi-big ${wiTone3(total)}">${fmtUsdS(total)}</div>
    <div class="wi-subcols"><span><b>WORST DROP</b><br><span class="down">-${esc(fmtUsd(worst))}</span></span>
      <span><b>WITH ALL ON</b><br>${fmtUsdS(allTotal)} <span class="mut">/ -${esc(fmtUsd(allWorst))} drop</span></span></div>
    <div class="wi-est">Dollars at your current risk of ${esc(fmtUsd(nowRisk))} a trade, on your ${esc(wiBasisWord(sz.basis))}. An estimate from past prices, not advice.</div></div>`;
  return wiPanelShell("strategies", sentence, wiFewWarn(trips.length, "trade") + sub + `<div class="wi-strats">${toggles}</div>` + curve, details, state);
}

function wiNotTakenPanel(data, state){
  const h = data.headline || {};
  if (!h.signals){
    const msg = h.catching_up
      ? "Prices are catching up on the signals I did not trade. Check back in a moment."
      : "Every signal was traded. Nothing was left out.";
    return wiPanelShell("nottaken", wiSay(esc(msg)), "", "", state);
  }
  const inDollars = isN(h.net_usd);
  const net = inDollars ? h.net_usd : (isN(h.net_r) ? h.net_r : 0);
  const tone = h.verdict === "about even" ? "flat" : wiTone(net);
  const dir = net > 0 ? "made" : net < 0 ? "lost" : "came out even";
  const amt = net === 0 ? "" : " " + (inDollars ? fmtUsd(Math.abs(net)) : wiR(Math.abs(net)));
  const openUnclear = (h.open || 0) + (h.unclear || 0);
  let verdict;
  if (net < 0) verdict = openUnclear ? "My limits have saved me money so far" : "My limits saved me money";
  else if (net > 0) verdict = openUnclear ? "My limits have cost me money so far" : "My limits cost me money";
  else verdict = "My limits came out about even";
  const caveat = openUnclear
    ? `. ${[h.open ? `${h.open} ${h.open === 1 ? "is" : "are"} still open` : "", h.unclear ? `${h.unclear} ${h.unclear === 1 ? "is" : "are"} unclear` : ""].filter(Boolean).join(" and ")}.` : ".";
  const sentence = wiSay(`The <b>${h.signals}</b> signal${h.signals === 1 ? "" : "s"} my limits refused would have <b class="${tone}">${esc(dir + amt)}</b>. ${esc(verdict)}${caveat}`);
  // the per-rule summary: one bar row per rule that blocked a trade; the rows add up to the sentence.
  const rules = data.by_rule || [];
  const vOf = r => (isN(r.net_usd) ? r.net_usd : (isN(r.net_r) ? r.net_r : 0));
  const maxAbs = Math.max(0.01, ...rules.map(r => Math.abs(vOf(r))));
  const rMixed = rules.some(r => vOf(r) > 0) && rules.some(r => vOf(r) < 0);
  const rrows = rules.map(r => {
    const v = vOf(r);
    const disp = isN(r.net_usd) ? fmtUsdS(r.net_usd) : wiR(r.net_r, true);
    return `<div class="wi-lrow"><div class="wi-rk">${esc(r.label)}<small>${r.count} refused</small></div>
      <div class="wi-ltrack">${wiRowBar(v, maxAbs, rMixed)}</div>
      <span class="wi-fval ${wiTone(v)}">${disp}</span></div>`;
  }).join("");
  const sub = wiSub(rules.length > 1 ? "One row per rule that blocked a trade. The rows add up to the total." : "The rule that blocked these trades.");
  const details = wiHeadline(h, data) + wiRuleTable(data.by_rule || [], state.rule) + wiCurveCard(data)
    + wiHonesty(data) + wiList(data.signals || [], state) + wiFootnote(data);
  return wiPanelShell("nottaken", sentence, wiFewWarn(h.signals, "signal") + sub + `<div class="wi-lrows">${rrows}</div>`, details, state);
}

function wiLimitPanel(data, state){
  const es = data.extra_slots || {}; const rows = es.rows || [];
  if (!rows.length)
    return wiPanelShell("limit", wiSay("Not enough refused signals to say what a bigger limit would have changed."), "", "", state);
  // candidates is how many signals this limit has actually refused. With none refused, a stepper full
  // of zeros would be noise, so say it plainly instead.
  if (es.candidates === 0)
    return wiPanelShell("limit", wiSay("Your limit has not refused any trade yet, so a bigger limit would have changed nothing."), "", "", state);
  const base = es.max_open_positions;
  const maxExtra = Math.max(...rows.map(r => r.extra || 0));
  const extra = Math.max(0, Math.min(maxExtra, state.limitExtra == null ? 1 : state.limitExtra));
  const sel = rows.find(r => (r.extra || 0) === extra) || rows[0];
  const baseRow = rows.find(r => r.baseline) || rows[0];
  const baseTaken = (baseRow && isN(baseRow.taken)) ? baseRow.taken : 0;
  const delta = (sel && baseRow && isN(sel.net_usd) && isN(baseRow.net_usd)) ? sel.net_usd - baseRow.net_usd : null;
  // "extra" trades are the ones the bigger limit lets through: taken at that limit minus taken at
  // today's limit. ``taken`` from the engine is the TOTAL taken at a limit, not the extra.
  const moreTaken = sel ? Math.max(0, (sel.taken || 0) - baseTaken) : 0;
  const curLimit = base != null ? base + (sel ? (sel.extra || 0) : 0) : null;
  const stepper = `<span class="wi-stepper"><button type="button" class="wi-step" data-wilimitstep="-1" aria-label="fewer">${esc("−")}</button><b class="wi-stepper-v">${curLimit != null ? curLimit : "n/a"}</b><button type="button" class="wi-step" data-wilimitstep="1" aria-label="more">+</button></span>`;
  let sentence;
  if (!sel || !sel.extra || moreTaken === 0){
    sentence = wiSay(`With ${stepper} open trades, the same as your limit now, <b>no more trades</b> would have been taken.`);
  } else {
    const dPhrase = delta == null ? wiR(sel.net_r, true) : `<b class="${wiTone3(delta)}">${esc(fmtUsdS(delta))}</b>`;
    sentence = wiSay(`With ${stepper} open trades instead of ${base}, <b>${moreTaken}</b> more trade${moreTaken === 1 ? "" : "s"} would have been taken: ${dPhrase}.`);
  }
  // the slot rows: the baseline shows no bar (item 7: zero is no bar, never a half-full track). The
  // deltas grow from a centre line when some raise and some lower the result (item 16).
  const deltaOf = r => (!r.baseline && isN(r.net_usd) && isN(baseRow.net_usd)) ? r.net_usd - baseRow.net_usd : null;
  const dMax = Math.max(0.01, ...rows.map(r => Math.abs(deltaOf(r) || 0)));
  const dMixed = rows.some(r => (deltaOf(r) || 0) > 0) && rows.some(r => (deltaOf(r) || 0) < 0);
  const slotRows = rows.map(r => {
    const d = deltaOf(r);
    const rMore = Math.max(0, (r.taken || 0) - baseTaken);
    const lab = r.baseline ? `Your limit now (${r.limit})` : `${r.limit} open trades`;
    const sub = r.baseline ? `${es.candidates || 0} signal${es.candidates === 1 ? "" : "s"} refused`
      : `${rMore} refused signal${rMore === 1 ? "" : "s"} taken`;
    const val = r.baseline ? `<span class="wi-fval mut">0 more</span>`
      : (d == null ? `<span class="wi-fval ${wiTone(r.net_r)}">${wiR(r.net_r, true)}</span>`
        : `<span class="wi-fval ${wiTone3(d)}">${fmtUsdS(d)}</span>`);
    const bar = r.baseline ? "" : wiRowBar(d || 0, dMax, dMixed);
    return `<div class="wi-lrow${(r.extra || 0) === extra ? " on" : ""}"><div class="wi-rk">${esc(lab)}<small>${sub}</small></div><div class="wi-ltrack">${bar}</div>${val}</div>`;
  }).join("");
  const sub = wiSub("Raising the limit lets refused trades through. More open trades also make the worst drop bigger.");
  const earlier = es.earlier_limits || [];
  const was = earlier.length ? `<div class="wi-est">Your max was ${earlier.map(esc).join(" or ")} for some of these. Extra trades are counted from the max in force then.</div>` : "";
  const details = `<div class="wi-box"><div class="wi-box-hd">With ${sel && sel.extra ? `${sel.extra} more open trade${sel.extra > 1 ? "s" : ""}` : "your limit"} allowed, you would have</div>
    <div class="wi-big ${wiTone3(delta)}">${delta == null ? "n/a" : fmtUsdS(delta) + " more"}</div>
    <div class="wi-subcols"><span><b>EXTRA TRADES TAKEN</b><br>${moreTaken}</span>
      <span><b>RESULT THEN</b><br><span class="${wiTone3(sel && sel.net_r)}">${sel && isN(sel.net_usd) ? fmtUsdS(sel.net_usd) : wiR(sel && sel.net_r, true)}</span></span></div>
    ${h_fewtrust(moreTaken, sel && sel.baseline)}<div class="wi-est">${esc(data.disclaimer || "An estimate from past prices, not advice. More open trades also make the worst drop bigger.")}</div></div>${was}`;
  return wiPanelShell("limit", sentence, wiFewWarn(moreTaken, "trade") + sub + `<div class="wi-lrows">${slotRows}</div>`, details, state);
}
// a "too few to trust yet" chip when the extra trades the bigger limit lets through are few
function h_fewtrust(moreTaken, baseline){
  return (!baseline && moreTaken > 0 && moreTaken < 20)
    ? `<span class="wi-fewtrust">too few to trust yet</span>` : "";
}

// What each open trade loses from NOW if its stop is hit: the way from entry to the stop it has now,
// plus the gain (or minus the loss) it holds at this moment, because the account's value already holds
// that. Null when the stop or the price is not known; 0 when the price is already past the stop.
function wiLossNow(p){
  const q = (trading().positions || []).find(x => x.strategy === p.strategy && x.symbol === p.symbol && x.connection === p.connection);
  if (!q || q.stop == null || !isN(q.stop) || !isN(q.entry) || !isN(q.qty)) return null;
  const open = positionOpenPnl(q);
  if (open == null || !isN(open)) return null;
  const d = String(q.side || p.side).toLowerCase() === "short" ? -1 : 1;
  return Math.max(0, (q.entry - q.stop) * q.qty * d + open);
}
// The room the account of these trades has to its loss limit, as its venue reports it, else to the
// limit set here. Null when the trades are not all on one account, so one room never answers for two.
function wiRoomNow(pos){
  const conns = [...new Set(pos.map(p => p.connection))];
  if (conns.length !== 1 || !conns[0]) return null;
  // a trade of this account that is not in the list would use the same room: then no claim
  if ((trading().positions || []).filter(x => x.connection === conns[0]).length !== pos.length) return null;
  const live = (trading().live_accounts || {})[conns[0]] || {};
  if (!live.error && live.loss_room != null && isN(live.loss_room)) return {usd: Number(live.loss_room), by: "the account's own loss limit"};
  const own = ((trading().floor_odds || {}).connections || {})[conns[0]] || {};
  return own.room_left_usd != null && isN(own.room_left_usd) ? {usd: Number(own.room_left_usd), by: "the loss limit you set"} : null;
}
function wiWorstPanel(data, state){
  const a = data.all_at_once || {};
  const pos = wiOpenPositions(data);
  // from now when every trade that has a stop can be measured from now; else all of them from entry.
  // One measure for the rows, the total and the bar, and the words say which.
  const nowLoss = pos.map(wiLossNow), hasStop = pos.map((p, i) => nowLoss[i] != null || isN(wiStopLoss(p)));
  const fromNow = pos.some((p, i) => hasStop[i]) && pos.every((p, i) => !hasStop[i] || nowLoss[i] != null);
  const lossOf = i => !hasStop[i] ? null : fromNow ? nowLoss[i] : wiStopLoss(pos[i]);
  const known = pos.map((p, i) => lossOf(i)).filter(v => v != null);
  const noStop = pos.length - known.length;
  const totalLoss = known.reduce((x, v) => x + v, 0);
  const lossMax = Math.max(0.01, ...known);
  const sumRows = pos.map((p, i) => {
    const loss = lossOf(i);
    const side = String(p.side || "").toLowerCase() === "short" ? "short" : "long";
    const pct = loss ? Math.max(3, Math.min(100, loss / lossMax * 100)) : 0;
    const val = loss != null ? `<span class="wi-fval down">${loss < 0.005 ? fmtUsd(0) : "-" + fmtUsd(loss)}</span>` : `<span class="wi-fval mut">no known stop</span>`;
    return `<div class="wi-lrow"><div class="wi-rk"><span>${esc(p.strategy || "")} <span class="${side === "long" ? "up" : "down"}">${side.toUpperCase()}</span> ${esc(wiShort(p.symbol))}</span></div>
      <div class="wi-ltrack">${pct ? `<span class="wi-ffill wi-bf-down" style="width:${pct.toFixed(1)}%"></span>` : ""}</div>${val}</div>`;
  }).join("");
  const noStopNote = noStop
    ? ` ${noStop} open trade${noStop === 1 ? " has" : "s have"} no known stop, so ${noStop === 1 ? "it is" : "they are"} not counted.` : "";
  const room = fromNow && !noStop ? wiRoomNow(pos) : null;
  const left = room ? room.usd - totalLoss : null;
  let sentence, wbar = "";
  if (!pos.length){
    sentence = wiSay("No trade is open right now, so nothing is at risk this moment.");
  } else if (!known.length){
    // every open trade is missing its stop: nothing can be totalled
    sentence = wiSay(`I have <b>${pos.length}</b> open trade${pos.length === 1 ? "" : "s"}, but ${pos.length === 1 ? "it has no" : "none has a"} known stop, so the loss cannot be counted.`);
  } else {
    const lead = noStop ? `If the <b>${known.length}</b> open trade${known.length === 1 ? "" : "s"} with a known stop hit ${known.length === 1 ? "it" : "them"} now, I would`
      : known.length === 1 ? "If my open trade hit its stop now, I would"
      : `If all <b>${known.length}</b> open trades hit their stops now, I would`;
    const rest = left == null ? "" : left >= 0
      ? ` and have <b class="up">${esc(fmtUsd(left))} room left</b>`
      : ` and be <b class="down">${esc(fmtUsd(-left))} past my loss limit</b>`;
    sentence = wiSay(`${lead} <b class="down">lose ${esc(fmtUsd(totalLoss))}${fromNow ? "" : " from entry"}</b>${rest}.${esc(noStopNote)}`);
    if (room && room.usd > 0){
      const at = Math.max(0, Math.min(100, left / room.usd * 100));
      wbar = `<div class="wi-wbar"><div class="wi-wseg"><span class="wi-wlost" style="width:${(100 - at).toFixed(1)}%"></span><span class="wi-wmk" style="left:${at.toFixed(1)}%"></span></div>
        <div class="wi-wends"><span class="lo">loss limit<br><b>${esc(fmtUsd(0))} room</b></span><span class="mid">after the stops<br><b>${esc(fmtUsd(Math.max(0, left)))} room</b></span><span class="hi">today<br><b>${esc(fmtUsd(room.usd))} room</b></span></div></div>`;
    }
  }
  const sub = room ? wiSub(`Room to ${room.by}. The mark is where the stops would leave it.`) : "";
  // the worst PAST moment, a separate block, from the corrected timeline walk (read with fallbacks
  // so the page works before and after that correction is merged)
  const low = a.worst_case_low_usd, floor = a.floor_usd, several = a.accounts > 1;
  const unjudged = (a.accounts_not_judged || []).map(esc).join(", "), noFloor = (a.accounts_without_floor || []).map(esc).join(", ");
  let floorLine;
  if (a.floor_known && isN(low) && isN(floor)){
    floorLine = `<div class="wi-n"><span class="k">Loss limit at the worst moment</span>
      <span class="v ${a.floor_breached ? "down" : "up"}">${fmtUsdS(low)} of ${fmtUsd(floor)}${a.floor_breached ? `, would breach${several && (a.accounts_breached || []).length ? " on " + a.accounts_breached.map(esc).join(", ") : ""}` : ""}</span>${
        unjudged ? `<span class="wi-est">not judged: ${unjudged}</span>` : ""}</div>`;
  } else {
    // each account is judged by its own real trades and its own limit: say which one could not be
    const why = several && unjudged ? `cannot be judged for ${unjudged}: no real trade there to size it by`
      : several && noFloor && floor != null ? `no loss limit set for ${noFloor}`
      : !isN(data.headline && data.headline.risk_per_trade_usd) && !several ? "no real trade yet, so this shows R only and does not judge the loss limit"
      : (floor == null ? "no loss limit set" : "not known for this period");
    floorLine = `<div class="wi-n"><span class="k">Loss limit</span><span class="v mut">${why}</span></div>`;   // names are escaped above
  }
  const where = (a.accounts > 1 && a.worst_case_connection) ? ` on ${esc(a.worst_case_connection)}` : "";
  const worstCase = isN(a.worst_case_stop_usd)
    ? `<div class="wi-n"><span class="k">Worst case at that moment</span><span class="v down">-${fmtUsd(Math.abs(a.worst_case_stop_usd))}</span></div>` : "";
  // Item 18: dollars first where known, R beside. worst_drawdown_usd is the drop in dollars.
  const ddUsd = a.worst_drawdown_usd, ddR = a.worst_drawdown_r;
  const dropVal = isN(ddUsd)
    ? `-${fmtUsd(Math.abs(ddUsd))} <span class="mut">(${esc(wiR(ddR != null ? -Math.abs(ddR) : null, true))})</span>`
    : wiLoss(ddR);
  const notCounted = a.not_counted ? `<div class="wi-est">${a.not_counted} signal${a.not_counted > 1 ? "s" : ""} not counted (prices or result not known).</div>` : "";
  const osLine = data.open_stop ? `<div class="wi-n" title="${esc(data.open_stop.says || "")}"><span class="k">Cost of stops at the US open</span><span class="v">${data.open_stop.r ? wiLoss(data.open_stop.r) : "0 R"}</span>${data.open_stop.not_charged ? `<span class="wi-est">${data.open_stop.not_charged} older not charged</span>` : ""}</div>` : "";
  const momLine = a.worst_case_open ? `<div class="wi-n" title="Real and what-if trades open together when it would have been worst"><span class="k">Open at the worst moment</span><span class="v mut">${a.worst_case_open}</span></div>` : "";
  const openLine = (a.open_now || a.real_open) ? `<div class="wi-n"><span class="k">Open now</span><span class="v mut">${a.open_now || 0} what if, ${a.real_open || 0} real</span></div>` : "";
  const past = (a.trades || a.max_concurrent || isN(a.worst_case_stop_usd))
    ? `<div class="wi-box wi-worst-past"><div class="wi-box-hd">The worst past moment${where}</div>
        <div class="wi-hgrid">
          <div class="wi-n"><span class="k">Most what-if open at once</span><span class="v">${a.max_concurrent != null ? a.max_concurrent : "n/a"}</span></div>
          <div class="wi-n"><span class="k">Worst running drop</span><span class="v down">${dropVal}</span></div>
          ${momLine}${worstCase}${floorLine}${openLine}${osLine}
        </div>${notCounted}
        <div class="wi-est">An estimate from past prices, not advice. These trades could not all have been taken, and nothing here suggests changing a limit.</div></div>`
    : "";
  const stopsNote = pos.length ? `<div class="wi-est">Measured from ${fromNow ? "the price now" : "each entry, not from the price now"}. Stops can slip in fast markets, so the real loss could be a little larger.</div>` : "";
  const summary = wbar + (sumRows ? `<div class="wi-lrows">${sumRows}</div>` : "") + stopsNote;
  return wiPanelShell("worst", sentence, sub + summary, past, state);
}

// fill the #v-whatif container: install the handlers once, load the report for the current scope
// and rule (a no-op when already loaded), then paint. ensureWhatif re-renders on completion.
export function paintWhatif(){
  wireWhatif();
  // the page can be opened by a direct link, before the Overview loaded the paper tracks; load
  // them here too so the Real | Paper | What if switch offers Paper when a paper track exists.
  try { if (D && D.paper === null && typeof loadPaper === "function") loadPaper(); } catch (e){ /* desk not ready */ }
  ensureWhatif();
  // the size, strategies and limit choices show the "Based on" pool counts and (for size) the
  // loss-limit chance, which come from the size scenario; load it on first paint so they are not
  // left at zero until a choice is clicked.
  if (["size", "strategies", "limit"].includes(WI.choice)) ensureSize();
  ensurePaperAccounts();
  const el = typeof document !== "undefined" ? document.getElementById("v-whatif") : null;
  if (el) setHTML(el, whatifPage(WI.data, WI));   // only when it changed: an open list or a pointer on a chart stays
  wiPaintHow();   // keep the How it works window in step (it is a body-level overlay)
}
