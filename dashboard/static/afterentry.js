/** "After the entry" on a strategy's own page, and the compact overview over every strategy.
 *
 *  It reads GET /api/after-entry (after_entry.py), which reads files only and never waits for a
 *  venue: Live and Paper each come back as a GROUP (a word, two rows "One candle later" and "One
 *  day later", the trade counts, and the detail numbers), with the per-strategy rows under
 *  `strategies` and, for one strategy, its own entries under `entries`. Nothing here changes a
 *  trade, a size or a setting; the card says so.
 *
 *  `catching_up > 0` means some prices are still being read on the server's own thread. The card
 *  says so quietly and asks again after a minute; the timer is cleared when the page is left, so it
 *  never polls fast and never polls a page nobody is on.
 *
 *  Top-level names are prefixed `ae`/`AE` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {esc, isNum, DASH} from "./util.js";
import {getJSON} from "./app.js";
import {S, itip, paint, render} from "./state.js";

/* One card per strategy page, keyed by strategy; and one overview read, shared across the Overview
   page. `timer` is the one re-ask scheduled while prices are still being read. */
export const AE = {key: "", data: null, loading: "", err: null, timer: 0, at: 0};
export const AEO = {data: null, loading: false, err: null, timer: 0, at: 0};

const AE_FRESH = 600000, AE_FRESH_ERR = 60000;   // read again after this long on a paint (error: sooner)
const AE_ENOUGH = 30;                    // separate trades needed before a word is more than a hint
const AE_TONE = {weak_entry: "bad", bad_exit: "warn", both_work: "good", costs: "warn", cannot_tell: "mut"};

/* A number from the check is dollars for each $1 risked: "$0.12", a loss "-$0.12". In a row or a
   table cell the heading carries "for each $1 risked", so the bare dollars are enough. */
function aeMoney(v){
  if (!isNum(v)) return DASH;
  const t = Math.abs(v).toFixed(2);
  return (v < 0 && t !== "0.00" ? "-" : "") + "$" + t;
}
function aeTradesLine(g){
  const sep = isNum(g.separate) ? g.separate : 0, all = isNum(g.trades) ? g.trades : 0;
  if (g.enough) return `${all} trade${all === 1 ? "" : "s"}, ${sep} count on their own`;
  return `${all} trade${all === 1 ? "" : "s"}, ${sep} count on their own, ${AE_ENOUGH} needed`;
}
function aeWordPill(g){
  const tone = AE_TONE[g.verdict] || "mut";
  return `<span class="ae-word ${tone}">${esc(g.word || "")}</span>`;
}

/* The detail numbers for a group, as a short structured hover: at most our way, at most against,
   the result and the result after costs, and what was left out. Shown as the quiet "i" beside the
   word, never as a wall of figures on the card. */
function aeDetailHover(g){
  const lo = g.left_out || {};
  const left = [isNum(lo.no_stop) && lo.no_stop ? `${lo.no_stop} with no stop` : "",
                isNum(lo.no_prices) && lo.no_prices ? `${lo.no_prices} with no prices yet` : "",
                isNum(lo.prices_differ) && lo.prices_differ ? `${lo.prices_differ} where prices differ` : ""].filter(Boolean).join(", ");
  const lines = [
    isNum(g.best) ? `At most our way: ${aeMoney(g.best)} for each $1 risked` : "",
    isNum(g.worst) ? `At most against us: ${aeMoney(g.worst)} for each $1 risked` : "",
    isNum(g.result) ? `Result from fill to exit: ${aeMoney(g.result)} (${g.closed || 0} closed)` : "",
    isNum(g.after_costs) ? `After costs: ${aeMoney(g.after_costs)}` : "",
    left ? `Left out: ${left}` : "",
  ].filter(Boolean).join("\n");
  return itip(lines);
}

/* One "One candle later" / "One day later" row: our average move, against entering at any moment. */
function aeWhenRow(label, w){
  if (!w) return `<div class="ae-r"><span class="ae-rl">${esc(label)}</span><span class="ae-rv mut">${DASH}</span></div>`;
  const better = isNum(w.better) ? w.better : (isNum(w.move) && isNum(w.any_moment) ? w.move - w.any_moment : null);
  const tone = isNum(better) ? (better > 0 ? "good" : better < 0 ? "bad" : "") : "";
  const any = isNum(w.any_moment) ? `<span class="ae-rany">any moment ${aeMoney(w.any_moment)}</span>` : "";
  return `<div class="ae-r"><span class="ae-rl">${esc(label)}</span>
    <span class="ae-rv ${tone}">${aeMoney(w.move)}</span>${any}</div>`;
}

/* One side (Live or Paper). `g` is always an object, also with no trades. With no trades there is no
   word and no row, only a plain line. The judge's `why` is the one line of plain words: the server's
   `says` repeats the numbers and the word that stand right beside it, so it is left out. */
function aeSide(title, g){
  if (!g || g.trades === 0){
    return `<div class="ae-side"><div class="ae-sideh">${esc(title)}</div>
      <div class="ae-empty dnote">No ${title.toLowerCase()} trades yet.</div></div>`;
  }
  const day = g.day ? aeWhenRow("One day later", g.day) : "";
  return `<div class="ae-side"><div class="ae-sideh">${esc(title)} ${aeWordPill(g)}${aeDetailHover(g)}</div>
    ${g.why ? `<p class="ae-why">${esc(g.why.charAt(0).toUpperCase() + g.why.slice(1))}.</p>` : ""}
    <div class="ae-rows">${aeWhenRow("One candle later", g.candle)}${day}</div>
    <div class="ae-count dnote">${esc(aeTradesLine(g))}</div></div>`;
}

/* The entries behind a click. The server keeps Live and Paper entries in their own lists, and the rows
   carry no kind of their own, so each list is shown under its name. Newest first, at most what came. */
const AE_STATUS = {ok: "", waiting: "day not over yet", no_stop: "no stop", no_prices: "no prices yet", prices_differ: "prices differ"};
function aeEntryRow(e){
  const when = aeMoney(e.candle && e.candle.move);
  const day = e.day && isNum(e.day.move) ? aeMoney(e.day.move) : e.day && Object.keys(e.day).length === 0 ? "no price" : DASH;
  const st = AE_STATUS[e.status];
  return `<div class="ae-erow"><span class="ae-esym">${esc(e.symbol || "")} <span class="ae-eside">${esc(e.side || "")}</span></span>
    <span class="ae-ecv">${when}</span><span class="ae-ecv">${day}</span><span class="ae-ecv">${isNum(e.result) ? aeMoney(e.result) : DASH}</span>
    ${st ? `<span class="dnote ae-est">${esc(st)}</span>` : ""}</div>`;
}
function aeEntrySection(title, entries){
  return `<div class="ae-esec"><div class="ae-esech dnote">${esc(title)}</div>
    <div class="ae-erow ae-eh"><span></span><span class="ae-ecv">1 candle</span><span class="ae-ecv">1 day</span><span class="ae-ecv">Result</span></div>
    <div class="ae-elist">${entries.map(aeEntryRow).join("")}</div></div>`;
}
function aeEntries(live, paper){
  const sections = [];
  if (live && live.length) sections.push(aeEntrySection("Live", live));
  if (paper && paper.length) sections.push(aeEntrySection("Paper", paper));
  if (!sections.length) return "";
  const total = (live ? live.length : 0) + (paper ? paper.length : 0);
  return `<details class="ae-entries"><summary>Show the ${total} newest entries</summary>
    ${sections.join("")}
    <p class="dnote ae-ecap">Each number is for each $1 risked.</p></details>`;
}

function aeCatching(d){
  if (!d || !(d.catching_up > 0)) return "";
  return `<p class="ae-catch dnote" role="status">Some prices are still being read. This updates on its own in a minute.</p>`;
}

/* ── the strategy-page card ── */
function aeShell(inner){
  return `<section class="dcard ae-card" id="aecard"><div class="dhead"><h2>After the entry</h2>
      <span class="dnote">does the entry do its work</span></div>
    <div class="dbody">${inner}</div></section>`;
}

export function aeCard(it){
  const name = it && it.name;
  if (!name) return "";
  if (AE.key !== name){ AE.key = name; AE.data = null; AE.err = null; AE.at = 0; aeClearTimer(); aeLoad(name); }
  else aeMaybeReload(name);
  if (AE.loading && !AE.data) return aeShell(`<div class="ae-empty">Reading what happened after each entry…</div>`);
  if (AE.err && !AE.data) return aeShell(`<div class="ae-empty">Could not read it: ${esc(AE.err)}<br>
      <span class="dnote">The dashboard is still running; nothing was changed.</span></div>`);
  const d = AE.data;
  if (!d) return "";
  aeScheduleIfCatchingUp(d, () => AE.key === name);
  return aeShell(`<div class="ae-two">${aeSide("Live", d.live)}${aeSide("Paper", d.paper)}</div>
    ${aeCatching(d)}
    ${aeEntries(d.live && d.live.entries, d.paper && d.paper.entries)}
    <p class="ae-note dnote">${esc(d.note || "This only measures. It changes no trade, no size and no setting.")}</p>`);
}

/* Read again when the open card's answer is older than it should be; never while one is in flight. */
function aeMaybeReload(name){
  if (AE.loading || !AE.at) return;
  const age = Date.now() - AE.at;
  if (age > (AE.err ? AE_FRESH_ERR : AE_FRESH)) aeLoad(name);
}

async function aeLoad(name){
  if (AE.loading === name) return;
  AE.loading = name;
  let data = null, err = null;
  try { data = await getJSON(`/api/after-entry?strategy=${encodeURIComponent(name)}`); }
  catch (e){ err = e.message; }
  if (AE.loading === name) AE.loading = "";
  if (AE.key !== name) return;              // the page moved on
  AE.data = data || AE.data; AE.err = err; AE.at = Date.now();
  if (S.view === "strategy") paint();
}

function aeClearTimer(){ if (AE.timer){ clearTimeout(AE.timer); AE.timer = 0; } }
/* Ask again after a minute while prices are still being read, and only while the same page is open.
   One timer at a time: the page repaints on every live push, so a timer restarted on each paint would
   never come due. When nothing is catching up, any pending timer is cancelled. */
function aeScheduleIfCatchingUp(d, stillHere){
  if (!(d.catching_up > 0)){ aeClearTimer(); return; }
  if (AE.timer) return;
  AE.timer = setTimeout(() => { AE.timer = 0; if (stillHere() && S.view === "strategy"){ AE.loading = ""; aeLoad(AE.key); } }, 60000);
}

/* ── the overview over every strategy ──
   A compact table, Live and Paper kept apart: one row a strategy with its trades, the "one day
   later" move, the "any moment" baseline, and the word. Read on the Overview page, beside the
   account overview and activity, where live and paper results are already read. */
function aeOvHead(side){
  return `<thead><tr><th>${esc(side)}</th><th class="num">Trades</th>
    <th class="num">One day later<span class="ae-ovsub">for each $1 risked</span></th>
    <th class="num">Any moment</th><th class="ae-ovwordh">What it says</th></tr></thead>`;
}
function aeOvRow(s){
  const day = s.day || {};
  const tone = AE_TONE[s.verdict] || "mut";
  return `<tr><td class="ae-ovnm"><a class="stratlink" href="#strategy/${encodeURIComponent(s.strategy)}">${esc(s.strategy)}</a></td>
    <td class="num" data-th="Trades">${isNum(s.trades) ? s.trades : DASH}</td>
    <td class="num" data-th="One day later">${isNum(day.move) ? aeMoney(day.move) : DASH}</td>
    <td class="num" data-th="Any moment">${isNum(day.any_moment) ? aeMoney(day.any_moment) : DASH}</td>
    <td class="ae-ovword" data-th="What it says"><span class="ae-word sm ${tone}">${esc(s.word || "")}</span></td></tr>`;
}
function aeOvSide(side, g){
  const rows = (g && g.strategies) || [];
  if (!rows.length) return "";
  return `<table class="ae-ovtab"><caption class="ae-ovcap">${esc(side)}</caption>${aeOvHead(side)}<tbody>${rows.map(aeOvRow).join("")}</tbody></table>`;
}
export function aeOverviewCard(){
  if (AEO.data === null && !AEO.loading && !AEO.err){ aeOverviewLoad(); return aeOvShell(`<div class="ae-empty">Loading…</div>`); }
  else aeOvMaybeReload();
  if (AEO.err && !AEO.data) return "";       // stay quiet on the Overview if the read fails
  const d = AEO.data;
  if (!d) return aeOvShell(`<div class="ae-empty">Loading…</div>`);
  const live = aeOvSide("Live", d.live), paper = aeOvSide("Paper", d.paper);
  if (!live && !paper) return "";            // nothing measured on any strategy yet: no empty card
  aeOvSchedule(d);
  return aeOvShell(`${live}${paper}${aeCatching(d)}
    <p class="ae-note dnote">${esc(d.note || "This only measures. It changes no trade, no size and no setting.")}</p>`);
}
function aeOvMaybeReload(){
  if (AEO.loading || !AEO.at) return;
  const age = Date.now() - AEO.at;
  if (age > (AEO.err ? AE_FRESH_ERR : AE_FRESH)) aeOverviewLoad();
}
function aeOvShell(inner){
  return `<section class="dcard ae-ovcard" id="aeovcard"><div class="dhead"><h2>After the entry</h2>
      <span class="dnote">live and paper, every strategy</span></div>
    <div class="dbody">${inner}</div></section>`;
}
async function aeOverviewLoad(){
  if (AEO.loading) return;
  AEO.loading = true;
  try { AEO.data = await getJSON(`/api/after-entry`); AEO.err = null; }
  catch (e){ AEO.err = e.message; if (AEO.data === null) AEO.data = false; }
  AEO.loading = false; AEO.at = Date.now();
  render();
}
function aeOvClearTimer(){ if (AEO.timer){ clearTimeout(AEO.timer); AEO.timer = 0; } }
/* One timer at a time, as on the strategy card: a timer restarted on each paint would never fire. */
function aeOvSchedule(d){
  if (!(d.catching_up > 0)){ aeOvClearTimer(); return; }
  if (AEO.timer) return;
  AEO.timer = setTimeout(() => { AEO.timer = 0; if (S.view === "overview"){ AEO.loading = false; aeOverviewLoad(); } }, 60000);
}
