/** "If you enter late" on a strategy's own page: the strategy's own test repeated with the entry a
 *  candle, 5m and 15m late, so you can see how much of the result needs perfect timing.
 *
 *  It reads GET /api/late-entry?strategy=&symbol= ({strategy, symbol, result, job}) and starts a
 *  check with POST /api/late-entry. The check runs in a process of its own and takes some seconds to
 *  two minutes, so the button posts, shows that it runs, and asks the GET again every few seconds
 *  only while job.running; job.error is shown as one plain sentence. The markets to offer are the
 *  strategy's own late_entry_markets. It measures and changes nothing; the rows say so.
 *
 *  Over the remote link the check is never started (the POST is local only): the button is switched
 *  off and says where it is run (hereOnly). The saved rows are still read.
 *
 *  Top-level names are prefixed `le`/`LE` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {esc, isNum, DASH} from "./util.js";
import {getJSON, post} from "./app.js";
import {S, hereOnly, itip, paint, remoteCan} from "./state.js";

export const LE = {strategy: "", symbol: "", data: null, loading: "", err: null, msg: "", busy: false, timer: 0, at: 0};

const LE_TONE = {keeps_most: "good", half: "warn", gone: "bad", cannot_tell: "mut"};
const LE_FRESH = 600000, LE_FRESH_ERR = 60000;

/* Dollars for each $1 risked: "$0.12", a loss "-$0.12". In a table the heading carries the unit. */
function leMoney(v){
  if (!isNum(v)) return DASH;
  const t = Math.abs(v).toFixed(2);
  return (v < 0 && t !== "0.00" ? "-" : "") + "$" + t;
}
function leTradesLine(r){
  const sep = isNum(r.separate) ? r.separate : 0, all = isNum(r.trades) ? r.trades : 0;
  return `${all} trade${all === 1 ? "" : "s"}, ${sep} count on their own`;
}
/* The detail behind the "i": how many live would refuse this late (counted as $0 in the late result)
   and why. The plain reason a row "cannot tell" is shown in the row itself, not here. */
function leWhyHover(r){
  const nt = r.not_taken_why || [];
  const lines = [
    isNum(r.not_taken) && r.not_taken ? `Live would refuse ${r.not_taken} of these this late; they count as $0 in the late result.` : "",
    ...nt.map(p => Array.isArray(p) ? `${p[1]} ${p[0]}` : String(p)),
  ].filter(Boolean).join("\n");
  return itip(lines);
}

/* One ROW of the table. The numbers stand in fixed columns whatever the length of the word. A row with
   no trades shows only its word and the plain reason: three "n/a" cells would be noise. The numbers
   already carry the word and the result, so `says` is dropped; only "cannot tell" keeps its `why`.
   `live_says` reads in the normal colour: it is a plain note, not a warning. */
function leRow(r){
  const tone = LE_TONE[r.verdict] || "mut";
  const why = r.why && (r.verdict === "cannot_tell" || !r.trades) ? r.why.charAt(0).toUpperCase() + r.why.slice(1) + (/[.!?]$/.test(r.why) ? "" : ".") : "";
  const line = [why, r.live_says].filter(Boolean).join(" ");
  const num = (k, v, cls) => `<span class="le-num ${cls || ""}"><span class="le-k">${k}</span>${v}</span>`;
  const nums = r.trades ? num("On time", leMoney(r.on_time)) + num("Late", leMoney(r.late))
    + num("Left", isNum(r.left_pct) ? `${r.left_pct}%` : DASH, tone) : "";
  return `<div class="le-tr${r.trades ? "" : " le-few"}"><span class="le-lbl">${esc(r.label || r.key || "")}${leWhyHover(r)}</span>${nums}
    <span class="le-wc"><span class="le-word ${tone}">${esc(r.word || "")}</span></span>
    ${line ? `<span class="le-live">${esc(line)}</span>` : ""}</div>`;
}

/* The rows of a result, as a small table so the numbers line up. */
function leRows(result){
  if (!result || !(result.rows || []).length){
    return `<p class="le-none dnote">${esc((result && result.says) || "No result yet.")}</p>`;
  }
  return `<div class="le-tbl"><div class="le-tr le-th" aria-hidden="true"><span>Delay</span><span class="le-num">On time</span><span class="le-num">Late</span>
      <span class="le-num">Left</span><span></span></div>${result.rows.map(leRow).join("")}</div>
    <p class="le-cap dnote">Each number is for each $1 risked.</p>
    <p class="le-note dnote">${esc(result.note || "This only measures. It changes no trade, no size and no setting.")}</p>`;
}

/* ── the strategy-page card ── */
function leMarkets(it){ return (it && it.late_entry_markets) || []; }
function leChoose(it, fallback){
  const markets = leMarkets(it);
  const want = String(LE.symbol || fallback || "").toUpperCase();
  return markets.includes(want) ? want : (markets[0] || want);
}
function leMarketSeg(it, sym){
  const markets = leMarkets(it);
  if (markets.length < 2) return "";
  return `<div class="le-mkts"><span class="le-mktl dnote">Market</span>
    <div class="ae-seg" role="group">${markets.map(m =>
      `<button type="button" class="ae-segb${m === sym ? " on" : ""}" data-le-mkt="${esc(m)}" aria-pressed="${m === sym}">${esc(m)}</button>`).join("")}</div></div>`;
}

export function leCard(it, fallbackSymbol){
  const name = it && it.name;
  const markets = leMarkets(it);
  if (!name || !markets.length) return "";              // no market the check can run on
  const sym = leChoose(it, fallbackSymbol);
  if (LE.strategy !== name || LE.symbol !== sym){ LE.strategy = name; LE.symbol = sym; LE.data = null; LE.err = null; LE.msg = ""; LE.at = 0; leClearTimer(); leLoad(name, sym); }
  else leMaybeReload(name, sym);

  const d = LE.data;
  const job = (d && d.job) || {};
  const running = !!(LE.busy || job.running);
  const result = d && d.result;

  const body = LE.loading && !d ? `<div class="le-empty">Reading the late-entry check…</div>`
    : LE.err && !d ? `<div class="le-empty">Could not read it: ${esc(LE.err)}<br><span class="dnote">The dashboard is still running; nothing was changed.</span></div>`
    : running ? `<div class="le-running"><span class="le-spin" aria-hidden="true"></span>
        <span>Checking it. This runs a short backtest again with the entry late, a few seconds to two minutes.</span></div>`
    : job.error ? `<p class="le-err" role="alert">${esc(job.error)}</p>${result ? leRows(result) : ""}`
    : result ? leRows(result)
    : `<p class="le-none dnote">Not checked yet. Run it to see how much of the result survives a late entry.</p>`;

  const stale = result && result.stale;
  const button = running ? `<button type="button" class="dbtn" disabled>Checking…</button>`
    : `<button type="button" class="dbtn" data-le-start="1">${result ? "Check again" : "Check it"}</button>`;
  const staleNote = stale && !running ? `<p class="le-stale dnote" role="note">The files or the main run changed since this was measured. Check it again.</p>` : "";

  return `<section class="dcard le-card" id="lecard"><div class="dhead"><h2>If you enter late</h2>
      <span class="dnote">how much needs perfect timing</span></div>
    <div class="dbody">
      ${leMarketSeg(it, sym)}
      ${staleNote}
      ${body}
      ${LE.msg ? `<p class="le-err" role="alert">${esc(LE.msg)}</p>` : ""}
      ${hereOnly(`<div class="le-act">${button}</div>`, "To run the check")}
    </div></section>`;
}

async function leLoad(name, sym){
  const key = name + "|" + sym;
  if (LE.loading === key) return;
  LE.loading = key;
  let data = null, err = null;
  try { data = await getJSON(`/api/late-entry?strategy=${encodeURIComponent(name)}&symbol=${encodeURIComponent(sym)}`); }
  catch (e){ err = e.message; }
  if (LE.loading === key) LE.loading = "";
  if (LE.strategy !== name || LE.symbol !== sym) return;   // page moved on
  LE.data = data || LE.data; LE.err = err; LE.at = Date.now();
  // keep asking while the job runs, every few seconds, never faster
  if (data && data.job && data.job.running) leSchedule(name, sym);
  else { LE.busy = false; leClearTimer(); }
  if (S.view === "strategy") paint();
}

/* Read the saved check again when the open card's answer is older than it should be; never while the
   job runs (the poll keeps it fresh then) and never while a read is already in flight. */
function leMaybeReload(name, sym){
  const job = (LE.data && LE.data.job) || {};
  if (LE.loading || LE.busy || job.running || !LE.at) return;
  const age = Date.now() - LE.at;
  if (age > (LE.err ? LE_FRESH_ERR : LE_FRESH)) leLoad(name, sym);
}

function leClearTimer(){ if (LE.timer){ clearTimeout(LE.timer); LE.timer = 0; } }
function leSchedule(name, sym){
  leClearTimer();
  LE.timer = setTimeout(() => { LE.timer = 0; if (LE.strategy === name && LE.symbol === sym && S.view === "strategy"){ LE.loading = ""; leLoad(name, sym); } }, 3000);
}

async function leStart(){
  const name = LE.strategy, sym = LE.symbol;
  if (!name || !sym || LE.busy || !remoteCan("here")) return;
  LE.busy = true; LE.msg = ""; if (S.view === "strategy") paint();
  try {
    const r = await post("/api/late-entry", {strategy: name, symbol: sym});
    if (r && r.started === false){ LE.busy = false; LE.msg = r.says || "It is already running."; }
    LE.loading = ""; await leLoad(name, sym);
  } catch (e){ LE.busy = false; LE.msg = e.message; LE.loading = ""; await leLoad(name, sym); }
}

if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", e => {
    const root = e.target.closest && e.target.closest("#lecard");
    if (!root) return;
    const mk = e.target.closest("[data-le-mkt]");
    if (mk){ LE.symbol = mk.dataset.leMkt; LE.data = null; LE.err = null; LE.msg = ""; leClearTimer(); leLoad(LE.strategy, LE.symbol); if (S.view === "strategy") paint(); return; }
    const s = e.target.closest("[data-le-start]");
    if (s){ leStart(); return; }
  });
}
