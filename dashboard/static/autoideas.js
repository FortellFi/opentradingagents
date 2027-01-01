/** Auto ideas on the Desk's Describe stage: your agent writes and tests one new idea on a schedule,
 *  keeps a pass on paper, and never trades. The card sits inside Describe (after the intro, before the
 *  two ways in); everything else on Describe is untouched. It reads GET /api/auto-ideas and writes with
 *  the POSTs in the contract; a change also arrives as the "auto_ideas" event and on the tab coming
 *  back. The countdown ticks in the page without repainting the Desk. The How it works modal, the "See
 *  all" list and one idea's detail window live at the body level, so a repaint never closes them.
 *
 *  Every name an idea carries (its name, market, text and reason) is written by an AI and is only ever
 *  shown as escaped text. Top-level names are prefixed `ai`/`AI` so the render harness, which inlines
 *  every module into one scope, sees no clash. */
import {esc, setHTML, isNum, CHECK_ICON} from "./util.js";
import {getJSON, post} from "./app.js";
import {remoteCan, hereOnly, info, render, now, ago} from "./state.js";
import {mpTrigger, mpRegister} from "./modelpick.js";
// after the server records a read, it is the only truth: re-read the state and the strategy page so the
// notice updates. These are function-declaration exports, so the import cycles resolve safely.
import {loadState} from "./live.js";
import {stratLoad} from "./strategy.js";
import {D, deskLoad, loadPaper} from "./desk.js";
// an idea shows the same record as the strategy page
import {sbRecord} from "./secondbuild.js";

export const AI = {
  data: null, loading: false, err: null, busy: "", msg: null,
  mode: "card",          // "card" | "settings"
  form: null,            // the settings edit buffer while mode === "settings"
  started: false,        // the form opened from "off" (Start), not from the header (Save)
  how: null,             // cached GET /api/auto-ideas/how
  overlay: null,         // body-level window: {kind:"how"|"detail"|"list"|"settings"|"run"|"learned"}
  list: null,            // {ideas, more, busy} for the "See all" window
  learned: null,         // {lessons, parked, progress, busy, err} for the What I have learned window
  names: {},             // id -> name of the building blocks seen in a search, for the chosen chips
  picks: {},             // per-kind search state for "I choose": {reason:{q,rows,busy}, data, tool}
  focusReturn: null,
};

/* ── little icons (stroke, in the step's own colour) ───────────────────────── */
const SV = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const AI_IC = {
  bolt: SV('<path d="M13 3L5 13h6l-1 8 8-10h-6z"/>'),
  power: SV('<path d="M12 4v8M7.5 7a7 7 0 109 0"/>'),
  pen: SV('<path d="M14 4l6 6M4 20l1-4L16 5l3 3L8 19z"/>'),
  lock: SV('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>'),
  chart: SV('<path d="M4 19V5M4 19h16M8 15l3-4 3 2 4-6"/>'),
  shield: SV('<path d="M12 3l7 3v5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/>'),
  close: SV('<path d="M6 6l12 12M18 6L6 18"/>'),
  gear: SV('<circle cx="12" cy="12" r="3"/><path d="M19.4 13a7.9 7.9 0 000-2l2-1.5-2-3.4-2.3 1a8 8 0 00-1.7-1L15 3H9l-.4 2.6a8 8 0 00-1.7 1l-2.3-1-2 3.4L4.6 11a7.9 7.9 0 000 2l-2 1.5 2 3.4 2.3-1a8 8 0 001.7 1L9 21h6l.4-2.6a8 8 0 001.7-1l2.3 1 2-3.4z"/>'),
  pause: SV('<path d="M9 5v14M15 5v14"/>'),
  play: SV('<path d="M7 5l12 7-12 7z"/>'),
  info: SV('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
  check: SV('<circle cx="12" cy="12" r="9"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/>'),
  spark: SV('<path d="M12 3v4M12 17v4M3 12h4M17 12h4"/><path d="M6.5 6.5l2.6 2.6M14.9 14.9l2.6 2.6M17.5 6.5l-2.6 2.6M9.1 14.9l-2.6 2.6"/>'),
  star: SV('<path d="M12 3l2 5 5 1-4 4 1 5-4-2-4 2 1-5-4-4 5-1z"/>'),
  sliders: SV('<path d="M4 6h8M18 6h2M4 12h4M10 12h10M4 18h12M18 18h2"/><circle cx="14" cy="6" r="2"/><circle cx="7" cy="12" r="2"/><circle cx="15" cy="18" r="2"/>'),
  target: SV('<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/>'),
  book: SV('<path d="M5 4h12a2 2 0 012 2v14H7a2 2 0 01-2-2z"/><path d="M9 4v16"/>'),
  layers: SV('<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>'),
  filter: SV('<path d="M3 5h18l-7 8v6l-4 2v-8z"/>'),
  cal: SV('<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M4 9h16M8 3v4M16 3v4"/>'),
  flask: SV('<path d="M9 3h6M10 3v6l-5 9a1 1 0 001 1h12a1 1 0 001-1l-5-9V3"/>'),
  paper: SV('<path d="M12 3v18M8 7h6a2.5 2.5 0 010 5H9a2.5 2.5 0 000 5h7"/>'),
  pulse: SV('<path d="M3 12h4l2-6 4 12 2-6h6"/>'),
  branch: SV('<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><path d="M6 8.5v4a3 3 0 003 3h3"/><path d="M15 12l3-3-3-3"/>'),
  loop: SV('<path d="M12 14c2-3 5-3 7-3V5c-2 0-5 0-7 3-2-3-5-3-7-3v6c2 0 5 0 7 3z"/><path d="M12 14v5"/>'),
  redo: SV('<path d="M4 12a8 8 0 0113-6.2"/><path d="M17 2.5v4h-4"/><path d="M20 12a8 8 0 01-13 6.2"/><path d="M7 21.5v-4h4"/>'),
  search: SV('<circle cx="11" cy="11" r="7"/><path d="M21 21l-4-4"/>'),
};
const AI_TICK = CHECK_ICON;
const AI_CROSS = SV('<path d="M6 6l12 12M18 6L6 18"/>');
const AI_DASH = SV('<path d="M6 12h12"/>');   // a neutral mark for an idea that gave no result

const AI_MARKETS = [["crypto", "Crypto"], ["stocks", "Stocks and ETFs"], ["commodities", "Commodities"]];
const aiMkt = k => (AI_MARKETS.find(m => m[0] === k) || [k, k])[1];
const AI_EVERY = [[2, "Every 2 hours", "2 h"], [4, "Every 4 hours", "4 h"], [8, "Every 8 hours", "8 h"], [24, "Once a day", "Daily"]];
const AI_CAP = [[4, "4"], [8, "8"], [12, "12"]];

/* ── the kinds, the three ways to pick, and the More-control choices ──
 * The kinds are ideas.FAMILIES (ten), in plain words. What the parts know arrives a
 * little after the first start, so every window works with a field that is still missing. */
const AI_FAMILIES = [
  ["trend", "Trend"], ["momentum", "Momentum"], ["breakout", "Breakout"], ["pullback", "Pullback"],
  ["mean_reversion", "Mean reversion"], ["volume", "Volume"], ["volatility", "Volatility"],
  ["seasonality", "Seasonal"], ["funding_positioning", "Funding and positioning"], ["other", "Other"],
];
const aiFam = k => (AI_FAMILIES.find(f => f[0] === k) || [k, k])[1];
const AI_HOLD = [["", "Any"], ["hours", "Hours"], ["days", "A few days"], ["weeks", "Weeks"]];
const AI_SIDE = [["long", "Long only"], ["short", "Short only"], ["both", "Both"]];
const AI_MIX = [["new", "More new"], ["mix", "A mix"], ["improve", "Improve"]];
const AI_BLOCKS = [[1, "1"], [2, "2"], [3, "3"]];
const AI_TESTM = [[4, "4"], [6, "6"], [8, "8"]];
// the three ways to pick: [slug, name, line, badge]
const AI_WHO = [
  ["agent", "My agent chooses", "It weighs your goal, your limits and what fits, then picks.", "Default"],
  ["random", "Surprise me", "A random idea from the ones that fit your account.", ""],
  ["mine", "I choose", "You set the kind, the tools and the markets.", ""],
];
const AI_WHO_IC = {agent: "spark", random: "star", mine: "sliders"};
// one switch per source an idea may learn from. "goal" is always on and cannot be turned off.
const AI_LEARN = [
  ["goal", "Goal and limits", true], ["library", "Library and Data", false], ["strategies", "Open strategies", false],
  ["screener", "Screener", false], ["events", "Events", false], ["backtests", "Backtests and sceptic check", false],
  ["paper", "Paper, 7 and 30 day results", false], ["live", "Live trades", false], ["whatif", "What if", false],
  ["lessons", "Lessons", false],
];
const AI_LEARN_DEFAULT = () => { const o = {}; AI_LEARN.forEach(([k]) => { o[k] = true; }); return o; };
const AI_MINE_KINDS = [["reasons", "reason", "Reasons the price should move", "Search reasons"],
  ["data", "data", "Data beside price", "Search the data that is there"],
  ["tools", "tool", "Tools", "Search indicators and concepts"]];
// The AI model field uses the shared picker (modelpick.js). Its list comes from a public source, not
// a hardcoded set, and is filtered to the models Auto ideas' own program can run. Empty = your agent's
// default. The engine still checks the id and returns the reason beside the field.
function aiModelField(f, ro, modelErr){
  mpRegister("ai-model", {label: "AI model for Auto ideas", filter: "claude-code",
    value: f.model || "", repaint: render,
    onpick: v => { if (AI.form){ AI.form.model = v; } render(); aiPaintOverlay(); }});
  const field = mpTrigger("ai-model", {value: f.model || "", placeholder: "Your agent's default",
                                        ro, label: "AI model for Auto ideas"});
  const note = modelErr
    ? `<span class="ai-fldnote bad" role="status">${esc(modelErr)}</span>`
    : `<span class="ai-fldnote">Only the models Auto ideas' own program can run. Empty uses your agent's own default.</span>`;
  return `<div class="ai-fld" data-ai-modelfld><span class="ai-fldl">AI model</span>${field}${note}</div>`;
}

const AI_HOW_FALLBACK = {   // the steps of auto_ideas.HOW, for a server that does not answer
  steps: [
    {title: "You turn it on", says: "Pick who chooses, how often and a daily limit. It is off until you do."},
    {title: "Your agent picks and writes", says: "It is sent your goal and your room as a number of trades, a kind of idea with building blocks from the library, the lessons that apply, and the name and first line of your strategies. No keys, no balances, no trades. It has no tools and sees no files."},
    {title: "The plan is locked", says: "The markets, the history, the costs and the pass bar are fixed before any result."},
    {title: "The app tests it", says: "Years of prices on several markets, with the fees, slippage and funding you would pay. The newest six months stay sealed. Only an idea that passes opens them, once."},
    {title: "One honest result", says: "Passed, parked, or dropped with one clear cause. A pass can start on paper, for a trial with a fixed end, and is built again from its words to check the code."},
    {title: "Never live without you", says: "Real money is always your step. Auto ideas cannot trade or change a limit."},
  ],
  notes: ["It uses your own AI plan.", "It runs only while the dashboard is open.", "It stops at your daily limit.",
    "Most ideas fail. The more you try, the more can pass by luck."],
};
const AI_STEP_IC = ["power", "pen", "lock", "chart", "check", "shield"];
const AI_STEP_TONE = ["accent", "warn", "mut", "accent", "up", "up"];

/* ── data in ───────────────────────────────────────────────────────────────── */
export async function aiLoad(force){
  if (AI.loading) return;
  AI.loading = true;
  try {
    const d = await getJSON("/api/auto-ideas");
    AI.data = d; AI.err = null; aiDeskFollows(d);
    if (AI.overlay && AI.overlay.kind === "settings" && (force || !AI.form)) AI.form = aiFormFrom(d.settings);
  } catch (e){ AI.err = e.message; }
  AI.loading = false;
  render();
}
// A new idea, one that went on paper or the example changes what the steps of the Desk hold: read those again,
// or Paper says "none" until the page is loaded anew.
let aiDeskKey = null;
function aiDeskFollows(d){
  const key = JSON.stringify([(d.example || {}).name, (d.tally || {}).listed, (d.recent || []).map(i => [i.id, !!i.on_paper])]);
  const was = aiDeskKey; aiDeskKey = key;
  if (was !== null && was !== key && D.stages !== null) deskLoad().then(() => loadPaper(true)).catch(() => {});
}
/* The live "auto_ideas" event and the tab coming back both land here. */
export function aiOnEvent(d){
  if (!d || typeof d !== "object") return;
  AI.data = d; aiDeskFollows(d);
  if (AI.list && AI.overlay && AI.overlay.kind === "list"){ /* keep the open list as the user paged it */ }
  render();
  aiPaintOverlay();
}
function aiFormFrom(s){
  s = s || {};
  const mine = s.mine || {};
  return {every_hours: s.every_hours, markets: [...(s.markets || [])], max_per_day: s.max_per_day,
    model: s.model || "", to_paper: !!s.to_paper, bar: {...(s.bar || {})},
    second_build: s.second_build !== false,
    // a missing key is its default, so an old settings file still opens.
    who: s.who || "agent", account: s.account || null, mix: s.mix || "new",
    blocks_max: isNum(s.blocks_max) ? s.blocks_max : 3, side: s.side || "both",
    test_markets: isNum(s.test_markets) ? s.test_markets : 6,
    mine: {families: [...(mine.families || [])], reasons: [...(mine.reasons || [])], tools: [...(mine.tools || [])],
           data: [...(mine.data || [])], markets: [...(mine.markets || [])], hold: mine.hold || "", text: mine.text || ""},
    learn_from: {...AI_LEARN_DEFAULT(), ...(s.learn_from || {}), goal: true}};
}
// the five numbers of the pass bar, editable on the page (stricter anywhere, looser only here)
const AI_BAR = [
  ["trades_min", "Min trades", 1],
  ["sharpe_min", "Min Sharpe", 0.1],
  ["profit_factor_min", "Min profit factor", 0.1],
  ["max_drawdown_pct", "Max worst drop %", 0.5],
  ["oos_min", "Min newest-part return %", 0.5],
];

/* ── the card, every state ─────────────────────────────────────────────────── */
export function aiCard(){
  const d = AI.data;
  if (AI.err && !d) return aiShell(`<div class="ai-empty">${esc(AI.err)}</div>`);
  if (!d){ if (!AI.loading) aiLoad(); return aiShell('<div class="ai-empty">Loading</div>'); }
  const st = d.state;
  if (st === "off") return aiOffCard();
  // The first run of five sits at the very top of the card while first_run is set and not closed.
  // During that run the card's own step line (Idea, Plan locked, Testing, Result) moves up INTO the
  // strip, under "First ideas N of 5", so it is shown once, not as a second running part below it.
  // Below the strip the usual between view (tally, today, recent) stays exactly as it is.
  // The strip hosts the running step line only while the first run is going AND the idea that runs is
  // one of its own. When the run has ended and a scheduled idea runs, that idea shows below as usual.
  const fr = d.first_run, frEnded = fr && (fr.state === "done" || fr.state === "stopped");
  const strip = aiFrActive() && !frEnded && d.now && (fr.ids || []).indexOf(d.now.id) >= 0;
  const body = (d.now && !strip) ? aiRunning(d.now) : aiBetween();
  return aiShell(aiFirstRunStrip() + body, aiHead());
}
// Whether the first-run strip is showing. A close is remembered across reloads by the run's
// started_at (localStorage), and an end state is never shown more than 24 h after it ended.
function aiFrClosedStart(){ try { return Number(localStorage.getItem("ota-fr-closed")); } catch (e){ return NaN; } }
function aiFrActive(){
  const fr = AI.data && AI.data.first_run;
  if (!fr) return false;
  const ended = fr.state === "done" || fr.state === "stopped";
  if (ended && isNum(fr.ended_at) && Date.now() - fr.ended_at * 1000 > 864e5) return false;
  return aiFrClosedStart() !== fr.started_at;
}

/* ── First run of five: the "First ideas N of 5" strip (new fr- classes only) ──────
   Shown at the top of the card while d.first_run is set and the user has not closed the end state.
   Where an idea would appear here and in the card below, the strip stays compact (mark + name +
   one word) and the card carries the detail. */
function aiIdeaIndex(d){
  const by = {};
  (d.recent || []).forEach(i => { if (i && i.id != null) by[i.id] = i; });
  if (d.last && d.last.id != null) by[d.last.id] = d.last;
  if (d.now && d.now.id != null) by[d.now.id] = d.now;
  return by;
}
function aiIdeaPassed(i){
  return !!i && (i.result === "pass" || aiOnPaper(i) || ["proven", "candidate", "trial"].indexOf(i.state) >= 0);
}
// an idea that ran but gave no result: neither a pass nor a drop, so a neutral mark, never a red cross
function aiIdeaUnfinished(i){ return !!i && i.result === "unfinished"; }
function aiFrMark(i, isNow){
  if (isNow) return `<span class="fr-mk now"><span class="ai-spin" aria-hidden="true"></span></span>`;
  if (!i) return `<span class="fr-mk"></span>`;
  if (aiIdeaUnfinished(i)) return `<span class="fr-mk none">${AI_DASH}</span>`;
  return aiIdeaPassed(i) ? `<span class="fr-mk pass">${AI_TICK}</span>` : `<span class="fr-mk drop">${AI_CROSS}</span>`;
}
// the example strategy that sits on paper during the first run, labelled so nobody mistakes it for a
// real find (d.example, engine-provided; left out when there is none)
function aiFrExample(ex){
  if (!ex) return "";
  const mkt = ex.market || aiMkt(ex.asset) || "";
  const onPaper = ex.state !== "dropped" && ex.state !== "retired";
  return `<div class="fr-idea ex"><span class="dtag warn">Example, not a find</span>
    <span class="fr-inm">${esc(ex.name || "")}</span>${mkt ? `<span class="fr-imkt">${esc(mkt)}</span>` : ""}
    ${onPaper ? `<span class="dtag good">On paper</span>` : ""}</div>`;
}
// one word for an idea in the "This run" list: On paper only when it really is (aiOnPaper), else
// Passed when the result passed, else the drop cause.
function aiFrRunWord(i, isNow){
  if (isNow) return "In progress";
  if (aiIdeaUnfinished(i)) return "No result";
  if (aiOnPaper(i)) return "On paper";
  if (i.result === "pass" || aiIdeaPassed(i)) return "Passed";
  return aiCauseLabel(i) || "Dropped";
}
// what the app answered when a press here was refused (no agent program, the limit reached): said in place
function aiFrMsg(){ return AI.msg && AI.msg.bad && !AI.overlay ? `<p class="ai-msg bad" role="alert">${esc(AI.msg.text)}</p>` : ""; }
function aiFirstRunStrip(){
  if (!aiFrActive()) return "";
  const d = AI.data, fr = d.first_run, ro = !remoteCan("here");      // over the link it is only read
  const wanted = isNum(fr.wanted) ? fr.wanted : 5;
  const done = isNum(fr.done) ? fr.done : 0;
  const running = fr.now != null;
  const ended = fr.state === "done" || fr.state === "stopped";
  // Count the idea in progress: the design says "2 of 5" while idea 2 is being tested.
  const cur = Math.min(wanted, done + (running ? 1 : 0));
  const by = aiIdeaIndex(d), ids = fr.ids || [];
  let marks = "";
  for (let i = 0; i < wanted; i++){
    const id = ids[i], isNow = id != null && running && id === fr.now;
    marks += aiFrMark(id != null ? by[id] : null, isNow);
  }
  const top = `<div class="fr-top"><span class="fr-t">First ideas <b>${cur} of ${wanted}</b></span>
    <div class="fr-marks">${marks}</div></div>`;
  // the card's own step line (Idea, Plan locked, Testing, Result) sits here during the run
  const step = (!ended && d.now && ids.indexOf(d.now.id) >= 0) ? aiRunning(d.now) : "";
  const runRows = ids.map(id => by[id]).filter(Boolean).map(i => {
    const isNow = running && i.id === fr.now;
    const mkt = i.market || aiMkt(i.asset) || "";
    // the one-line idea: a fresh row carries it in i.idea, a recent one in i.text (see aiLrow)
    const words = i.idea || i.text || "";
    const line = !isNow && words ? `<span class="fr-ridea">${esc(words)}</span>` : "";
    const wc = isNow ? "now" : aiIdeaUnfinished(i) ? "none" : aiIdeaPassed(i) ? "pass" : "drop";
    return `<div class="fr-run"><span class="fr-rmk">${aiFrMark(i, isNow)}</span>
      <span class="fr-rmid"><span class="fr-rtop"><span class="fr-rnm">${esc(i.name || "New idea")}</span>${mkt ? `<span class="fr-rmkt">${esc(mkt)}</span>` : ""}</span>${line}</span>
      <span class="fr-rword ${wc}">${esc(aiFrRunWord(i, isNow))}</span></div>`;
  }).join("");
  const list = runRows ? `<div class="fr-list"><div class="fr-listh">This run</div>${runRows}</div>` : "";
  const example = aiFrExample(d.example);
  if (!ended){
    // the step line already carries the count, so a "says" that only repeats it is left out; a held
    // run (no idea in progress) keeps its says, which tells why it waits and until when.
    const says = (fr.says && !running) ? `<div class="fr-says">${esc(fr.says)}</div>` : "";
    const stop = ro ? "" : `<div class="fr-act"><button type="button" class="dbtn sm" data-ai="frstop"${AI.busy ? " disabled" : ""}>Stop</button></div>`;
    return `<div class="fr-strip">${top}${step}${says}${list}${example}${aiFrMsg()}${stop}</div>`;
  }
  const passed = isNum(fr.passed) ? fr.passed : 0;
  const unfinished = isNum(fr.unfinished) ? fr.unfinished : 0;
  const failed = isNum(fr.failed) ? fr.failed : Math.max(0, done - passed - unfinished);
  // "to paper" only when every idea that passed really is on paper (aiOnPaper), never from the count alone
  const passedRows = ids.map(id => by[id]).filter(i => i && aiIdeaPassed(i) && !aiIdeaUnfinished(i));
  const allPaper = passed > 0 && passedRows.length >= passed && passedRows.every(aiOnPaper);
  const parts = [];
  if (done) parts.push(`${passed} passed${allPaper ? " to paper" : ""}`);
  if (failed) parts.push(`${failed} did not`);
  if (unfinished) parts.push(`${unfinished} had no result`);
  const sum = (parts.length ? parts.join(", ") : "No ideas ran") + ".";
  // A stopped run still has ideas left: Start goes on with them (first_run.left). A done run offers 5 more.
  const left = isNum(fr.left) ? fr.left : 0;
  const more = fr.more || {};
  const goOn = fr.state === "stopped" && left > 0;
  const mainBtn = ro ? "" : goOn
    ? `<button type="button" class="dbtn sm" data-ai="frgoon"${AI.busy ? " disabled" : ""}>Go on with ${left}</button>`
    : `<button type="button" class="dbtn sm" data-ai="frmore"${AI.busy ? " disabled" : ""}${more.asks ? ` data-fr-asks="${esc(more.asks)}"` : ""}>Try 5 more</button>`;
  const close = ro ? "" : `<button type="button" class="fr-x" data-ai="frclose" aria-label="Close this">${AI_IC.close}</button>`;
  // over the daily limit: ask inline (never a native dialog), with the engine's own sentence
  const foot = AI.frAsk
    ? `<div class="fr-ask" role="alertdialog"><span class="fr-asktx">${esc(AI.frAsk)}</span>
        <span class="fr-askact"><button type="button" class="dbtn sm" data-ai="frmoreno">No</button><button type="button" class="dbtn sm primary" data-ai="frmoreyes">Yes, go on</button></span></div>`
    : `<div class="fr-act">${mainBtn}${close}</div>`;
  return `<div class="fr-strip done">${top}
    <div class="fr-sum ${passed > 0 ? "good" : "none"}">${esc(sum)}</div>
    ${fr.state === "stopped" && fr.says ? `<div class="fr-says">${esc(fr.says)}</div>` : ""}
    ${list}${example}${aiFrMsg()}${foot}</div>`;
}
function aiShell(body, head){
  return `<section class="ai-card" aria-label="Auto ideas">${head || aiHeadPlain()}<div class="ai-body">${body}</div></section>`;
}
// beside "How it works", whether Auto ideas is on or off: the page with the report of all kinds
const aiPayLink = () => `<a class="ai-hiw" href="#ideaspay">${AI_IC.chart}Which ideas pay off</a>`;
function aiHeadPlain(){
  return `<div class="ai-top"><span class="ai-name">Auto ideas</span>
    <button type="button" class="ai-hiw" data-ai="how">${AI_IC.info}How it works</button>${aiPayLink()}</div>`;
}
const AI_WORD = {waiting: "On", running: "Testing", paused: "Paused", cap: "Daily limit reached",
  no_agent: "No agent", signed_out: "Signed out", failed: "Paused"};
// the state of one idea (idea_judge): the plain word (contract words) and the pill tone
const AI_STATE_WORD = {dropped: "Tested and dropped", candidate: "Candidate", trial: "On trial",
  proven: "Proven on paper", retired: "Retired", parked: "Parked", unfinished: "Unfinished"};
const AI_STATE_TONE = {dropped: "bad", candidate: "info", trial: "warn", proven: "good",
  retired: "", parked: "", unfinished: ""};
// a dropped idea's one main cause, as a short label from the fixed set (never the raw code)
const AI_CAUSE_LABEL = {costs: "Costs too high", no_edge: "No edge", too_few_trades: "Too few trades",
  one_market: "One market only", drop_too_big: "Drop too big", sealed_failed: "Failed on unseen months",
  duplicate: "Same as another", does_not_fit: "Does not fit"};
function aiCauseLabel(idea){ return (idea.cause && AI_CAUSE_LABEL[idea.cause]) || ""; }
// a passed idea waiting its turn for a paper trial (at most three run at once): its place in line
function aiWaitWord(idea){ return isNum(idea.waits) ? `Waiting for paper, number ${idea.waits}` : ""; }
// the short line shown in a row or strip: a dropped idea shows its cause label, the rest the reason
function aiCause(idea){ return idea.state === "dropped" ? (aiCauseLabel(idea) || idea.reason || "") : (idea.reason || ""); }
// the box on the Desk shows the dropped idea's cause label and then its reason sentence
function aiCauseFull(idea){
  if (idea.state !== "dropped") return idea.reason || "";
  const lab = aiCauseLabel(idea);
  return lab ? (idea.reason ? `${lab}. ${idea.reason}` : lab) : (idea.reason || "");
}
// On paper never shows on a dropped or retired idea
function aiOnPaper(idea){ return !!idea.on_paper && idea.state !== "dropped" && idea.state !== "retired"; }
// "N label", singular or plural
function aiPlural(n, one, many){ return `${Number(n).toLocaleString()} ${n === 1 ? one : (many || one + "s")}`; }
// money for each $1 risked, from an R number; at most two decimals
function aiMoney(r){ return isNum(r) ? `${r >= 0 ? "+" : "-"}$${Math.abs(r).toFixed(2)}` : null; }
// a measure's "got": the engine's ready-to-print "shown" when it is there, else formatted by unit
function aiGot(m){
  if (!m) return "-";
  if (m.shown !== null && m.shown !== undefined && m.shown !== "") return m.shown;
  if (m.got === null || m.got === undefined) return "-";
  if (m.unit === "R") return aiMoney(m.got);
  if (m.unit === "share"){ const p = m.got > 1 ? m.got : m.got * 100; return `${Math.round(p)}%`; }
  return isNum(m.got) ? Math.round(m.got).toLocaleString() : String(m.got);
}
// an old costed figure, at most two decimals (no three-decimal numbers)
function aiOldNum(m){ return isNum(m.got) ? (Math.round(m.got * 100) / 100).toLocaleString() : String(m.got); }
// a folded block, with the same chevron the "More control" fold uses
function aiFold(title, inner){
  return `<details class="ai2-fold"><summary>${esc(title)}<span class="ai2-foldch">${SV('<path d="M9 6l6 6-6 6"/>')}</span></summary>${inner}</details>`;
}
function aiHead(){
  const d = AI.data, st = d.state;
  // the state word is the state only (On, Paused, ...). A run shows the idea number. The last result
  // belongs to the strip below, never here, so "Passed" is not said twice.
  let word = AI_WORD[st] || "On", wc = st === "waiting" ? "up" : st === "cap" || st === "no_agent" ? "mut" : "";
  if (d.now){ word = d.now.step === "result" ? "Result" : (isNum(d.now.number) ? `Testing idea ${d.now.number}` : "Testing"); wc = "accent"; }
  const running = !!d.now;
  const paused = st === "paused" || st === "failed";
  const acts = [
    `<button type="button" class="dbtn sm" data-ai="${paused ? "resume" : "pause"}" ${AI.busy ? "disabled" : ""}>${AI_IC[paused ? "play" : "pause"]}${paused ? "Resume" : "Pause"}</button>`,
    `<button type="button" class="dbtn sm" data-ai="settings" data-look>${AI_IC.gear}Settings</button>`,
    running ? "" : `<button type="button" class="dbtn sm" data-ai="run" ${AI.busy || st === "cap" ? "disabled" : ""}>${AI_IC.play}<span>Run <span class="ai-wideword">one </span>now</span></button>`,
  ].join("");
  return `<div class="ai-top"><span class="ai-name">Auto ideas</span>
    <span class="ai-state ${wc}">${esc(word)}</span>
    <button type="button" class="ai-hiw" data-ai="how">${AI_IC.info}How it works</button>${aiPayLink()}
    ${hereOnly(`<div class="ai-acts">${acts}</div>`)}</div>`;
}

function aiOffCard(){
  // The slim later prompt (first_offer): shown once when a goal or venue is set after "Not now".
  // Only one appears at a time, so it replaces the usual small offer below.
  const of = AI.data && AI.data.first_offer;
  if (of && of.show){
    const because = of.because === "goal" ? "You set a goal." : of.because === "venue" ? "You picked a venue." : "";
    const ready = of.ready !== false;
    const prob = !ready && of.problem ? `<span class="fr-pprob">${esc(of.problem)}</span>` : "";
    return `<section class="ai-card accent" aria-label="Auto ideas">
      <div class="fr-prompt"><span class="fr-pic">${AI_IC.bolt}</span>
        <span class="fr-ptx"><b>Find ideas for you?</b> ${esc([because, of.cost].filter(Boolean).join(" "))} ${prob}</span>
        ${hereOnly(`<span class="fr-pact"><button type="button" class="dbtn sm" data-ai="frnotnow">Not now</button><button type="button" class="dbtn sm primary" data-ai="frstart"${ready && !AI.busy ? "" : " disabled"}>Start</button></span>`)}</div>${aiFrMsg()}</section>`;
  }
  return `<section class="ai-card ai-off accent" aria-label="Auto ideas">
    <div class="ai-top"><span class="ai-ico">${AI_IC.bolt}</span>
      <div class="ai-lead"><span class="ai-name lg">Auto ideas</span>
        <p>Your agent writes and tests one new idea on a schedule, and can keep a pass on paper.
          <button type="button" class="ai-hiw" data-ai="how">${AI_IC.info}How it works</button>${aiPayLink()}</p></div>
      ${hereOnly(`<button type="button" class="dbtn primary" data-ai="turnon">Turn on</button>`)}</div>
  </section>`;
}

/* running: four steps in one row, then one line about the idea */
const AI_STEPS = [["idea", "Idea"], ["plan", "Plan locked"], ["testing", "Testing"], ["result", "Result"]];
function aiRunning(nw){
  const at = AI_STEPS.findIndex(s => s[0] === nw.step), outcome = null;
  const left = isNum(nw.eta_s) && nw.eta_s > 0 ? aiEta(nw.eta_s) : "";
  const desc = nw.step === "idea" ? "Writing the rules." : (nw.text || "");
  const name = nw.name ? `<span class="ai-rlnm">${esc(nw.name)}</span>` : `<span class="ai-rlnm mut">New idea</span>`;
  const mkt = nw.market ? `<span class="ai-rlmkt">${esc(nw.market)}</span>` : "";
  return aiStepsRow(at, outcome) +
    `<div class="ai-runline">${name}${mkt}<span class="ai-rldesc">${esc(desc)}</span>${left ? `<span class="ai-rlleft">${esc(left)}</span>` : ""}</div>`;
}
function aiStepsRow(active, outcome){
  let h = '<div class="ai-steps">';
  for (let i = 0; i < 4; i++){
    if (i > 0){ let cc = "ai-con"; if (outcome || i < active) cc = "ai-con done"; else if (i === active) cc = "ai-con live"; h += `<div class="${cc}"></div>`; }
    let cls = "pend", mark = String(i + 1);
    if (outcome === "fail" && i === 3){ cls = "err"; mark = AI_CROSS; }
    else if (outcome){ cls = "done"; mark = AI_TICK; }
    else if (i < active){ cls = "done"; mark = AI_TICK; }
    else if (i === active){ cls = "cur"; mark = '<span class="ai-spin" aria-hidden="true"></span>'; }
    h += `<div class="ai-step ${cls}"><span class="ai-mark">${mark}</span><span class="ai-lab">${esc(AI_STEPS[i][1])}</span></div>`;
  }
  return h + "</div>";
}
function aiEta(s){ const m = Math.round(s / 60); return m <= 1 ? "About a minute left" : `About ${m} minutes left`; }

// "3 candidates, 1 proven on paper" from the counts map, left out when the map is missing
function aiKeptWord(c){
  if (!c) return "";
  const bits = [];
  if (isNum(c.candidates)) bits.push(`${c.candidates} candidate${c.candidates === 1 ? "" : "s"}`);
  if (isNum(c.proven)) bits.push(`${c.proven} proven on paper`);
  return bits.join(", ");
}
/* the Desk card when nothing fits the account: the honest banner, the counts, and what comes next.
 * Shown only when the server serves nothing_fits; otherwise the ordinary between view runs. */
function aiNothingFits(){
  const d = AI.data, nf = d.nothing_fits, c = d.counts || {};
  const kept = aiKeptWord(c);
  const parkedN = isNum(c.parked) ? c.parked : (nf && nf.parked);
  const note = isNum(parkedN)
    ? `Parked ideas come back on their own when your goal, your size, the venue or your data change. ${parkedN} ${parkedN === 1 ? "is" : "are"} waiting in What I have learned.`
    : `Parked ideas come back on their own when your goal, your size, the venue or your data change.`;
  const next = nf.change
    ? `<span class="ai-kvv" style="font-size:13.5px">${esc(nf.change)}</span>`
    : `<span class="ai-kvv mut">Waiting for a change</span>`;
  return `<div class="ai-banner warn" role="status"><b>Nothing fits this account now.</b> ${esc(nf.says || "")}</div>
    <div class="ai-row">
      ${isNum(c.tested) ? `<div class="ai-kv"><span class="ai-kvl">Tested so far</span><span class="ai-kvv">${c.tested.toLocaleString()} ideas</span></div>` : ""}
      ${kept ? `<div class="ai-kv"><span class="ai-kvl">Kept</span><span class="ai-kvv" style="font-size:13.5px">${esc(kept)}</span></div>` : ""}
    </div>
    <div class="ai-row"><div class="ai-kv"><span class="ai-kvl">${nf.change ? "The cheapest change" : "Next idea"}</span>${next}</div></div>
    <div class="ai-note">${esc(note)} <button type="button" class="ai-link" data-ai="learned">What I have learned</button></div>`;
}
/* A quiet line in the "what is going on" area when a second build is running, waiting or held. It is
   separate from an idea's own run (the two never run together), so it reads as its own small note. */
function aiSecondGoing(){
  const s = AI.data && AI.data.second_build;
  if (!s) return "";
  // one asked for by hand runs even when the setting is off, so `now` and `asked` are shown either way;
  // the "waiting" and "hold" lines only make sense while the setting is on
  let txt = "";
  if (s.now && s.now.says) txt = s.now.says;
  else if (s.asked) txt = "A second build was asked for.";
  else if (s.on && s.hold && s.hold.says) txt = s.hold.says;
  else if (s.on && isNum(s.waiting) && s.waiting > 0) txt = `${s.waiting} pass${s.waiting === 1 ? "" : "es"} waiting for a second build.`;
  if (!txt) return "";
  const mark = s.now ? `<span class="ai-spin" aria-hidden="true"></span>` : "";
  return `<div class="ai-second dnote" role="status">${mark}Second build: ${esc(txt)}</div>`;
}
/* between runs: the next run, the tally, the luck line, today's squares and the recent list */
function aiBetween(){
  const d = AI.data;
  if (d.nothing_fits) return aiNothingFits();
  const prob = d.problem ? `<div class="ai-banner ${d.state === "cap" ? "mut" : "warn"}" role="status">${esc(d.problem.says)}</div>` : "";
  const second = aiSecondGoing();
  // while the first run is going, the schedule is on hold: the next idea comes after these five, so
  // a countdown to a scheduled time would mislead.
  const frRunning = d.first_run && d.first_run.state !== "done" && d.first_run.state !== "stopped";
  const nextKv = frRunning
    ? `<div class="ai-kv"><span class="ai-kvl">Next idea</span><span class="ai-kvv mut">After these 5</span></div>`
    : d.next_at && d.state !== "paused" && d.state !== "off"
    ? `<div class="ai-kv"><span class="ai-kvl">Next idea in</span><span class="ai-kvv" id="ai-countdown" data-ai-next="${d.next_at}">${esc(aiCountdown(d.next_at))}${d.next_asset ? `<small>${esc(aiMkt(d.next_asset))}</small>` : ""}</span></div>`
    : `<div class="ai-kv"><span class="ai-kvl">Next idea</span><span class="ai-kvv mut">${d.state === "paused" ? "Paused" : "Off"}</span></div>`;
  const tally = `<div class="ai-kv"><span class="ai-kvl">Passed</span><span class="ai-kvv">${d.tally.passed.toLocaleString()} of ${d.tally.tried.toLocaleString()}</span></div>`;
  const luck = `<div class="ai-luck"><span>Most ideas fail. The more you try, the more can pass by <span class="ai-nowrap">luck. ${info("With many tries, a few weak ideas look good by chance. Each pass still meets every rule, and paper is the real check.", "Why this matters")}</span></span></div>`;
  const today = aiToday(d.today, d.today_left);
  const result = d.last ? aiResultStrip(d.last) : "";
  const listed = isNum(d.tally.listed) ? d.tally.listed : (d.recent || []).length;
  // the last idea already has its own box above, so the list starts at the one before it
  let recentRows = d.recent || [];
  if (d.last && recentRows.length && recentRows[0].id === d.last.id) recentRows = recentRows.slice(1);
  const recent = recentRows.length
    ? `<div class="ai-recent"><div class="ai-recenth"><b>Recent ideas</b><span class="ai2-recentlinks"><button type="button" class="ai-link" data-ai="learned">What I have learned</button><button type="button" class="ai-link" data-ai="list">See all ${listed.toLocaleString()}</button></span></div>${aiList(recentRows)}</div>`
    : `<div class="ai-recent"><div class="ai-empty">No earlier ideas yet. The next one writes itself on the schedule.</div></div>`;
  return `${prob}${second}<div class="ai-row">${nextKv}${tally}</div>${luck}${today}${result}${recent}`;
}
function aiToday(today, left){
  today = today || []; left = left || 0;
  const sq = today.map(t => {
    const r = t.result;
    const cls = r === "pass" ? "pass" : r === "fail" ? "fail" : "none";
    const g = r === "pass" ? AI_TICK : r === "fail" ? AI_CROSS : "";
    return `<span class="ai-sq ${cls}">${g}</span>`;
  }).concat(Array.from({length: Math.max(0, left)}, () => `<span class="ai-sq"></span>`)).join("");
  const p = today.filter(t => t.result === "pass").length, f = today.filter(t => t.result === "fail").length;
  const words = [p ? `${p} passed` : "", f ? `${f} did not` : "", left ? `${left} not yet` : ""].filter(Boolean).join(", ");
  return `<div class="ai-day"><span class="ai-kvl">Today</span><div class="ai-sqrow">${sq || '<span class="mut">Nothing yet</span>'}</div>${words ? `<span class="ai-daywords">${esc(words)}.</span>` : ""}</div>`;
}
const AI_FIG = [["return_pct", "Return"], ["max_drawdown_pct", "Worst drop"], ["trades", "Trades"]];
function aiMeasure(idea, key){ return (idea.measures || []).find(m => m.key === key); }
function aiFigVal(key, m){
  if (!m || !isNum(m.got)) return "-";
  if (key === "return_pct") return `${m.got > 0 ? "+" : ""}${m.got.toFixed(0)}%`;
  if (key === "max_drawdown_pct") return `${Math.abs(m.got).toFixed(0)}%`;
  return m.got.toLocaleString();
}
function aiResultStrip(idea){
  const r = idea.result, waitw = aiWaitWord(idea);
  if (r === "pass"){
    const figs = AI_FIG.map(([k, l]) => `<span class="ai-fig"><span class="ai-figl">${l}</span><span class="ai-figv">${esc(aiFigVal(k, aiMeasure(idea, k)))}</span></span>`).join("");
    const badge = waitw ? `<span class="ai-ipaper"${idea.paper_note ? ` title="${esc(idea.paper_note)}"` : ""}>${esc(waitw)}</span>`
      : aiOnPaper(idea) ? '<span class="ai-ipaper">On paper now</span>' : "";
    return `<button type="button" class="ai-strip pass" data-ai="detail" data-ai-id="${esc(idea.id)}">
      <span class="ai-striptop"><span class="ai-stripr">Passed</span><span class="ai-stripnm">${esc(idea.name || "")}</span>${badge}</span>
      <span class="ai-figs">${figs}</span></button>`;
  }
  const word = r === "fail" ? "Did not pass" : "Unfinished";
  // the box carries the dropped idea's cause label and then its reason sentence
  return `<button type="button" class="ai-strip ${r === "fail" ? "fail" : "mut"}" data-ai="detail" data-ai-id="${esc(idea.id)}">
    <span class="ai-striptop"><span class="ai-stripr">${esc((idea.state && AI_STATE_WORD[idea.state]) || word)}</span>${idea.name ? `<span class="ai-stripnm">${esc(idea.name)}</span>` : ""}</span>
    <span class="ai-stripreason">${esc(aiCauseFull(idea))}</span></button>`;
}
function aiList(rows){
  return `<div class="ai-tbl">${rows.map(aiRow).join("")}</div>`;
}
/* The second-build record as one quiet tag beside the result, never part of pass or fail. */
const AI_SB_WORD = {same: "2nd build: same", mostly: "2nd build: mostly", differ: "2nd build: differ",
  not_built: "2nd build: not built", too_few: "2nd build: too few", unfinished: "2nd build: unfinished",
  waiting: "2nd build: waiting", running: "2nd build: running"};
const AI_SB_TONE = {same: "good", mostly: "good", differ: "warn"};
function aiSecondTag(sb){
  if (!sb || !sb.state) return "";
  const w = AI_SB_WORD[sb.state]; if (!w) return "";
  return `<span class="dtag ${AI_SB_TONE[sb.state] || ""} ai-sbtag">${esc(w)}</span>`;
}
function aiRow(idea){
  const waitw = aiWaitWord(idea);
  const tag = waitw ? `<span class="dtag warn">${esc(waitw)}</span>`
    : idea.state && AI_STATE_WORD[idea.state]
    ? `<span class="dtag ${AI_STATE_TONE[idea.state] || ""}">${esc(AI_STATE_WORD[idea.state])}</span>`
    : idea.result === "pass" ? '<span class="dtag good">Pass</span>'
    : idea.result === "fail" ? '<span class="dtag bad">Fail</span>' : '<span class="dtag">Unfinished</span>';
  const nm = idea.name ? esc(idea.name) : '<span class="mut">New idea</span>';
  const paper = aiOnPaper(idea) ? '<span class="ai-ipaper">On paper</span>' : "";
  return `<button type="button" class="ai-lrow" data-ai="detail" data-ai-id="${esc(idea.id)}"${waitw && idea.paper_note ? ` title="${esc(idea.paper_note)}"` : ""}>
    <span class="ai-lmain"><span class="ai-lnm">${nm}</span><span class="ai-lidea">${esc(idea.text || "")}</span></span>
    <span class="ai-lmkt">${esc(idea.market ? idea.market : aiMkt(idea.asset))}</span>
    <span class="ai-ltags">${tag}${aiSecondTag(idea.second_build)}</span>
    <span class="ai-lreason"><span class="ai-rtext">${esc(aiCause(idea))}</span>${paper}</span>
    <span class="ai-lwhen">${esc(ago(idea.at * 1000))}</span></button>`;
}

/* The "written by Auto ideas" notice for a strategy it wrote, on the strategy page, the live row and
 * the idea window. ac is {says, read}; only the server's sentence is shown. The "I have read the code"
 * button is not here for now: it returns later inside a window that shows the exact code. */
const AI_CODE = {};   // strategy name -> {ac, extra}, so a click can open the code window with its versions
export function aiCodeNotice(name, ac, extra){
  if (!ac || !ac.says) return "";
  if (name && ac.versions && ac.versions.length) AI_CODE[name] = {ac, extra: extra || {}};
  const btn = (name && ac.versions && ac.versions.length)
    ? `<button type="button" class="ai-codebtn" data-ai="code" data-ai-strat="${esc(name)}">Read the code</button>` : "";
  return `<div class="ai-codenote${ac.read ? " read" : ""}" role="note">${AI_IC.lock}<span class="ai-codetx">${esc(ac.says)}</span>${btn}</div>`;
}

/* the one line under the Describe tile while a run goes on */
export function aiTileLine(){
  const d = AI.data;
  if (!d) return "";
  if (d.now) return `<span class="pauto">Auto ideas: testing</span>`;
  if (d.state === "waiting") return `<span class="pauto">Auto ideas: on</span>`;
  return "";
}

/* ── settings in its own window: the card behind stays as it is ──────── */
function aiSnap(f){
  const m = f.mine || {};
  return JSON.stringify({every_hours: f.every_hours, max_per_day: f.max_per_day,
    markets: [...(f.markets || [])].sort(), model: f.model || "", to_paper: !!f.to_paper, bar: f.bar || {},
    second_build: !!f.second_build,
    who: f.who || "agent", account: f.account || null, mix: f.mix || "new", blocks_max: f.blocks_max,
    side: f.side || "both", test_markets: f.test_markets,
    mine: {families: [...(m.families || [])].sort(), reasons: [...(m.reasons || [])].sort(), tools: [...(m.tools || [])].sort(),
           data: [...(m.data || [])].sort(), markets: [...(m.markets || [])].sort(), hold: m.hold || "", text: m.text || ""},
    learn_from: f.learn_from || {}}); }
function aiDirty(){ return !!(AI.form && AI.orig && aiSnap(AI.form) !== AI.orig); }
/* what it costs in AI use, with the choices as they stand in the form */
const SECOND_USES_FALLBACK = "Each idea that passes is asked for once more, from its words only: one question, or two with a repair. About 1 idea in 20 passes.";
export function aiUses(f){
  const n = Math.min(Number(f.max_per_day) || 0, Math.ceil(24 / (Number(f.every_hours) || 24)));
  let t = `This uses your own AI plan. An idea is one question to your agent, or two when its answer needs a repair. `
    + `On this schedule that is up to ${n} idea${n === 1 ? "" : "s"} a day, and never more than ${f.max_per_day} with the ones you start yourself.`;
  // the second-build cost is added only while the switch is on in the form
  if (f.second_build) t += " " + ((AI.data && AI.data.second_build && AI.data.second_build.uses) || SECOND_USES_FALLBACK);
  return t;
}
// a top-level segmented control bound to AI.form[name] (data-ai-set).
function aiSeg(name, opts, val, ro){
  return `<div class="ai-seg" role="group">${opts.map(([v, l, sh]) =>
    `<button type="button" class="ai-segb${String(val) === String(v) ? " on" : ""}" data-ai-set="${name}" data-ai-val="${esc(String(v))}" aria-pressed="${String(val) === String(v)}" ${ro ? "disabled" : ""}>${sh ? `<span class="ai-seglong">${esc(l)}</span><span class="ai-segshort">${esc(sh)}</span>` : esc(l)}</button>`).join("")}</div>`;
}
// a segmented control bound to AI.form.mine[name] (data-ai-mine).
function aiMineSeg(name, opts, val, ro){
  return `<div class="ai-seg" role="group">${opts.map(([v, l]) =>
    `<button type="button" class="ai-segb${String(val) === String(v) ? " on" : ""}" data-ai-mine="${name}" data-ai-val="${esc(String(v))}" aria-pressed="${String(val) === String(v)}" ${ro ? "disabled" : ""}>${esc(l)}</button>`).join("")}</div>`;
}

/* The goal line: reads AI.data.goal (goals.for_account). The loss shown always comes
 * from the account's limits, never typed here. "Change" opens the goal on Your profile. */
function aiGoalLine(f, ro){
  const g = AI.data && AI.data.goal;
  const accts = (AI.data && AI.data.accounts) || (g && g.accounts) || [];
  const acctSeg = accts.length > 1
    ? `<span class="ai2-goalacct">Account <span class="ai2-miniseg">${accts.map(a =>
        `<button type="button" class="ai2-mini${(f.account || (g && g.connection)) === a.connection ? " on" : ""}" data-ai-acct="${esc(a.connection)}" ${ro ? "disabled" : ""}>${esc(a.label || a.connection)}</button>`).join("")}</span></span>`
    : (g && g.label ? `<span class="ai2-goalacct">Account <span class="ai2-miniseg"><span class="ai2-mini on" aria-disabled="true">${esc(g.label)}</span></span></span>` : "");
  const hasAmount = g && isNum(g.make_usd);
  // without an amount: one short line (the loss limit, in plain words); the long sentence only on hover
  const lose = g && isNum(g.lose_usd) ? `$${g.lose_usd.toLocaleString()}` : "";
  const text = hasAmount
    ? `Make <b>$${g.make_usd.toLocaleString()}</b> before losing <b>$${isNum(g.lose_usd) ? g.lose_usd.toLocaleString() : esc(String(g.lose_usd))}</b>`
    : `No amount set. Goal: grow${lose ? `, can lose <b>${lose}</b>` : ""}`;
  const hover = !hasAmount && g && g.says ? ` title="${esc(g.says)}"` : "";
  const btn = hasAmount ? "Change" : "Set an amount";
  return `<div class="ai2-goal"><span class="ai2-goall">Goal from your settings</span>
    <span class="ai2-goalt"${hover}>${text}</span>${acctSeg}
    <button type="button" class="ai2-goalc" data-ai="goal">${btn}</button></div>`;
}

/* Who picks the idea: three cards (agent default, surprise me, I choose). */
function aiWhoPicks(f, ro){
  const cards = AI_WHO.map(([slug, nm, line, badge]) => {
    const on = (f.who || "agent") === slug;
    return `<button type="button" class="ai2-who${on ? " sel" : ""}" data-ai-who="${slug}" aria-pressed="${on}" ${ro ? "disabled" : ""}>
      <span class="ai2-whotick">${AI_TICK}</span>
      <span class="ai2-whoic">${AI_IC[AI_WHO_IC[slug]]}</span>
      <span class="ai2-whonm">${esc(nm)}${badge ? `<span class="ai2-whobadge">${esc(badge)}</span>` : ""}</span>
      <span class="ai2-wholine">${esc(line)}</span></button>`;
  }).join("");
  return `<div class="ai2-whol">Who picks the idea?</div><div class="ai2-whos">${cards}</div>`;
}

function aiBlockName(id){
  const known = AI.names[id] || ((AI.data && AI.data.picked) || {})[id]; if (known) return known;
  const w = String(id).replace(/[-_]+/g, " "); return w.charAt(0).toUpperCase() + w.slice(1);
}
// the chosen chips plus a live search for one picker kind (reason, data, tool)
function aiPickerRow(formKey, kind, label, placeholder, ro){
  const chosen = (AI.form.mine[formKey] || []);     // ids; the names come from the search, else from the id itself
  const chips = chosen.length ? `<div class="ai2-chips">${chosen.map(c =>
    `<span class="ai2-chip">${esc(aiBlockName(c))}${ro ? "" : `<button type="button" class="ai2-cx" data-ai-mineremove="${formKey}" data-ai-id="${esc(c)}" aria-label="Remove">${AI_IC.close}</button>`}</span>`).join("")}</div>` : "";
  const st = AI.picks[kind] || {};
  const drop = (!ro && st.q) ? (st.busy
      ? `<div class="ai2-drop"><div class="ai2-dmsg">Searching</div></div>`
      : st.err ? `<div class="ai2-drop"><div class="ai2-dmsg">The search did not work. Try again.</div></div>`
      : (st.rows && st.rows.length)
        ? `<div class="ai2-drop">${st.rows.map(r => `<div class="ai2-dropr"><span class="ai2-dnm">${esc(r.name)}</span><span class="ai2-dds">${esc(r.line || r.kind || "")}</span><button type="button" class="ai2-dadd" data-ai-pickadd="${formKey}" data-ai-id="${esc(r.id)}" data-ai-nm="${esc(r.name)}">Add</button></div>`).join("")}</div>`
        : `<div class="ai2-drop"><div class="ai2-dmsg">Nothing found for "${esc(st.q)}".</div></div>`) : "";
  const count = chosen.length ? `<span class="ai2-pickn">${chosen.length} chosen</span>` : "";
  return `<div class="ai2-pick">
    <span class="ai2-pickl">${esc(label)} ${count}</span>
    ${chips}
    <label class="ai2-search">${AI_IC.search}<input type="text" data-ai-pick="${kind}" data-ai-pickkey="${formKey}" value="${esc(st.q || "")}" placeholder="${esc(placeholder)}" ${ro ? "disabled" : ""} aria-label="${esc(label)}"></label>
    ${drop}</div>`;
}

/* I choose: the pickers, selected first, then a search. Kinds of idea are the ten families. */
function aiPickers(f, ro){
  const fams = `<div class="ai2-pick full"><span class="ai2-pickl">Kinds of idea <span class="ai2-pickn">${f.mine.families.length} of ${AI_FAMILIES.length} chosen</span></span>
    <div class="ai-seg wrap" role="group">${AI_FAMILIES.map(([v, l]) => {
      const on = f.mine.families.includes(v);
      return `<button type="button" class="ai-segb${on ? " on" : ""}" data-ai-fam="${v}" aria-pressed="${on}" ${ro ? "disabled" : ""}>${esc(l)}</button>`;
    }).join("")}</div></div>`;
  const mkts = `<div class="ai2-pick"><span class="ai2-pickl">Markets <span class="ai2-pickn">${f.mine.markets.length} chosen</span></span>
    <div class="ai-seg wrap" role="group">${AI_MARKETS.map(([v, l]) => {
      const on = f.mine.markets.includes(v);
      return `<button type="button" class="ai-segb${on ? " on" : ""}" data-ai-minemkt="${v}" aria-pressed="${on}" ${ro ? "disabled" : ""}>${esc(l)}</button>`;
    }).join("")}</div></div>`;
  const hold = `<div class="ai2-pick"><span class="ai2-pickl">Holding time</span>${aiMineSeg("hold", AI_HOLD, f.mine.hold, ro)}</div>`;
  const text = `<div class="ai2-pick full"><span class="ai2-pickl">Describe it in your own words <span class="ai2-pickn">optional</span></span>
    <textarea class="ai2-ta" data-ai-minetext rows="2" placeholder="For example: fade a sharp push into the round price in the hours before funding resets, only when the range is calm." ${ro ? "disabled" : ""} aria-label="Describe the idea in your own words">${esc(f.mine.text || "")}</textarea></div>`;
  return `<div class="ai2-picks">${fams}
    ${aiPickerRow("reasons", "reason", "Reasons the price should move", "Search reasons", ro)}
    ${aiPickerRow("data", "data", "Data beside price", "Search the data that is there", ro)}
    <div class="full">${aiPickerRow("tools", "tool", "Tools", "Search indicators and concepts", ro)}</div>
    ${mkts}${hold}${text}</div>`;
}

/* More control (folded): the six power settings, markets to consider, the model and the pass bar. */
function aiMoreControl(f, ro, modelErr, barFields){
  const open = AI.overlay && AI.overlay.moreOpen;
  const consider = `<div class="ai-seg wrap" role="group">${AI_MARKETS.map(([v, l]) => {
    const on = f.markets.includes(v);
    return `<button type="button" class="ai-segb${on ? " on" : ""}" data-ai-mkt="${v}" aria-pressed="${on}" ${ro ? "disabled" : ""}>${esc(l)}</button>`;
  }).join("")}</div>`;
  const learn = `<div class="ai2-learn">${AI_LEARN.map(([k, lab, lock]) => {
    const on = lock ? true : !!(f.learn_from && f.learn_from[k]);
    return `<div class="ai2-userow"><span class="ai2-un">${esc(lab)}</span>${lock ? `<span class="ai2-ux">always on</span>` : ""}
      <button type="button" class="ai2-tgl${on ? " on" : ""}${lock ? " lock" : ""}" data-ai-learn="${k}" aria-pressed="${on}" ${lock || ro ? "disabled" : ""} aria-label="${esc(lab)}"></button></div>`;
  }).join("")}</div>`;
  return `<div class="ai2-more${open ? " open" : ""}">
    <button type="button" class="ai2-morehd" data-look data-ai="morefold" aria-expanded="${!!open}">More control
      <span class="ai2-ch">${SV('<path d="M9 6l6 6-6 6"/>')}</span></button>
    <div class="ai2-morebody">
      <div class="ai2-moregrid">
        <div class="ai-fld"><span class="ai-fldl">New ideas, or improve what runs</span>${aiSeg("mix", AI_MIX, f.mix, ro)}</div>
        <div class="ai-fld"><span class="ai-fldl">Building blocks an idea may combine</span>${aiSeg("blocks_max", AI_BLOCKS, f.blocks_max, ro)}
          <span class="ai-fldnote">Fewer blocks keep an idea simple and easier to trust.</span></div>
        <div class="ai-fld"><span class="ai-fldl">Trade direction</span>${aiSeg("side", AI_SIDE, f.side, ro)}</div>
        <div class="ai-fld"><span class="ai-fldl">Markets to test each idea on</span>${aiSeg("test_markets", AI_TESTM, f.test_markets, ro)}
          <span class="ai-fldnote">More markets make a pass harder to reach by luck.</span></div>
      </div>
      <div class="ai-fld"><span class="ai-fldl">Markets to consider</span>${consider}</div>
      <div class="ai-fld"><span class="ai-fldl">What each idea may learn from</span>${learn}</div>
      ${aiModelField(f, ro, modelErr)}
      <div class="ai-fld ai-wide ai-barbox" style="margin-top:0"><span class="ai-fldl">The pass bar ${info("A strategy must clear every one of these to pass. You can make it stricter anywhere; you can loosen it only here, on the page, and never below your own pass rules.", "The pass bar")}</span>
        <div class="ai-bargrid">${barFields}</div>
        <span class="ai-fldnote">Stricter from anywhere, looser only here on the page. It can never go below your own pass rules.</span></div>
    </div></div>`;
}

function aiSettingsModal(){
  const f = AI.form || aiFormFrom((AI.data && AI.data.settings) || {every_hours: 4, markets: ["crypto"], max_per_day: 8, model: "", to_paper: false});
  const bar = (AI.data && AI.data.settings && AI.data.settings.bar) || {};
  const ro = !remoteCan("here");   // over the link these can be read, never changed (remote.POST_RIGHTS)
  const modelErr = AI.msg && AI.msg.bad && /\bmodel\b/i.test(AI.msg.text) ? AI.msg.text : "";
  const otherMsg = AI.msg && !modelErr ? AI.msg : null;
  const fb = {...bar, ...(f.bar || {})};   // the bar in force, with the person's edits on top
  const barFields = AI_BAR.map(([k, lab, step]) => `<label class="ai-barfld"><span>${esc(lab)}</span>
    <input type="number" inputmode="decimal" step="${step}" data-ai-bar="${k}" value="${esc(isNum(fb[k]) ? String(fb[k]) : "")}" ${ro ? "disabled" : ""}></label>`).join("");
  const start = AI.started;
  const confirming = AI.overlay && AI.overlay.confirmClose;
  const foot = confirming
    ? `<span class="ai-foottx">Discard changes?</span>
       <button type="button" class="dbtn danger" data-ai="discard">Discard</button>
       <button type="button" class="dbtn" data-ai="keepedit">Keep editing</button>`
    : ro ? `<span class="ai-ronote">A read-only link: change this on the computer that runs the dashboard</span>`
    : `<button type="button" class="dbtn primary" data-ai="${start ? "start" : "save"}" ${AI.busy ? "disabled" : ""}>${AI.busy ? "Saving" : start ? "Start" : "Save"}</button>
       <button type="button" class="dbtn" data-ai="cancel">Cancel</button>
       ${start ? "" : `<button type="button" class="dbtn danger" data-ai="turnoff">Turn off</button>`}`;
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="Auto ideas settings">
    <div class="d3-modalbox ai-modalbox lg ai-setbox accent" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${AI_IC.gear}</span><h2>${start ? "Turn on Auto ideas" : "Auto ideas settings"}</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">
        <p class="ai-uses">${esc(aiUses(f))}</p>
        ${hereOnly(`${aiGoalLine(f, ro)}
        ${aiWhoPicks(f, ro)}
        ${f.who === "mine" ? aiPickers(f, ro) : ""}
        <div class="ai-cfg">
          <div class="ai-cfgrow">
            <div class="ai-fld"><span class="ai-fldl">How often</span>${aiSeg("every_hours", AI_EVERY, f.every_hours, ro)}</div>
            <div class="ai-fld"><span class="ai-fldl">Daily limit</span>${aiSeg("max_per_day", AI_CAP, f.max_per_day, ro)}</div>
          </div>
          <div class="ai-fld ai-wide"><span class="ai-fldl">On a pass</span>
            <label class="ai-switch"><input type="checkbox" data-ai-paper ${f.to_paper ? "checked" : ""} ${ro ? "disabled" : ""}><span>Start it on paper by itself</span></label>
            <label class="ai-switch"><input type="checkbox" data-ai-second ${f.second_build ? "checked" : ""} ${ro ? "disabled" : ""}><span>Check a pass with a second build</span></label></div>
        </div>
        ${aiMoreControl(f, ro, modelErr, barFields)}`)}
        ${otherMsg ? `<p class="ai-msg ${otherMsg.bad ? "bad" : "ok"}" role="status">${esc(otherMsg.text)}</p>` : ""}
      </div>
      <div class="ai-modalfoot">${foot}</div>
    </div></div>`;
}

/* ── run one idea now: a confirmation window ─────────────────────────── */
function aiRunModal(){
  const d = AI.data || {}, s = d.settings || {};
  const used = (d.today || []).length;
  const cap = isNum(s.max_per_day) ? s.max_per_day : used + (d.today_left || 0);
  const mkt = d.next_asset ? aiMkt(d.next_asset) : "the next market";
  const running = !!d.now;
  const full = d.state === "cap" || (isNum(d.today_left) && d.today_left <= 0 && cap);
  const row = (k, v) => `<div class="ai-runrow"><span class="ai-runk">${esc(k)}</span><span class="ai-runv">${esc(v)}</span></div>`;
  const body = running
    ? `<p class="ai-runnote">An idea is being tested right now. Wait for it to finish, then run another.</p>`
    : full
    ? `<p class="ai-runnote">Today's limit is reached, ${used} of ${cap} used. It opens again tomorrow.</p>`
    : `<div class="ai-runrows">
         ${row("Market", mkt)}
         ${row("Takes", "about 1 to 2 minutes")}
         ${row("Uses", "your own AI plan")}
         ${row("Today", `${used} of ${cap} used`)}
       </div>`;
  const msg = AI.msg && AI.msg.bad ? `<p class="ai-msg bad" role="status">${esc(AI.msg.text)}</p>` : "";
  const foot = (running || full)
    ? `<button type="button" class="dbtn" data-ai="close">Close</button>`
    : `<button type="button" class="dbtn primary" data-ai="runok" ${AI.busy ? "disabled" : ""}>${AI.busy ? "Starting" : "Run it"}</button>
       <button type="button" class="dbtn" data-ai="close">Cancel</button>`;
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="Run one idea now">
    <div class="d3-modalbox ai-modalbox ai-runbox" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${AI_IC.play}</span><h2>Run one idea now</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">${body}${msg}</div>
      <div class="ai-modalfoot">${foot}</div>
    </div></div>`;
}
async function aiRunNow(){
  AI.busy = "run"; AI.msg = null; render(); aiPaintOverlay();
  try { AI.data = await post("/api/auto-ideas/run", {}); AI.busy = ""; AI.overlay = null; render(); aiPaintOverlay(); }
  catch (e){ AI.busy = ""; AI.msg = {text: e.message, bad: true}; render(); aiPaintOverlay(); }
}

/* ── body-level windows: How it works, detail, the full list ───────────────── */
function aiOverlayHTML(){
  const o = AI.overlay;
  return o.kind === "how" ? aiHowModal(AI.how || AI_HOW_FALLBACK)
    : o.kind === "detail" ? aiDetailModal(o.idea)
    : o.kind === "code" ? aiCodeModal(o)
    : o.kind === "settings" ? aiSettingsModal()
    : o.kind === "run" ? aiRunModal()
    : o.kind === "learned" ? aiLearnedModal()
    : aiListModal();
}
export function aiOverlayNode(){
  const o = AI.overlay;
  if (!o) return null;
  const host = aiEnsureHost();
  setHTML(host, aiOverlayHTML());
  const w = host.querySelector(".d3-modal"); if (w) w.dataset.aiKind = o.kind;
  return host;
}
/* small helpers shared by these controls */
function aiToggle(arr, v){ const i = arr.indexOf(v); if (i >= 0) arr.splice(i, 1); else arr.push(v); return arr; }
let aiPickTimer = null;
function aiPickSearch(kind, q){
  q = (q || "").trim();
  AI.picks[kind] = {q, rows: (AI.picks[kind] || {}).rows || [], busy: !!q, err: false};
  aiPaintOverlay();
  if (aiPickTimer) clearTimeout(aiPickTimer);
  if (!q){ AI.picks[kind] = {q: "", rows: [], busy: false, err: false}; aiPaintOverlay(); return; }
  aiPickTimer = setTimeout(async () => {
    try {
      const r = await getJSON(`/api/auto-ideas/blocks?kind=${encodeURIComponent(kind)}&q=${encodeURIComponent(q)}&limit=6`);
      if ((AI.picks[kind] || {}).q === q) AI.picks[kind] = {q, rows: r.blocks || r.rows || [], busy: false, err: false};
    } catch (e){ if ((AI.picks[kind] || {}).q === q) AI.picks[kind] = {q, rows: [], busy: false, err: true}; }
    aiPaintOverlay();
  }, 220);
}
function aiEnsureHost(){
  if (typeof document === "undefined") return null;
  let h = document.getElementById("ai-overlay-host");
  if (!h){ h = document.createElement("div"); h.id = "ai-overlay-host"; document.body.appendChild(h); }
  return h;
}
function aiPaintOverlay(){
  if (typeof document === "undefined") return;
  if (!AI.overlay){ const h = document.getElementById("ai-overlay-host"); if (h) h.innerHTML = ""; return; }
  const host = aiEnsureHost(), cur = host.querySelector(".d3-modal");
  const at = aiPlace();
  // A window that is already open stays: only its inside changes. A new window element plays its opening
  // fade again, which made every choice flash.
  if (cur && cur.dataset.aiKind === AI.overlay.kind){
    const box = document.createElement("div"); box.innerHTML = aiOverlayHTML();
    const next = box.querySelector(".d3-modal");
    if (aiSameInside(cur, next)) return;
    cur.className = next.className;
    cur.setAttribute("aria-label", next.getAttribute("aria-label") || "");
    cur.replaceChildren(...next.childNodes);
  } else aiOverlayNode();   // fills the body-level host
  aiHowClamp();
  aiPutBack(at);
}
/* How it works: a step longer than two lines is cut at a word, with a "..." button at the end of its
   second line. Measured, so it follows the width of the window; the open step shows its whole text. */
function aiHowClamp(){
  if (!AI.overlay || AI.overlay.kind !== "how") return;
  const host = document.getElementById("ai-overlay-host");
  if (!host.querySelectorAll) return;
  host.querySelectorAll(".ai-hstep").forEach(step => {
    const says = step.querySelector(".ai-hsays"), txt = step.querySelector(".ai-htext");
    const full = txt.dataset.full || (txt.dataset.full = txt.textContent);
    txt.textContent = full;
    if (step.classList.contains("open")) return;
    step.classList.remove("more");
    const most = parseFloat(getComputedStyle(says).lineHeight) * 2.5;   // two lines, the button makes its own a little taller
    if (!(says.scrollHeight > most)) return;
    step.classList.add("more");
    const words = full.split(" ");
    while (words.length > 1 && says.scrollHeight > most){ words.pop(); txt.textContent = words.join(" "); }
  });
}
/* Nothing to change: the same content, and every field holds what the form holds. */
function aiSameInside(cur, next){
  const f = w => [...w.querySelectorAll("input,textarea")].map(e => e.type === "checkbox" ? e.checked : e.value).join("\n");
  return cur.className === next.className && cur.innerHTML === next.innerHTML && f(cur) === f(next);
}
/* A window is painted anew while it is open (a choice, a live event): how far it was scrolled, which
   control had the focus, and a field somebody types in stay as they were. */
const AI_SCROLL = [".d3-modalbody", ".ai-codepre"];
function aiPlace(){
  const h = document.getElementById("ai-overlay-host");
  if (!h || !h.querySelector) return null;
  const a = document.activeElement, held = a && a.dataset && h.contains && h.contains(a) ? a : null;
  const sel = held ? Object.keys(held.dataset).map(k => `[data-${k.replace(/[A-Z]/g, c => "-" + c.toLowerCase())}="${CSS.escape(held.dataset[k])}"]`).join("") : "";
  const typed = held && /^(INPUT|TEXTAREA)$/.test(held.tagName) && held.type !== "checkbox" ? held : null;
  return {top: AI_SCROLL.map(s => (h.querySelector(s) || {}).scrollTop || 0), sel, typed,
    caret: typed ? [typed.selectionStart, typed.selectionEnd] : null};
}
function aiPutBack(at){
  const h = at && document.getElementById("ai-overlay-host");
  if (!h) return;
  AI_SCROLL.forEach((s, i) => { const e = h.querySelector(s); if (e && at.top[i]) e.scrollTop = at.top[i]; });
  let e = at.sel && h.querySelector(at.sel);
  // the field with the caret goes back itself, unless the form now holds something else
  const t = at.typed;
  if (e && t && e !== t && e.tagName === t.tagName && e.value.trim() === t.value.trim() && !e.disabled){ e.replaceWith(t); e = t; }
  if (e && e !== document.activeElement && e.focus) e.focus({preventScroll: true});
  if (e && e === t && isNum(at.caret[0])) t.setSelectionRange(...at.caret);
}
// one teach card. The count line shows only when the part has served a count, so the window still
// reads well before anything was counted.
function aiTeachCard(ic, nm, line, count){
  const cl = (count === undefined || count === null || count === "")
    ? "" : `<span class="ai2-teachc">${count}</span>`;
  return `<div class="ai2-teach"><div class="ai2-teachtop"><span class="ai2-teachic">${AI_IC[ic]}</span><span class="ai2-teachnm">${esc(nm)}</span></div>
    <span class="ai2-teachl">${esc(line)}</span>${cl}</div>`;
}
// "N label" with the number bold, or nothing when the number is missing
function aiCount(n, label){ return isNum(n) ? `<b>${n.toLocaleString()}</b> ${esc(label)}` : null; }
export function aiHowModal(how){
  how = how || AI_HOW_FALLBACK;
  const d = AI.data || {}, parts = d.parts || {}, g = d.goal;
  const open = AI.overlay ? AI.overlay.stepOpen : null;
  const steps = (how.steps || []).map((s, i) => `<div class="ai-hstep t-${AI_STEP_TONE[i] || "accent"}${open === i ? " open" : ""}">
    <span class="ai-hnum">${AI_IC[AI_STEP_IC[i] || "shield"]}</span>
    <div class="ai-hb"><b><span class="ai-hn">${i + 1}</span>${esc(s.title)}</b><span class="ai-hsays"><span class="ai-htext">${esc(s.says)}</span>
      <button type="button" class="ai-hmore" data-look data-ai="hstep" data-ai-step="${i}" aria-expanded="${open === i}" aria-label="Show ${open === i ? "less" : "all"} of step ${i + 1}">${open === i ? "Less" : "..."}</button></span></div></div>`).join("");
  const notes = (how.notes || []).map(n => esc(n)).join(" ");
  const goalCount = g && isNum(g.make_usd) ? `<b>$${esc(String(g.make_usd))}</b> target, <b>$${esc(String(g.lose_usd))}</b> room` : "no amount set";
  const newsCount = parts.events === undefined ? null : `event dates <b>${parts.events ? "known" : "none yet"}</b>`;
  const teach = `<div class="ai2-hteach">
    <div class="ai2-sech" style="margin-top:0">What each part teaches your next idea</div>
    <p class="ai2-teachintro">The longer the dashboard runs, the more it has to reason on. Every part feeds the next idea.</p>
    <div class="ai2-teachrow">
      <div class="ai2-teachg t-goal"><div class="ai2-teachgh">Your goal</div><div class="ai2-teachgrid">
        ${aiTeachCard("target", "Goal and limits", "What to aim for, how much can be lost.", goalCount)}</div></div>
      <div class="ai2-teachg t-test"><div class="ai2-teachgh">Tests</div><div class="ai2-teachgrid">
        ${aiTeachCard("flask", "Backtests and sceptic check", "Why ideas fail: costs, luck, one lucky stretch.", aiCount(parts.tests, "tests run"))}</div></div>
    </div>
    <div class="ai2-teachg t-know"><div class="ai2-teachgh">Knowledge</div><div class="ai2-teachgrid two">
      ${aiTeachCard("book", "Library and Data", "Which tools and information fit.",
        (parts.buildable && isNum(parts.buildable.tools))
          ? `<b>${parts.buildable.tools.toLocaleString()}</b> tools ready${isNum(parts.buildable.reasons) ? `, <b>${parts.buildable.reasons.toLocaleString()}</b> reasons` : ""}`
          : aiCount(parts.library, "tools ready"))}
      ${aiTeachCard("layers", "Open strategies", "What already runs, so a new idea adds something.", aiCount(parts.strategies, "running now"))}
      ${aiTeachCard("filter", "Screener", "Which markets are worth testing.", aiCount(parts.screener, "markets scanned"))}
      ${aiTeachCard("cal", "Events", "When a kind of idea tends to fail.", newsCount)}</div></div>
    <div class="ai2-teachg t-real"><div class="ai2-teachgh">Real results</div><div class="ai2-teachgrid three">
      ${aiTeachCard("paper", "Paper, 7 and 30 day", "What works now.", aiCount(parts.paper, "on paper"))}
      ${aiTeachCard("pulse", "Live trades", "Real costs, where live differs from the test.", aiCount(parts.live, "live trades"))}
      ${aiTeachCard("branch", "What if", "Whether limits block good trades, how parked ideas would do.", aiCount(parts.whatif, "refused signals"))}</div></div>
  </div>`;
  const lessonCount = isNum(parts.lessons) ? `<span class="ai2-loopcount">${aiPlural(parts.lessons, "lesson")}</span>` : "";
  const loop = `<div class="ai2-loop">
    <span class="ai2-loopic">${AI_IC.loop}</span>
    <div class="ai2-loopmain"><div class="ai2-loopnm">Lessons ${lessonCount}</div>
      <div class="ai2-loopl">Everything above becomes a short lesson with its proof. Your next idea reads the ones that apply.</div></div>
    <div class="ai2-looparrow">${AI_IC.redo}<button type="button" class="ai2-loopnext" data-ai="learned">What I have learned</button></div></div>`;
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="How Auto ideas works">
    <div class="d3-modalbox ai-modalbox ai2-xl" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${AI_IC.bolt}</span><h2>How Auto ideas works</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">
        <div class="ai2-hiw">
          <div class="ai2-hsteps"><div class="ai2-sech" style="margin-top:0">The steps</div><div class="ai-hsteps">${steps}</div></div>
          ${teach}
        </div>
        ${loop}
        ${notes ? `<p class="ai-hnotes"><b>Good to know.</b> ${notes}</p>` : ""}</div>
    </div></div>`;
}
const AI_BLK_TAG = {reason: "Reason", state: "State", tool: "Tool", exit: "Exit", data: "Data", concept: "Concept"};
function aiPct(v){
  if (!isNum(v)) return null;
  const p = v > 1 ? v : v * 100;
  return `${Math.round(p)}%`;
}
/* One idea from start to finish: the reason, the building blocks, the checks, the costed test, whether
 * it brings the goal closer, its state, and what it added to memory. The cards, checks,
 * judged, state and learned are shown only when the idea carries them, so an older idea still
 * opens with just its measures. */
function aiDetailModal(idea){
  // a passed idea waiting its turn for paper leads with that, with its note in the hover
  const waitw = aiWaitWord(idea);
  const stWord = waitw || (idea.state && AI_STATE_WORD[idea.state]);
  const tag = stWord ? `<span class="dtag ${waitw ? "warn" : (AI_STATE_TONE[idea.state] || "")}"${waitw && idea.paper_note ? ` title="${esc(idea.paper_note)}"` : ""}>${esc(stWord)}</span>`
    : idea.result === "pass" ? '<span class="dtag good">Passed</span>'
    : idea.result === "fail" ? '<span class="dtag bad">Did not pass</span>' : '<span class="dtag">Unfinished</span>';
  // the agent's own sentence for why it tried this idea
  const why = idea.why ? `<p class="ai-dwhy"><b>Why your agent tried it.</b> ${esc(idea.why)}</p>` : "";
  // how this kind was picked (the direction rationale), folded so the full text is always readable
  const picked = idea.why_direction ? aiFold("How this kind was picked", `<p>${esc(idea.why_direction)}</p>`) : "";
  // building blocks it used
  const cards = (idea.cards && idea.cards.length)
    ? `<div class="ai2-sech">Building blocks it used, and why</div>${idea.cards.map(c =>
        `<div class="ai2-blk"><span class="ai2-blktag">${esc(AI_BLK_TAG[c.kind] || c.kind || "")}</span>
          <div class="ai2-blkmain"><div class="ai2-blknm">${esc(c.name || "")}</div>${c.why ? `<div class="ai2-blkwhy">${esc(c.why)}</div>` : ""}</div></div>`).join("")}` : "";
  // checks before the test
  const checks = (idea.checks && idea.checks.length)
    ? `<div class="ai2-sech">Checks before the test</div><div class="ai2-checks">${idea.checks.map(c => {
        // a check carries a short label and a says; show both as "label: says" when both are there
        const text = typeof c === "string" ? c
          : c.text ? c.text
          : (c.label && c.says) ? `${c.label}: ${c.says}`
          : (c.label || c.says || "");
        const ok = typeof c === "string" ? true : c.ok !== false;
        return `<div class="ai2-checkr"><span class="ai2-ck${ok ? "" : " no"}">${ok ? AI_TICK : AI_CROSS}</span>${esc(text)}</div>`;
      }).join("")}</div>` : "";
  const j = idea.judged || {};
  // the test, with costs: the new measures first, each "got" as money for each $1 risked
  const jm = (j.measures && j.measures.length) ? j.measures : [];
  const jrows = jm.filter(m => m.key !== "sealed").map(m => `<tr><td>${esc(m.label)}</td>
    <td class="num">${esc(aiGot(m))}</td><td>${esc(m.needed || "")}</td>
    <td>${m.ok ? `<span class="dtag good">Met</span>` : `<span class="dtag bad">No</span>`}</td></tr>`).join("");
  const table = jrows ? `<div class="ai2-sech">The test, with your costs</div>
    <table class="ai-dtbl"><thead><tr><th>Measure</th><th class="num">Got</th><th>Needed</th><th></th></tr></thead><tbody>${jrows}</tbody></table>` : "";
  // the newest months the test never saw, as its own clear row
  // (the engine gives its word in judged.sealed and its numbers in sealed)
  const sn = idea.sealed && typeof idea.sealed === "object" ? idea.sealed : {};
  const sx = typeof idea.sealed === "string" ? idea.sealed : typeof j.sealed === "string" ? j.sealed : null;
  const sr = isNum(idea.sealed_r) ? idea.sealed_r : sn.avg_r;
  const sm = isNum(sr) ? `${aiMoney(sr)} for each $1 risked` : "";
  const sealedRow = (jrows || sx) ? `<div class="ai2-sealed"><span class="ai2-sealedl">Newest six months, never seen before</span>
    <span class="ai2-sealedv">${sx === "held" ? (sm || "Held up")
      : sx === "failed" ? `Did not hold up${sm ? `, ${sm}` : ""}` : sx === "too_few" ? "Too few trades to tell" : "Not opened"}</span></div>` : "";
  // the old costed figures, folded (percent signs kept), at most two decimals
  const oldm = (idea.measures && idea.measures.length) ? idea.measures : [];
  const orows = oldm.map(m => `<tr><td>${esc(m.label)}</td>
    <td class="num">${m.got === null || m.got === undefined ? "-" : esc(aiOldNum(m))}</td>
    <td>${esc(m.needed)}</td><td>${m.ok ? `<span class="dtag good">Met</span>` : `<span class="dtag bad">No</span>`}</td></tr>`).join("");
  const oldTable = orows ? aiFold("More numbers",
    `<table class="ai-dtbl"><thead><tr><th>Measure</th><th class="num">Got</th><th>Needed</th><th></th></tr></thead><tbody>${orows}</tbody></table>`) : "";
  const notes = (j.info && j.info.length) ? `<div class="ai2-tnotes">${j.info.map(n => `<div class="ai2-tnote">${esc(n)}</div>`).join("")}</div>` : "";
  // does it bring the goal closer? three odds with a goal amount; a prompt without one. "n/a" never shows.
  const goal = j.goal || idea.goal;
  const hasOdds = goal && (isNum(goal.no_edge) || isNum(goal.with_idea));
  const odds = hasOdds ? `<div class="ai2-sech">Does it bring the goal closer?</div>
    ${goal.says ? `<p class="ai2-oddslab">${esc(goal.says)}</p>` : ""}
    <div class="ai2-odds">
      <div class="ai2-oddsc"><div class="ai2-oddsv">${goal.no_edge > 0 && goal.no_edge < 0.005 ? "under 1%" : esc(aiPct(goal.no_edge) || "-")}</div><div class="ai2-oddsl">With no edge</div></div>
      <div class="ai2-oddsc"><div class="ai2-oddsv">${isNum(goal.now) ? esc(aiPct(goal.now)) : '<span class="ai2-oddsnone">nothing runs yet</span>'}</div><div class="ai2-oddsl">All that runs</div></div>
      <div class="ai2-oddsc hi"><div class="ai2-oddsv">${esc(aiPct(goal.with_idea) || "-")}</div><div class="ai2-oddsl">With this idea</div></div>
    </div>
    ${goal.months_says ? `<p class="ai2-oddsmo">${esc(goal.months_says)}</p>` : ""}`
    // with an amount set, an idea without odds is one that made nothing: there was nothing to play forward
    : AI.data && AI.data.goal && isNum(AI.data.goal.make_usd) ? `<div class="ai2-sech">Does it bring the goal closer?</div>
    <p class="ai2-oddslab">${j.cause ? "No. It made nothing after costs, so there is no chance to work out." : "This was not worked out for this idea."}</p>`
    : `<div class="ai2-sech">Does it bring the goal closer?</div>
    <p class="ai2-oddslab">Set an amount to make, and this shows your chance of reaching it.</p>
    <button type="button" class="ai-link" data-ai="goal">Set a goal amount</button>
    <p class="ai2-oddsgrow">Without a target your agent just grows the account, one proven idea at a time.</p>`;
  // state on paper: the place in line while it waits, or its trial bar when one is running
  const tr = idea.trial;
  const state = waitw ? `<div class="ai2-sech">State</div>
    <div class="ai2-trial"><span class="ai2-trl">${esc(waitw)}</span>${idea.paper_note ? `<span class="ai2-tc">${esc(idea.paper_note)}</span>` : ""}</div>`
    : tr && isNum(tr.need) ? `<div class="ai2-sech">State</div>
    <div class="ai2-trial"><span class="ai2-trl">${esc(tr.says || "On trial on paper")}</span>
      <span class="ai2-pbar"><i style="width:${Math.max(0, Math.min(100, Math.round((tr.trades || 0) / tr.need * 100)))}%"></i></span>
      <span class="ai2-tc">${isNum(tr.trades) ? tr.trades : 0} of ${tr.need} trades</span></div>` : "";
  // what it added to memory
  const learned = idea.learned ? `<div class="ai2-sech">What it added to memory</div><p class="ai2-learnednote">${esc(idea.learned)}</p>` : "";
  // the second build record, beside the result, never part of the pass or fail
  const second = (idea.second_build && typeof sbRecord === "function")
    ? `<div class="ai2-sech">Second build</div>${sbRecord(idea.second_build, {compact: true})}` : "";
  const confirm = idea.confirm && idea.confirm.says ? `<p class="ai-dconfirm">${esc(idea.confirm.says)}</p>` : "";
  const paperNote = idea.paper_note ? `<p class="ai-dpaper">${esc(idea.paper_note)}</p>` : "";
  const lock = idea.plan_locked && !cards ? `<span class="ai-dlock">${AI_IC.lock}Plan locked before the result</span>` : "";
  const code = idea.code && idea.code.says ? aiCodeNotice(idea.name, idea.code, {desc: idea.text, why: idea.why || idea.why_direction}) : "";
  // a dropped idea leads with its one main cause as a short label, then the full reason sentence
  const cause = idea.state === "dropped"
    ? `<p class="ai-dcause"><b>${esc(aiCauseLabel(idea) || "Tested and dropped")}.</b> ${esc(idea.reason || "")}</p>`
    : (idea.reason && !hasOdds) ? `<p class="ai-dreason">${esc(idea.reason)}</p>` : "";
  const mktCount = isNum(idea.markets_tested) ? `<span class="mut">tested on ${idea.markets_tested} markets</span>` : "";
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="Idea detail">
    <div class="d3-modalbox ai-modalbox" tabindex="-1">
      <div class="d3-modalhd"><h2>${esc(idea.name || "New idea")}</h2>${tag}
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">
        <div class="ai-dmeta">${idea.market ? `<span class="ai-rlmkt">${esc(idea.market)}</span>` : ""}<span class="mut">${esc(aiMkt(idea.asset))}</span>${mktCount}<span class="mut">${esc(ago(idea.at * 1000))}</span>${aiOnPaper(idea) ? '<span class="ai-ipaper">On paper</span>' : ""}</div>
        ${idea.text ? `<p class="ai-dtext">${esc(idea.text)}</p>` : ""}
        ${why}
        ${picked}
        ${cause}
        ${cards}
        ${checks}
        ${table}
        ${sealedRow}
        ${oldTable}
        ${notes}
        ${odds}
        ${second}
        ${state}
        ${learned}
        ${paperNote}
        ${lock}
        ${confirm}
        ${code}
        ${idea.strategy_href ? `<a class="dbtn sm" href="${esc(idea.strategy_href)}">Open the strategy</a>` : ""}
      </div>
    </div></div>`;
}
function aiListModal(){
  const L = AI.list || {ideas: [], more: false, busy: false};
  const body = L.ideas.length ? aiList(L.ideas) : '<div class="ai-empty">No ideas yet.</div>';
  const more = L.more ? `<div class="ai-morerow"><button type="button" class="dbtn sm" data-ai="more" ${L.busy ? "disabled" : ""}>${L.busy ? "Loading" : "Load more"}</button></div>` : "";
  // only the listed ideas are shown; any earlier ones were counted before this list began
  const before = AI.data && AI.data.tally && AI.data.tally.before;
  const beforeLine = before && isNum(before.tried) && before.tried > 0
    ? `<p class="ai-beforeline">${before.tried.toLocaleString()} earlier ideas were counted before this list began.</p>` : "";
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="All ideas">
    <div class="d3-modalbox ai-modalbox lg ai-listmbox" tabindex="-1">
      <div class="d3-modalhd"><h2>All ideas</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody ai-listbody">${body}${more}${beforeLine}</div>
    </div></div>`;
}

/* ── What I have learned: lessons, parked ideas, and three plain measures ────── */
const AI_LES_TONE = {holds: "good", hint: "info", early: "", over: "bad"};
const AI_LES_WORD = {holds: "Holds up", hint: "Hint", early: "Too early", over: "No longer true"};
function aiLessonCard(l){
  const tone = AI_LES_TONE[l.state] || "", word = AI_LES_WORD[l.state] || "Too early";
  const acts = remoteCan("here") && !l.readonly
    ? `<div class="ai2-lesacts">
        <button type="button" class="ai2-ibtn" data-ai="lesson" data-ai-lesson="${esc(l.id)}" data-ai-lact="edit">Edit</button>
        <button type="button" class="ai2-ibtn" data-ai="lesson" data-ai-lesson="${esc(l.id)}" data-ai-lact="${l.muted ? "unmute" : "mute"}">${l.muted ? "Unmute" : "Mute"}</button>
        <button type="button" class="ai2-ibtn" data-ai="lesson" data-ai-lesson="${esc(l.id)}" data-ai-lact="delete">Delete</button></div>` : "";
  return `<div class="ai2-les${l.muted ? " muted" : ""}">
    <div class="ai2-lestop"><span class="dtag ${tone}">${esc(word)}</span>${l.by === "user" ? `<span class="ai2-lesby">yours</span>` : ""}${acts}</div>
    <div class="ai2-lestx">${esc(l.text || "")}</div>
    ${l.proof ? `<div class="ai2-lesproof">${esc(l.proof)}</div>` : ""}</div>`;
}
function aiParkCard(p){
  // the server fills name from title when it has code; title always carries the words, so prefer it
  const nm = p.title || p.name || "An idea";
  return `<div class="ai2-park">
    <div class="ai2-parktop"><span class="ai2-parknm">${esc(nm)}</span><span class="dtag">Parked</span>
      ${p.whatif_href ? `<a class="ai2-parklink" href="${esc(p.whatif_href)}">See in What if</a>` : ""}</div>
    ${p.change ? `<div class="ai2-parkchg"><b>What would change it.</b> ${esc(p.change)}</div>` : ""}</div>`;
}
function aiMeasureCard(m){
  const early = !m || m.early || m.value == null;
  return `<div class="ai2-meas${early ? " early" : ""}"><div class="ai2-measl">${esc((m && m.label) || "")}</div>
    <div class="ai2-measv">${esc((m && (m.value != null ? String(m.value) : "Too early")) || "Too early")}</div>
    ${m && m.note ? `<div class="ai2-measnote">${esc(m.note)}</div>` : ""}</div>`;
}
function aiLearnedModal(){
  const L = AI.learned || {};
  const body = L.busy && !L.lessons ? `<div class="ai-empty">Loading</div>`
    : L.err ? `<div class="ai-empty">${esc(L.err)}</div>`
    : !L.lessons ? `<div class="ai-empty">Not there yet. Lessons appear once ideas have been tried.</div>`
    : (() => {
        const lessons = (L.lessons || []);
        const lesSec = lessons.length
          ? `<div class="ai2-sech" style="margin-top:4px">Lessons</div>${lessons.map(aiLessonCard).join("")}`
          : `<div class="ai2-sech" style="margin-top:4px">Lessons</div><div class="ai-empty">No lessons yet.</div>`;
        const parked = (L.parked || []);
        const parkSec = parked.length ? `<div class="ai2-sech">Parked ideas</div>${parked.map(aiParkCard).join("")}` : "";
        const prog = L.progress || {};
        const measures = Array.isArray(prog) ? prog : (prog.measures || []);
        const progSec = measures.length ? `<div class="ai2-sech">Is it getting better?</div>
          <div class="ai2-measgrid">${measures.map(aiMeasureCard).join("")}</div>` : "";
        return `${lesSec}${parkSec}${progSec}`;
      })();
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="What I have learned">
    <div class="d3-modalbox ai-modalbox lg" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${AI_IC.loop}</span><h2>What I have learned</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">${body}</div>
    </div></div>`;
}
async function aiOpenLearned(){
  AI.overlay = {kind: "learned"}; AI.learned = {...(AI.learned || {}), busy: true, err: null};
  aiOpenReady();
  try { const r = await getJSON("/api/auto-ideas/learned");
    AI.learned = {lessons: r.lessons || [], parked: r.parked || [], progress: r.progress || [], busy: false, err: null};
  } catch (e){ AI.learned = {...(AI.learned || {}), busy: false, err: `Could not be read: ${e.message}`}; }
  aiPaintOverlay();
}
async function aiLessonAct(id, act){
  if (!id || !act) return;
  let text = null;
  if (act === "edit"){
    if (typeof prompt === "undefined") return;
    const cur = (AI.learned && (AI.learned.lessons || []).find(l => String(l.id) === String(id))) || {};
    text = prompt("Edit this lesson", cur.text || "");
    if (text == null) return;
  }
  try { await post("/api/auto-ideas/lesson", {id, act, text});
    const r = await getJSON("/api/auto-ideas/learned");
    AI.learned = {lessons: r.lessons || [], parked: r.parked || [], progress: r.progress || [], busy: false, err: null};
  } catch (e){ AI.learned = {...(AI.learned || {}), err: e.message}; }
  aiPaintOverlay();
}

/* ── countdown that ticks without a Desk repaint ───────────────────────────── */
function aiCountdown(nextAt){
  const left = Math.max(0, Math.round((nextAt * 1000 - now()) / 1000));
  if (left <= 0) return "due now";
  const h = Math.floor(left / 3600), m = Math.floor((left % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m`;
}
let aiTimer = null;
function aiTick(){
  if (typeof document === "undefined") return;
  const el = document.getElementById("ai-countdown");
  if (el && el.dataset.aiNext){
    const next = Number(el.dataset.aiNext), small = el.querySelector("small");
    el.firstChild && (el.firstChild.textContent = aiCountdown(next));
    void small;
  }
}
if (typeof window !== "undefined") aiTimer = setInterval(aiTick, 1000);

/* ── actions ───────────────────────────────────────────────────────────────── */
async function aiDo(path, bodyObj, ok){
  AI.busy = ok || "busy"; AI.msg = null; render(); aiPaintOverlay();
  try {
    const d = await post(path, bodyObj);
    AI.data = d; AI.busy = ""; AI.msg = null;
    if (ok === "start" || ok === "save"){ AI.overlay = null; AI.form = null; AI.orig = null; AI.started = false; }
    render(); aiPaintOverlay();
  } catch (e){ AI.busy = ""; AI.msg = {text: e.message, bad: true}; render(); aiPaintOverlay(); }
}
async function aiOpenHow(){
  AI.overlay = {kind: "how"};
  if (!AI.how){ try { AI.how = await getJSON("/api/auto-ideas/how"); } catch (e){ AI.how = AI_HOW_FALLBACK; } }
  aiOpenReady();
}
async function aiOpenList(){
  AI.overlay = {kind: "list"}; AI.list = {ideas: (AI.data && AI.data.recent) || [], more: true, busy: true};
  aiOpenReady();
  try { const r = await getJSON("/api/auto-ideas/list?limit=50"); AI.list = {ideas: r.ideas || [], more: !!r.more, busy: false}; }
  catch (e){ AI.list = {ideas: AI.list.ideas, more: false, busy: false}; }
  aiPaintOverlay();
}
async function aiMore(){
  if (!AI.list || !AI.list.ideas.length) return;
  AI.list.busy = true; aiPaintOverlay();
  const last = AI.list.ideas[AI.list.ideas.length - 1];
  try {
    const r = await getJSON(`/api/auto-ideas/list?before=${last.number}&limit=50`);
    AI.list = {ideas: AI.list.ideas.concat(r.ideas || []), more: !!r.more, busy: false};
  } catch (e){ AI.list.busy = false; }
  aiPaintOverlay();
}
function aiFindIdea(id){
  const d = AI.data || {};
  return (AI.list && AI.list.ideas || []).find(x => x.id === id)
    || (d.recent || []).find(x => x.id === id) || (d.last && d.last.id === id ? d.last : null);
}
function aiOpenDetail(id){
  const idea = aiFindIdea(id); if (!idea) return;
  AI.overlay = {kind: "detail", idea}; aiOpenReady();
}
/* ── the code window: read the exact code of a version before you say you have ── */
function aiVerIndex(ac){
  const vs = (ac && ac.versions) || [];
  const i = vs.findIndex(v => !v.read);
  return i >= 0 ? i : 0;
}
export function aiCodeModal(o){
  const ac = o.ac || {}, vs = ac.versions || [];
  const v = vs[o.ver] || {};
  const tabs = vs.length > 1
    ? `<div class="ai-cvtabs" role="tablist">${vs.map((x, i) => `<button type="button" class="ai-cvtab${i === o.ver ? " on" : ""}${x.read ? " read" : ""}" data-ai="cver" data-ai-ver="${i}" role="tab" aria-selected="${i === o.ver}">${esc(x.version || ("v" + (i + 1)))}<span class="ai-cvwhere">${esc((x.where || []).join(", "))}</span></button>`).join("")}</div>`
    : (v.where && v.where.length ? `<p class="ai-cvwhere1">Runs in ${esc(v.where.join(", "))}</p>` : "");
  const ex = o.extra || {};
  const rules = (ex.desc || ex.why)
    ? `<div class="ai-crules">${ex.desc ? `<p class="ai-cdesc">${esc(ex.desc)}</p>` : ""}${ex.why ? `<p class="ai-cwhy"><b>Why your agent tried it.</b> ${esc(ex.why)}</p>` : ""}</div>` : "";
  const body = o.cerr ? `<p class="ai-cerr" role="alert">${esc(o.cerr)}</p>`
    : o.text == null ? `<p class="ai-cloading">Loading the code…</p>`
    : `<pre class="ai-codepre"><code>${esc(o.text)}</code></pre>`;
  const read = v.read || o.cread;
  const foot = o.cmsg ? `<p class="ai-msg bad" role="status">${esc(o.cmsg)}</p>` : "";
  const btn = read ? `<span class="ai-cread">${AI_IC.check || ""}You have read this version.</span>`
    : (o.text != null && !o.cerr
        ? hereOnly(`<button type="button" class="dbtn sm" data-ai="codeok" ${o.cbusy ? "disabled" : ""}>${o.cbusy ? "Saving" : "I have read this code"}</button>`, "To say you have read it") : "");
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="Read the code">
    <div class="d3-modalbox ai-modalbox ai-codebox" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${AI_IC.lock}</span><h2>${esc(o.strat)}</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">
        ${tabs}
        ${rules}
        ${body}
        ${foot}
        <div class="ai-cfoot">${btn}</div>
      </div>
    </div></div>`;
}
function aiOpenCode(name){
  const rec = AI_CODE[name]; if (!rec) return;
  AI.overlay = {kind: "code", strat: name, ac: rec.ac, extra: rec.extra || {}, ver: aiVerIndex(rec.ac),
    text: null, cread: false, cerr: null, cmsg: null, cbusy: false};
  aiOpenReady();
  aiFetchCode();
}
export async function aiFetchCode(){
  const o = AI.overlay; if (!o || o.kind !== "code") return;
  const v = (o.ac.versions || [])[o.ver] || {};
  // the answer counts only while this version is still the one asked for: a late answer of another
  // tab must never stand above a button that confirms this one. `shown` is the hash of the text on screen.
  const want = o.want = {code: v.code || ""};
  o.text = null; o.shown = null; o.cread = false; o.cerr = null; aiPaintOverlay();
  try {
    const r = await getJSON(`/api/auto-ideas/code?strategy=${encodeURIComponent(o.strat)}&code=${encodeURIComponent(v.code || "")}`);
    if (o.want === want){ o.text = r.text || ""; o.shown = want.code; o.cread = !!r.read; }
  } catch (e){ if (o.want === want) o.cerr = e.message; }
  aiPaintOverlay();
}
export async function aiReadThisCode(){
  const o = AI.overlay; if (!o || o.kind !== "code") return;
  const code = o.shown;
  if (!code || o.cbusy) return;
  o.cbusy = true; o.cmsg = null; aiPaintOverlay();
  let ok = false;
  try { await post("/api/auto-ideas/read", {strategy: o.strat, code}); ok = true; }
  catch (e){ o.cmsg = e.message; }   // a 409: the code changed since it was shown
  o.cbusy = false;
  // read the strategy and the stages again; the registry updates from that repaint, so the window
  // then shows only what the server says
  try { await loadState(); } catch (e){ /* the poll will catch up */ }
  try { await stratLoad(); } catch (e){ /* not on a strategy page */ }
  const rec = AI_CODE[o.strat];
  if (rec) o.ac = rec.ac;
  // the list can come back in another order: stay on the code just read; after a 409 go to the one to read
  const at = ok ? (o.ac.versions || []).findIndex(x => x.code === code) : -1;
  o.ver = at >= 0 ? at : aiVerIndex(o.ac);
  aiFetchCode();                        // reload the code and its server read flag
}
function aiOpenReady(){
  if (typeof document !== "undefined") AI.focusReturn = document.activeElement;
  render(); aiPaintOverlay();
  if (typeof requestAnimationFrame !== "undefined") requestAnimationFrame(aiFocusOverlay);
}
function aiFocusOverlay(){
  const h = typeof document !== "undefined" && document.getElementById("ai-overlay-host");
  const box = h && h.querySelector(".ai-modalbox");
  if (box) box.focus();
}
function aiClose(){
  // closing the settings window with unsaved edits asks in the window itself, never silently
  if (AI.overlay && AI.overlay.kind === "settings" && aiDirty() && !AI.overlay.confirmClose){
    AI.overlay.confirmClose = true; aiPaintOverlay(); return;
  }
  AI.overlay = null; AI.list = null; AI.form = null; AI.orig = null; AI.started = false; AI.picks = {};
  aiPaintOverlay();
  const r = AI.focusReturn; AI.focusReturn = null;
  if (r && r.focus) try { r.focus(); } catch (e){ /* gone in a repaint */ }
}

/* ── events: clicks, typing, keyboard (guarded so node tests can import) ────── */
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", ev => {
    if (!ev.target.closest) return;
    // the "Read the code" button sits on the strategy page and the live row, outside the card
    const cb = ev.target.closest('[data-ai="code"]');
    if (cb){ aiOpenCode(cb.dataset.aiStrat); return; }
    const host = ev.target.closest(".ai-card, #ai-overlay-host");
    if (!host) return;
    // a link inside a window goes to another page: the window must not stay open on top of it
    const link = ev.target.closest("a[href]");
    if (link && link.closest("#ai-overlay-host") && !ev.metaKey && !ev.ctrlKey && !ev.shiftKey){
      AI.overlay = null; AI.focusReturn = null; aiPaintOverlay(); return; }
    const b = ev.target.closest("[data-ai]"); if (!b) return;
    const act = b.dataset.ai;
    if (act === "how"){ aiOpenHow(); return; }
    if (act === "close"){ aiClose(); return; }
    if (act === "list"){ aiOpenList(); return; }
    if (act === "more"){ aiMore(); return; }
    if (act === "detail"){ aiOpenDetail(b.dataset.aiId); return; }
    if (act === "codeok"){ aiReadThisCode(); return; }
    if (act === "cver"){ const o = AI.overlay; if (o && o.kind === "code" && !o.cbusy){ o.ver = Number(b.dataset.aiVer); o.cmsg = null; aiFetchCode(); } return; }
    if (act === "turnon"){ AI.form = aiFormFrom((AI.data && AI.data.settings) || {every_hours: 4, markets: ["crypto"], max_per_day: 8, model: "", to_paper: false}); AI.orig = aiSnap(AI.form); AI.started = true; AI.msg = null; AI.overlay = {kind: "settings"}; aiOpenReady(); return; }
    if (act === "settings"){ AI.form = aiFormFrom(AI.data.settings); AI.orig = aiSnap(AI.form); AI.started = false; AI.msg = null; AI.overlay = {kind: "settings"}; aiOpenReady(); return; }
    if (act === "cancel"){ AI.overlay = null; AI.form = null; AI.started = false; AI.msg = null; render(); aiPaintOverlay(); return; }
    if (act === "discard"){ AI.overlay = null; AI.form = null; AI.started = false; AI.msg = null; render(); aiPaintOverlay(); return; }
    if (act === "keepedit"){ if (AI.overlay) AI.overlay.confirmClose = false; aiPaintOverlay(); return; }
    if (act === "pause"){ aiDo("/api/auto-ideas/pause", {paused: true}, "busy"); return; }
    if (act === "resume"){ aiDo("/api/auto-ideas/pause", {paused: false}, "busy"); return; }
    if (act === "run"){ AI.msg = null; AI.overlay = {kind: "run"}; aiOpenReady(); return; }
    if (act === "runok"){ aiRunNow(); return; }
    if (act === "turnoff"){ aiDo("/api/auto-ideas/on", {on: false}, "save"); return; }
    if (act === "start"){ post("/api/auto-ideas/settings", AI.form).then(() => aiDo("/api/auto-ideas/on", {on: true}, "start")).catch(e => { AI.busy = ""; AI.msg = {text: e.message, bad: true}; render(); aiPaintOverlay(); }); return; }
    if (act === "save"){ aiDo("/api/auto-ideas/settings", AI.form, "save"); return; }
    // the first run of five ideas: POST /api/auto-ideas/first-run
    if (act === "frstop"){ aiDo("/api/auto-ideas/first-run", {action: "stop"}, "busy"); return; }
    if (act === "frstart" || act === "frgoon"){ aiDo("/api/auto-ideas/first-run", {action: "start"}, "start"); return; }
    if (act === "frnotnow"){ aiDo("/api/auto-ideas/first-run", {action: "not_now"}, "busy"); return; }
    if (act === "frmore"){
      // over the daily limit, the engine gives the sentence to ask; show it inline, do not post yet
      const asks = b.dataset.frAsks;
      if (asks){ AI.frAsk = asks; render(); }
      else aiDo("/api/auto-ideas/first-run", {action: "more", over_limit_ok: false}, "busy");
      return;
    }
    if (act === "frmoreyes"){ AI.frAsk = null; aiDo("/api/auto-ideas/first-run", {action: "more", over_limit_ok: true}, "busy"); return; }
    if (act === "frmoreno"){ AI.frAsk = null; render(); return; }
    if (act === "frclose"){
      const fr = AI.data && AI.data.first_run;
      try { if (fr && isNum(fr.started_at)) localStorage.setItem("ota-fr-closed", String(fr.started_at)); } catch (e){ /* ignore */ }
      render(); return;
    }
    if (act === "learned"){ aiOpenLearned(); return; }
    if (act === "goal"){   // the amount is part of the goal on Your profile, so there is one place for it
      if (AI.overlay && AI.overlay.kind === "settings" && aiDirty()){ AI.msg = {text: "Save these settings first, then set the amount.", bad: true}; aiPaintOverlay(); return; }
      AI.overlay = null; AI.form = null; AI.started = false; AI.msg = null; aiPaintOverlay();
      document.dispatchEvent(new CustomEvent("ai-open-goal")); return; }
    if (act === "morefold"){   // in place; the state is kept for the next repaint
      const open = AI.overlay.moreOpen = !AI.overlay.moreOpen;
      b.closest(".ai2-more").classList.toggle("open", open); b.setAttribute("aria-expanded", String(open));
      return; }
    if (act === "hstep"){      // one step open at a time
      const i = Number(b.dataset.aiStep);
      AI.overlay.stepOpen = AI.overlay.stepOpen === i ? null : i; aiPaintOverlay(); return; }
    if (act === "lesson"){ aiLessonAct(b.dataset.aiLesson, b.dataset.aiLact); return; }
  });
  // segmented choices and toggles in the form (never a full desk render: keep the caret)
  document.addEventListener("click", ev => {
    if (!(ev.target.closest && ev.target.closest(".ai-card, #ai-overlay-host")) || !AI.form) return;
    const seg = ev.target.closest("[data-ai-set]");
    if (seg){ const k = seg.dataset.aiSet, raw = seg.dataset.aiVal;
      // numbers stay numbers (every_hours, max_per_day, blocks_max, test_markets); the model and the
      // string choices (who, mix, side) stay strings
      AI.form[k] = (k !== "model" && /^-?\d+(\.\d+)?$/.test(raw)) ? Number(raw) : raw; render(); aiPaintOverlay(); return; }
    const mk = ev.target.closest("[data-ai-mkt]");
    if (mk){ const v = mk.dataset.aiMkt, i = AI.form.markets.indexOf(v);
      if (i >= 0){ if (AI.form.markets.length > 1) AI.form.markets.splice(i, 1); } else AI.form.markets.push(v);
      render(); aiPaintOverlay(); return; }
    // who, the mine.* segments and chips, families, the learn-from switches
    const who = ev.target.closest("[data-ai-who]");
    if (who){ AI.form.who = who.dataset.aiWho; render(); aiPaintOverlay(); return; }
    const acct = ev.target.closest("[data-ai-acct]");
    if (acct){ AI.form.account = acct.dataset.aiAcct; render(); aiPaintOverlay(); return; }
    const ms = ev.target.closest("[data-ai-mine]");
    if (ms){ AI.form.mine = AI.form.mine || {}; AI.form.mine[ms.dataset.aiMine] = ms.dataset.aiVal; render(); aiPaintOverlay(); return; }
    const fam = ev.target.closest("[data-ai-fam]");
    if (fam){ aiToggle(AI.form.mine.families, fam.dataset.aiFam); render(); aiPaintOverlay(); return; }
    const mm = ev.target.closest("[data-ai-minemkt]");
    if (mm){ aiToggle(AI.form.mine.markets, mm.dataset.aiMinemkt); render(); aiPaintOverlay(); return; }
    const rm = ev.target.closest("[data-ai-mineremove]");
    if (rm){ const key = rm.dataset.aiMineremove, id = rm.dataset.aiId;
      AI.form.mine[key] = (AI.form.mine[key] || []).filter(c => c !== id); render(); aiPaintOverlay(); return; }
    const add = ev.target.closest("[data-ai-pickadd]");
    if (add){ const key = add.dataset.aiPickadd, id = add.dataset.aiId, nm = add.dataset.aiNm;
      const arr = AI.form.mine[key] = AI.form.mine[key] || [];
      AI.names[id] = nm; if (!arr.includes(id)) arr.push(id); render(); aiPaintOverlay(); return; }
    const ln = ev.target.closest("[data-ai-learn]");
    if (ln){ const k = ln.dataset.aiLearn; if (k !== "goal"){ AI.form.learn_from = AI.form.learn_from || {}; AI.form.learn_from[k] = !AI.form.learn_from[k]; render(); aiPaintOverlay(); } return; }
  });
  // the "I choose" pickers: typing in a search box queries the blocks route (debounced)
  document.addEventListener("input", ev => {
    if (!AI.form || !ev.target.closest) return;
    const pk = ev.target.closest("[data-ai-pick]");
    if (pk){ aiPickSearch(pk.dataset.aiPick, pk.value); return; }
    const tx = ev.target.closest("[data-ai-minetext]");
    if (tx){ AI.form.mine.text = tx.value; return; }
  });
  // text and number fields: keep the typed value on every keystroke, so a background repaint never
  // loses it (the field is painted from AI.form). No full render here, so the caret stays put.
  document.addEventListener("input", ev => {
    if (!AI.form || !ev.target.closest) return;
    const b = ev.target.closest("[data-ai-bar]");
    if (b){ AI.form.bar = AI.form.bar || {}; const v = b.value.trim();
      if (v === "") delete AI.form.bar[b.dataset.aiBar]; else AI.form.bar[b.dataset.aiBar] = Number(v); return; }
  });
  document.addEventListener("change", ev => {
    if (!AI.form || !ev.target.closest) return;
    const pp = ev.target.closest("[data-ai-paper]");
    if (pp){ AI.form.to_paper = pp.checked; return; }
    const sb = ev.target.closest("[data-ai-second]");
    // the cost sentence changes with this toggle, so repaint the window to update aiUses
    if (sb){ AI.form.second_build = sb.checked; aiPaintOverlay(); return; }
  });
  // keyboard in the window: Escape closes, Tab is trapped, focus returns to the opener
  document.addEventListener("keydown", ev => {
    if (!AI.overlay) return;
    if (ev.key === "Escape"){ ev.preventDefault(); aiClose(); return; }
    if (ev.key !== "Tab") return;
    const host = document.getElementById("ai-overlay-host");
    const box = host && host.querySelector(".ai-modalbox"); if (!box) return;
    const f = box.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),[tabindex]:not([tabindex="-1"])');
    if (!f.length){ ev.preventDefault(); box.focus(); return; }
    const first = f[0], last = f[f.length - 1], a = document.activeElement;
    if (ev.shiftKey && (a === first || a === box)){ ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && a === last){ ev.preventDefault(); first.focus(); }
  });
  if (typeof addEventListener === "function") addEventListener("resize", aiHowClamp);
  // the tab coming back: read again so the countdown and state are fresh
  document.addEventListener("visibilitychange", () => { if (!document.hidden) aiLoad(true); });
}
