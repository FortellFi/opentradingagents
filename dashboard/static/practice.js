/** The Practice run dialog: the exact order the real account would place for a strategy's
 *  next signal, what is lost if its stop is hit, and every check a real order goes through.
 *  It calls /api/practice, which sends NOTHING to the venue. Top-level names here are unique
 *  (PR / prun*) because the render test inlines page modules into one scope.
 */
import {esc, isNum} from "./util.js";
import {assetMark} from "./assetmark.js";
import {post} from "./app.js";
import {fmtP, fmtUsd, fmtUsdS} from "./state.js";
import {canGoLive} from "./detail.js";

export const PR = {open: false, strategy: "", symbol: "", phase: "idle", data: null, err: "", lastFocus: null};

export function openPractice(strategy, symbol){
  PR.open = true; PR.strategy = strategy; PR.symbol = String(symbol || "").toUpperCase();
  PR.phase = "loading"; PR.data = null; PR.err = "";
  PR.lastFocus = document.activeElement;
  paintPractice();
  runPractice();
}

export function closePractice(){
  if (!PR.open) return;
  PR.open = false; PR.data = null; PR.err = ""; PR.phase = "idle";
  paintPractice();
  const f = PR.lastFocus; PR.lastFocus = null;
  if (f && f.focus) try { f.focus(); } catch (e) {}
}

async function runPractice(){
  PR.phase = "loading"; PR.err = ""; paintPractice();
  try {
    PR.data = await post("/api/practice", {strategy: PR.strategy, symbol: PR.symbol});
    PR.phase = "result";
  } catch (e){
    PR.err = e.message || "Something went wrong."; PR.phase = "error";
  }
  paintPractice();
}

/* ── pure render (no document): the render test calls prunDialogHTML(state) directly ── */

const PRUN_VIC = {ready: "✓", "would be refused": "!", "could not check": "?"};
const PRUN_VCLS = {ready: "ok", "would be refused": "warn", "could not check": "warn"};

function prunSide(side){ return side === "short" ? `<span class="down">Sell</span>` : `<span class="up">Buy</span>`; }

function prunPct(a, b){
  if (!isNum(a) || !isNum(b) || !b) return "";
  const d = (a - b) / b * 100, s = d >= 0 ? "up" : "down";
  return ` <small class="${s}">${d >= 0 ? "+" : ""}${d.toFixed(d >= 10 || d <= -10 ? 0 : 1)}%</small>`;
}

function prunPlural(n, word){ return `${n} ${word}` + (n === 1 ? "" : "s"); }

/** What a paper run still lacks, for the strip: the same facts as the page's readiness card. */
function prunPaperShort(p){
  const d = p.days, dn = p.days_need, t = p.trades, tn = p.trades_need;
  const ret = p.return_pct, pmin = p.profit_need;
  if (Number.isInteger(d) && Number.isInteger(dn) && d < dn) return `${d} of ${dn} days`;
  if (Number.isInteger(t) && Number.isInteger(tn) && t < tn) return `${t} of ${tn} trades`;
  if (isNum(ret) && isNum(pmin) && ret < pmin) return `${Number.isInteger(dn) ? dn : Math.floor(d || 0)} days, down ${Math.abs(ret).toFixed(1)}%`;
  return "not finished";
}

/** The slim three-step guide: Paper → Practice run (here) → Go live, each with its real
 *  state underneath. It is a guide, not buttons. */
function prunStrip(d){
  const p = (d && d.paper) || {};
  let paperSub;
  if (!p.on_paper) paperSub = `<span class="prun-stepsub">not started</span>`;
  else if (p.ready) paperSub = `<span class="prun-stepsub ok">✓ ${prunPlural(isNum(p.days) ? Math.floor(p.days) : 0, "day")}, ${prunPlural(isNum(p.trades) ? p.trades : 0, "trade")}</span>`;
  else paperSub = `<span class="prun-stepsub">${esc(prunPaperShort(p))}</span>`;
  const step = (cls, name, q, sub) => `<div class="prun-step${cls}">
      <div class="prun-stepn">${esc(name)}</div><div class="prun-stepq">${esc(q)}</div>${sub}</div>`;
  return `<div class="prun-strip" aria-label="Paper, then Practice run, then Go live">
    ${step("", "Paper", "Does it make money?", paperSub)}
    <span class="prun-stepar" aria-hidden="true">›</span>
    ${step(" cur", "Practice run", "Would the next order go through?", `<span class="prun-stepsub">takes seconds, nothing is sent</span>`)}
    <span class="prun-stepar" aria-hidden="true">›</span>
    ${step("", "Go live", "Real orders", `<span class="prun-stepsub">you decide</span>`)}
  </div>`;
}

function prunCheckRow(c){
  const ok = c.ok, cls = ok === true ? "pass" : ok === null ? "soft" : "block";
  const ic = ok === true ? "✓" : ok === null ? "∼" : "✕";
  const fix = c.fix ? `<small>${esc(capFirst(c.fix))}</small>` : "";
  return `<div class="ck-row ${cls}"><span class="ck-ic">${ic}</span><span class="ck-l">${esc(capFirst(c.says))}${fix}</span></div>`;
}

/** The one-line answer, directly under the strip, the same shape in every state: an icon, the
 *  verdict in plain words, and under it (small) only the signal line. Colour by tone. */
const PRUN_BTONE = {ok: "✓", warn: "!", muted: "·"};
function prunBanner(d){
  const b = d.banner || {tone: "muted", text: "Could not check"};
  const ic = PRUN_BTONE[b.tone] || "·";
  const reason = b.reason ? ` <span class="prun-bnr-reason">${esc(b.reason)}</span>` : "";
  const sig = d.signal_line ? `<div class="prun-bnr-sig">${esc(d.signal_line)}</div>` : "";
  return `<div class="prun-bnr ${esc(b.tone || "muted")}">
    <div class="prun-bnr-head"><span class="prun-bnr-ic">${ic}</span><b>${esc(b.text || "")}</b>${reason}</div>
    ${sig}</div>`;
}

function prunPrice(p){ return isNum(p) ? "$" + fmtP(p) : "n/a"; }

function prunOrder(o, fresh){
  if (!o) return "";
  // when the order is too small to place, show the size it WANTED (never a bare 0), under a
  // title that says it is what the order would try
  const qty = o.would_place ? o.qty : (isNum(o.shown_qty) ? o.shown_qty : o.wanted_qty);
  const title = !o.would_place ? "The order it would try" : fresh ? "The order it would place now" : "An order like the next one";
  const cells = [
    [`Entry`, `about ${esc(prunPrice(o.price))}`],
    o.stop != null ? [`Stop`, `${esc(prunPrice(o.stop))}${prunPct(o.stop, o.price)}`] : null,
    o.target != null ? [`Target`, `${esc(prunPrice(o.target))}${prunPct(o.target, o.price)}`] : null,
    isNum(o.leverage) ? [`Leverage`, `${o.leverage}x`] : null,
  ].filter(Boolean);
  const notional = isNum(o.notional_usd) ? ` <small>about ${esc(fmtUsd(o.notional_usd))}</small>` : "";
  const note = o.size_note ? `<div class="prun-risk-sub">${esc(o.size_note)}</div>` : "";   // your own size settings
  return `<div class="prun-sec">${esc(title)}</div>
    <div class="prun-order">${prunSide(o.side)} ${esc(fmtQtyPR(qty))} ${assetMark(o.symbol)}${esc(baseOf(o.symbol))}${notional}</div>${note}
    <div class="btv-pg prun-pg">${cells.map(([k, v]) =>
      `<div class="btv-pcell"><span class="k">${esc(k)}</span><span class="v">${v}</span></div>`).join("")}</div>`;
}

function prunRisk(d){
  const s = d.if_stopped || {}, f = d.fees || {};
  if (!isNum(s.loss_usd) && !isNum(f.round_trip_usd)) return "";
  const pct = isNum(s.pct_of_account) ? ` <span>about ${s.pct_of_account}% of the account</span>` : "";
  // the round trip: a trade pays both legs, so show in and out, not one side
  const fees = isNum(f.round_trip_usd)
    ? `<div class="prun-risk-sub">Costs in and out about ${esc(fmtUsd(f.round_trip_usd))}${f.assumed ? " (assumed)" : ""}</div>` : "";
  const main = isNum(s.loss_usd)
    ? `<div class="prun-risk-main">If the stop is hit: <b class="down">${esc(fmtUsdS(-Math.abs(s.loss_usd)))}</b>${pct}</div>` : "";
  return `<div class="prun-risk">${main}${fees}</div>`;
}

function fmtQtyPR(q){ return !isNum(q) ? "n/a" : q >= 1 ? String(+q.toFixed(3)) : String(+q.toPrecision(3)); }
function capFirst(s){ s = String(s || ""); return s ? s[0].toUpperCase() + s.slice(1) : s; }
function baseOf(sym){ return String(sym || "").replace(/USDT$|USD$|PERP$/i, "") || String(sym || ""); }

/** The whole dialog body for a given state. Pure: the render test calls this directly. */
export function prunDialogHTML(st){
  const who = `<b>${esc(st.strategy)}</b> · ${assetMark(st.symbol)}${esc(st.symbol)}`;
  const top = `<div class="prun-top"><h3 id="prun-t">Practice run</h3>
      <span class="prun-badge"><i></i>Nothing is sent</span></div>`;
  if (st.phase === "loading"){
    return `<div class="dialog prundlg" role="dialog" aria-modal="true" aria-labelledby="prun-t" tabindex="-1">
      <div class="prun-head">${top}<div class="prun-who">${who}</div></div>
      <div class="prun-body"><div class="prun-load" role="status">Checking your account…</div></div>
      <div class="acts"><button class="dbtn" data-prclose>Close</button></div></div>`;
  }
  if (st.phase === "error"){
    return `<div class="dialog prundlg" role="dialog" aria-modal="true" aria-labelledby="prun-t" tabindex="-1">
      <div class="prun-head">${top}<div class="prun-who">${who}</div></div>
      <div class="prun-body"><div class="prun-err" role="alert">Could not run the practice check. ${esc(st.err || "")}<br>
        <span class="dnote">Nothing was sent.</span></div></div>
      <div class="acts"><button class="dbtn" data-prclose>Close</button>
        <button class="dbtn" data-pragain>Run again</button></div></div>`;
  }
  const d = st.data || {};
  const v = d.verdict || "could not check";
  const whoLine = `<div class="prun-who">${who}${d.connection ? ` · ${esc(d.connection)}` : ""}</div>`;

  // lead with the failed and warning rows; fold the passed ones into one line that opens on
  // click. On a refused result it stays closed (the problems lead); on ready it opens.
  const rows = d.checks || [];
  const lead = rows.filter(c => c.ok === false || c.ok === null);
  const passed = rows.filter(c => c.ok === true);
  const foldOpen = v === "ready";
  const passBlock = passed.length
    ? `<details class="prun-passes"${foldOpen ? " open" : ""}><summary>${passed.length} check${passed.length === 1 ? "" : "s"} passed</summary>
        ${passed.map(prunCheckRow).join("")}</details>`
    : "";
  const checks = rows.length
    ? `<div class="prun-sec">Checks</div><div class="ck">${lead.map(prunCheckRow).join("")}${passBlock}</div>` : "";

  // the answer leads (prunBanner); the bottom keeps only the "Not tested" line, no closing paragraph
  const notes = d.not_tested ? `<p class="dnote">${esc(d.not_tested)}</p>` : "";

  // the dialog's Go live mirrors the page's exactly (canGoLive): only when paper is ready, and
  // then the page is not already live. Otherwise only Close and Run again.
  const allowLive = canGoLive(d.paper && d.paper.ready, false);
  const golive = allowLive
    ? `<button class="dbtn primary" data-golive="${esc(st.strategy)}|${esc(st.symbol)}" data-prgolive title="Going live is your decision">Go live</button>`
    : `<button class="dbtn" data-pragain>Run again</button>`;
  return `<div class="dialog prundlg" role="dialog" aria-modal="true" aria-labelledby="prun-t" tabindex="-1">
    <div class="prun-head">${top}${whoLine}</div>
    <div class="prun-body">
      ${prunStrip(d)}
      ${prunBanner(d)}
      ${prunOrder(d.order, (d.signal || {}).fresh)}
      ${prunRisk(d)}
      ${checks}
      <div class="prun-notes">${notes}</div>
    </div>
    <div class="acts"><button class="dbtn" data-prclose>Close</button>${golive}</div></div>`;
}

/* ── mount + focus management (not exercised by the render test) ── */

export function paintPractice(){
  const el = document.getElementById("practiceModal");
  if (!el) return;
  if (!PR.open){ el.innerHTML = ""; return; }
  el.innerHTML = `<div class="modal" data-prbg>${prunDialogHTML(PR)}</div>`;
  const dlg = el.querySelector(".prundlg");
  if (dlg){
    // focus the dialog itself (never an action button), so a long result opens at the top
    // with the title in view rather than scrolled down to Go live; focus is returned on close
    try { dlg.focus({preventScroll: true}); } catch (e) { try { dlg.focus(); } catch (e2) {} }
    dlg.scrollTop = 0;
  }
}

// a click on the dim backdrop or Close closes; Run again re-runs; Go live closes and lets the
// Desk's own handler open the Live step (the button carries data-golive)
document.addEventListener("click", e => {
  if (!PR.open) return;
  const bg = e.target.closest("[data-prbg]");
  if (bg && e.target === bg){ closePractice(); return; }
  if (e.target.closest("[data-prclose]")){ closePractice(); return; }
  if (e.target.closest("[data-pragain]")){ runPractice(); return; }
  if (e.target.closest("[data-prgolive]")){ closePractice(); return; }  // the Desk opens step 3
});

// Escape closes; Tab is trapped inside the dialog and focus is returned on close
document.addEventListener("keydown", e => {
  if (!PR.open) return;
  if (e.key === "Escape"){ e.preventDefault(); closePractice(); return; }
  if (e.key !== "Tab") return;
  const el = document.getElementById("practiceModal");
  const dlg = el && el.querySelector(".prundlg");
  if (!dlg) return;
  const f = [...dlg.querySelectorAll('button,[href],input,[tabindex]:not([tabindex="-1"])')].filter(x => !x.disabled);
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1], a = document.activeElement;
  if (e.shiftKey && (a === first || a === dlg)){ e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && a === last){ e.preventDefault(); first.focus(); }
});
