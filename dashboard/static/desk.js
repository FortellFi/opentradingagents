/** The Desk: four steps, and the strip is the only way between them. */
import {$, DASH, esc, fmtPct, isNum, pct1, setHTML} from "./util.js";
import {getJSON, post, writeHash} from "./app.js";
import {feedHTML} from "./feed.js";
import {L, famWord} from "./library.js";
import {loadState} from "./live.js";
import {S, ago, fmtClock, fmtDT, fmtP, fmtUsd, fmtUsdS, itip} from "./state.js";
import {EXP_TAG, accountLabel, askConfirm, conns, exName, liveStateWord, markHTML, paperVsLive, positions, priceFeed, stakesTag, trading, tsMs, venueOf} from "./trading.js";
import {DET, closeDetail, detailHTML, detailLoad, openDetail} from "./detail.js";

/* ── the Desk ───────────────────────────────────────────────────────────────
   Four steps: Describe, Backtest, Paper, Live. Inside the Desk the strip is the
   only navigation, so a step is never reachable except by choosing it there.

   Every plain word is the label and the jargon is a quiet sub-label with a hover,
   never the other way round: a row says "Worst drop", not "max drawdown". At most
   four things per row; a fifth goes behind an expand. One primary action per step,
   the same button on every row of it.                                        */
export const D = {step: 0, stages: null, runs: null, paper: null, deps: null, flash: "",
           cmp: {strategy: null, a: null, b: null}, busy: false, msg: null, focus: null};
// One place for anything the Desk needs to say back, shown above the strip. The rest of the
// page reports per-item errors in the item; a step-wide action has no item to report in.
/* "Open <strategy>" from the feed, a position or an alert. There is no page per strategy any
   more, so it lands on the step that strategy is on, with its row scrolled to and marked:
   live if it trades real money anywhere, paper if it runs there, otherwise its backtest. */
/* A strategy's name always opens the strategy's own page - its rules, illustration, where it
   runs, backtest and the full text - in every step; a row opens that step's own screen (e.g.
   the paper track). The optional symbol highlights one market on that page. */
export function stratHref(strategy, symbol){
  return `#strategy/${encodeURIComponent(strategy)}`
    + (symbol ? `/${encodeURIComponent(symbol)}` : "");
}
export function openStrategy(id){
  const at = String(id || "").lastIndexOf(":");
  const strategy = at > 0 ? id.slice(0, at) : String(id || ""), symbol = at > 0 ? id.slice(at + 1) : "";
  D.focus = {strategy, symbol, pick: true};
  D.msg = null;
  S.view = "desk";
  pickStep();
}
// Which step a strategy is on is only known once paper and deployments have loaded, which
// on a cold start takes a while; until then the step is left alone and chosen when they land.
function pickStep(){
  const f = D.focus;
  if (!f || !f.pick || (D.paper === null && D.deps === null)) return false;
  const dep = (D.deps || []).find(d => d.strategy === f.strategy && d.symbol === f.symbol);
  const paper = (D.paper || []).some(t => t.strategy === f.strategy && t.symbol === f.symbol);
  D.step = dep && (dep.trading_on || []).length ? 3 : paper || dep ? 2 : 1;
  f.pick = false;
  return true;
}
function focusRow(el){
  if (!D.focus) return;
  if (D.focus.pick){
    if (pickStep()){ writeHash(); paintDesk(true); }
    return;
  }
  const {strategy, symbol} = D.focus;
  const rows = [...el.querySelectorAll("[data-row]")];
  const row = rows.find(r => r.dataset.row === `${strategy}|${symbol}`)
           || rows.find(r => r.dataset.row.split("|")[0] === strategy);
  if (!row && (D.stages === null || D.paper === null)) return;   // still loading: next paint
  D.focus = null;
  if (!row) return;
  row.classList.add("hl");
  row.scrollIntoView({block: "center", behavior: "smooth"});
  setTimeout(() => row.classList.remove("hl"), 2400);
}

/* The server says "not yet" with a 409 instead of an error. That is a question, not a failure:
   say what is missing and let the person decide. Nothing here weakens the check: the same
   choice is what the command line's --anyway is. */
export function missingWords(m){
  m = m || {};
  const part = (n, w) => n > 0 ? `${n} more ${w}${n === 1 ? "" : "s"}` : "";
  return [part(m.days, "day"), part(m.trades, "trade")].filter(Boolean).join(" and ");
}
export function askNotReady(err, what, trade){
  const d = err && err.data;
  if (!d || !d.not_ready) return false;
  const c = conns().find(x => x.name === what.venue), need = missingWords(d.missing);
  askConfirm({title: "Not ready for real money yet", danger: !c || c.testnet !== true,
    ok: "Trade it anyway", cancel: "Not yet",
    body: `<p><b>${esc(what.strategy)}</b> on ${esc(what.symbol)} has not finished its practice run${need ? `: it needs ${esc(need)}` : ""}.
      Until then there is little to say it works on anything but luck.</p>
      <p>If you trade it now, it can lose real money. Claude will still ask you before each order.</p>`,
    onOk: trade});
  return true;
}
// Switch an exchange on for a strategy. A strategy that is not ready asks first, and only a
// yes sends it again with anyway; a no leaves the switch off. True means "asked, nothing yet".
async function tradeLive(strategy, symbol, venue, anyway){
  try {
    await post("/api/promote", {strategy, symbol, to: "live", venue, approval: "ask", ...(anyway ? {anyway: true} : {})});
  } catch (err){
    const again = async () => {
      try { await tradeLive(strategy, symbol, venue, true); await deskLoad(); await loadState(); }
      catch (e){ deskSay(e.message, true); }
    };
    if (!anyway && askNotReady(err, {strategy, symbol, venue}, again)) return true;
    throw err;
  }
  return false;
}
export function deskSay(text, bad){ D.msg = text ? {text, bad: !!bad} : null; paintDesk(true); }
export const STEP_NAMES = [["Describe", "Tell Claude your idea"], ["Backtest", "Tested against past data"],
                    ["Paper", "Pretend money, real prices"], ["Live", "Real money, your say-so"]];
export const RULE_ROWS = [
  ["sharpe_min", "Steadiness", "at least", "Sharpe ratio - how smooth the gains were, not just how big", 0.1, ""],
  ["max_drawdown_pct", "Worst drop", "no more than", "max drawdown - the biggest fall from a high point before recovering", 1, "%"],
  ["trades_min", "Trades tested", "at least", "trade count - too few and a pass could be luck", 10, ""],
  ["profit_factor_min", "Wins outweigh losses", "by at least", "profit factor - total won divided by total lost", 0.1, "x"],
];
export const CMP_ROWS = [["return_pct", "Would have made", "return"], ["sharpe", "Steadiness", "Sharpe ratio"],
                  ["max_drawdown_pct", "Worst drop", "max drawdown"], ["trades", "Trades tested", ""],
                  ["profit_factor", "Wins outweigh losses by", "profit factor"]];

export async function deskLoad(){
  try {
    const [stages, runs, paper, deps] = await Promise.all(
      ["/api/stages", "/api/runs", "/api/paper", "/api/deployments"].map(getJSON));
    D.stages = stages.stages; D.runs = runs; D.paper = paper.paper; D.deps = deps.deployments;
    if (!D.teaser) D.teaser = (await getJSON("/api/library?limit=3").catch(() => ({items: []}))).items || [];
  } catch (e){ D.error = e.message; }
  if (!D.error && D.stages === null) D.stages = [];   // answered, and genuinely nothing there
  paintDesk(true);
}

/** True only once the Desk knows. Until the first load lands, D.stages is null -- which is
 *  "not known yet", not "nothing here". Treating the two the same showed the empty-desk hero
 *  and locked the later steps for as long as the endpoints took, which on a cold start is
 *  long enough to read as "none of my strategies are here any more". */
const deskKnown = () => D.stages !== null;
const deskEmpty = () => deskKnown() && !D.stages.some(x => x.runs > 0 || x.stage !== "describe");

/** Shown instead of the steps when the Desk could not be read. Without it a server that
 *  stopped answering looks exactly like a desk with nothing on it, and the user is invited
 *  to describe their first strategy. */
export function deskErrorHTML(){
  if (!D.error) return "";
  return `<div class="dcard"><div class="dempty">Could not read the Desk: ${esc(D.error)}<br>
    <span class="dnote">The dashboard is still running; this is the server not answering.
    Nothing has been changed.</span></div></div>`;
}

export function deskStrip(){
  const n = (D.stages || []).filter(s => s.runs > 0 || s.stage !== "describe");
  const counts = [null, n.length || null,
                  (D.paper || []).length || null,
                  (D.deps || []).filter(d => (d.trading_on || []).length).length || null];
  const empty = deskEmpty();
  return `<div class="journey" role="tablist">${STEP_NAMES.map(([name, sub], i) =>
    `<button class="jstep ${i === D.step ? "" : empty && i > 0 ? "locked" : "done"}"
       role="tab" data-step="${i}" aria-current="${i === D.step}">
       <b>${i + 1} · ${esc(name)}</b><small>${esc(sub)}</small>
       ${counts[i] != null ? `<span class="cnt">${counts[i]}</span>` : ""}</button>`).join("")}</div>`;
}

/* ── step 1 ── nothing here costs anything, and the page says so first ── */
export const PROMPTS = ["Fade the opening gap on SPY", "Buy RSI dips while the trend is up on BTC",
                 "Long the week's top 5 gainers, short the losers",
                 "Trade the first break out of a quiet range"];
export function heroHTML(){
  return `<div class="hero">
    <div><h1>Let's find your first strategy.</h1>
      <p>Describe a trading idea in plain English. Claude writes the rules, tests them against
        history, and shows you whether it would have worked - before any money is involved.</p></div>
    <div class="row"><span class="dnote">Say it in the Claude chat - or start from one of these</span></div>
    <div class="prompts">${PROMPTS.map(t => `<button class="prompt" data-libask="${esc(t)}">${esc(t)}</button>`).join("")}</div>
  </div>`;
}
/* ── step 1's Claude panel: what Claude actually did recently ──
   Read from the trade journal (trades.jsonl) in the trading snapshot the page already holds,
   filtered to the entries Claude made (source "claude"). No new polling and no venue calls:
   it redraws from the same snapshot, so an action Claude takes shows up on the next state
   push. Only events that record who made them appear here; today that is trade_settings
   (activate / ask-first / off), the kill switch, and limit changes. */
export const CLAUDE_ACTIONS = 7;
const LIMIT_WORDS = {max_total_loss_usd: "loss floor", max_position_usd: "position cap",
                     max_leverage: "max leverage", max_open_positions: "open-position cap",
                     max_daily_loss_usd: "daily loss floor"};
function limitPhrase(k, v){
  const w = LIMIT_WORDS[k] || String(k).replace(/_usd$/, "").replace(/_/g, " ");
  const val = /_usd$/.test(k) && isNum(v) ? fmtUsd(v, Number.isInteger(v) ? 0 : 2) : esc(String(v));
  return `Set the ${w} to ${val}`;
}
/** One plain-words line for a journal entry Claude made. The strategy, where there is one,
    rides along as a quiet tag; the symbol is in the sentence itself. */
export function claudeLine(e){
  const sym = e.symbol ? ` ${esc(e.symbol)}` : "";
  const strat = e.strategy ? ` <span class="ca-s">${esc(e.strategy)}</span>` : "";
  if (e.event === "trade_settings"){
    const verb = e.mode === "auto" ? `Switched${sym} to auto`
      : e.mode === "ask" ? `Set${sym} to ask-first`
      : `Stopped watching${sym}`;
    return verb + strat;
  }
  if (e.event === "kill_switch")
    return e.on ? "Turned the kill switch on - stopped everything" : "Turned the kill switch off";
  if (e.event === "limits_set"){
    const parts = Object.entries(e.changed || {}).map(([k, v]) => limitPhrase(k, v));
    return parts.length ? parts.join("; ") : "Set the hard limits";
  }
  return esc(String(e.event || "Made a change").replace(/_/g, " ")) + sym + strat;
}
export function claudePanel(){
  const journal = (S.data && S.data.trading && S.data.trading.journal) || [];
  const acts = journal.filter(e => e && e.source === "claude").slice(0, CLAUDE_ACTIONS);
  // kept from before: the point that Claude reads the page's state on its next turn
  const note = `<p class="dnote ca-note">Anything you change here, Claude sees on its next
    turn - the rules, your profile, what is running.</p>`;
  if (!acts.length)
    return `<div class="dbody cwait">
      <p class="dnote">Waiting for you in the chat. Nothing yet - ask Claude to set something
        up, and what it changes shows up here.</p>${note}</div>`;
  const rows = acts.map(e => `<li class="ca-row">
    <span class="ca-when">${esc(ago((e.at || 0) * 1000))}</span>
    <span class="ca-what">${claudeLine(e)}</span></li>`).join("");
  return `<div class="dbody ca-body"><ul class="ca-list">${rows}</ul>${note}</div>`;
}
export function stepDescribe(){
  const teaser = (D.teaser || []).slice(0, 3);
  const empty = deskEmpty();
  return `<p class="lead"><b>Step 1 · Describe.</b> Tell Claude your idea, in your own words -
    in the Claude chat, not here. No money is involved.</p>
  ${empty ? heroHTML() : ""}
  <div class="steps3">
    <div><b>You say it</b>"Buy when it dips in an uptrend, sell when it recovers." Plain words are enough.</div>
    <div><b>Claude writes and tests it</b>It turns that into rules and checks them against years of past data. You see pass or fail in step 2.</div>
    <div><b>Then it runs on pretend money</b>If it passes, press "Try it on paper" and it runs on today's prices with pretend money - step 3. Real money is step 4, and only you can switch that on.</div>
  </div>
  <div class="g2">
    <div class="dcard">
      <div class="dhead"><h2>Ideas to start from</h2>
        <button class="dbtn" data-view="library">See the whole library</button></div>
      <div class="dbody">
        ${teaser.length ? `<div class="libteaser">${teaser.map(t => `
          <button class="lc" data-libteaser="${esc(t.slug)}">
            ${t.image ? `<div class="th"><img src="${esc(t.image)}" alt="" loading="lazy" onerror="this.closest('.thumb,.th,.lheromedia')?.classList.add('imgfail');this.remove()"></div>` : ""}
            <div class="cardin"><div class="m">${esc(famWord(t.family))}</div><h4>${esc(t.name)}</h4></div>
          </button>`).join("")}</div>
          <p class="dnote" style="margin-top:12px">Click one to see what it does and the
            exact sentence to hand Claude.</p>`
        : D.teaser ? `<p class="dnote">The library could not be read. It ships with this
            repository, so if this persists the install is incomplete.</p>`
          : `<p class="dnote">Loading the library…</p>`}
      </div>
    </div>
    <div class="dcard claudecard">
      <div class="dhead"><h2>Claude</h2><span class="dtag">recent actions</span></div>
      ${claudePanel()}
    </div>
  </div>`;
}

/* ── step 2 ── the verdict, the rules that decided it, and what changed ── */
/* The four numbers your rules judge, plus the return that is the point of the thing. A
   number under its own label is read at a glance; the same figures inside a sentence have
   to be parsed. The rule each one answers to is how a cell knows to mark itself failed,
   and the sentence verdict() wrote for it becomes that cell's tooltip - so the plain-words
   reason is still one hover away and still identical to what Claude says in the chat. */
/** Every backtest and every paper track runs the same practice account, so a dollar on one
    row means a dollar on another, and the step's lead line says so once. */
export const PRACTICE_USD = 10000;

export const BT_STATS = [
  // dollars, not percent: "made $1,262" is read; "+12.6%" has to be converted first
  ["return_pct", "return", null,
   m => isNum(m.net_pnl) ? fmtUsdS(m.net_pnl, 0) : isNum(m.return_pct) ? fmtUsdS(PRACTICE_USD * m.return_pct / 100, 0) : DASH,
   m => `What the practice account made or lost, on ${fmtUsd(PRACTICE_USD, 0)} to start, after the fees and slippage named on the left.${isNum(m.return_pct) ? ` That is ${fmtPct(m.return_pct, 1)}.` : ""}`,
   m => isNum(m.final_equity) ? `on ${fmtUsd(PRACTICE_USD, 0)}, ended at ${fmtUsd(m.final_equity, 0)}` : ""],
  ["sharpe", "steadiness", "sharpe_min", m => isNum(m.sharpe) ? m.sharpe.toFixed(2) : DASH,
   "Sharpe ratio: the return measured against how much it lurched about on the way there. Two strategies can end at the same number, and the steadier one is the one you could actually have held. 1 is a reasonable ride; below 0 it lost money and was bumpy about it.",
   m => m.rules ? `you asked for ${m.rules.sharpe_min}` : ""],
  ["max_drawdown_pct", "worst drop", "max_drawdown_pct", m => pct1(m.max_drawdown_pct),
   "Max drawdown: the deepest fall from a peak to the low that followed before it recovered. The worst stretch you would have had to sit through without giving up. Kept as a percentage because a drop only means anything next to what it dropped from.",
   m => m.rules ? `your limit is ${m.rules.max_drawdown_pct}%` : ""],
  ["trades", "trades", "trades_min", m => isNum(m.trades) ? String(m.trades) : DASH,
   "How many round trips the test took. A handful of trades can look brilliant by luck; the more there are, the more the other numbers mean.",
   m => wonLost(m.all_trades) || (m.rules ? `you asked for at least ${m.rules.trades_min}` : "")],
  ["profit_factor", "win / loss", "profit_factor_min",
   m => isNum(m.profit_factor) ? m.profit_factor.toFixed(2) + "x" : "no losses",
   "Profit factor: every dollar the wins made, divided by every dollar the losses cost. Above 1 means the wins were bigger; 2x means twice as much won as lost.",
   m => wonAgainst(m.all_trades)],
];

/** "33 won, 28 lost" and "$4,197 won against $2,935 lost" - the two sentences the win/loss
 *  numbers hide. Both are read off the trades, so they are empty for a run made before the
 *  trades were kept rather than guessed at from the totals. */
export function wonLost(trades){
  if (!Array.isArray(trades) || !trades.length) return "";
  const w = trades.filter(t => t.pnl > 0).length;
  return `${w} won, ${trades.length - w} lost`;
}
export function wonAgainst(trades){
  if (!Array.isArray(trades) || !trades.length) return "";
  const w = trades.filter(t => t.pnl > 0).reduce((a, t) => a + t.pnl, 0);
  const l = -trades.filter(t => t.pnl <= 0).reduce((a, t) => a + t.pnl, 0);
  return `${fmtUsd(w, 0)} won against ${fmtUsd(l, 0)} lost`;
}

/* One strip, two steps. Step 3 keeps step 2's first four labels so paper can be read against
   the backtest column by column - that comparison is the only reason paper exists as a
   control, and a sentence makes it impossible. */
export function statStrip(cells, m, missed, says, big){
  return `<div class="btstats${big ? " big" : ""}">${cells.map(([key, label, rule, fmt, means, small]) => {
    const i = rule ? (missed || []).indexOf(rule) : -1;
    const why = i >= 0 ? (says || [])[i] : "";
    const v = fmt(m);
    const tone = v === DASH ? "" : key === "return_pct" ? (m.net_pnl >= 0 || m.return_pct >= 0 ? "up" : "down")
      : i >= 0 ? "down" : "";
    const tip = typeof means === "function" ? means(m) : means;
    // the label always says what the number is; the value, when it missed a rule, says why
    // the sub-line is the detail page's: a row has no room for it, and the same five cells
    // serve both, so it is asked for rather than always drawn
    const sub = big && small ? (typeof small === "function" ? small(m) : small) : "";
    return `<div class="btstat${i >= 0 ? " miss" : ""}">
      <b class="${tone}${why ? " jar" : ""}"${why ? ` data-tip="${esc(why)}"` : ""}>${v}</b>
      <span class="jar" data-tip="${esc(tip)}">${label}</span>
      ${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
  }).join("")}</div>`;
}

export function btStats(s){
  const r = s.latest_run;
  if (!r) return `<span class="dnote">Not tested yet. Ask Claude to backtest it.</span>`;
  return statStrip(BT_STATS, r.metrics || {}, r.missed, r.says);
}

/* What the last run was tested on, so "passed" is never read as passing on every market
   the idea lists, and a result tested with no costs says so beside the number. */
export function testedOn(s){
  const r = s.latest_run;
  if (!r || !(r.symbols || []).filter(Boolean).length)
    return `trades ${esc((s.markets || []).join(", "))} · ${esc(s.timeframe || "")}`;
  const c = r.costs || {}, fee = +c.fee_bps || 0, slip = +c.slippage_bps || 0;
  const costs = fee || slip ? `fees ${fee} bps + slippage ${slip} bps` : "no fees or slippage";
  return `tested on ${esc(r.symbols.filter(Boolean).join(", "))} · ${esc(r.timeframe || s.timeframe || "")} · ${costs}`;
}

/* The market "Try it on paper" sends: the one the backtest passed on, when it tested one. */
export function paperSymbol(s){
  const tested = ((s.latest_run || {}).symbols || []).filter(Boolean);
  const single = !s.universe || s.universe === "single";
  return single && tested.length === 1 ? tested[0] : (s.markets || [])[0];
}

export function stepBacktest(){
  const rows = (D.stages || []).filter(s => s.runs > 0);
  const order = {live: 0, paper: 1, backtest: 2, describe: 3};
  rows.sort((a, b) => order[a.stage] - order[b.stage] || a.strategy.localeCompare(b.strategy));
  const body = rows.map(s => {
    const r = s.latest_run, pass = r && r.verdict === "pass";
    const tag = !r ? `<span class="dtag">not tested</span>`
      : pass ? `<span class="dtag good">passed</span>` : `<span class="dtag bad">failed</span>`;
    const btn = s.stage === "live" ? `<button class="dbtn done">Trading real money</button>`
      : s.stage === "paper" ? `<button class="dbtn done">On paper · step 3</button>`
      : pass ? `<button class="dbtn primary" data-topaper="${esc(s.strategy)}">Try it on paper</button>`
      : `<button class="dbtn" disabled>Try it on paper</button>`;
    return `<div class="row2 open" data-row="${esc(s.strategy)}" data-detopen="bt|${esc(s.strategy)}">
      <div class="nm"><div class="nmtop"><a class="rowopen stratlink" href="${stratHref(s.strategy)}"
          title="Open the ${esc(s.strategy)} strategy page">${esc(s.strategy)}<span class="mxgo" aria-hidden="true">→</span></a>${tag}</div>
        <div class="dnote">${testedOn(s)}</div></div>
      <div class="say">${btStats(s)}</div><div class="act">${btn}</div></div>`;
  }).join("");
  return `<p class="lead"><b>Step 2 · Backtest.</b> Claude tested your idea against past data, as if
    you had traded it back then on a ${fmtUsd(PRACTICE_USD, 0)} practice account. Nothing is
    bought or sold; no money is involved.</p>
  ${rows.length ? `<div class="dcard">${body}<div class="dbody" style="border-top:1px solid var(--line)">
      <p class="dnote">"Passed" means the test cleared your rules. A strategy that passed and moved
      on keeps its row here, so ideas do not vanish the moment they work.</p></div></div>`
    : `<div class="dcard"><div class="dempty">Nothing here yet.<br>Describe an idea in step 1 -
       Claude tests it and the result shows up here.</div></div>`}
  <div class="g2"><div>${cmpCard()}</div><div>${rulesCard()}</div></div>`;
}

export function rulesCard(){
  const r = (D.runs && D.runs.rules) || {};
  const chosen = D.runs && D.runs.rules_chosen_by_you;
  return `<div class="dcard"><div class="dhead"><h2>Your pass rules</h2>
      ${chosen ? "" : `<span class="dtag warn">still the shipped numbers</span>`}</div>
    <div class="dbody" style="padding-bottom:6px"><p class="dnote">These are your rules, not
      ours. Change one and every strategy is judged again - rows below flip between passed
      and failed as you move it.</p></div>
    ${RULE_ROWS.map(([k, label, pre, tip, step, unit]) => `<div class="crit2">
        <div class="l">${esc(label)} - ${esc(pre)} <b>${esc(String(r[k]))}${esc(unit)}</b>
          <small><span class="jar" data-tip="${esc(tip)}">${esc(tip.split(" - ")[0])}</span></small></div>
        <div class="critval"><input type="number" data-rule="${k}" value="${esc(String(r[k]))}"
          step="${step}" min="0" aria-label="${esc(label)}">${esc(unit)}</div></div>`).join("")}
    ${D.flash ? `<div class="flash">${D.flash}</div>` : ""}
    <div class="dbody" style="border-top:1px solid var(--line)"><p class="dnote">Asked during
      setup and kept with your profile, so Claude uses the same four.</p></div></div>`;
}

/* ── compare two tries: the diff is the product, the curves are decoration ── */
/* Two equity curves on the same axes: same window, same start, so the only difference is
   the rules listed beside them. */
export function eqSVG(series, h = 170){
  const all = series.flatMap(x => x.v);
  if (all.length < 2) return "";
  const W = 820, pad = {l: 52, r: 10, t: 8, b: 18};
  let mn = Math.min(...all), mx = Math.max(...all);
  const room = (mx - mn) * 0.06 || 1;
  mn -= room; mx += room;
  const n = Math.max(...series.map(x => x.v.length));
  const X = i => pad.l + i / (n - 1) * (W - pad.l - pad.r);
  const Y = v => pad.t + (1 - (v - mn) / (mx - mn)) * (h - pad.t - pad.b);
  const ticks = [mn + room, (mn + mx) / 2, mx - room];
  return `<svg class="chart" viewBox="0 0 ${W} ${h}" preserveAspectRatio="none"
      style="height:${h}px;width:100%;display:block">
    ${ticks.map(t => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${Y(t)}" y2="${Y(t)}" stroke="var(--line)"/>
      <text x="${pad.l - 6}" y="${Y(t) + 3}" text-anchor="end">$${Math.round(t / 1000)}k</text>`).join("")}
    ${series.map(x => `<path d="${x.v.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1)).join(" ")}"
      fill="none" stroke="${x.c}" stroke-width="${x.w || 1.8}" ${x.dash ? 'stroke-dasharray="4 3"' : ""}
      vector-effect="non-scaling-stroke" stroke-linejoin="round"/>`).join("")}
    ${series.map(x => `<circle cx="${X(x.v.length - 1)}" cy="${Y(x.v[x.v.length - 1])}" r="3"
      fill="${x.c}" stroke="var(--surface)" stroke-width="1.5"/>`).join("")}
  </svg>`;
}
export const curveOf = r => (r.equity_curve || []).map(p => p[1]);

export function cmpCard(){
  const all = (D.runs && D.runs.runs) || [];
  const byStrategy = {};
  all.forEach(r => (byStrategy[r.strategy] = byStrategy[r.strategy] || []).push(r));
  const names = Object.keys(byStrategy).filter(n => byStrategy[n].length > 1).sort();
  if (!names.length) return `<div class="dcard"><div class="dhead"><h2>Compare two tries</h2></div>
    <div class="dempty">Once Claude has tried a strategy twice, the two tries can be compared
    here - and what it changed between them is the part worth reading.</div></div>`;
  if (!names.includes(D.cmp.strategy)) D.cmp = {strategy: names[0], a: null, b: null};
  const runs = byStrategy[D.cmp.strategy].slice().sort((x, y) => x.n - y.n);
  const ns = runs.map(r => r.n);
  if (!ns.includes(D.cmp.a)) D.cmp.a = ns[ns.length - 2];
  if (!ns.includes(D.cmp.b) || D.cmp.b === D.cmp.a) D.cmp.b = ns[ns.length - 1];
  const A = runs.find(r => r.n === D.cmp.a), B = runs.find(r => r.n === D.cmp.b);
  const lo = Math.min(D.cmp.a, D.cmp.b), hi = Math.max(D.cmp.a, D.cmp.b);
  const changed = runs.filter(r => r.n > lo && r.n <= hi)
                      .flatMap(r => r.changed_from_previous || []);
  const opt = sel => runs.map(r => `<option value="${r.n}" ${r.n === sel ? "selected" : ""}>Try #${r.n} · ${r.verdict === "pass" ? "passed" : "failed"}</option>`).join("");
  const better = k => {
    const a = (A.metrics || {})[k], b = (B.metrics || {})[k];
    if (!isNum(a) || !isNum(b) || a === b) return "";
    const lowerIsBetter = k === "max_drawdown_pct";
    return (lowerIsBetter ? a < b : a > b) ? "a" : "b";
  };
  const cell = (r, k) => {
    const v = (r.metrics || {})[k];
    if (!isNum(v)) return DASH;
    return k === "trades" ? String(v) : k === "return_pct" || k === "max_drawdown_pct" ? pct1(v) : v.toFixed(2);
  };
  return `<div class="dcard"><div class="dhead"><h2>Compare two tries</h2>
      <span class="dnote">what Claude changed, and what it did</span></div>
    <div class="pick">
      <select data-cmp="strategy">${names.map(n => `<option ${n === D.cmp.strategy ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>
      <span class="swatch" style="background:var(--ink-3)"></span>
      <select data-cmp="a">${opt(D.cmp.a)}</select><span class="dnote">vs</span>
      <span class="swatch" style="background:var(--claude)"></span>
      <select data-cmp="b">${opt(D.cmp.b)}</select></div>
    <div class="g2" style="gap:0">
    <div class="dbody">
      ${eqSVG([{v: curveOf(A), c: "var(--ink-3)", w: 1.5, dash: true},
               {v: curveOf(B), c: "var(--claude)"}])
        || `<p class="dnote">These two tries were run before curves were kept. Re-run the
             strategy and the next comparison draws them.</p>`}
      <p class="dnote" style="margin-top:6px">Same past data, same window, same start. The only
        difference is the rules listed beside it.</p>
    </div>
    <div class="dbody" style="border-left:1px solid var(--line)">
      <div style="font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--ink-3);margin-bottom:8px">What Claude changed, try #${lo} → #${hi}</div>
      ${changed.length ? `<div class="chg">${changed.map(c => `<div><b>→</b><span>${esc(c)}</span></div>`).join("")}</div>`
        : `<p class="dnote">Claude did not record what it changed between these two. It writes
           that down when it re-runs a strategy; without it, two numbers are just two numbers.</p>`}
    </div></div>
    <div class="dbody" style="border-top:1px solid var(--line)"><div class="cmpkv">
      <span></span><span class="n dnote">Try #${D.cmp.a}</span><span class="n dnote">Try #${D.cmp.b}</span>
      ${CMP_ROWS.map(([k, label, sub]) => { const w = better(k); return `<span class="lab">${esc(label)}${sub ? `<small>${esc(sub)}</small>` : ""}</span>
        <span class="n ${w === "a" ? "best" : ""}">${cell(A, k)}</span>
        <span class="n ${w === "b" ? "best" : ""}">${cell(B, k)}</span>`; }).join("")}
    </div><p class="dnote" style="margin-top:9px">Green is the better of the two.</p></div></div>`;
}

/* ── step 3 ── paper never stops, so a live strategy keeps its row here ── */
/* Step 3's strip. The first four cells are step 2's, label for label, so paper reads against
   the backtest column by column - that comparison is the only reason paper exists as a
   control group. The fifth is paper's alone: what it is holding at this second, which lives
   in the live state rather than the track, so a row that has closed nothing yet can still
   show it is in a position. */
export const PAPER_STATS = [
  ["return_pct", "return", null,
   t => t.metrics && isNum(t.metrics.net_pnl) ? fmtUsdS(t.metrics.net_pnl, 0) : DASH,
   t => `What the practice account has made or lost since this went on paper, on ${fmtUsd(PRACTICE_USD, 0)} to start.${
     t.metrics && isNum(t.metrics.return_pct) ? ` That is ${fmtPct(t.metrics.return_pct, 1)}.` : " Too early to say."}`,
   t => t.metrics && isNum(t.metrics.final_equity)
     ? `on ${fmtUsd(PRACTICE_USD, 0)}, now ${fmtUsd(t.metrics.final_equity, 0)}` : "too early to say"],
  ["sharpe", "steadiness", null,
   t => t.metrics && isNum(t.metrics.sharpe) ? t.metrics.sharpe.toFixed(2) : DASH,
   "Sharpe ratio: the return measured against how much it lurched about getting there. The same number step 2 shows, measured the same way, so the two can be compared.",
   t => t.metrics ? "the same measure as step 2" : "too early to say"],
  ["max_drawdown_pct", "worst drop", null,
   t => t.metrics && isNum(t.metrics.max_drawdown_pct) ? pct1(t.metrics.max_drawdown_pct) : DASH,
   "The deepest fall from a peak since this went on paper. Worse than the backtest's means the live-money version would have been harder to hold than the test suggested.",
   t => t.metrics && isNum(t.metrics.max_drawdown_pct)
     ? `about ${fmtUsd(PRACTICE_USD * t.metrics.max_drawdown_pct / 100, 0)} down from a high` : "too early to say"],
  ["trades", "trades", null, t => isNum(t.trades) ? String(t.trades) : DASH,
   t => t.last_trade
     ? `Round trips closed since this went on paper. The last one closed ${ago(t.last_trade.exit_ts)}: ${t.last_trade.side}, ${fmtUsdS(t.last_trade.pnl, 2)}, ended on ${t.last_trade.exit_reason}.`
     : isNum(t.trades)
       ? "Round trips closed since this went on paper. Nothing has closed yet - a position still open is in the cell beside this one."
       : "Not counted yet: the engine needs a longer window before it can be run over this run at all, so there is no number to show rather than a zero.",
   t => wonLost(t.closed) || (isNum(t.trades) ? "" : "not counted yet")],
  ["position", "holding", null, t => posValue(t), t => posTip(t), t => posSmall(t)],
];
/** The sub-line under HOLDING: what the open trade is doing, or why there is no trade. */
export function posSmall(t){
  const r = liveRow(t), o = r && r.open_trade;
  if (!r) return "";
  const split = liveSplit(r);
  if (split) return split;
  if (!o) return "watching";
  return isNum(o.unrealized_pct) ? `${fmtPct(o.unrealized_pct, 2)} so far, not yet counted` : "open now";
}

/* HOLDING is the paper run's position. When an exchange this trades on (Ask or Auto) holds
   something else -- the live entry failed, say -- the line under it says both apart. */
function liveSplit(r){
  for (const c of r.connections || []){
    if (!c || !c.connection || (c.mode || "off") === "off") continue;
    const s = paperVsLive(r.strategy, r.symbol, c.connection, r.open_trade && r.open_trade.side);
    if (s) return s;
  }
  return "";
}

function liveRow(t){
  const rows = (S.data && S.data.active) || [];
  return rows.find(x => x.strategy === t.strategy && x.symbol === t.symbol) || null;
}

export function posValue(t){
  const r = liveRow(t);
  if (!r) return DASH;
  const o = r.open_trade;
  if (!o) return `<span class="flat">flat</span>`;
  return `<span class="${o.side === "short" ? "down" : "up"}">${esc(String(o.side).toUpperCase())}</span>`;
}

export function posTip(t){
  const r = liveRow(t);
  if (!r) return "Nothing is reporting on this one right now.";
  const o = r.open_trade;
  const split = liveSplit(r), live = split ? ` Live is not the same: ${split}.` : "";
  if (!o) return `Not in a trade on paper. ${r.state}, last price ${fmtP(r.price)}.${live}`;
  return `On paper, in a ${o.side} opened at ${fmtClock(o.entry_ts)} from ${fmtP(o.entry)}.${
    isNum(o.unrealized_pct) ? ` ${fmtPct(o.unrealized_pct, 2)} so far, which is not counted in the numbers beside this until it closes.` : ""}${live}`;
}

/* The two gates to step 4, as the numbers they are. "Needs 30 more days and 20 more trades"
   says what is missing but never what you have, so progress is invisible until it is done. */
export function readyBars(r){
  if (!r || !isNum(r.days_need)) return `<div class="dnote">${esc((r && r.says) || "")}</div>`;
  if (r.ready) return `<div class="gateok">Ready for real money.</div>`;
  const bar = (have, need, label) => {
    const pct = Math.max(0, Math.min(100, (have / need) * 100));
    return `<div class="gate"><span>${have} / ${need} ${label}</span>
      <i><b style="width:${pct.toFixed(1)}%"></b></i></div>`;
  };
  // The bars only count days and trades, so a run that has both but lost money would show
  // two full bars and no reason. The note carries that reason (and any other) in words.
  return `<div class="gates">${bar(r.trades, r.trades_need, "trades")}
    ${bar(r.days, r.days_need, r.days_need === 1 ? "day" : "days")}</div>
    ${r.says ? `<div class="dnote">${esc(r.says)}</div>` : ""}`;
}

/* A paper return is always net of trading costs, so the row says so: the numbers beside it
   are after the venue's fee and slippage, not the costless best case. */
export function afterCosts(t){
  const fee = +t.fee_bps || 0, slip = +t.slippage_bps || 0;
  if (!fee && !slip) return "";
  return ` · <span class="jar" data-tip="The return, steadiness and worst drop beside this are after ${fee} bps fee and ${slip} bps slippage a side - the realistic cost on this venue, not a costless best case. Pin execution.fee_bps / slippage_bps in config to change it.">after costs</span>`;
}

export function stepPaper(){
  const rows = D.paper || [];
  return `<p class="lead"><b>Step 3 · Paper.</b> Running on today's real prices with pretend money -
    the same ${fmtUsd(PRACTICE_USD, 0)} practice account as step 2, so the two can be read against
    each other. You don't need an exchange account.</p>
  ${rows.length ? `<div class="dcard">${rows.map(t => {
    if (t.error) return `<div class="row2"><div class="nm"><div class="nmtop">
      <b>${esc(t.strategy)}</b><span class="dtag bad">no prices</span></div></div>
      <div class="say">${esc(t.error)}</div><div class="act"></div></div>`;
    const live = t.also_live_on || [], ready = t.readiness && t.readiness.ready;
    const door = `paper|${esc(t.strategy)}|${esc(t.symbol)}`;
    const lr = liveRow(t), split = lr ? liveSplit(lr) : "";   // paper and the exchange disagree
    return `<div class="row2 open" data-row="${esc(t.strategy)}|${esc(t.symbol)}" data-detopen="${door}">
      <div class="nm"><div class="nmtop"><a class="rowopen stratlink" href="${stratHref(t.strategy, t.symbol)}"
          title="Open the ${esc(t.strategy)} strategy page">${esc(t.strategy)}<span class="mxgo" aria-hidden="true">→</span></a>
        ${ready ? `<span class="dtag good">ready</span>` : ""}</div>
        <div class="dnote">${esc(t.symbol)} · ${esc(t.timeframe || "")} ·
        ${t.days} day${t.days === 1 ? "" : "s"}${live.length ? ` · also live on ${esc(live.join(", "))}` : ""}${afterCosts(t)}</div>
        ${split ? `<div class="dnote split" role="status">${esc(split)}</div>` : ""}
        ${t.complete === false ? `<div class="dnote"><span class="jar" data-tip="Paper has been running longer than the price history on hand, so these figures start later than the day it began.">measured from part of the run</span></div>` : ""}</div>
      <div class="say">${statStrip(PAPER_STATS, t, [], [])}</div>
      <div class="act">${live.length
        ? `<button class="dbtn done">Live · paper continues</button>`
        : `${readyBars(t.readiness)}
           <button class="dbtn ${ready ? "primary" : ""}" data-golive="${esc(t.strategy)}|${esc(t.symbol)}" ${ready ? "" : "disabled"}>Go live</button>`}</div></div>`;
  }).join("")}<div class="dbody" style="border-top:1px solid var(--line)">
      <p class="dnote">"Ready" means it has run long enough and made enough trades to be worth
      believing. A strategy you have taken live <b>keeps running here on pretend money too</b>,
      as the control: if live falls behind paper, the exchange is costing you more than the
      strategy is making.</p></div></div>`
    : `<div class="dcard"><div class="dempty">Nothing here yet.<br>When a strategy passes its test
       in step 2, press "Try it on paper" and it appears here.</div></div>`}`;
}

/* ── step 4 ── only the person at the keyboard can switch this on ── */
/* One exchange under a strategy: its logo, the account label, the price feed it reads, what
   it has at stake, the live state, and an Off / Ask / Auto switch. Each exchange is its own
   trade -- own size, own stop, own price feed -- so switching one never touches the others. */
function exchangeRow(d, live, c, floorSet){
  const mode = (live && live.approval) || "off";
  const v = c && venueOf(c);
  const tag = c ? stakesTag(c) : {word: "Real money", cls: "t-real"};
  const feed = c ? priceFeed(c) : (live && live.venue) || "";
  const pos = positions().find(p => p.connection === (live && live.venue)
    && p.symbol === d.symbol && p.strategy === d.strategy);
  const row = liveRow(d), paperSide = row && row.open_trade && row.open_trade.side;
  const split = mode !== "off" && !!paperVsLive(d.strategy, d.symbol, live && live.venue, paperSide);
  const state = mode === "off" ? (pos ? `In a trade · ${esc(pos.side)}` : "Off")
    : liveStateWord(d.strategy, d.symbol, live && live.venue, paperSide, pos, "Waiting for a signal");
  const label = c ? accountLabel(c) : esc((live && live.venue) || "");
  const seg = ["off", "ask", "auto"].map(m => {
    const on = m === mode, word = m === "off" ? "Off" : m === "ask" ? "Ask" : "Auto";
    return `<button class="segb${on ? " sel" : ""}${on && m === "auto" ? " auto" : ""}"
      role="radio" aria-checked="${on}" ${floorSet ? "" : "disabled"}
      data-mx="${esc(d.strategy)}|${esc(d.symbol)}|${esc((live && live.venue) || "")}" data-mxmode="${m}"
      aria-label="${word} · ${esc(d.strategy)} on ${esc((live && live.venue) || "")}">${word}</button>`;
  }).join("");
  return `<div class="mxrow">
    ${markHTML(v && v.k, (v && v.mark) || (c ? exName(c) : "·").slice(0, 2).toUpperCase())}
    <span class="mxnm"><div class="a">${esc(label)}</div><div class="p">prices from ${esc(feed)}</div></span>
    <span class="dtag ${tag.cls === "t-eval" ? "warn" : tag.cls === "t-real" ? "bad" : "good"} mxtag">${esc(tag.word)}</span>${v && v.experimental ? EXP_TAG : ""}
    <span class="mxstate${mode === "off" && !pos ? "" : " on"}${split ? " split" : ""}">${state}</span>
    <span class="mxseg" role="radiogroup" aria-label="Trading mode">${seg}</span></div>${ruleLine(live)}`;
}
/* The switch-off rule the user chose for this exchange, if any: its thresholds, where the
   count stands, and why it fired when it did. Read-only; it is set by asking Claude. */
function ruleLine(live){
  const st = live && live.switch_off_status; if (!st) return "";
  const n = st.now || {}, R = st.rule || {}, off = live.approval === "off" && st.switched_off;
  const usd = v => `$${Number(v).toFixed(2)}`;
  const rule = [isNum(R.max_drawdown_usd) && `drawdown ${usd(R.max_drawdown_usd)}`,
    isNum(R.max_losing_streak) && `${R.max_losing_streak} losses in a row`,
    isNum(R.min_win_rate_pct) && `win rate under ${R.min_win_rate_pct}% after ${R.min_win_rate_after}`].filter(Boolean).join(" · ");
  const now = [`${n.trades || 0} trade${n.trades === 1 ? "" : "s"}`, isNum(n.drawdown_usd) && `drawdown ${usd(n.drawdown_usd)}`,
    isNum(n.losing_streak) && `streak ${n.losing_streak}`, isNum(n.win_rate_pct) && `win ${n.win_rate_pct}%`].filter(Boolean).join(" · ");
  const tip = `Crossed: no new entries here. Held positions keep their stop and still exit. Source: ${st.source === "config" ? "default in config.yaml" : "this strategy"}.`;
  return `<div class="mxrule${off ? " fired" : ""}">
    <span class="k">Switch-off rule${itip(tip)}</span><span class="v">${esc(rule || "none")}</span>
    ${off ? `<span class="why">Switched off ${esc(fmtDT(tsMs(off.at)))}: ${esc(off.reason || "")}</span>`
      : `<span class="now">now ${esc(now)}</span>`}</div>`;
}
export function stepLive(){
  const cs = conns();
  // only what you took live: a paper deployment is step 3's business, and listing it here
  // made step 4 look like three strategies were one switch away from real money
  const rows = (D.deps || []).filter(d => (d.live || []).length);
  const floorSet = S.data && S.data.trading && S.data.trading.limits
    && S.data.trading.limits.max_total_loss_usd != null;
  const nOn = rows.reduce((a, d) => a + (d.trading_on || []).length, 0);
  return `<p class="lead"><b>Step 4 · Live.</b> Trading on the exchanges you choose - Real money,
    an Evaluation, or practice, each its own trade. <b>Only you can switch these on</b> - Claude
    can watch and can stop everything, but it cannot start anything.</p>
  ${floorSet ? "" : `<div class="guard"><div><b>Trading is switched off until you set a floor.</b>
    Decide how much you are willing to lose in total, and everything stops and closes once it
    is reached. Set it on <button class="dbtn" data-view="connections" style="padding:2px 7px">Connections</button>.</div></div>`}
  ${rows.length ? `<div class="dcard">
    <div class="dhead"><h2>Live trading</h2><span class="dnote">${cs.length} exchange${cs.length === 1 ? "" : "s"} connected · ${nOn} switched on</span>
      <button class="dbtn danger" data-act="kill">Stop everything</button></div>
    ${rows.map(d => {
      const live = d.live || [], on = (d.trading_on || []).length;
      const onNames = new Set(live.map(l => l.venue));
      const avail = cs.filter(c => !onNames.has(c.name));
      return `<div class="mxblock">
        <div class="mxhead"><a class="mxopen" href="${stratHref(d.strategy, d.symbol)}"
            title="Open the ${esc(d.strategy)} strategy page"><b>${esc(d.strategy)}</b><span class="sym">${esc(d.symbol)}</span><span class="mxgo" aria-hidden="true">→</span></a>
          <span class="mxsum"><em>On ${on}</em> of ${live.length} exchange${live.length === 1 ? "" : "s"}</span></div>
        ${live.map(l => exchangeRow(d, l, cs.find(c => c.name === l.venue), floorSet)).join("")}
        ${avail.length ? `<details class="mxadd"><summary>+ Trade it on another exchange</summary>
          <div class="mxaddlist">${avail.map(c => `<button class="dbtn ghost"
            data-mxadd="${esc(d.strategy)}|${esc(d.symbol)}|${esc(c.name)}" ${floorSet ? "" : "disabled"}>
            ${esc(accountLabel(c))}</button>`).join("")}</div></details>` : ""}</div>`;
    }).join("")}
    <div class="dbody" style="border-top:1px solid var(--line)"><p class="dnote">
      <b>Each exchange is its own trade</b> with its own size, stop and price feed; switching one
      off never touches the others. Your stop sits at the exchange, so a position stays protected
      even if this software stops running, and an exchange switched off still closes a trade it
      already opened. "Stop everything" closes every position at once, on every exchange - an
      emergency stop, not a pause.</p></div></div>`
    : `<div class="dcard"><div class="dempty">Nothing is trading yet.<br>Watch a strategy
       on paper in step 3, and when you are satisfied with what it does, take it live from
       there. Nothing arrives here on its own.</div></div>`}`;
}

/* What the running strategies have decided, newest first. On every step, because it is the
   thing a user came to look at whichever step they happen to be reading.

   Step 4 is the exception: there the feed is the real-money record, so it shows only what a
   strategy trading real money decided. Paper lines under "Real money, your say-so" read as
   money moving, which is the one mistake this page must never make - and with nothing live
   there is nothing to show, so the card does not appear at all. */
export function deskFeed(){
  const onLive = D.step === 3;
  const liveOn = (D.deps || []).filter(d => (d.trading_on || []).length);
  if (onLive && !liveOn.length) return "";
  const ids = new Set(liveOn.map(d => `${d.strategy}|${d.symbol}`));
  const feed = feedHTML(12, onLive ? (s => ids.has(`${s.strategy}|${s.symbol}`)) : null);
  const running = onLive ? liveOn.length : (D.paper || []).length;
  if (!feed && !running) return "";
  return `<div class="dcard" id="deskfeed"><div class="dhead"><h2>What just happened</h2>
      ${running ? `<span class="dnote">${running} strateg${running === 1 ? "y" : "ies"} ${
        onLive ? "trading live" : "watching on paper"}</span>` : ""}</div>
    ${feed || `<div class="dempty">${onLive
      ? `Nothing yet. A line appears here when a strategy you took live opens or closes a
         trade on an exchange. What it does on paper stays in step 3.`
      : `Nothing yet. A line appears when a strategy changes its mind - it opens a trade or
         closes one. A candle where nothing changes is not news, so a quiet stretch here means
         the strategies are watching and waiting, not that something is wrong.`}</div>`}
    </div>`;
}

export function paintDesk(force){
  const el = $("#desk");
  if (!el) return;
  if (D.stages === null && !D.busy){ D.busy = true; deskLoad().finally(() => { D.busy = false; }); }
  const banner = D.msg ? `<div class="guard" ${D.msg.bad ? 'style="border-color:var(--down)"' : ""}>
      <div>${D.msg.bad ? "<b>That did not work.</b> " : ""}${esc(D.msg.text)}</div>
      <button class="dbtn" data-deskmsg="x">Dismiss</button></div>` : "";
  const n = (D.stages || []).filter(x => x.runs > 0 || x.stage !== "describe").length;
  const live = (D.deps || []).filter(x => (x.trading_on || []).length).length;
  const head = n ? `<div class="hero mini"><div style="flex:1">
      <h1>Your strategies</h1>
      <p>${n} idea${n === 1 ? "" : "s"} so far · ${live} trading live</p></div>
      <span class="dnote">New idea? Tell Claude in the chat.</span></div>` : "";
  const failed = deskErrorHTML();
  if (failed) return setHTML(el, banner + failed);
  if (DET.kind && !DET.data && !DET.err) detailLoad(() => paintDesk(true));
  const html = DET.kind
    ? banner + deskStrip() + detailHTML()
    : banner + head + deskStrip()
      + [stepDescribe, stepBacktest, stepPaper, stepLive][D.step]() + deskFeed();
  if (force) el._h = null;
  setHTML(el, html);
  focusRow(el);
}

/** Open a detail page, or go back to the step it belongs to. Both write the hash, so a
 *  detail page can be reloaded onto and the back button leaves it. */
export function goDetail(kind, strategy, key){
  D.msg = null;
  D.step = kind === "paper" ? 2 : 1;
  openDetail(kind, strategy, key);
  paintDesk(true); writeHash(); scrollTo(0, 0);
}
export function goStep(step){
  D.msg = null; D.step = step; closeDetail();
  paintDesk(true); writeHash(); scrollTo(0, 0);
}

/* ── actions ── one door each, and they all go through the same endpoints the CLI uses ── */
document.addEventListener("click", async e => {
  // a strategy name is an anchor to #strategy/<name>: let the browser navigate (which pushes
  // a history entry, so Back returns here) rather than opening the row's own screen under it
  if (e.target.closest("a[href^='#strategy']")) return;
  const t = e.target.closest("[data-step],[data-topaper],[data-golive],[data-venue],[data-mx],[data-mxadd],[data-deskmsg]"
    + ",[data-detopen],[data-detback],[data-detbt],[data-detfilter]");
  if (!t) return;
  if (t.dataset.deskmsg !== undefined){ deskSay(null); return; }
  if (t.dataset.detfilter !== undefined){ DET.filter = t.dataset.detfilter; paintDesk(true); return; }
  if (t.dataset.detback !== undefined){ goStep(+t.dataset.detback); return; }
  if (t.dataset.detbt !== undefined){
    const [strategy, n] = t.dataset.detbt.split("|");
    return goDetail("bt", strategy, n);
  }
  if (t.dataset.detopen !== undefined && !e.target.closest("button:not(.rowopen),select,input,a")){
    const [kind, strategy, symbol] = t.dataset.detopen.split("|");
    return goDetail(kind === "paper" ? "paper" : "bt", strategy, kind === "paper" ? symbol : null);
  }
  if (t.dataset.step !== undefined){ D.msg = null; D.step = +t.dataset.step; closeDetail(); paintDesk(true); writeHash(); scrollTo(0, 0); return; }
  try {
    if (t.dataset.topaper){
      const s = (D.stages || []).find(x => x.strategy === t.dataset.topaper) || {};
      const symbol = paperSymbol(s);
      if (!symbol) throw new Error(`${t.dataset.topaper} does not say which market it trades`);
      await post("/api/promote", {strategy: t.dataset.topaper, symbol, to: "paper"});
      D.step = 2;
    } else if (t.dataset.golive){
      const [strategy, symbol] = t.dataset.golive.split("|");
      const conns = (S.data && S.data.trading && S.data.trading.connections) || [];
      if (!conns.length) throw new Error("connect an exchange first, on the Connections page");
      D.step = 3;
      deskSay(`${strategy} is ready for real money. Switch on an exchange below to start -
               nothing trades until you do.`);
    } else if (t.dataset.venue){
      const [strategy, symbol, venue] = t.dataset.venue.split("|");
      const on = t.getAttribute("aria-checked") === "true";
      if (on) await post("/api/stop", {strategy, symbol, venue});
      else if (confirm(`Trade ${strategy} on ${symbol} with real money at ${venue}?\n\n`
                       + `Claude will ask you before each order.`))
        { if (await tradeLive(strategy, symbol, venue, false)) return; }
      else return;
    } else if (t.dataset.mx){
      // one segment of an exchange's Off / Ask / Auto switch. Auto takes the same explicit
      // confirm the page asks for today, through the in-page dialog, never window.confirm.
      const [strategy, symbol, connection] = t.dataset.mx.split("|");
      const mode = t.dataset.mxmode;
      if (t.getAttribute("aria-checked") === "true") return;   // already on this mode
      if (mode === "auto"){
        const c = conns().find(x => x.name === connection), stake = c ? stakesTag(c) : {word: "Real money"};
        const line = stake.word === "Real money" ? `<p><b>This connection uses real money. You can lose it.</b></p>`
          : stake.word === "Evaluation" ? `<p><b>This is an evaluation: a paper balance, but real stakes.</b> Losing its loss room ends the run you paid for.</p>`
          : `<p>This is practice money, so nothing real is at stake.</p>`;
        askConfirm({title: "Place orders automatically?", ok: "Turn on Auto", danger: stake.word !== "Paper",
          body: `<p>Orders will be placed on <b>${esc(connection)}</b> without asking, every time
            ${esc(strategy)} signals on ${esc(symbol)}.</p>${line}
            <p>It still stops at your limits, and you can switch back to Ask or Off at any time,
            or press Stop everything.</p>`,
          onOk: async () => {
            try { await post("/api/trade-settings", {strategy, symbol, connection, mode: "auto"});
              await deskLoad(); await loadState(); }
            catch (err){ deskSay(err.message, true); }
          }});
        return;
      }
      await post("/api/trade-settings", {strategy, symbol, connection, mode});
    } else if (t.dataset.mxadd){
      // adding a connection puts it on in Ask (approve each order) -- the safe default; the
      // user can switch it to Auto or Off from its row.
      const [strategy, symbol, connection] = t.dataset.mxadd.split("|");
      await post("/api/trade-settings", {strategy, symbol, connection, mode: "ask"});
    }
    await deskLoad();
    await loadState();
  } catch (err){ deskSay(err.message, true); }
});
document.addEventListener("change", async e => {
  const rule = e.target.closest("input[data-rule]");
  if (rule){
    const before = (D.stages || []).map(s => [s.strategy, s.latest_run && s.latest_run.verdict]);
    try {
      const out = await post("/api/rules", {rules: {[rule.dataset.rule]: rule.value}});
      const flipped = (out.strategies || []).filter(x => x.was !== x.verdict);
      D.flash = flipped.length
        ? flipped.map(x => `<b>${esc(x.strategy)}</b> ${x.verdict === "pass" ? "now passes" : "no longer passes"}`).join(" · ")
        : "Rules changed - every verdict still stands.";
      await deskLoad();
    } catch (err){ deskSay(err.message, true); }
    return;
  }
  const tryPick = e.target.closest("select[data-dettry]");
  if (tryPick){ goDetail("bt", DET.strategy, tryPick.value); return; }
  const cmp = e.target.closest("select[data-cmp]");
  if (cmp){
    const k = cmp.dataset.cmp;
    D.cmp[k] = k === "strategy" ? cmp.value : +cmp.value;
    if (k === "strategy"){ D.cmp.a = D.cmp.b = null; }
    paintDesk(true);
  }
});

/* A chart is drawn at a width rather than stretched to one, so a window that changes size
   has to redraw it. Only while a detail page is open: nothing else here is measured. */
let resizeWait = 0;
addEventListener("resize", () => {
  if (!DET.kind) return;
  clearTimeout(resizeWait);
  resizeWait = setTimeout(() => paintDesk(true), 200);
});
