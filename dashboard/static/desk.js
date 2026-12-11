/** The Desk: four steps, and the strip is the only way between them. */
import {$, DASH, esc, fmtPct, isNum, pct1, setHTML} from "./util.js";
import {getJSON, post, writeHash} from "./app.js";
import {feedHTML} from "./feed.js";
import {L, famWord} from "./library.js";
import {loadState} from "./live.js";
import {S, ago, fmtClock, fmtP} from "./state.js";
import {conns, trading} from "./trading.js";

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
            ${t.image ? `<div class="th"><img src="${esc(t.image)}" alt="" loading="lazy"></div>` : ""}
            <div class="cardin"><div class="m">${esc(famWord(t.family))}</div><h4>${esc(t.name)}</h4></div>
          </button>`).join("")}</div>
          <p class="dnote" style="margin-top:12px">Click one to see what it does and the
            exact sentence to hand Claude.</p>`
        : D.teaser ? `<p class="dnote">The library could not be read. It ships with this
            repository, so if this persists the install is incomplete.</p>`
          : `<p class="dnote">Loading the library…</p>`}
      </div>
    </div>
    <div class="dcard">
      <div class="dhead"><h2>Claude</h2><span class="dtag">in the chat</span></div>
      <div class="dbody"><p class="dnote">Waiting for you in the chat. Anything you change
        here, Claude sees on its next turn - the rules, your profile, what is running.</p></div>
    </div>
  </div>`;
}

/* ── step 2 ── the verdict, the rules that decided it, and what changed ── */
/* The four numbers your rules judge, plus the return that is the point of the thing. A
   number under its own label is read at a glance; the same figures inside a sentence have
   to be parsed. The rule each one answers to is how a cell knows to mark itself failed,
   and the sentence verdict() wrote for it becomes that cell's tooltip - so the plain-words
   reason is still one hover away and still identical to what Claude says in the chat. */
export const BT_STATS = [
  // signed, now that no sentence around it says "made" or "lost"
  ["return_pct", "return", null, m => fmtPct(m.return_pct, 1),
   "What the account would have ended at, as a percentage of what it started with, after the fees and slippage named on the left."],
  ["sharpe", "steadiness", "sharpe_min", m => isNum(m.sharpe) ? m.sharpe.toFixed(2) : DASH,
   "Sharpe ratio: the return measured against how much it lurched about on the way there. Two strategies can end at the same number, and the steadier one is the one you could actually have held. 1 is a reasonable ride; below 0 it lost money and was bumpy about it."],
  ["max_drawdown_pct", "worst drop", "max_drawdown_pct", m => pct1(m.max_drawdown_pct),
   "Max drawdown: the deepest fall from a peak to the low that followed before it recovered. The worst stretch you would have had to sit through without giving up."],
  ["trades", "trades", "trades_min", m => isNum(m.trades) ? String(m.trades) : DASH,
   "How many round trips the test took. A handful of trades can look brilliant by luck; the more there are, the more the other numbers mean."],
  ["profit_factor", "win / loss", "profit_factor_min",
   m => isNum(m.profit_factor) ? m.profit_factor.toFixed(2) + "x" : "no losses",
   "Profit factor: every dollar the wins made, divided by every dollar the losses cost. Above 1 means the wins were bigger; 2x means twice as much won as lost."],
];

export function btStats(s){
  const r = s.latest_run;
  if (!r) return `<span class="dnote">Not tested yet. Ask Claude to backtest it.</span>`;
  const m = r.metrics || {}, missed = r.missed || [], says = r.says || [];
  return `<div class="btstats">${BT_STATS.map(([key, label, rule, fmt, means]) => {
    const i = rule ? missed.indexOf(rule) : -1;
    const why = i >= 0 ? says[i] : "";
    const tone = key === "return_pct" ? (m.return_pct >= 0 ? "up" : "down") : i >= 0 ? "down" : "";
    // the label always says what the number is; the value, when it missed, says why
    return `<div class="btstat${i >= 0 ? " miss" : ""}">
      <b class="${tone}${why ? " jar" : ""}"${why ? ` data-tip="${esc(why)}"` : ""}>${fmt(m)}</b>
      <span class="jar" data-tip="${esc(means)}">${label}</span></div>`;
  }).join("")}</div>`;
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
    return `<div class="row2" data-row="${esc(s.strategy)}">
      <div class="nm"><div class="nmtop"><b>${esc(s.strategy)}</b>${tag}</div>
        <div class="dnote">${testedOn(s)}</div></div>
      <div class="say">${btStats(s)}</div><div class="act">${btn}</div></div>`;
  }).join("");
  return `<p class="lead"><b>Step 2 · Backtest.</b> Claude tested your idea against past data, as if
    you had traded it back then. Nothing is bought or sold; no money is involved.</p>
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
/* What this strategy is doing at this second. It lives in the live state rather than in the
   paper track, so a row that has traded nothing yet can still show it is in a position -
   three true lines ("In SHORT", "nothing happened", "0 trades") read as broken otherwise. */
export function liveState(strategy, symbol){
  const rows = (S.data && S.data.active) || [];
  const r = rows.find(x => x.strategy === strategy && x.symbol === symbol);
  if (!r) return "";
  const t = r.open_trade;
  const body = t
    ? `${esc(r.state)} since ${fmtClock(t.entry_ts)} · from ${fmtP(t.entry)}${
        isNum(t.unrealized_pct) ? ` · <span class="${t.unrealized_pct >= 0 ? "up" : "down"}">${fmtPct(t.unrealized_pct, 2)}</span> so far` : ""}`
    : `${esc(r.state)} · last ${fmtP(r.price)}`;
  return `<div class="nowline"><i class="${t ? "on" : ""}"></i>${body}</div>`;
}

/* What it has done since the day it went on paper -- the number of round trips and when the
   last one closed. The backtest's trade count is over the whole history and would answer a
   different question, so this comes from the paper track only. */
export function paperActivity(t){
  const last = t.last_trade;
  const n = t.trades || 0;
  if (!n) return `<div class="dnote">No trade has closed yet on paper.</div>`;
  const pnl = last && isNum(last.pnl_pct)
    ? ` <span class="${last.pnl_pct >= 0 ? "up" : "down"}">${fmtPct(last.pnl_pct, 2)}</span>` : "";
  return `<div class="dnote">${n} trade${n === 1 ? "" : "s"} on paper${last
    ? ` · last closed ${ago(last.exit_ts)}, ${esc(last.side)}${pnl} (${esc(last.exit_reason)})` : ""}</div>`;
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
  return `<div class="gates">${bar(r.trades, r.trades_need, "trades")}
    ${bar(r.days, r.days_need, r.days_need === 1 ? "day" : "days")}</div>`;
}

export function stepPaper(){
  const rows = D.paper || [];
  return `<p class="lead"><b>Step 3 · Paper.</b> Running on today's real prices with pretend money,
    so you can watch it decide before risking anything. You don't need an exchange account.</p>
  ${rows.length ? `<div class="dcard">${rows.map(t => {
    if (t.error) return `<div class="row2"><div class="nm"><div class="nmtop">
      <b>${esc(t.strategy)}</b><span class="dtag bad">no prices</span></div></div>
      <div class="say">${esc(t.error)}</div><div class="act"></div></div>`;
    const live = t.also_live_on || [], ready = t.readiness && t.readiness.ready;
    const m = t.metrics;
    return `<div class="row2" data-row="${esc(t.strategy)}|${esc(t.symbol)}">
      <div class="nm"><div class="nmtop"><b>${esc(t.strategy)}</b>
        ${ready ? `<span class="dtag good">ready</span>` : `<span class="dtag">not yet</span>`}</div>
        <div class="dnote">${esc(t.symbol)} ·
        ${t.days} day${t.days === 1 ? "" : "s"}${live.length ? ` · also live on ${esc(live.join(", "))}` : ""}</div></div>
      <div class="say">${liveState(t.strategy, t.symbol)}
        ${m ? `<div><b>${m.return_pct >= 0 ? "Up" : "Down"} ${pct1(m.return_pct)}</b>
          on pretend money${t.complete === false ? ` <span class="jar" data-tip="Paper has been running longer than the price history on hand, so these figures start later than the day it began.">from part of the run</span>` : ""}</div>` : ""}
        ${paperActivity(t)}
        ${readyBars(t.readiness)}</div>
      <div class="act">${live.length
        ? `<button class="dbtn done">Live · paper continues</button>`
        : `<button class="dbtn ${ready ? "primary" : ""}" data-golive="${esc(t.strategy)}|${esc(t.symbol)}" ${ready ? "" : "disabled"}>Go live</button>`}</div></div>`;
  }).join("")}<div class="dbody" style="border-top:1px solid var(--line)">
      <p class="dnote">"Ready" means it has run long enough and made enough trades to be worth
      believing. A strategy you have taken live <b>keeps running here on pretend money too</b>,
      as the control: if live falls behind paper, the exchange is costing you more than the
      strategy is making.</p></div></div>`
    : `<div class="dcard"><div class="dempty">Nothing here yet.<br>When a strategy passes its test
       in step 2, press "Try it on paper" and it appears here.</div></div>`}`;
}

/* ── step 4 ── only the person at the keyboard can switch this on ── */
export function stepLive(){
  const conns = ((S.data && S.data.trading && S.data.trading.connections) || []);
  // only what you took live: a paper deployment is step 3's business, and listing it here
  // made step 4 look like three strategies were one switch away from real money
  const rows = (D.deps || []).filter(d => (d.live || []).length);
  const floorSet = S.data && S.data.trading && S.data.trading.limits
    && S.data.trading.limits.max_total_loss_usd != null;
  return `<p class="lead"><b>Step 4 · Live.</b> Trading real money on the exchanges you choose.
    <b>Only you can switch these on</b> - Claude can watch and can stop everything, but it
    cannot start anything.</p>
  ${floorSet ? "" : `<div class="guard"><div><b>Trading is switched off until you set a floor.</b>
    Decide how much you are willing to lose in total, and everything stops and closes once it
    is reached. Set it on <button class="dbtn" data-view="trading" style="padding:2px 7px">Connections</button>.</div></div>`}
  ${rows.length ? `<div class="dcard">
    <div class="dhead"><h2>Real money</h2><span class="dnote">${conns.length} exchange${conns.length === 1 ? "" : "s"} connected</span>
      <button class="dbtn danger" data-act="kill">Stop everything</button></div>
    ${rows.map(d => {
      const on = d.trading_on || [];
      return `<div class="liverow" data-row="${esc(d.strategy)}|${esc(d.symbol)}"><div><b>${esc(d.strategy)}</b>
        <div class="dnote">${esc(d.symbol)}</div>
        <div class="how">${on.length ? on.map(v => `<div><b>${esc(v)}</b> · trading real money</div>`).join("")
          : "<div>Not trading real money. Switch on an exchange to start.</div>"}</div></div>
        <div class="venues">${conns.length ? conns.map(c => {
          const live = (d.live || []).find(x => x.venue === c.name);
          const isOn = !!(live && live.approval !== "off");
          const real = c.testnet === false;
          return `<div class="venue ${isOn ? "on" : ""}"><div class="nm2">${esc(c.name)}
            <small>${isOn ? (real ? "trading real money" : "trading, practice account") : real ? "real money, off" : "practice, off"}</small></div>
            <button class="tog" role="switch" aria-checked="${isOn}" ${floorSet ? "" : "disabled"}
              data-venue="${esc(d.strategy)}|${esc(d.symbol)}|${esc(c.name)}"
              aria-label="${isOn ? "Stop" : "Start"} ${esc(d.strategy)} on ${esc(c.name)}"></button></div>`;
        }).join("") : `<p class="dnote">No exchange is connected, so there is nothing to switch
          on. Connect one on <button class="dbtn" data-view="trading" style="padding:2px 7px">Connections</button> -
          your key goes into this page and never into the chat.</p>`}</div></div>`;
    }).join("")}
    <div class="dbody" style="border-top:1px solid var(--line)"><p class="dnote">
      <b>Your stop sits at the exchange</b>, so a position stays protected even if this software
      stops running. "Stop everything" closes every position at once, on every exchange - it is
      an emergency stop, not a pause. Switching one exchange off leaves the strategy watching
      and still closes a trade it already opened.</p></div></div>`
    : `<div class="dcard"><div class="dempty">Nothing is trading real money.<br>Watch a strategy
       on paper in step 3, and when you are satisfied with what it does, take it live from
       there. Nothing arrives here on its own.</div></div>`}`;
}

/* What the running strategies have decided, newest first. On every step, because it is the
   thing a user came to look at whichever step they happen to be reading. */
export function deskFeed(){
  const feed = feedHTML(12), running = (D.paper || []).length;
  if (!feed && !running) return "";
  return `<div class="dcard" id="deskfeed"><div class="dhead"><h2>What just happened</h2>
      ${running ? `<span class="dnote">${running} strateg${running === 1 ? "y" : "ies"} watching
        on paper</span>` : ""}</div>
    ${feed || `<div class="dempty">Nothing yet. A line appears when a strategy changes its mind -
      it opens a trade or closes one. A candle where nothing changes is not news, so a quiet
      stretch here means the strategies are watching and waiting, not that something is wrong.</div>`}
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
      <p>${n} idea${n === 1 ? "" : "s"} so far · ${live} trading real money</p></div>
      <span class="dnote">New idea? Tell Claude in the chat.</span></div>` : "";
  const failed = deskErrorHTML();
  if (failed) return setHTML(el, banner + failed);
  const html = banner + head + deskStrip()
             + [stepDescribe, stepBacktest, stepPaper, stepLive][D.step]() + deskFeed();
  if (force) el._h = null;
  setHTML(el, html);
  focusRow(el);
}

/* ── actions ── one door each, and they all go through the same endpoints the CLI uses ── */
document.addEventListener("click", async e => {
  const t = e.target.closest("[data-step],[data-topaper],[data-golive],[data-venue],[data-deskmsg]");
  if (!t) return;
  if (t.dataset.deskmsg !== undefined){ deskSay(null); return; }
  if (t.dataset.step !== undefined){ D.msg = null; D.step = +t.dataset.step; paintDesk(true); writeHash(); scrollTo(0, 0); return; }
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
        await post("/api/promote", {strategy, symbol, to: "live", venue, approval: "ask"});
      else return;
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
  const cmp = e.target.closest("select[data-cmp]");
  if (cmp){
    const k = cmp.dataset.cmp;
    D.cmp[k] = k === "strategy" ? cmp.value : +cmp.value;
    if (k === "strategy"){ D.cmp.a = D.cmp.b = null; }
    paintDesk(true);
  }
});
