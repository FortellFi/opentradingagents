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

export const AI = {
  data: null, loading: false, err: null, busy: "", msg: null,
  mode: "card",          // "card" | "settings"
  form: null,            // the settings edit buffer while mode === "settings"
  started: false,        // the form opened from "off" (Start), not from the header (Save)
  how: null,             // cached GET /api/auto-ideas/how
  overlay: null,         // body-level window: {kind:"how"} | {kind:"detail", idea} | {kind:"list"}
  list: null,            // {ideas, more, busy} for the "See all" window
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
};
const AI_TICK = CHECK_ICON;
const AI_CROSS = SV('<path d="M6 6l12 12M18 6L6 18"/>');

const AI_MARKETS = [["crypto", "Crypto"], ["stocks", "Stocks and ETFs"], ["commodities", "Commodities"]];
const aiMkt = k => (AI_MARKETS.find(m => m[0] === k) || [k, k])[1];
const AI_EVERY = [[2, "Every 2 hours", "2 h"], [4, "Every 4 hours", "4 h"], [8, "Every 8 hours", "8 h"], [24, "Once a day", "Daily"]];
const AI_CAP = [[4, "4"], [8, "8"], [12, "12"]];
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

const AI_HOW_FALLBACK = {
  steps: [
    {title: "You turn it on", says: "Pick how often, which markets and a daily limit. It stays off until you do."},
    {title: "Your agent writes one idea", says: "It is sent the markets to choose from, the name and first line of each of your strategies, your goal and the last ideas. No keys, no balances, no trades."},
    {title: "The plan is locked", says: "The market, the history, the costs and the pass bar are fixed before any result."},
    {title: "The app tests it", says: "It runs the rules over years of prices, with the fees and slippage you would pay."},
    {title: "One clear result", says: "A fail shows the one reason. A pass starts on paper, if you switched that on."},
    {title: "Never live without you", says: "You take a strategy live yourself. Auto ideas cannot trade."},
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
    AI.data = d; AI.err = null;
    if (AI.overlay && AI.overlay.kind === "settings" && (force || !AI.form)) AI.form = aiFormFrom(d.settings);
  } catch (e){ AI.err = e.message; }
  AI.loading = false;
  render();
}
/* The live "auto_ideas" event and the tab coming back both land here. */
export function aiOnEvent(d){
  if (!d || typeof d !== "object") return;
  AI.data = d;
  if (AI.list && AI.overlay && AI.overlay.kind === "list"){ /* keep the open list as the user paged it */ }
  render();
  aiPaintOverlay();
}
function aiFormFrom(s){
  return {every_hours: s.every_hours, markets: [...(s.markets || [])], max_per_day: s.max_per_day,
    model: s.model || "", to_paper: !!s.to_paper, bar: {...(s.bar || {})}};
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
  const body = d.now ? aiRunning(d.now) : aiBetween();
  return aiShell(body, aiHead());
}
function aiShell(body, head){
  return `<section class="ai-card" aria-label="Auto ideas">${head || aiHeadPlain()}<div class="ai-body">${body}</div></section>`;
}
function aiHeadPlain(){
  return `<div class="ai-top"><span class="ai-name">Auto ideas</span>
    <button type="button" class="ai-hiw" data-ai="how">${AI_IC.info}How it works</button></div>`;
}
const AI_WORD = {waiting: "On", running: "Testing", paused: "Paused", cap: "Daily limit reached",
  no_agent: "No agent", signed_out: "Signed out", failed: "Paused"};
function aiHead(){
  const d = AI.data, st = d.state;
  // the state word is the state only (On, Paused, ...). A run shows the idea number. The last result
  // belongs to the strip below, never here, so "Passed" is not said twice.
  let word = AI_WORD[st] || "On", wc = st === "waiting" ? "up" : st === "cap" || st === "no_agent" ? "mut" : "";
  if (d.now){ word = d.now.step === "result" ? "Result" : `Testing idea ${d.now.number}`; wc = "accent"; }
  const running = !!d.now;
  const paused = st === "paused" || st === "failed";
  const acts = [
    `<button type="button" class="dbtn sm" data-ai="${paused ? "resume" : "pause"}" ${AI.busy ? "disabled" : ""}>${AI_IC[paused ? "play" : "pause"]}${paused ? "Resume" : "Pause"}</button>`,
    `<button type="button" class="dbtn sm" data-ai="settings" data-look>${AI_IC.gear}Settings</button>`,
    running ? "" : `<button type="button" class="dbtn sm" data-ai="run" ${AI.busy || st === "cap" ? "disabled" : ""}>${AI_IC.play}<span>Run <span class="ai-wideword">one </span>now</span></button>`,
  ].join("");
  return `<div class="ai-top"><span class="ai-name">Auto ideas</span>
    <span class="ai-state ${wc}">${esc(word)}</span>
    <button type="button" class="ai-hiw" data-ai="how">${AI_IC.info}How it works</button>
    ${hereOnly(`<div class="ai-acts">${acts}</div>`)}</div>`;
}

function aiOffCard(){
  return `<section class="ai-card ai-off accent" aria-label="Auto ideas">
    <div class="ai-top"><span class="ai-ico">${AI_IC.bolt}</span>
      <div class="ai-lead"><span class="ai-name lg">Auto ideas</span>
        <p>Your agent writes and tests one new idea on a schedule, and can keep a pass on paper.
          <button type="button" class="ai-hiw" data-ai="how">${AI_IC.info}How it works</button></p></div>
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

/* between runs: the next run, the tally, the luck line, today's squares and the recent list */
function aiBetween(){
  const d = AI.data;
  const prob = d.problem ? `<div class="ai-banner ${d.state === "cap" ? "mut" : "warn"}" role="status">${esc(d.problem.says)}</div>` : "";
  const nextKv = d.next_at && d.state !== "paused" && d.state !== "off"
    ? `<div class="ai-kv"><span class="ai-kvl">Next idea in</span><span class="ai-kvv" id="ai-countdown" data-ai-next="${d.next_at}">${esc(aiCountdown(d.next_at))}${d.next_asset ? `<small>${esc(aiMkt(d.next_asset))}</small>` : ""}</span></div>`
    : `<div class="ai-kv"><span class="ai-kvl">Next idea</span><span class="ai-kvv mut">${d.state === "paused" ? "Paused" : "Off"}</span></div>`;
  const tally = `<div class="ai-kv"><span class="ai-kvl">Passed</span><span class="ai-kvv">${d.tally.passed.toLocaleString()} of ${d.tally.tried.toLocaleString()}</span></div>`;
  const luck = `<div class="ai-luck"><span>Most ideas fail. The more you try, the more can pass by <span class="ai-nowrap">luck. ${info("With many tries, a few weak ideas look good by chance. Each pass still meets every rule, and paper is the real check.", "Why this matters")}</span></span></div>`;
  const today = aiToday(d.today, d.today_left);
  const result = d.last ? aiResultStrip(d.last) : "";
  const listed = isNum(d.tally.listed) ? d.tally.listed : (d.recent || []).length;
  const recent = (d.recent && d.recent.length)
    ? `<div class="ai-recent"><div class="ai-recenth"><b>Recent ideas</b><button type="button" class="ai-link" data-ai="list">See all ${listed.toLocaleString()}</button></div>${aiList(d.recent)}</div>`
    : `<div class="ai-recent"><div class="ai-empty">No ideas yet. The first one writes itself on the schedule.</div></div>`;
  return `${prob}<div class="ai-row">${nextKv}${tally}</div>${luck}${today}${result}${recent}`;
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
  if (!m || !isNum(m.got)) return "n/a";
  if (key === "return_pct") return `${m.got > 0 ? "+" : ""}${m.got.toFixed(0)}%`;
  if (key === "max_drawdown_pct") return `${Math.abs(m.got).toFixed(0)}%`;
  return m.got.toLocaleString();
}
function aiResultStrip(idea){
  const r = idea.result;
  if (r === "pass"){
    const figs = AI_FIG.map(([k, l]) => `<span class="ai-fig"><span class="ai-figl">${l}</span><span class="ai-figv">${esc(aiFigVal(k, aiMeasure(idea, k)))}</span></span>`).join("");
    return `<button type="button" class="ai-strip pass" data-ai="detail" data-ai-id="${esc(idea.id)}">
      <span class="ai-striptop"><span class="ai-stripr">Passed</span><span class="ai-stripnm">${esc(idea.name || "")}</span>${idea.on_paper ? '<span class="ai-ipaper">On paper now</span>' : ""}</span>
      <span class="ai-figs">${figs}</span></button>`;
  }
  const word = r === "fail" ? "Did not pass" : "Unfinished";
  return `<button type="button" class="ai-strip ${r === "fail" ? "fail" : "mut"}" data-ai="detail" data-ai-id="${esc(idea.id)}">
    <span class="ai-striptop"><span class="ai-stripr">${word}</span>${idea.name ? `<span class="ai-stripnm">${esc(idea.name)}</span>` : ""}</span>
    <span class="ai-stripreason">${esc(idea.reason || "")}</span></button>`;
}
function aiList(rows){
  return `<div class="ai-tbl">${rows.map(aiRow).join("")}</div>`;
}
function aiRow(idea){
  const tag = idea.result === "pass" ? '<span class="dtag good">Pass</span>'
    : idea.result === "fail" ? '<span class="dtag bad">Fail</span>' : '<span class="dtag">Unfinished</span>';
  const nm = idea.name ? esc(idea.name) : '<span class="mut">New idea</span>';
  const paper = idea.on_paper ? '<span class="ai-ipaper">On paper</span>' : "";
  return `<button type="button" class="ai-lrow" data-ai="detail" data-ai-id="${esc(idea.id)}">
    <span class="ai-lmain"><span class="ai-lnm">${nm}</span><span class="ai-lidea">${esc(idea.text || "")}</span></span>
    <span class="ai-lmkt">${esc(idea.market ? idea.market : aiMkt(idea.asset))}</span>
    ${tag}
    <span class="ai-lreason"><span class="ai-rtext">${esc(idea.reason || "")}</span>${paper}</span>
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
function aiSnap(f){ return JSON.stringify({every_hours: f.every_hours, max_per_day: f.max_per_day,
  markets: [...(f.markets || [])].sort(), model: f.model || "", to_paper: !!f.to_paper, bar: f.bar || {}}); }
function aiDirty(){ return !!(AI.form && AI.orig && aiSnap(AI.form) !== AI.orig); }
/* what it costs in AI use, with the choices as they stand in the form */
export function aiUses(f){
  const n = Math.min(Number(f.max_per_day) || 0, Math.ceil(24 / (Number(f.every_hours) || 24)));
  return `This uses your own AI plan. An idea is one question to your agent, or two when its answer needs a repair. `
    + `On this schedule that is up to ${n} idea${n === 1 ? "" : "s"} a day, and never more than ${f.max_per_day} with the ones you start yourself.`;
}
function aiSettingsModal(){
  const f = AI.form || aiFormFrom((AI.data && AI.data.settings) || {every_hours: 4, markets: ["crypto"], max_per_day: 8, model: "", to_paper: false});
  const bar = (AI.data && AI.data.settings && AI.data.settings.bar) || {};
  const ro = !remoteCan("here");   // over the link these can be read, never changed (remote.POST_RIGHTS)
  const seg = (name, opts, val) => `<div class="ai-seg" role="group">${opts.map(([v, l, sh]) =>
    `<button type="button" class="ai-segb${String(val) === String(v) ? " on" : ""}" data-ai-set="${name}" data-ai-val="${esc(String(v))}" aria-pressed="${String(val) === String(v)}">${sh ? `<span class="ai-seglong">${esc(l)}</span><span class="ai-segshort">${esc(sh)}</span>` : esc(l)}</button>`).join("")}</div>`;
  const mkts = `<div class="ai-seg wrap" role="group">${AI_MARKETS.map(([v, l]) => {
    const on = f.markets.includes(v);
    return `<button type="button" class="ai-segb${on ? " on" : ""}" data-ai-mkt="${v}" aria-pressed="${on}">${esc(l)}</button>`;
  }).join("")}</div>`;
  const modelErr = AI.msg && AI.msg.bad && /\bmodel\b/i.test(AI.msg.text) ? AI.msg.text : "";
  const otherMsg = AI.msg && !modelErr ? AI.msg : null;
  const fb = {...bar, ...(f.bar || {})};   // the bar in force, with the person's edits on top
  const barFields = AI_BAR.map(([k, lab, step]) => `<label class="ai-barfld"><span>${esc(lab)}</span>
    <input type="number" inputmode="decimal" step="${step}" data-ai-bar="${k}" value="${esc(isNum(fb[k]) ? String(fb[k]) : "")}"></label>`).join("");
  const start = AI.started;
  const confirming = AI.overlay && AI.overlay.confirmClose;
  const foot = confirming
    ? `<span class="ai-foottx">Discard changes?</span>
       <button type="button" class="dbtn danger" data-ai="discard">Discard</button>
       <button type="button" class="dbtn" data-ai="keepedit">Keep editing</button>`
    : ro ? `<button type="button" class="dbtn" data-ai="cancel">Close</button>`
    : `<button type="button" class="dbtn primary" data-ai="${start ? "start" : "save"}" ${AI.busy ? "disabled" : ""}>${AI.busy ? "Saving" : start ? "Start" : "Save"}</button>
       <button type="button" class="dbtn" data-ai="cancel">Cancel</button>
       ${start ? "" : `<button type="button" class="dbtn danger" data-ai="turnoff">Turn off</button>`}`;
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="Auto ideas settings">
    <div class="d3-modalbox ai-modalbox lg ai-setbox accent" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${AI_IC.gear}</span><h2>${start ? "Turn on Auto ideas" : "Auto ideas settings"}</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">
        <p class="ai-uses">${esc(aiUses(f))}</p>
        ${hereOnly(`<div class="ai-cfg">
          <div class="ai-fld ai-wide"><span class="ai-fldl">How often</span>${seg("every_hours", AI_EVERY, f.every_hours)}</div>
          <div class="ai-fld ai-wide"><span class="ai-fldl">Daily limit</span>${seg("max_per_day", AI_CAP, f.max_per_day)}</div>
          <div class="ai-fld ai-wide"><span class="ai-fldl">Markets</span>${mkts}</div>
          ${aiModelField(f, ro, modelErr)}
          <div class="ai-fld"><span class="ai-fldl">On a pass</span>
            <label class="ai-switch"><input type="checkbox" data-ai-paper ${f.to_paper ? "checked" : ""}><span>Start it on paper by itself</span></label></div>
        </div>
        <div class="ai-fld ai-wide ai-barbox"><span class="ai-fldl">The pass bar ${info("A strategy must clear every one of these to pass. You can make it stricter anywhere; you can loosen it only here, on the page, and never below your own pass rules.", "The pass bar")}</span>
          <div class="ai-bargrid">${barFields}</div>
          <span class="ai-fldnote">Stricter from anywhere, looser only here on the page. It can never go below your own pass rules.</span></div>`)}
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
  aiPutBack(at);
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
  if (e && t && e !== t && e.tagName === t.tagName && e.value === t.value && !e.disabled){ e.replaceWith(t); e = t; }
  if (e && e !== document.activeElement && e.focus) e.focus({preventScroll: true});
  if (e && e === t && isNum(at.caret[0])) t.setSelectionRange(...at.caret);
}
export function aiHowModal(how){
  how = how || AI_HOW_FALLBACK;
  const steps = (how.steps || []).map((s, i) => `<div class="ai-hstep t-${AI_STEP_TONE[i] || "accent"}">
    <span class="ai-hnum">${AI_IC[AI_STEP_IC[i] || "shield"]}</span>
    <div class="ai-hb"><b><span class="ai-hn">${i + 1}</span>${esc(s.title)}</b><span>${esc(s.says)}</span></div></div>`).join("");
  const notes = (how.notes || []).map(n => esc(n)).join(" ");
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="How Auto ideas works">
    <div class="d3-modalbox ai-modalbox" tabindex="-1">
      <div class="d3-modalhd"><span class="ai-ico sm">${AI_IC.bolt}</span><h2>How Auto ideas works</h2>
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody"><div class="ai-hsteps">${steps}</div>
        ${notes ? `<p class="ai-hnotes"><b>Good to know.</b> ${notes}</p>` : ""}</div>
    </div></div>`;
}
function aiDetailModal(idea){
  const tag = idea.result === "pass" ? '<span class="dtag good">Passed</span>'
    : idea.result === "fail" ? '<span class="dtag bad">Did not pass</span>' : '<span class="dtag">Unfinished</span>';
  const rows = (idea.measures || []).map(m => `<tr><td>${esc(m.label)}</td>
    <td class="num">${m.got === null || !isNum(m.got) ? "n/a" : esc(String(m.got))}</td>
    <td>${esc(m.needed)}</td><td>${m.ok ? `<span class="dtag good">Met</span>` : `<span class="dtag bad">No</span>`}</td></tr>`).join("");
  const lock = idea.plan_locked ? `<span class="ai-dlock">${AI_IC.lock}Plan locked before the result</span>` : "";
  const why = idea.why ? `<p class="ai-dwhy"><b>Why your agent tried it.</b> ${esc(idea.why)}</p>` : "";
  const confirm = idea.confirm && idea.confirm.says ? `<p class="ai-dconfirm">${esc(idea.confirm.says)}</p>` : "";
  const paperNote = idea.paper_note ? `<p class="ai-dpaper">${esc(idea.paper_note)}</p>` : "";
  const code = idea.code && idea.code.says ? aiCodeNotice(idea.name, idea.code, {desc: idea.text, why: idea.why}) : "";
  return `<div class="d3-modal ai-modal" role="dialog" aria-modal="true" aria-label="Idea detail">
    <div class="d3-modalbox ai-modalbox" tabindex="-1">
      <div class="d3-modalhd"><h2>${esc(idea.name || "New idea")}</h2>${tag}
        <button type="button" class="d3-modalx" data-ai="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">
        <div class="ai-dmeta">${idea.market ? `<span class="ai-rlmkt">${esc(idea.market)}</span>` : ""}<span class="mut">${esc(aiMkt(idea.asset))}</span><span class="mut">${esc(ago(idea.at * 1000))}</span>${idea.on_paper ? '<span class="ai-ipaper">On paper</span>' : ""}</div>
        ${idea.text ? `<p class="ai-dtext">${esc(idea.text)}</p>` : ""}
        ${why}
        <p class="ai-dreason">${esc(idea.reason || "")}</p>
        ${rows ? `<table class="ai-dtbl"><thead><tr><th>Measure</th><th class="num">Got</th><th>Needed</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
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
  AI.overlay = null; AI.list = null; AI.form = null; AI.orig = null; AI.started = false;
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
  });
  // segmented choices and toggles in the form (never a full desk render: keep the caret)
  document.addEventListener("click", ev => {
    if (!(ev.target.closest && ev.target.closest(".ai-card, #ai-overlay-host")) || !AI.form) return;
    const seg = ev.target.closest("[data-ai-set]");
    if (seg){ const k = seg.dataset.aiSet; AI.form[k] = k === "model" ? seg.dataset.aiVal : Number(seg.dataset.aiVal); render(); aiPaintOverlay(); return; }
    const mk = ev.target.closest("[data-ai-mkt]");
    if (mk){ const v = mk.dataset.aiMkt, i = AI.form.markets.indexOf(v);
      if (i >= 0){ if (AI.form.markets.length > 1) AI.form.markets.splice(i, 1); } else AI.form.markets.push(v);
      render(); aiPaintOverlay(); return; }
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
  // the tab coming back: read again so the countdown and state are fresh
  document.addEventListener("visibilitychange", () => { if (!document.hidden) aiLoad(true); });
}
