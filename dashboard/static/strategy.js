/** A strategy's own page: its rules, an illustration, where it runs, its backtest, how it
 *  trades and the full text Claude reads. Reached from every strategy name on the Desk, so
 *  it always works -- a strategy with no dashboard backtest says so plainly, it never shows
 *  an error page. Everything here is read from /api/strategy, which reads local files only;
 *  "where it runs" reuses the paper and deployment data the Desk already loaded and the live
 *  state the page already holds, so this page never calls a venue either. */
import {$, DASH, esc, fmtPct, friendlyError, isNum, orderWords, PART_SEP, pct1, setHTML} from "./util.js";
import {assetMark} from "./assetmark.js";
import {getJSON, post} from "./app.js";
import {SCHEM_LABELS, artSections, inline, mdHTML, schematic, schematicKey, sectionChips, sectionTakeaway} from "./library.js";
import {BT_STATS, D, PRACTICE_USD, deskLoad, statStrip} from "./desk.js";
import {newsDetailCard} from "./newscheck.js";
import {svCard} from "./sceptrev.js";
import {aeCard} from "./afterentry.js";
import {leCard} from "./lateentry.js";
import {sbStrategyCard} from "./secondbuild.js";
import {ago, fmtDay, fmtUsdS, remoteCan, remoteWhy} from "./state.js";
import {accountLabel, conns, positions, stakesTag} from "./trading.js";
import {aiCodeNotice} from "./autoideas.js";

/* What page is open and what the server said about it. The symbol, when the route carries
   one, highlights that market in "Where it runs" and nothing else. */
export const STRAT = {name: "", symbol: "", data: null, err: null, errStatus: 0, busy: false};

/** Open the page for a strategy (optionally highlighting one market). Called from the hash
    router; the hash is the source of truth, so this only sets state and paints. */
export function stratOpen(name, symbol){
  symbol = String(symbol || "").toUpperCase();
  if (STRAT.name !== name || STRAT.symbol !== symbol){
    STRAT.name = name; STRAT.symbol = symbol; STRAT.data = null; STRAT.err = null; STRAT.errStatus = 0;
  }
}

export async function stratLoad(){
  if (STRAT.busy || !STRAT.name) return;
  STRAT.busy = true; STRAT.err = null;
  const name = STRAT.name;
  try {
    const [data] = await Promise.all([
      getJSON(`/api/strategy?name=${encodeURIComponent(name)}`),
      // the Desk's paper tracks and deployments feed "Where it runs"; load them once if a
      // reload landed straight on this page before the Desk was ever opened
      D.stages === null ? deskLoad() : Promise.resolve(),
    ]);
    if (STRAT.name === name) STRAT.data = data;      // ignore a stale response after navigation
  } catch (e){ if (STRAT.name === name){ STRAT.err = e.message; STRAT.errStatus = e.status || 0; } }
  STRAT.busy = false; paintStrategy(true);
}

/* ── small icons, the Library's set, for the glance cards ── */
const SIC = {
  info:    `<circle cx="12" cy="12" r="9"/><path d="M12 8h.01M11 12h1v4h1"/>`,
  signal:  `<path d="M3 12h4l3-8 4 16 3-8h4"/>`,
  settings:`<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l1.6 1.6M17.4 17.4L19 19M19 5l-1.6 1.6M6.6 17.4L5 19"/>`,
  warn:    `<path d="M12 3l9 16H3z"/><path d="M12 9v4M12 16h.01"/>`,
};
const sico = k => `<svg viewBox="0 0 24 24" aria-hidden="true" class="sico">${SIC[k] || SIC.info}</svg>`;
function howIcon(title){
  const t = String(title).toLowerCase();
  if (/setting|param/.test(t)) return "settings";
  if (/fail|break|caveat|watch|pitfall|risk|mistake/.test(t)) return "warn";
  if (/work|entry|enter|exit|stop|signal|trade|idea|rule|how/.test(t)) return "signal";
  return "info";
}

/* ── the illustration: chosen exactly like the Library's, from the name and kind tags ── */
function illo(it){
  const key = schematicKey({name: it.name, family: (it.tags || []).join(" ")});
  const label = SCHEM_LABELS[key] || SCHEM_LABELS.glyph;
  return `<figure class="lheromedia schem">${schematic(key)}
    <figcaption>Illustration${PART_SEP}generic ${esc(label)} schematic, not real data</figcaption></figure>`;
}

/* ── the hero ── name, kind, timeframe, data source, markets, illustration ── */
function hero(it){
  const bits = [];
  if (it.kind) bits.push(`<span class="dtag">${esc(it.kind)}</span>`);
  bits.push(`<span class="dtag">${esc(it.timeframe || "")} candles</span>`);
  if (it.source) bits.push(`<span class="dtag${it.data_pinned ? " warn" : ""}" ${it.data_pinned
    ? `title="The author pinned this price source in strategy.md with data:, so every market reads it."` : ""}>prices from ${esc(it.source)}${it.data_pinned ? ", pinned" : ""}</span>`);
  if ((it.inputs || []).length) bits.push(inputsTag(it.inputs));
  // the generic schematic illustration and the stat tiles (Markets / Timeframe / Universe / Backtests
  // saved) are cut: the schematic was a drawing of the idea, not this strategy's data, and the tiles
  // repeated the timeframe and markets that already sit in the chips above and in "For agents".
  return `<section class="dcard lhero nomedia">
    <div class="lherobody">
      <div class="lherotop">${bits.join("")}</div>
      <h1>${esc(it.name)}</h1>
      ${it.description ? `<p class="llead">${esc(it.description)}</p>` : ""}
      ${it.built ? "" : `<p class="dnote">An idea with no signal.py yet - ask your agent to write it.</p>`}
    </div></section>`;
}
/* the inputs beside price it reads (inputs: in strategy.md): one tag, one short line each on hover */
function inputsTag(list){
  const froms = [...new Set(list.map(x => x.from || "none: this source lacks it"))];
  const tip = [
    ...list.map(x => `${x.word[0].toUpperCase()}${x.word.slice(1)}: ${x.unit}`),
    `From: ${froms.join(", ")}`,
    "If unknown: no new position",
  ].join("\n");
  return `<span class="dtag"><span class="jar" tabindex="0" data-tip="${esc(tip)}">reads ${esc(list.map(x => x.word).join(", "))}</span></span>`;
}
function statTile(label, value){
  if (value == null || value === "") return "";
  return `<div class="statile"><span class="sv">${esc(String(value))}</span>
    <span class="sl">${esc(label)}</span></div>`;
}

/* ── where it runs: one row per market, paper status and live status per connection ──
   Read from the Desk's paper tracks and deployments and the page's live state, all of which
   are already loaded; no venue is called. Each line links to the step it belongs to. */
function whereItRuns(it){
  const deps = it.deployments || [];
  const paper = D.paper || [];
  const markets = [...new Set([...(it.markets || []), ...deps.map(d => d.symbol)])];
  if (!markets.length) return "";
  const rows = markets.map(sym => marketRow(it.name, sym, deps.find(d => d.symbol === sym), paper)).join("");
  // the footer legend is cut: each row already reads plainly (market, its paper track, the exchanges it
  // trades on), so a paragraph re-explaining the layout was noise.
  return `<section class="dcard"><div class="dhead"><h2>Where it runs</h2>
      <span class="dnote">paper and live, per market</span></div>
    <div class="wrun">${rows}</div></section>`;
}
function marketRow(name, sym, dep, paper){
  const track = paper.find(t => t.strategy === name && t.symbol === sym);
  const hl = STRAT.symbol && STRAT.symbol === sym ? " hl" : "";
  let paperHTML;
  if (track && !track.error && track.metrics){
    const m = track.metrics;
    const made = isNum(m.net_pnl) ? fmtUsdS(m.net_pnl, 0)
      : isNum(m.return_pct) ? fmtUsdS(PRACTICE_USD * m.return_pct / 100, 0) : DASH;
    paperHTML = `<a class="wline stratlink" href="#desk/2/paper/${encodeURIComponent(name)}/${encodeURIComponent(sym)}"
        title="Open the paper screen for ${esc(sym)}">
        <span class="wtag paper">On paper</span>
        <span class="wsay">${track.days} day${track.days === 1 ? "" : "s"}${PART_SEP}${isNum(track.trades) ? track.trades : DASH} trades${PART_SEP}${made} after costs</span>
        <span class="mxgo" aria-hidden="true">→</span></a>`;
  } else if (track && track.error){
    paperHTML = `<div class="wline"><span class="wtag paper">On paper</span><span class="wsay dnote">no prices right now</span></div>`;
  } else if (track){
    paperHTML = `<a class="wline stratlink" href="#desk/2/paper/${encodeURIComponent(name)}/${encodeURIComponent(sym)}">
      <span class="wtag paper">On paper</span><span class="wsay dnote">too early to say</span>
      <span class="mxgo" aria-hidden="true">→</span></a>`;
  } else {
    paperHTML = `<div class="wline"><span class="wtag off">Not on paper</span>
      <span class="wsay dnote">a market it watches, not yet running here</span></div>`;
  }
  const live = (dep && dep.live) || [];
  const liveHTML = live.map(l => liveLine(name, sym, l)).join("");
  return `<div class="wrunrow${hl}"><div class="wsym">${assetMark(sym)}${esc(sym)}</div>
    <div class="wbody">${paperHTML}${liveHTML}</div></div>`;
}
function liveLine(name, sym, l){
  const c = conns().find(x => x.name === l.venue);
  const mode = l.approval || "off";
  const word = mode === "off" ? "Off" : mode === "ask" ? "Ask" : "Auto";
  const pos = positions().find(p => p.connection === l.venue && p.symbol === sym && p.strategy === name);
  const state = pos ? `In a trade, ${esc(pos.side)}` : word === "Off" ? "not opening new trades" : "watching for a signal";
  const tag = c ? stakesTag(c) : {word: "Real money", cls: "t-real"};
  const label = c ? esc(accountLabel(c)) : esc(l.venue || "");
  return `<a class="wline live stratlink" href="#desk/3" title="Open step 4, Live">
    <span class="wtag mode-${esc(mode)}">${word}</span>
    <span class="wsay">${label}<span class="dtag ${tag.cls === "t-eval" ? "warn" : tag.cls === "t-real" ? "bad" : "good"}">${esc(tag.word)}</span>${PART_SEP}${state}</span>
    <span class="mxgo" aria-hidden="true">→</span></a>`;
}

/* ── backtest: a recorded run if there is one, a kept backtest.json if there is one, and a
   plain "none yet" otherwise -- never an error page ── */
function backtestCard(it){
  const run = it.run;
  const recorded = run ? `<div class="dbody">
      <div class="dnote" style="margin-bottom:10px">Try #${run.n}${isNum(run.started_at) ? `${PART_SEP}tested ${esc(fmtDay(run.started_at * 1000, true))}` : ""}
        ${(run.symbols || []).filter(Boolean).length ? `${PART_SEP}${esc(run.symbols.filter(Boolean).join(", "))}` : ""}${PART_SEP}${esc(run.timeframe || it.timeframe || "")}</div>
      ${statStrip(BT_STATS, run.metrics || {}, run.missed, run.says)}
      ${run.variants && run.variants.warn
        ? `<p class="cxsay warn" style="margin:12px 0 0">${esc((run.variants.warning || ""))}.</p>`
        : (run.variants && run.variants.on_market_tried > 1
          ? `<p class="dnote" style="margin-top:12px">${run.variants.on_market_tried} variants tried on this market (${run.variants.on_market_passed || 0} passed).</p>`
          : "")}
      <p class="dnote" style="margin-top:12px"><a class="dbtn" style="padding:2px 8px"
        href="#desk/1/bt/${encodeURIComponent(it.name)}/${run.n}">See the full backtest →</a></p></div>`
    : `<div class="dempty">No backtest saved in the dashboard yet.<br>
        <span class="dnote">Ask your agent to backtest it, and its numbers appear here with a link to the run.</span></div>`;
  // the second "backtest.json kept in the folder" block is cut: it showed a second set of numbers that
  // could silently disagree with the recorded dashboard run above. The dashboard run is the one source;
  // the author's own file is still read by an agent and shown under "For agents".
  return `<section class="dcard"><div class="dhead"><h2>Backtest</h2>
      ${run ? `<span class="dtag ${run.verdict === "pass" ? "good" : "bad"}">${run.verdict === "pass" ? "passed" : "failed"}</span>` : ""}</div>
    ${recorded}${recentStrat(it)}</section>`;
}

/* ── the last 7 and 30 days of REAL trades on the
   account trading now (server reads the journal only, no backtest). Paper recent lives on the
   paper screen, which has the trades to window, so a paper-only market links there instead. The
   kind is named on every line; an amber mark means a window is below what the test led to
   expect for that many trades, information only. ── */
function recentStrat(it){
  const rc = it.last_days;
  if (!rc) return "";
  const sym = rc.symbol ? ` <span class="rc-hsym">${assetMark(rc.symbol)}${esc(rc.symbol)}</span>` : "";
  if (rc.kind_available !== "real"){
    if (!rc.paper_on_detail || !rc.symbol) return "";
    return `<div class="rc-strat"><div class="rc-head">Last 7 and 30 days${sym}</div>
      <p class="dnote" style="margin:4px 0 0">Its last 7 and 30 days on paper are on the
        <a class="stratlink" href="#desk/2/paper/${encodeURIComponent(it.name)}/${encodeURIComponent(rc.symbol)}">paper screen</a>,
        which keeps the trades to measure them.</p></div>`;
  }
  const cnt = n => `${n} trade${n === 1 ? "" : "s"}`;
  const covers = w => w.run_short && isNum(w.covers_days) ? ` <small class="rc-c">covers ${Math.round(w.covers_days)} days</small>` : "";
  const line = w => {
    let val = "", tone = "", tip = w.says || "";
    if (w.status === "ok"){
      val = `${isNum(w.net_pnl) ? fmtUsdS(w.net_pnl, 0) : DASH} <small class="rc-n">${cnt(w.trades)}${covers(w)}</small>`;
      tone = isNum(w.net_pnl) ? (w.net_pnl > 0 ? "up" : w.net_pnl < 0 ? "down" : "flat") : "";
    } else {
      val = `<span class="rc-mut">${w.status === "too_young" ? `running ${Math.max(0, Math.floor(w.run_days || 0))} day${Math.floor(w.run_days || 0) === 1 ? "" : "s"}` : "no trades"}</span>`;
    }
    return `<div class="rc-row${w.worse ? " worse" : ""}">
      <span class="rc-l">${esc(w.label)}<span class="dtag">live</span></span>
      <span class="rc-v ${tone} ${tip ? "jar" : ""}"${tip ? ` data-tip="${esc(tip)}"` : ""}>${w.worse ? `<i class="rc-flag" aria-hidden="true">!</i>` : ""}${val}</span></div>`;
  };
  const t = rc.tested;
  const testedRow = t ? `<div class="rc-row rc-tested">
      <span class="rc-l">Tested<span class="dtag ref">past prices</span></span>
      <span class="rc-v rc-refv ${t.says ? "jar" : ""}"${t.says ? ` data-tip="${esc(t.says)}"` : ""}>${
        isNum(t.return_pct) ? `${fmtPct(t.return_pct, 1)} <small class="rc-n">${esc(t.period_says || "its test")}${isNum(t.trades) ? ", " + cnt(t.trades) : ""}</small>`
        : isNum(t.avg_r) ? `${(t.avg_r >= 0 ? "+" : "\u2212") + Math.abs(t.avg_r).toFixed(2)}R <small class="rc-n">a trade</small>` : `<span class="rc-mut">no tested number</span>`}</span></div>` : "";
  return `<div class="rc-strat"><div class="rc-head">Last 7 and 30 days${sym}<span class="dnote" style="font-weight:400"> real trades, beside the tested result</span></div>
    <div class="rc-rows">${(rc.windows || []).map(line).join("")}${testedRow}</div></div>`;
}

/* ── the case against: the author's own argument against the idea, from strategy.md's own
   section. Read straight after the backtest, because it is read against those numbers. Shown
   only when the section exists; it is a note, never a verdict, so there is no empty card. ──
   The heading is matched the same way dashboard/case_against.py matches it. */
const CA_HEAD = /^(?:the\s+)?case against\b/i;
const CA_ANSWER = {build: "worth testing", "cannot tell yet": "cannot tell yet", skip: "skip"};
const CA_WRITTEN = {
  before: {word: "written before testing", cls: "",
    hover: "Settled before the first test, so it is a fair check of the idea."},
  after: {word: "written after testing", cls: "warn",
    hover: "Written after the first test, so a goal that moved to fit the numbers proves less."},
  changed: {word: "changed after testing", cls: "warn",
    hover: "Changed after the first test, so a goal that moved to fit the numbers proves less."},
};
function caseAgainstCard(it){
  const ca = it.case_against;
  if (!ca) return "";
  const a = CA_ANSWER[ca.answer];
  // neutral on purpose: a green "worth testing" beside a failed backtest would read as approval
  const answer = a ? `<span class="dtag">your agent's answer: ${esc(a)}</span>` : "";
  const w = CA_WRITTEN[ca.written];
  const wrongIf = ca.wrong_if
    ? `<p class="caif"><span class="cakey">Wrong if</span>
        <span class="cawhat">${inline(esc(ca.wrong_if))}</span>
        ${w ? `<span class="dtag${w.cls ? " " + w.cls : ""}" title="${esc(w.hover)}">${esc(w.word)}</span>` : ""}</p>`
    : "";
  const pts = ca.points || [];
  const li = p => `<li>${inline(esc(p))}</li>`;
  const more = pts.length > 3
    ? `<details class="camore"><summary>${pts.length - 3} more</summary>
        <ul class="calist">${pts.slice(3).map(li).join("")}</ul></details>`
    : "";
  const points = pts.length ? `<ul class="calist">${pts.slice(0, 3).map(li).join("")}</ul>${more}` : "";
  return `<section class="dcard caseagainst"><div class="dhead"><h2>The case against</h2>${answer}</div>
    <div class="dbody">${wrongIf}${points}</div></section>`;
}

/* ── the test plan: what was written down and locked before testing (dashboard/testplan.py), whether
   the last run kept to it, and how many tries count. Shown once a plan exists, or once you ask for
   one. While a plan is required, your yes or no to a test added after a result is given here. ── */
const PLAN = {busy: false, err: ""};
const planCap = s => { s = String(s || ""); return s.charAt(0).toUpperCase() + s.slice(1); };
const planTries = n => `${n} ${n === 1 ? "try" : "tries"}`;
function planTerms(p){
  const t = p.terms || {}, c = Object.values(t.costs || {})[0] || {};
  const grid = Object.entries(p.tries || {}).map(([k, v]) => `${k} ${v.join(", ")}`);
  return [`${(t.markets || []).map(m => m.join(" + ")).join(", ")} ${t.timeframe || ""}`,
    isNum(t.bars) ? `${t.bars.toLocaleString("en-US")} bars` : "",
    t.data_source ? `prices from ${String(t.data_source).split(":")[0]}` : "",
    isNum(c.fee_bps) ? `fee ${c.fee_bps} and slippage ${c.slippage_bps} bps` : "",
    !("funding_bps" in c) ? "" : isNum(c.funding_bps) ? `funding ${c.funding_bps} bps per 8 h` : "the venue's own funding",
    t.holdout_pct ? `last ${t.holdout_pct}% held back` : "nothing held back",
    grid.length ? `trying ${grid.join("; ")}` : "the settings as they are"].filter(Boolean).join("; ");
}
function planAsk(p, mode){
  if (!p.needs_yes) return "";
  const seen = `This plan was added after ${planTries(p.seen)} had a result.`;
  if (p.answer || mode !== "required") return `<p class="tpnote">${seen}${p.answer ? ` You said ${esc(p.answer)}.` : ""}</p>`;
  const b = (v, word) => `<button type="button" class="dbtn" data-planans="${v}" data-plan="${esc(p.id)}" ${PLAN.busy ? "disabled" : ""}>${word}</button>`;
  return `<div class="tpask"><p><b>Your yes is needed.</b> ${seen} Its runs cannot pass until you agree, and they stay marked as changed.</p>
    ${remoteCan("full") ? `<div class="tpacts">${b("yes", "Yes, let it count")}${b("no", "No")}</div>` : `<p class="tpnote">To answer: ${esc(remoteWhy())}</p>`}
    ${PLAN.err ? `<p class="down" role="alert">${esc(PLAN.err)}</p>` : ""}</div>`;
}
function planCard(it){
  const b = it.test_plan;
  if (!b || (!(b.plans || []).length && b.mode === "off")) return "";
  const p = b.plans[0], last = b.last_run, c = b.count || {};
  const tag = p && !last ? `<span class="dtag">Locked, not run yet</span>`
    : `<span class="dtag${!last || last.state === "none" ? "" : last.state === "planned" ? " good" : " warn"}">${esc(last ? `Last run: ${last.word}` : "No plan")}</span>`;
  const row = (k, v) => v ? `<div class="tprow"><span class="cakey">${k}</span><span class="cawhat">${v}</span></div>` : "";
  const notes = [
    p && p.problem ? `<b>${esc(planCap(p.problem))}.</b> No run counts as planned under it.` : "",
    last && last.differs.length ? `Run ${esc(String(last.n))} was not as planned: ${esc(last.differs.join("; "))}.` : "",
    b.edited ? "The strategy was edited after this plan was locked, so its next run will not be as planned." : "",
    c.gone_runs ? `${c.gone_runs} saved ${c.gone_runs === 1 ? "run is" : "runs are"} missing from the history. The journal still has ${c.gone_runs === 1 ? "it" : "them"}, and ${c.gone_runs === 1 ? "it counts" : "they count"}.` : "",
  ].filter(Boolean).map(n => `<p class="tpnote">${n}</p>`).join("");
  const older = b.plans.slice(1);
  const others = (c.names || []).filter(n => n !== it.name);
  const plan = p ? `${row("Idea", esc(p.idea))}${row("Why", esc(p.why))}${row("Wrong if", esc(p.wrong_if))}
      ${row("Will test", p.terms ? esc(planTerms(p)) : "")}
      ${row("Locked", `${esc(fmtDay((p.at || 0) * 1000, true))}, ${planTries(p.planned)} planned${p.change ? `. Changed: ${esc(p.change)}` : ""}`)}
      ${older.length ? `<details class="camore"><summary>${older.length} earlier ${older.length === 1 ? "plan" : "plans"}, all counted</summary>
        ${older.map(o => row(esc(fmtDay((o.at || 0) * 1000)), `${planTries(o.planned)}${o.change ? `. Changed: ${esc(o.change)}` : ""}${o.problem ? `. ${esc(planCap(o.problem))}` : ""}`)).join("")}</details>` : ""}`
    : `<p class="dnote">Nothing was written down before testing. Your agent can lock a plan before the first run of the next idea.</p>`;
  const tile = (big, label, sub) => `<div class="btv-tile"><div class="btv-tl">${label}</div><div class="btv-tb">${big}</div><div class="btv-ts">${esc(sub)}</div></div>`;
  return `<section class="dcard caseagainst testplan"><div class="dhead"><h2>Test plan</h2>${tag}</div>
    <div class="dbody">${p ? planAsk(p, b.mode) : ""}${notes}${plan}
      <div class="htiles">${tile(c.trials || 0, "Tries for this idea", c.says || "")}${
        tile(c.everything || 0, "Tries on this computer", `${c.strategies || 0} ${c.strategies === 1 ? "strategy" : "strategies"}`)}</div>
      <p class="dnote">The more ideas you try, the more pass by luck, so every try counts.${others.length ? ` Counted together with ${esc(others.join(", "))}: the same rules under another name.` : ""} ${esc(b.honest || "")}</p></div></section>`;
}

/* ── how it trades: glance cards from strategy.md's own sections, plus the settings ──
   One card per section the author wrote (entry, exit, stop, when it works, when it fails,
   the idea), each a one-line takeaway and chips lifted from its own words with the Library's
   helpers. A last card lists the params and risk defaults as chips. Nothing invented. */
function splitBold(text){
  const out = [];
  let introDone = false;
  for (const p of String(text || "").split(/\n{2,}/)){
    const t = p.trim();
    if (!t) continue;
    const m = /^\*\*([^*]+?):?\*\*\s*([\s\S]*)$/.exec(t);
    if (m){ out.push({title: m[1].trim(), text: m[2].trim(), bullets: []}); }
    else if (!introDone){ out.push({title: "The idea", text: t, bullets: []}); introDone = true; }
  }
  return out;
}
function howItTrades(it){
  const art = artSections(it.article || "");
  const secs = [...splitBold(art.lead),
                // the case against has its own card above; drop it here so it never shows twice
                ...art.sections.filter(s => !CA_HEAD.test(s.title))
                  .map(s => ({title: s.title, text: s.text, bullets: s.bullets}))];
  const cards = secs.map(s => {
    const take = sectionTakeaway(s), chips = sectionChips(s);
    if (!take && !chips.length) return "";
    return `<div class="iccard"><div class="ichd">${sico(howIcon(s.title))}<h4>${esc(s.title)}</h4></div>
      ${take ? `<p class="ictake">${inline(esc(take))}</p>` : ""}
      ${chips.length ? `<div class="icchips">${chips.map(c => `<span class="icchip">${esc(c)}</span>`).join("")}</div>` : ""}</div>`;
  }).filter(Boolean);
  // the Settings card is merged into "For agents" (which already lists the params and risk), so it is
  // not repeated here. How it trades is collapsed into a <details> so the page opens on the facts
  // (where it runs, its backtest) and the prose glance is one click away.
  if (!cards.length) return "";
  return `<details class="dcard agents"><summary><span class="eyebrow">How it trades</span>
      <span class="dnote">A one-line glance per rule, lifted from the strategy's own words.</span></summary>
    <div class="dbody"><div class="icgrid">${cards.join("")}</div></div></details>`;
}
function settingsAsChips(it){
  const chips = [];
  for (const [k, v] of Object.entries(it.params || {}))
    chips.push(`<span class="icchip">${esc(k)} ${esc(String(v))}</span>`);
  const r = it.risk || {};
  if (isNum(r.risk_per_trade_pct)) chips.push(`<span class="icchip">risk ${esc(String(r.risk_per_trade_pct))}% a trade</span>`);
  if (isNum(r.max_leverage)) chips.push(`<span class="icchip">max leverage ${esc(String(r.max_leverage))}x</span>`);
  if (r.allow_short === false) chips.push(`<span class="icchip">long only</span>`);
  return chips.join("");
}

/* ── recent activity: the last few journal events, in plain words. No venue call. ── */
const ACT_REASON = {stop: "stop hit", target: "target hit", signal: "rules said exit",
                    time_limit: "time limit", trailing_stop: "trailing stop", end: "still open"};
/* One plain phrase per position or entry event (dashboard/strategy_page.py ACTIVITY_EVENTS). */
const ACT_WORDS = {approval_requested: "Asked for your approval", nofill: "No fill, tried again",
  open_unknown: "Fill unknown, tracked as open", open_confirmed: "Fill confirmed", open_not_filled: "Did not fill, nothing booked",
  open_unprotected: "Open without a stop, closing it", close_failed: "Could not close, still open",
  exit_caught_up: "Missed exit caught up", missing_but_protected: "Not shown at the venue, its stop is live",
  missing_no_close_shown: "No close shown, kept open", closed_after_missing: "Closed after it went missing",
  closed_without_proof: "Booked closed at an estimate", close_withdrawn: "Close taken back, managed again",
  closed_other_there: "Closed, a position not yours is there", closed_whole: "Closed whole, a part added by hand too",
  closed_whole_position: "Closed whole, a part added by hand too", reduced_outside: "Reduced outside your agent",
  added_outside: "A part added by hand", added_unprotected: "A part added by hand, no stop",
  found_at_venue: "Found at the venue, now on the books", switched_off: "Switched off by your rule",
  switch_off_rule: "Switch-off rule changed", account_position_check: "Is this trade yours? Kept until you say",
  account_position_kept: "Kept on the new account", account_other_trade_left: "Another trade left alone",
  missing_account_unsure: "Not shown, kept open: account not confirmed"};
function activityLine(e){
  const sym = e.symbol ? ` on ${esc(e.symbol)}` : "";
  const side = e.side ? `${esc(e.side)} ` : "";
  if (e.event === "opened") return `Opened a ${side}trade${sym}`;
  if (e.event === "closed"){
    const pnl = isNum(e.pnl) ? `, ${fmtUsdS(e.pnl, 2)}` : "";
    const why = e.reason ? ` (${esc(ACT_REASON[e.reason] || e.reason)})` : "";
    return `Closed a ${side}trade${sym}${pnl}${why}`;
  }
  // venue reasons are shown as one plain sentence, the raw text behind a hover, never raw JSON
  const fe = raw => raw ? `, <span class="jar" title="${esc(String(raw))}">${esc(orderWords(e.event === "failed" ? e : raw))}</span>` : "";
  if (e.event === "rejected") return `An order${sym} was turned down by the limits${fe(e.reason)}`;
  if (e.event === "failed") return `An order${sym} did not go through${fe(e.error)}`;
  if (e.event === "skipped") return `Skipped a signal${sym}${fe(e.reason)}`;
  if (e.event === "liquidation_before_stop") return `The venue's liquidation${sym}${isNum(e.liquidation) ? ` (${esc(String(e.liquidation))})` : ""} comes before the stop; nothing was closed`;
  if (e.event === "stop_moved") return `Moved the stop${sym}${isNum(e.stop_to) ? ` to ${esc(String(e.stop_to))}` : ""} (trailing stop)`;
  const words = ACT_WORDS[e.event];
  if (words) return `${esc(words)}${e.side ? ` (${esc(e.side)})` : ""}${sym}`;
  return `${esc(String(e.event || "").replace(/_/g, " "))}${sym}`;
}
function activityCard(it){
  const acts = it.activity || [];
  if (!acts.length) return `<section class="dcard"><div class="dhead"><h2>Recent activity</h2></div>
    <div class="dempty">Nothing yet.<br><span class="dnote">When this strategy opens or closes a
    trade on an exchange, or an order is turned down, it shows here.</span></div></section>`;
  const rows = acts.slice(0, 5).map(e => `<li class="ca-row">
    <span class="ca-when">${esc(ago((e.at || 0) * 1000))}</span>
    <span class="ca-what">${activityLine(e)}</span></li>`).join("");
  return `<section class="dcard"><div class="dhead"><h2>Recent activity</h2>
      <span class="dnote">the last ${Math.min(acts.length, 5)} from the trade journal</span></div>
    <div class="dbody ca-body"><ul class="ca-list">${rows}</ul></div></section>`;
}

/* ── signal to order: how long this strategy's live trades took, and what the delay cost.
   Live only; paper has no order, so nothing shows there. Read from /api/strategy's lead_time. ── */
function fmtSecs(x){ return x == null ? null : (x < 60 ? `${x.toFixed(1)}s` : `${(x / 60).toFixed(1)} min`); }
function leadTimeCard(it){
  const lt = it.lead_time || {}, g = lt.overall;
  if (!g || !g.trades) return "";   // nothing live yet: show nothing, never a card of zeros
  const head = `<div class="dhead"><h2>Signal to order</h2>
    <span class="dnote">live trades, candle close to fill</span></div>`;
  if (g.too_few) return `<section class="dcard">${head}
    <div class="dempty">Only ${g.trades} live trade${g.trades === 1 ? "" : "s"} so far, too few to judge
      <span class="dnote">(need at least ${lt.min_trades || 5})</span>.</div></section>`;
  const tot = g.total, yc = g.your_computer, wy = g.waiting_for_you, ex = g.the_exchange, pm = g.price_move_pct;
  const moveTile = pm && pm.median != null
    ? `<div class="statile"><span class="sv ${pm.median > 0 ? "down" : pm.median < 0 ? "up" : ""}">${Math.abs(pm.median).toFixed(2)}%</span>
        <span class="sl">price ${pm.median > 0 ? "against you" : pm.median < 0 ? "for you" : "moved"}</span></div>` : "";
  const tiles = [
    statTile("typically", fmtSecs(tot.median)),
    statTile("your computer", fmtSecs(yc.median)),
    wy && wy.n ? statTile("waiting for you", fmtSecs(wy.median)) : "",
    statTile("the exchange", fmtSecs(ex.median)),
    moveTile,
  ].filter(Boolean).join("");
  const slow = tot.slowest != null ? ` Slowest ${fmtSecs(tot.slowest)}.` : "";
  const moveSay = pm && pm.median != null
    ? ` Price: ${pm.against} against you, ${pm.for_you} for you.` : "";
  const asked = wy && wy.n ? ` You were asked on ${wy.n}.` : "";
  return `<section class="dcard">${head}
    <div class="ltiles" title="Your computer: candle, decision, sending
Waiting for you: your approval, counted apart
The exchange: its answer to the order">${tiles}</div>
    <p class="dnote" style="padding:0 16px 12px">Over ${g.trades} live trade${g.trades === 1 ? "" : "s"}.${asked}${slow}${moveSay}</p>
  </section>`;
}

/* ── for agents: the full strategy.md prose, the params, and signal.py's path ── */
function forAgents(it){
  const params = Object.keys(it.params || {}).length
    ? `<code>${esc(Object.entries(it.params).map(([k, v]) => `${k} ${v}`).join(", "))}</code>` : DASH;
  const risk = it.risk || {};
  const kv = [
    ["Timeframe", esc(it.timeframe || DASH)],
    ["Markets", esc((it.markets || []).join(", ") || DASH)],
    ["Price source", esc(it.source || DASH) + (it.data_pinned ? " (pinned in strategy.md)" : "")],
    ...((it.inputs || []).length ? [["Inputs", `<code>${esc(it.inputs.map(x => x.name).join(", "))}</code>`]] : []),
    ["Params", params],
    ["Risk", `<code>${esc(`risk_per_trade_pct ${risk.risk_per_trade_pct}, max_leverage ${risk.max_leverage}, allow_short ${risk.allow_short}`)}</code>`],
    // its extra exits and, beside them, the default take-profit rule it trades with (exits.target_rule)
    ...(((it.exits || []).length || it.take_profit)
      ? [["Exits", [...(it.exits || []), ...(it.take_profit ? [it.take_profit] : [])].map(esc).join("<br>")]] : []),
    ["Signal", `<code>${esc(it.signal_path || "")}</code>${it.built ? "" : " <span class=\"dnote\">(not written yet)</span>"}`],
  ];
  return `<details class="dcard agents"><summary><span class="eyebrow">For agents</span>
      <span class="dnote">The full strategy.md your agent reads, its settings, and where its code lives.</span></summary>
    <div class="dbody">
      <dl class="kv">${kv.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl>
      ${it.article ? `<div class="art">${mdHTML(it.article)}</div>` : `<p class="dnote">No prose in strategy.md.</p>`}
    </div></details>`;
}

// a real-money-on-auto warning above the fold: when any of this strategy's live lines is set to Auto on
// a real-money account, orders go in without asking. The line says so and where the mode is changed.
function realMoneyAutoBanner(it){
  const cs = conns(), hits = [];
  (it.deployments || []).forEach(d => (d.live || []).forEach(l => {
    if ((l.approval || "") !== "auto") return;
    const c = cs.find(x => x.name === l.venue), tag = c ? stakesTag(c) : null;
    if (tag && tag.cls === "t-real") hits.push(c ? accountLabel(c) : l.venue);
  }));
  if (!hits.length) return "";
  const where = [...new Set(hits)].join(", ");
  return `<div class="guard" role="alert" style="border-color:var(--down)"><div>
    <b>Trading real money on Auto.</b> This strategy places orders without asking on ${esc(where)}.
    Change its mode on its <a class="link" href="#desk/3">live controls</a>, where Auto always asks you to confirm.
    </div></div>`;
}
/* The market the sceptic card speaks about: the one asked for, else one that trades live, else one on
   paper, else the market of the recorded run, else the first the strategy has. Only a market the server
   lists: the address may hold anything, and the card puts it into a message the user copies. */
function scepticSymbol(it){ return runMarket(it, it.sceptic || []); }
/* The market a card about one market opens on: the one in the address, else where it runs, else that of its test. */
function runMarket(it, known = it.late_entry_markets || []){
  const deps = it.deployments || [], dep = deps.find(d => (d.live || []).length) || deps[0];
  return [STRAT.symbol, dep && dep.symbol, ((it.run && it.run.symbols) || [])[0]].map(x => String(x || "").toUpperCase())
    .find(x => known.includes(x)) || known[0] || "";
}
export function strategyHTML(it){
  // the Back button is cut: the browser Back, and every strategy-name link, already navigate; a button
  // that only does what Back does was clutter at the top of the page.
  return `<div class="ldetail det">
    ${realMoneyAutoBanner(it)}
    ${aiCodeNotice(it.name, it.auto_code, {desc: it.description})}
    ${hero(it)}
    ${newsDetailCard((D.stages || []).find(s => s.strategy === it.name))}
    ${whereItRuns(it)}
    ${leadTimeCard(it)}
    ${backtestCard(it)}
    ${aeCard(it)}
    ${leCard(it, runMarket(it))}
    ${caseAgainstCard(it)}
    ${planCard(it)}
    ${svCard(it, scepticSymbol(it))}
    ${sbStrategyCard(it)}
    ${howItTrades(it)}
    ${activityCard(it)}
    ${forAgents(it)}</div>`;
}

/** Words typed on the page are already in their box: take them as drawn, so the next paint does not
    replace the box under the cursor. */
export function strategyTyped(){
  const el = $("#strategy");
  if (el && STRAT.data) el._h = strategyHTML(STRAT.data);
}

export function paintStrategy(force){
  const el = $("#strategy");
  if (!el) return;
  if (!STRAT.data && !STRAT.err && !STRAT.busy) stratLoad();
  const html = STRAT.err
    ? `<div class="ldetail det"><div><button class="dbtn" data-stratback="1">← Back</button></div>
        <div class="dcard"><div class="dempty">${STRAT.errStatus === 404
          ? `No strategy called <b>${esc(STRAT.name)}</b> was found. It may have been renamed or removed.<br>
            <span class="dnote">Pick one from the Desk, or ask your agent to write it.</span>`
          : `Could not read it: ${esc(STRAT.err)}<br>
            <span class="dnote">The dashboard is still running; this is the server not answering.
            Nothing has been changed.</span>`}</div></div></div>`
    : !STRAT.data ? `<div class="ldetail det"><div class="dcard"><div class="dempty">Opening…</div></div></div>`
    : strategyHTML(STRAT.data);
  if (force) el._h = null;
  setHTML(el, html);
}

document.addEventListener("click", e => {
  const t = e.target.closest("[data-stratback]");
  if (!t) return;
  if (history.length > 1) history.back();
  else location.hash = "#desk/1";
});
document.addEventListener("click", async e => {
  const t = e.target.closest("[data-planans]");
  if (!t || PLAN.busy) return;
  PLAN.busy = true; PLAN.err = ""; paintStrategy();
  try { await post("/api/test-plan/answer", {plan: t.dataset.plan, answer: t.dataset.planans}); }
  catch (err){ PLAN.err = err.message; }
  PLAN.busy = false; stratLoad();
});
