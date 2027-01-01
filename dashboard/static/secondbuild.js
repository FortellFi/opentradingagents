/** "Second build": a strategy that passed is asked for once more, from its words only, and the two
 *  builds are compared. It informs only, and is shown beside the result of an idea or on a strategy's
 *  page, never as part of the pass or fail.
 *
 *  Renders:
 *   - sbRecord(sb, opts): one record (or the quiet "waiting"/"running" line), shared by the idea
 *     detail in Auto ideas, the strategy page and anywhere a record is shown. A function-declaration
 *     export, safe inside the import cycle with autoideas.js.
 *   - sbStrategyCard(it): the strategy's own card. The last record, a button to ask for one that opens
 *     a confirm showing the cost first and only then sends yes:true, and a Stop button while one runs.
 *   - a body-level read-only code window this module owns and paints itself, opened by any
 *     [data-sb-code] button, so the second code can be read from any surface.
 *
 *  It reads GET /api/auto-ideas/second-build?strategy= and ?id=, and writes with POST
 *  {action:"start"|"stop", ...}, on this computer only (hereOnly). Over the remote link it is read.
 *  All text from the AI or the data is escaped.
 *
 *  Top-level names are prefixed `sb`/`SB` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {esc, isNum, setHTML} from "./util.js";
import {getJSON, post} from "./app.js";
import {S, hereOnly, paint, remoteCan} from "./state.js";

export const SB = {strategy: "", data: null, loading: "", err: null, msg: "", busy: false, confirm: false, timer: 0, at: 0};
const SBC = {open: false, id: "", rec: null, text: null, err: null, back: null};

const SB_TONE = {same: "good", mostly: "good", differ: "warn", not_built: "mut", too_few: "mut", unfinished: "mut"};

/* Whether this value is the one being made now, not an ended record. `running()` on the server sends a
   `step` and no `state`; the idea list also sends {state:"running"}. Either way there is no verdict. */
function sbIsRunning(sb){ return !!(sb && (sb.step || sb.state === "running")); }
function sbIsWaiting(sb){ return !!(sb && sb.state === "waiting"); }

/* The one closing sentence. "Which of the two is wrong" is only a question when they differ. */
function sbNote(sb){
  return sb && sb.note && (sb.state === "mostly" || sb.state === "differ") ? sb.note
    : "It only informs. It changes no verdict, no paper trial and no trade.";
}
/* ── one record, shared everywhere ── */
export function sbRecord(sb, opts){
  opts = opts || {};
  if (!sb) return "";
  // the quiet in-progress states, not a record yet (a running job carries no verdict, only a step and says)
  if (sbIsRunning(sb) || sbIsWaiting(sb)){
    const run = sbIsRunning(sb);
    const mark = run ? `<span class="ai-spin" aria-hidden="true"></span>` : "";
    return `<div class="sb-quiet dnote">${mark}${esc(sb.says || (run ? "A second build is running." : "Waiting for its second build."))}</div>`;
  }
  const tone = SB_TONE[sb.state] || "mut";
  const code = (sb.id && opts.code !== false)
    ? `<button type="button" class="dbtn sb-codebtn" data-sb-code="${esc(sb.id)}">Read the second code</button>` : "";
  const says = sb.says ? `<p class="sb-says">${esc(sb.says)}</p>` : "";
  // the share matched beside chance, only when there are enough entries to tell
  const share = (sb.enough && isNum(sb.match_pct))
    ? `<div class="sb-share"><span class="sb-sharev">${sb.match_pct}% matched</span>
        <span class="sb-sharesub dnote">${isNum(sb.chance_pct) ? `about ${sb.chance_pct}% by chance` : ""}${sb.decides ? ` (by ${esc(sb.decides === "time" ? "time on the same side" : "entries")})` : ""}</span></div>` : "";
  const note = opts.hideNote ? "" : `<p class="sb-noteln dnote">${esc(sbNote(sb))}</p>`;
  const diffs = sbDiffs(sb);
  // the guesses, what was left out and who answered are quiet detail: folded behind one "More"
  const more = sbMore(sb);
  const changed = sb.changed === true
    ? `<p class="sb-changed dnote" role="note">The strategy was edited since, so this is about an older version.</p>` : "";
  return `<div class="sb-rec ${opts.compact ? "compact" : ""}">
    <div class="sb-rhead"><span class="sb-word ${tone}">${esc(sb.verdict || "")}</span>${share}${code}</div>
    ${says}${diffs}${more}${changed}${note}</div>`;
}
/* "What the second builder had to guess", "was not given" and "Answered by" behind one click. */
function sbMore(sb){
  const guessed = (sb.guessed && sb.guessed.length)
    ? `<div class="sb-guessed"><span class="sb-gl dnote">What the second builder had to guess</span>
        <ul class="sb-glist">${sb.guessed.slice(0, 5).map(g => `<li>${esc(g)}</li>`).join("")}</ul></div>` : "";
  const left = sbLeftOut(sb);
  const who = sbWho(sb);
  const inner = `${guessed}${left}${who}`;
  if (!inner.trim()) return "";
  return `<details class="sb-more"><summary>More</summary><div class="sb-morebody">${inner}</div></details>`;
}
const SB_DIFF_KIND = {only_strategy: "only the first build entered", only_second: "only the second build entered",
  later: "the second entered a candle later", earlier: "the second entered a candle earlier",
  other_side: "opposite sides", exit: "a different exit"};
function sbDiffs(sb){
  const ds = sb.differences || [];
  if (!ds.length) return "";
  const li = d => {
    const kind = SB_DIFF_KIND[d.kind] || (d.kind ? String(d.kind).replace(/_/g, " ") : "");
    const where = [d.market, d.when].filter(Boolean).map(esc).join(", ");
    const say = d.says ? esc(d.says) : kind ? esc(kind) : "";
    return `<li>${where ? `<span class="sb-dwhen">${where}</span> ` : ""}${say}</li>`;
  };
  const more = isNum(sb.difference_count) && sb.difference_count > ds.length
    ? `<li class="dnote">and ${sb.difference_count - ds.length} more</li>` : "";
  return `<div class="sb-diffs"><span class="sb-gl dnote">Where they differ</span>
    <ul class="sb-dlist">${ds.slice(0, 5).map(li).join("")}${more}</ul></div>`;
}
function sbLeftOut(sb){
  const lo = sb.left_out || [];
  if (!lo.length) return "";
  return `<p class="sb-left dnote">The second builder was not given: ${lo.map(esc).join(", ")}.</p>`;
}
function sbWho(sb){
  const bits = [];
  if (sb.model) bits.push(esc(sb.model));
  // the engine keeps the count under `used.answers`, not a top-level `answers`
  const ans = sb.used && isNum(sb.used.answers) ? sb.used.answers : null;
  if (ans !== null) bits.push(`${ans} question${ans === 1 ? "" : "s"}`);
  if (!bits.length) return "";
  return `<p class="sb-who dnote">Answered by ${bits.join(", ")}.</p>`;
}

/* ── the strategy-page card ── */
/* How long a loaded answer stays fresh before it is read again on the next paint: ten minutes, or one
   minute after a read failed, as elsewhere on the dashboard. */
const SB_FRESH = 600000, SB_FRESH_ERR = 60000;

export function sbStrategyCard(it){
  const name = it && it.name;
  if (!name) return "";
  if (SB.strategy !== name){ SB.strategy = name; SB.data = null; SB.err = null; SB.msg = ""; SB.confirm = false; SB.at = 0; sbClearTimer(); sbLoad(name); }
  else sbMaybeReload(name);
  const d = SB.data;
  const now = d && d.now;                       // the one being made now (has a step, no verdict)
  const asked = !!(d && d.asked);               // asked for; the dashboard starts it in a moment
  const active = !!(now || asked);              // something is in flight on the server

  let inner;
  if (SB.loading && !d) inner = `<div class="sb-empty">Reading the second build…</div>`;
  else if (SB.err && !d) inner = `<div class="sb-empty">Could not read it: ${esc(SB.err)}<br><span class="dnote">The dashboard is still running; nothing was changed.</span></div>`;
  else if (now) inner = sbRecord(now, {hideNote: true});
  else if (asked) inner = `<div class="sb-quiet dnote"><span class="ai-spin" aria-hidden="true"></span>Asked for. It starts in a moment.</div>`;
  else if (d && d.last) inner = sbRecord(d.last, {hideNote: true});
  else inner = `<p class="sb-none dnote">${esc((d && d.says) || "It has no second build yet.")}</p>`;
  if (active) sbSchedule(name);                 // keep asking while it is asked for or runs

  const cost = (d && d.cost) || "";
  const confirmBox = SB.confirm && !active
    ? `<div class="sb-confirm"><p class="sb-cost">${esc(cost)}</p>
        <div class="sb-confirm-act">
          <button type="button" class="dbtn" data-sb="ask-yes" ${SB.busy ? "disabled" : ""}>${SB.busy ? "Starting…" : "Ask for a second build"}</button>
          <button type="button" class="dbtn" data-sb="ask-no">Cancel</button></div></div>` : "";
  const act = active
    ? `<button type="button" class="dbtn" data-sb="stop" ${SB.busy ? "disabled" : ""}>${SB.busy ? "Stopping…" : "Stop"}</button>`
    : SB.confirm ? ""
    : `<button type="button" class="dbtn" data-sb="ask">Ask for a second build</button>`;

  // one measures-only sentence per card: the record's own note, else the short default
  const note = sbNote(!active && d && d.last);
  return `<section class="dcard sb-card" id="sbcard"><div class="dhead"><h2>Second build</h2>
      <span class="dnote">does the code match the words</span></div>
    <div class="dbody">
      ${inner}
      ${SB.msg ? `<p class="sb-cerr" role="alert">${esc(SB.msg)}</p>` : ""}
      ${hereOnly(`${confirmBox}<div class="sb-act">${act}</div>`, active ? "To stop it" : "To ask for one")}
      <p class="sb-note dnote">${esc(note)}</p>
    </div></section>`;
}

/* Read again when the open card's answer is older than it should be; never while one is in flight. */
function sbMaybeReload(name){
  if (SB.loading || !SB.at) return;
  const age = Date.now() - SB.at;
  if (age > (SB.err ? SB_FRESH_ERR : SB_FRESH)) sbLoad(name);
}

async function sbLoad(name){
  if (SB.loading === name) return;
  SB.loading = name;
  let data = null, err = null;
  try { data = await getJSON(`/api/auto-ideas/second-build?strategy=${encodeURIComponent(name)}`); }
  catch (e){ err = e.message; }
  if (SB.loading === name) SB.loading = "";
  if (SB.strategy !== name) return;
  SB.data = data || SB.data; SB.err = err; SB.at = Date.now();
  const active = !!(data && (data.now || data.asked));
  if (active) sbSchedule(name); else sbClearTimer();
  if (S.view === "strategy") paint();
}
function sbClearTimer(){ if (SB.timer){ clearTimeout(SB.timer); SB.timer = 0; } }
/* Start one timer, and only one: the page repaints on every live push, so a timer restarted on each
   paint would never come due. */
function sbSchedule(name){
  if (SB.timer) return;
  SB.timer = setTimeout(() => { SB.timer = 0; if (SB.strategy === name && S.view === "strategy"){ SB.loading = ""; sbLoad(name); } }, 4000);
}
async function sbStart(){
  const name = SB.strategy;
  if (!name || SB.busy || !remoteCan("here")) return;
  SB.busy = true; SB.msg = ""; if (S.view === "strategy") paint();
  try {
    await post("/api/auto-ideas/second-build", {action: "start", strategy: name, symbol: null, yes: true});
    SB.confirm = false;
  } catch (e){ SB.msg = e.message; }
  SB.busy = false; SB.loading = ""; await sbLoad(name);      // busy is for the click alone, not the run
}
async function sbStop(){
  const name = SB.strategy;
  if (!name || SB.busy || !remoteCan("here")) return;
  SB.busy = true; SB.msg = ""; if (S.view === "strategy") paint();
  try { await post("/api/auto-ideas/second-build", {action: "stop"}); }
  catch (e){ SB.msg = e.message; }
  SB.busy = false; SB.loading = ""; await sbLoad(name);
}

/* ── the read-only code window (owned and painted by this module) ── */
function sbCodeHost(){
  if (typeof document === "undefined") return null;
  let h = document.getElementById("sb-code-host");
  if (!h){ h = document.createElement("div"); h.id = "sb-code-host"; (document.body || document.documentElement).appendChild(h); }
  return h;
}
function sbCodePaint(){
  const h = sbCodeHost(); if (!h) return;
  if (!SBC.open){ setHTML(h, ""); return; }
  const body = SBC.err ? `<p class="sb-cerr" role="alert">${esc(SBC.err)}</p>`
    : SBC.text == null ? `<p class="sb-cloading">Loading the second code…</p>`
    : `<pre class="sb-codepre"><code>${esc(SBC.text)}</code></pre>`;
  const sub = SBC.rec && SBC.rec.verdict ? `<p class="sb-csub dnote">${esc(SBC.rec.verdict)}. Read only, it changes nothing.</p>` : "";
  setHTML(h, `<div class="d3-modal sb-modal" role="dialog" aria-modal="true" aria-label="The second code">
    <div class="d3-modalbox ai-modalbox lg sb-codebox" tabindex="-1">
      <div class="d3-modalhd"><h2>The second code</h2>
        <button type="button" class="d3-modalx" data-sb="codeclose" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">${sub}${body}</div>
    </div></div>`);
}
async function sbOpenCode(id, opener){
  SBC.open = true; SBC.id = id; SBC.text = null; SBC.err = null; SBC.rec = null; SBC.back = opener || null;
  sbCodePaint();
  const box = sbCodeHost().querySelector(".d3-modalx"); if (box) box.focus();
  try {
    const r = await getJSON(`/api/auto-ideas/second-build?id=${encodeURIComponent(id)}`);
    if (SBC.id !== id) return;
    SBC.text = r.code || ""; SBC.rec = r;
  } catch (e){ if (SBC.id === id) SBC.err = e.message; }
  sbCodePaint();
}
function sbCloseCode(){ SBC.open = false; SBC.id = ""; SBC.text = null; SBC.rec = null; sbCodePaint();
  if (SBC.back && SBC.back.isConnected) SBC.back.focus();
  SBC.back = null; }

if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", e => {
    if (!e.target.closest) return;
    const code = e.target.closest("[data-sb-code]");
    if (code){ sbOpenCode(code.dataset.sbCode, code); return; }
    const cx = e.target.closest('[data-sb="codeclose"]');
    if (cx || (e.target.closest(".sb-modal") && !e.target.closest(".sb-codebox"))){ sbCloseCode(); return; }
    const root = e.target.closest("#sbcard");
    if (!root) return;
    const b = e.target.closest("[data-sb]"); if (!b) return;
    const act = b.dataset.sb;
    if (act === "ask"){ SB.confirm = true; if (S.view === "strategy") paint(); return; }
    if (act === "ask-no"){ SB.confirm = false; if (S.view === "strategy") paint(); return; }
    if (act === "ask-yes"){ sbStart(); return; }
    if (act === "stop"){ sbStop(); return; }
  });
  // first in line and alone: an idea's window may be open below it, and that one stays
  document.addEventListener("keydown", e => { if (e.key === "Escape" && SBC.open){ e.stopImmediatePropagation(); sbCloseCode(); } }, true);
}
