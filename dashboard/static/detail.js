/** One row, opened: a backtest result or a paper track with the room a row does not have.
 *
 *  The rule the Desk is built on holds here too - the plain word is the label and the
 *  jargon is a quiet sub-label with a hover. A detail page adds nothing a row implies; it
 *  shows the things a row cannot fit: the equity curve, the months the rules never saw,
 *  every trade, and for paper the comparison against the backtest it came from, which is
 *  the entire reason paper runs at all.
 */
import {DASH, esc, fmtPct, isNum, pct1} from "./util.js";
import {getJSON} from "./app.js";
import {BT_STATS, D, PAPER_STATS, PRACTICE_USD, RULE_ROWS, afterCosts, statStrip, stratHref, testedOn} from "./desk.js";
import {S, ago, fmtDay, fmtDT, fmtUsd, fmtUsdS} from "./state.js";

/* What is open, and what the server said about it. Kept beside D rather than in it so a
   Desk reload does not drop the page the user is reading. */
export const DET = {kind: null, strategy: "", symbol: "", n: null,
                    data: null, err: null, busy: false, filter: "all"};

export function openDetail(kind, strategy, key){
  const same = DET.kind === kind && DET.strategy === strategy
            && String(kind === "paper" ? DET.symbol : DET.n) === String(key);
  DET.kind = kind; DET.strategy = strategy; DET.filter = "all";
  if (kind === "paper"){ DET.symbol = String(key || "").toUpperCase(); DET.n = null; }
  else { DET.n = key == null ? null : +key; DET.symbol = ""; }
  if (!same){ DET.data = null; DET.err = null; }
}
export function closeDetail(){ DET.kind = null; DET.data = null; DET.err = null; }

/** Fetched per page rather than kept in the Desk's payloads: a run carries every trade it
 *  took, and the Desk polls its lists every minute. */
export async function detailLoad(repaint){
  if (DET.busy) return;
  DET.busy = true; DET.err = null;
  try {
    if (DET.kind === "paper"){
      DET.data = await getJSON(`/api/paper/detail?strategy=${encodeURIComponent(DET.strategy)}`
        + `&symbol=${encodeURIComponent(DET.symbol)}`);
    } else {
      const q = `/api/runs?strategy=${encodeURIComponent(DET.strategy)}`
              + (DET.n ? `&n=${DET.n}` : "");
      const got = await getJSON(q);
      const runs = got.runs || [];
      DET.data = DET.n ? runs[0] : runs[runs.length - 1];
      if (!DET.data) throw new Error(`no run #${DET.n || ""} on record for ${DET.strategy}`);
      if (!DET.n) DET.n = DET.data.n;
    }
  } catch (e){ DET.err = e.message; }
  DET.busy = false;
  if (repaint) repaint();
}

/* ── shared parts ─────────────────────────────────────────────────────────── */

/** The charts are drawn at a width rather than stretched to one: axis text squashed to fit
 *  a narrow card is the first thing that stops being readable. Taken from the window
 *  instead of the element because the page is a string when this runs. */
export function chartW(wide){
  const page = Math.min(typeof innerWidth === "number" ? innerWidth : 1280, 1280) - 60;
  return Math.max(300, Math.round(wide ? page - 32 : page * 0.6 - 32));
}
const chartH = w => w < 600 ? 160 : 190;

const BACK = `<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>`;
const TICK = `<svg viewBox="0 0 24 24"><path d="M5 12l5 5L19 7"/></svg>`;
const CROSS = `<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>`;

function crumb(step, label){
  return `<button class="crumb" data-detback="${step}">${BACK}${esc(label)}</button>`;
}

/** The equity curve, with the money axis in dollars and the time axis in dates, because a
 *  curve without a date is a shape rather than a result. `band` shades a stretch of it: the
 *  months a backtest never saw, or the days paper ran before the price history on hand. */
export function eqChart(pts, opt = {}){
  pts = (pts || []).filter(p => Array.isArray(p) && isNum(p[0]) && isNum(p[1]));
  if (pts.length < 2) return "";
  const W = opt.w || chartW(true), h = opt.h || chartH(W), pad = {l: 54, r: 14, t: 10, b: 20};
  const v = pts.map(p => p[1]);
  let mn = Math.min(...v, PRACTICE_USD), mx = Math.max(...v, PRACTICE_USD);
  const room = (mx - mn) * 0.08 || 1; mn -= room; mx += room;
  const t0 = isNum(opt.from) ? Math.min(opt.from, pts[0][0]) : pts[0][0];
  const t1 = pts[pts.length - 1][0];
  const X = ts => pad.l + (t1 === t0 ? 1 : (ts - t0) / (t1 - t0)) * (W - pad.l - pad.r);
  const Y = y => pad.t + (1 - (y - mn) / (mx - mn)) * (h - pad.t - pad.b);
  const ticks = [mn + room, (mn + mx) / 2, mx - room];
  const span = t1 - t0, DAY = 864e5;
  const every = span > 180 * DAY ? 60 * DAY : span > 60 * DAY ? 30 * DAY
              : span > 10 * DAY ? 4 * DAY : Math.max(DAY, span / 5);
  const marks = []; for (let t = t0; t <= t1; t += every) marks.push(t);
  const last = pts[pts.length - 1];
  const band = opt.band ? `<rect x="${X(opt.band[0]).toFixed(1)}" y="${pad.t}"
      width="${Math.max(0, X(opt.band[1]) - X(opt.band[0])).toFixed(1)}" height="${h - pad.t - pad.b}"
      fill="${opt.bandFill || "var(--accent-bg)"}"/>
    <line x1="${X(opt.band[0]).toFixed(1)}" x2="${X(opt.band[0]).toFixed(1)}" y1="${pad.t}"
      y2="${h - pad.b}" stroke="var(--line-2)"/>
    ${opt.bandSay ? `<text x="${(X(opt.band[0]) + 6).toFixed(1)}" y="${h - pad.b - 6}"
      style="fill:var(--ink-2)">${esc(opt.bandSay)}</text>` : ""}` : "";
  return `<svg class="chart" viewBox="0 0 ${W} ${h}" style="height:${h}px;width:100%;display:block">
    ${band}
    ${ticks.map(t => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${Y(t).toFixed(1)}" y2="${Y(t).toFixed(1)}" stroke="var(--line)"/>
      <text x="${pad.l - 6}" y="${(Y(t) + 3).toFixed(1)}" text-anchor="end">$${(t / 1000).toFixed(t < 100000 ? 2 : 1)}k</text>`).join("")}
    <line x1="${pad.l}" x2="${W - pad.r}" y1="${Y(PRACTICE_USD).toFixed(1)}" y2="${Y(PRACTICE_USD).toFixed(1)}"
      stroke="var(--ink-3)" stroke-dasharray="4 3"/>
    ${marks.map(m => `<text x="${X(m).toFixed(1)}" y="${h - 4}" text-anchor="middle">${esc(fmtDay(m))}</text>`).join("")}
    <path d="${pts.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join(" ")}"
      fill="none" stroke="var(--claude)" stroke-width="1.8" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>
    <circle cx="${X(last[0]).toFixed(1)}" cy="${Y(last[1]).toFixed(1)}" r="3" fill="var(--claude)"
      stroke="var(--surface)" stroke-width="1.5"/>
    <text x="${(X(last[0]) - 6).toFixed(1)}" y="${(Y(last[1]) - 7).toFixed(1)}" text-anchor="end"
      style="fill:var(--ink);font-weight:600;font-size:11px">${esc(fmtUsd(last[1], 0))}</text>
  </svg>`;
}

/** Wins and losses in dollar buckets. The shape is the point: many small losses and a
 *  longer tail of wins is a different strategy from one big win carrying 60 small losses,
 *  and the five numbers above cannot tell them apart. */
export function histChart(trades, opt = {}){
  const pnl = (trades || []).map(t => t.pnl).filter(isNum);
  if (pnl.length < 2) return "";
  const W = opt.w || chartW(false), h = 120, pad = {l: 8, r: 8, t: 14, b: 20};
  const lo0 = Math.min(...pnl), hi0 = Math.max(...pnl);
  const step = niceStep((hi0 - lo0) / 14);
  const lo = Math.floor(lo0 / step) * step, hi = Math.ceil(hi0 / step) * step + (hi0 === lo0 ? step : 0);
  const bins = [];
  for (let b = lo; b < hi - 1e-9; b += step)
    bins.push({b, n: pnl.filter(v => v >= b - 1e-9 && v < b + step - 1e-9).length});
  const mxn = Math.max(...bins.map(x => x.n)) || 1, bw = (W - pad.l - pad.r) / bins.length;
  const Y = n => pad.t + (1 - n / mxn) * (h - pad.t - pad.b);
  const at = v => pad.l + (v - lo) / (hi - lo || 1) * (W - pad.l - pad.r);
  return `<svg class="chart" viewBox="0 0 ${W} ${h}" style="height:${h}px;width:100%;display:block">
    ${bins.map((x, i) => x.n ? `<rect x="${(pad.l + i * bw + 1.5).toFixed(1)}" y="${Y(x.n).toFixed(1)}"
        width="${Math.max(1, bw - 3).toFixed(1)}" height="${(h - pad.b - Y(x.n)).toFixed(1)}" rx="2"
        fill="${x.b < 0 ? "var(--down)" : "var(--up)"}" opacity=".85"/>
      <text x="${(pad.l + i * bw + bw / 2).toFixed(1)}" y="${(Y(x.n) - 4).toFixed(1)}" text-anchor="middle">${x.n}</text>` : "").join("")}
    <line x1="${at(0).toFixed(1)}" x2="${at(0).toFixed(1)}" y1="${pad.t - 6}" y2="${h - pad.b}"
      stroke="var(--ink-3)" stroke-dasharray="3 3"/>
    <line x1="${pad.l}" x2="${W - pad.r}" y1="${h - pad.b}" y2="${h - pad.b}" stroke="var(--line)"/>
    ${[lo, 0, hi].map(v => `<text x="${at(v).toFixed(1)}" y="${h - 5}" text-anchor="middle">${esc(fmtUsdS(v, 0))}</text>`).join("")}
  </svg>`;
}
function niceStep(x){
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(1, x))));
  return [1, 2, 5, 10].map(m => m * p).find(v => v >= x) || p * 10;
}

const REASON = {stop: "stop hit", target: "target hit", signal: "rules said exit",
                time_limit: "time limit", trailing_stop: "trailing stop", end: "still open at the last candle"};
const REASON_SAY = `"Stop hit" means the trade lost what it was allowed to lose and was closed.
 "Target hit" means it reached the price it was aiming for. "Rules said exit" means the strategy
 itself decided to get out. "Time limit" means it was held as long as its exits allow without
 reaching either, and was closed at that candle's close. "Trailing stop" means the stop had been
 moved up behind a winning trade and price came back to it. The last line can say a trade was still open on the final candle,
 closed at that price so nothing is left hanging.`;

function held(t){
  const h = Math.round((t.exit_ts - t.entry_ts) / 36e5);
  return h >= 48 ? `${Math.round(h / 24)} days` : `${h} h`;
}
/** Every trade, newest first. The filter is the row's own facts, so nothing is computed
 *  that the row does not already show. */
export function tradeTable(trades, tabs){
  const all = (trades || []).slice().reverse();
  const f = DET.filter;
  const rows = all.filter(t => f === "all" ? true : f === "win" ? t.pnl > 0 : f === "loss" ? t.pnl <= 0
    : isNum(tabs && tabs.oosFrom) && t.entry_ts >= tabs.oosFrom);
  const pill = (k, label, n) => `<button data-detfilter="${k}" aria-pressed="${f === k}">${label}<span class="n">${n}</span></button>`;
  const head = `<div class="lseg sm">${pill("all", "All", all.length)}
    ${pill("win", "Won", all.filter(t => t.pnl > 0).length)}
    ${pill("loss", "Lost", all.filter(t => t.pnl <= 0).length)}
    ${isNum(tabs && tabs.oosFrom) ? pill("oos", "Unseen part", all.filter(t => t.entry_ts >= tabs.oosFrom).length) : ""}</div>`;
  return `<div class="dhead"><h2>${esc(tabs && tabs.title || "Every trade")}</h2>${head}</div>
    <div class="tw"><table><thead><tr><th>Opened</th><th>Side</th><th class="num">In → out</th>
      <th class="hidesm">Held</th><th>Ended on</th><th class="num">Made</th>
      <th class="num hidesm"><span class="jar" data-tip="R: profit measured in units of what the trade risked. +2R means it made twice what it could have lost at the stop.">R</span></th></tr></thead>
    <tbody>${rows.map(t => `<tr>
      <td>${esc(fmtDT(t.entry_ts))}</td>
      <td><span class="side-${t.side === "short" ? "short" : "long"}">${esc(String(t.side).toUpperCase())}</span></td>
      <td class="num">${esc(fmtUsd(t.entry, 0))} → ${esc(fmtUsd(t.exit, 0))}</td>
      <td class="hidesm mut">${esc(held(t))}</td>
      <td class="reason">${esc(REASON[t.exit_reason] || t.exit_reason || "")}</td>
      <td class="num ${t.pnl > 0 ? "up" : "down"}" style="font-weight:600">${esc(fmtUsdS(t.pnl, 0))}</td>
      <td class="num opt mut">${isNum(t.r) ? esc((t.r > 0 ? "+" : "−") + Math.abs(t.r).toFixed(1) + "R") : DASH}</td>
    </tr>`).join("")}</tbody></table></div>
    ${rows.length ? "" : `<div class="dempty">No trade matches that filter.</div>`}
    <div class="dbody" style="border-top:1px solid var(--line)"><p class="dnote">${REASON_SAY}</p></div>`;
}

/* ── the backtest page ────────────────────────────────────────────────────── */

const RULE_OF = {sharpe_min: "sharpe", max_drawdown_pct: "max_drawdown_pct",
                 trades_min: "trades", profit_factor_min: "profit_factor"};
const RULE_VAL = {sharpe_min: v => isNum(v) ? v.toFixed(2) : DASH,
                  max_drawdown_pct: v => pct1(v),
                  trades_min: v => isNum(v) ? String(v) : DASH,
                  profit_factor_min: v => isNum(v) ? v.toFixed(2) + "x" : "no losses"};

/** The four rules as rows: what you asked for, what it got, and - when it missed - the same
 *  sentence Claude says in the chat, because a user told two different reasons for one
 *  number learns nothing. The thresholds come from the run, not from today's rules: a rule
 *  moved last week did not judge a run made last month. */
export function rulesVerdict(r){
  const m = r.metrics || {}, rules = r.rules || (D.runs && D.runs.rules) || {};
  const missed = r.missed || [], says = r.says || [];
  const rows = RULE_ROWS.map(([k, label, pre, tip, , unit]) => {
    const i = missed.indexOf(k), bad = i >= 0;
    return `<div class="vrow ${bad ? "miss" : "ok"}">
      <div class="mark">${bad ? CROSS : TICK}</div>
      <div class="l">${esc(label)} - ${esc(pre)} ${esc(String(rules[k]))}${esc(unit)}
        <small><span class="jar" data-tip="${esc(tip)}">${esc(tip.split(" - ")[0])}</span></small></div>
      <div class="have">${RULE_VAL[k]((m)[RULE_OF[k]])}<small>${esc(pre === "no more than" ? "limit" : "needed")} ${esc(String(rules[k]))}${esc(unit)}</small></div>
      ${bad ? `<div class="why">${esc(says[i] || "")}</div>` : ""}</div>`;
  }).join("");
  const n = missed.length;
  return `<div class="dcard"><div class="dhead"><h2>Did it pass your rules?</h2>
      ${n ? `<span class="dtag bad">missed ${n} of ${RULE_ROWS.length}</span>`
          : `<span class="dtag good">passed all ${RULE_ROWS.length}</span>`}</div>
    ${rows}
    <div class="dbody" style="border-top:1px solid var(--line)"><p class="dnote">These are your
      rules, not ours - change them on step 2 and this run is judged again. The sentences are
      the same ones Claude says in the chat.</p></div></div>`;
}

const OOS_ROWS = [["return_pct", "Would have made", "return"], ["trades", "Trades", ""],
                  ["win_rate", "Trades that won", "win rate"],
                  ["profit_factor", "Wins outweigh losses by", "profit factor"],
                  ["avg_r", "Made per dollar risked", "average R"]];

/** The months the rules were never shown. Rules written and tuned on the whole history will
 *  always look good on it; the only honest question is what they did afterwards. */
export function oosCard(r){
  const o = r.out_of_sample || {}, m = r.metrics || {};
  const from = o.from_ts;
  if (!isNum(from) || !o.trades) return `<div class="dcard">
    <div class="dhead"><h2>On the months it never saw</h2><span class="dnote">out of sample</span></div>
    <div class="dempty">${isNum(from) ? `The unseen part starts ${esc(fmtDay(from, true))}, and no trade opened in it.<br>
      <span class="dnote">Nothing to compare: the rules never fired in those months, which is
      itself worth knowing.</span>` : `This run did not keep an unseen part.<br>
      <span class="dnote">Re-run the strategy and the last quarter of the history is held back.</span>`}</div></div>`;
  const cell = (src, k) => {
    const v = src[k];
    if (!isNum(v)) return DASH;
    return k === "return_pct" ? fmtUsdS(PRACTICE_USD * v / 100, 0) : k === "trades" ? String(v)
         : k === "win_rate" ? Math.round(v * 100) + "%" : k === "avg_r" ? fmtUsd(v, 2)
         : v.toFixed(2) + "x";
  };
  return `<div class="dcard"><div class="dhead"><h2>On the months it never saw</h2>
      <span class="dnote">out of sample</span></div>
    <div class="dbody"><div class="cmpkv">
      <span></span><span class="n dnote">whole test</span><span class="n dnote">unseen part</span>
      ${OOS_ROWS.map(([k, label, sub]) => {
        // Win rate carries its Wilson range as a hover on each column, so neither the whole
        // test nor the thinner unseen tail is read as more certain than its trade count allows.
        const mTip = k === "win_rate" ? m.win_rate_says : "", oTip = k === "win_rate" ? o.win_rate_says : "";
        return `<span class="lab">${esc(label)}${sub ? `<small>${esc(sub)}</small>` : ""}</span>
        <span class="n ${k === "return_pct" && isNum(m[k]) ? (m[k] >= 0 ? "up" : "down") : ""}${mTip ? " jar" : ""}"${mTip ? ` data-tip="${esc(mTip)}"` : ""}>${cell(m, k)}</span>
        <span class="n ${k === "return_pct" && isNum(o[k]) ? (o[k] >= 0 ? "up" : "down") : ""}${oTip ? " jar" : ""}"${oTip ? ` data-tip="${esc(oTip)}"` : ""}>${cell(o, k)}</span>`;
      }).join("")}
      <span class="lab">Steadiness<small>Sharpe ratio</small></span>
      <span class="n">${isNum(m.sharpe) ? m.sharpe.toFixed(2) : DASH}</span>
      <span class="n faint jar" data-tip="Not measured on the unseen part alone. Steadiness and worst drop are read off the whole equity curve, which is drawn above.">${DASH}</span>
    </div>
    <p class="dnote" style="margin-top:12px">From ${esc(fmtDay(from, true))}. If the unseen part
      is much weaker than the whole, the rules learned the past rather than a pattern.</p></div></div>`;
}

/* ── is the edge real? three report-only checks, built from the run's own numbers ──
   None of these changes the verdict above; they put the result in context. The plain
   word leads, the jargon is a quiet sub-label, same as every other card. */

/** Break-even: the win rate the strategy needs just to cover its costs, against the win
 *  rate it got. A wide margin is headroom; a negative one means the wins are too small to
 *  pay for the losses and the costs. */
function breakEvenCard(be){
  if (!be || !isNum(be.win_rate_needed)) return "";
  const need = be.win_rate_needed, got = be.win_rate_actual, margin = be.margin;
  const ahead = isNum(margin) && margin >= 0;
  const pctw = v => isNum(v) ? Math.round(v * 100) + "%" : DASH;
  return `<div class="dcard"><div class="dhead"><h2>Win rate it needs to break even</h2>
      <span class="dnote">after fees and slippage</span></div>
    <div class="dbody"><div class="cmpkv">
      <span></span><span class="n dnote">needed</span><span class="n dnote">it got</span>
      <span class="lab">Win rate<small>share of trades that won</small></span>
      <span class="n">${pctw(need)}</span>
      <span class="n ${ahead ? "best" : "down"}">${pctw(got)}</span>
    </div>
    <p class="dnote" style="margin-top:12px">${ahead
      ? `It won <b class="up">${isNum(margin) ? (margin * 100).toFixed(1) : DASH} points</b> more
         often than it had to - that gap is its margin over just covering costs.`
      : `It won <b class="down">${isNum(margin) ? Math.abs(margin * 100).toFixed(1) : DASH} points</b>
         less often than it needed to, so the wins did not pay for the losses and the costs.`}
      The break-even win rate is <code>(L + c) / (W + L)</code> on per-trade returns: average
      loss ${pct1(be.avg_loss * 100)}, average win ${pct1(be.avg_win * 100)}, round-trip cost
      ${pct1(be.round_trip_cost * 100)}.</p></div></div>`;
}

/** Buy-and-hold: what one buy over the same window, paying the same costs once, would have
 *  done. Two comparisons: the raw return gap, and the gap once both sides take the same
 *  drawdown, because buy-and-hold is fully invested while the strategy risks a fraction. */
function baselineCard(bh, m){
  if (!bh || !isNum(bh.return_pct)) return "";
  const usd = v => isNum(v) ? fmtUsdS(PRACTICE_USD * v / 100, 0) : DASH;
  const edge = (e) => isNum(e)
    ? `<span class="n ${e >= 0 ? "best" : "down"}">${usd(e)}</span>`   // fmtUsdS already signs
    : `<span class="n">${DASH}</span>`;
  const ratio = v => isNum(v) ? v.toFixed(2) : DASH;
  const oos = bh.out_of_sample || {};
  const hasOos = isNum(oos.return_pct);
  // which side earned more per unit of worst drop, in plain words
  const sr = bh.return_per_drawdown, br = bh.baseline_return_per_drawdown;
  let verdict;
  if (isNum(sr) && isNum(br))
    verdict = sr > br ? `Per unit of worst drop the <b class="up">strategy</b> earned more (${ratio(sr)} against ${ratio(br)}), so it is the better deal for the risk it took.`
      : sr < br ? `Per unit of worst drop <b class="down">buying and holding</b> earned more (${ratio(br)} against ${ratio(sr)}), so the strategy did not pay for the risk it took.`
      : `Per unit of worst drop the two were even (${ratio(sr)} each).`;
  else verdict = "One side had no drawdown to divide by, so there is no per-risk comparison.";
  const scaled = isNum(bh.baseline_scaled_return_pct)
    ? ` Matched to the strategy's ${isNum(m.max_drawdown_pct) ? pct1(m.max_drawdown_pct) : DASH} worst drop,
        buy and hold returns about ${usd(bh.baseline_scaled_return_pct)}, an edge of
        ${isNum(bh.risk_adjusted_edge_pct) ? usd(bh.risk_adjusted_edge_pct) : DASH}.` : "";
  return `<div class="dcard"><div class="dhead"><h2>Against just buying and holding</h2>
      <span class="dnote">same market, same window, same costs</span></div>
    <div class="dbody"><div class="cmpkv">
      <span></span><span class="n dnote">strategy</span><span class="n dnote">buy and hold</span>
      <span class="lab">Would have made<small>return</small></span>
      <span class="n ${isNum(m.return_pct) && m.return_pct >= 0 ? "up" : "down"}">${usd(m.return_pct)}</span>
      <span class="n ${bh.return_pct >= 0 ? "up" : "down"}">${usd(bh.return_pct)}</span>
      <span class="lab">Worst drop<small>max drawdown</small></span>
      <span class="n">${isNum(m.max_drawdown_pct) ? pct1(m.max_drawdown_pct) : DASH}</span>
      <span class="n">${pct1(bh.max_drawdown_pct)}</span>
      <span class="lab">Made per unit of drop<small>return / worst drop</small></span>
      <span class="n ${isNum(sr) && isNum(br) && sr >= br ? "best" : ""}">${ratio(sr)}</span>
      <span class="n ${isNum(sr) && isNum(br) && br > sr ? "best" : ""}">${ratio(br)}</span>
    </div>
    <div class="cmpkv" style="margin-top:10px;grid-template-columns:1fr auto">
      <span class="lab">Raw edge over the baseline<small>return gap, whole test</small></span>${edge(bh.edge_pct)}
      ${hasOos ? `<span class="lab">Raw edge on the unseen part<small>return gap, out of sample</small></span>${edge(oos.edge_pct)}` : ""}
    </div>
    <p class="dnote" style="margin-top:12px">One buy at the window's first price and one sell at its
      last, charged the same fee and slippage. The raw gap is not like for like: buy and hold is
      fully invested while the strategy risks a fraction of equity per trade, so a bigger raw
      return usually comes with a far bigger drop. ${verdict}${scaled}</p></div></div>`;
}

/** Bad luck: the strategy's own trades re-drawn in a different order 2000 times, from a
 *  fixed seed. The one-in-twenty worst outcome is what a bad run of the same edge looks
 *  like - the headline result is one draw among many. */
function badLuckCard(bl){
  if (!bl || !isNum(bl.median_return_pct)) return "";
  const usd = v => isNum(v) ? fmtUsdS(PRACTICE_USD * v / 100, 0) : DASH;
  return `<div class="dcard"><div class="dhead"><h2>If the trades came in a different order</h2>
      <span class="dnote">${bl.runs} reshuffles, fixed seed</span></div>
    <div class="dbody"><div class="cmpkv">
      <span></span><span class="n dnote">typical</span><span class="n dnote">1 in 20 worst</span>
      <span class="lab">Return<small>end of the run</small></span>
      <span class="n ${bl.median_return_pct >= 0 ? "up" : "down"}">${usd(bl.median_return_pct)}</span>
      <span class="n ${bl.worst_return_pct >= 0 ? "up" : "down"}">${usd(bl.worst_return_pct)}</span>
      <span class="lab">Worst drop<small>max drawdown</small></span>
      <span class="n">${pct1(bl.median_max_drawdown_pct)}</span>
      <span class="n">${pct1(bl.worst_max_drawdown_pct)}</span>
    </div>
    <p class="dnote" style="margin-top:12px"><b class="${bl.share_losing > 0.5 ? "down" : ""}">${Math.round(bl.share_losing * 100)}%</b>
      of the reshuffles ended below the ${esc(fmtUsd(PRACTICE_USD, 0))} it started with. The same
      trades in a different order spread this wide, so read the headline result as one draw, not
      the only one.</p></div></div>`;
}

function edgeReal(r){
  const be = breakEvenCard(r.break_even), bh = baselineCard(r.buy_and_hold, r.metrics || {}),
        bl = badLuckCard(r.bad_luck);
  if (!be && !bh && !bl) return "";
  return `<div class="dcard" style="background:none;border:none;padding:0;box-shadow:none">
      <div class="dhead" style="padding-left:2px"><h2>Is the edge real?</h2>
        <span class="dnote">report only - none of this changes the verdict</span></div></div>
    ${bh}${be}${bl}`;
}

/** Multiple testing made visible: how many distinct variants (params, code version, market)
 *  this market was the best of, and - on a pass after many tries - a plain caution that a
 *  pass after many tries is weaker evidence. Report-only: it never changes the verdict. */
function variantsCard(r){
  const v = r.variants || {};
  const tried = v.on_market_tried || 0;
  if (tried <= 1 && !v.warn) return "";          // nothing worth a card on the first variant
  const head = `<div class="dhead"><h2>How many tries</h2>
      ${v.warn ? `<span class="dtag warn">best of ${tried}</span>`
               : `<span class="dnote">${tried} variants on this market</span>`}</div>`;
  const body = v.warn
    ? `<div class="dbody"><p class="cxsay warn" style="margin:0 0 8px">${esc(v.warning || "")}.</p>
        ${v.note ? `<p class="dnote">${esc(v.note)}</p>` : ""}
        <p class="dnote">A variant is a distinct set of parameters, code version, and
          market/timeframe. ${v.on_market_passed || 0} of the ${tried} tried on this market passed.</p></div>`
    : `<div class="dbody"><p class="dnote">${tried} distinct variants tried on this market so far
        (${v.on_market_passed || 0} passed). A variant is a distinct set of parameters, code version,
        and market/timeframe; re-running an unchanged one is not a new try.</p></div>`;
  return `<div class="dcard">${head}${body}</div>`;
}

/** Walk-forward: the same fixed rule run on several later blocks, each after an embargo gap.
 *  Report only, never a verdict. A rule tuned on the whole past can look good once; the
 *  question this answers is whether it kept working block after block, not just on average. */
export function walkForwardCard(r){
  const wf = r.walk_forward;
  if (!wf) return "";
  const res = wf.results || [];
  const head = `<div class="dhead"><h2>Does it hold up block by block</h2>
      <span class="dnote">walk-forward · report only</span></div>`;
  if (!res.length) return `<div class="dcard">${head}
    <div class="dempty">${esc(wf.note || "Not enough history to split into walk-forward blocks.")}<br>
      <span class="dnote">The settings are fixed, so this runs the one rule on later blocks
        without re-tuning. It needs more candles to carve out that many blocks around the gap.</span></div></div>`;
  const rows = res.map(b => `<tr>
    <td>#${b.index}</td>
    <td>${esc(fmtDay(b.from_ts, true))} to ${esc(fmtDay(b.to_ts, true))}</td>
    <td class="num ${isNum(b.return_pct) ? (b.return_pct >= 0 ? "up" : "down") : ""}" style="font-weight:600">${isNum(b.return_pct) ? esc(fmtUsdS(PRACTICE_USD * b.return_pct / 100, 0)) : DASH}</td>
    <td class="num">${isNum(b.max_drawdown_pct) ? esc(pct1(b.max_drawdown_pct)) : DASH}</td>
    <td class="num">${isNum(b.trades) ? b.trades : DASH}</td>
    <td class="num">${isNum(b.profit_factor) ? b.profit_factor.toFixed(2) + "x" : DASH}</td></tr>`).join("");
  return `<div class="dcard">${head}
    <div class="dbody">
      <p class="dnote" style="margin-top:0">${esc(String(wf.positive_blocks))} of ${res.length}
        blocks made money, best-to-worst spread ${esc(pct1(wf.return_spread_pct))}. Each block
        sits behind a ${esc(String(wf.gap_bars))}-candle embargo, about the length of a typical
        trade, so no position is counted across the seam.</p></div>
    <div class="tw"><table><thead><tr><th>Block</th><th>Period</th><th class="num">Return</th>
      <th class="num">Worst drop</th><th class="num">Trades</th>
      <th class="num"><span class="jar" data-tip="Profit factor: dollars won for every dollar lost in the block. Blank when the block had no losing trade.">Profit factor</span></th></tr></thead>
    <tbody>${rows}</tbody></table></div>
    <div class="dbody" style="border-top:1px solid var(--line)"><p class="dnote">The settings are
      fixed, so this is not a re-tune per block. It asks whether the one rule kept working on
      later months it was not shaped on, not whether a re-tuned rule would have.</p></div></div>`;
}

function changedCard(r, runs){
  const ch = r.changed_from_previous || [];
  const prev = runs.filter(x => x.n < r.n).slice(-1)[0];
  return `<div class="dcard"><div class="dhead"><h2>What Claude changed</h2>
      <span class="dnote">${prev ? `since try #${prev.n}` : "first try"}</span></div>
    ${ch.length ? `<div class="dbody"><div class="chg">${ch.map(c => `<div><b>→</b><span>${esc(c)}</span></div>`).join("")}</div>
      ${prev && prev.metrics ? `<p class="dnote" style="margin-top:10px">Try #${prev.n} made
        ${esc(fmtUsdS(isNum(prev.metrics.net_pnl) ? prev.metrics.net_pnl
                      : PRACTICE_USD * prev.metrics.return_pct / 100, 0))}
        with a ${esc(pct1(prev.metrics.max_drawdown_pct))} worst drop, over
        ${esc(String(prev.metrics.trades))} trades.</p>` : ""}</div>`
      : `<div class="dempty">${prev ? "Nothing was written down for this try." : "This is the first try, so there is nothing to compare it with."}<br>
        <span class="dnote">When Claude re-runs it, what it changed is written down here.</span></div>`}</div>`;
}

function testedCard(r){
  const c = r.costs || {}, fee = +c.fee_bps || 0, slip = +c.slippage_bps || 0;
  const o = r.out_of_sample || {};
  const kv = [
    ["Market", esc((r.symbols || []).filter(Boolean).join(", ") || DASH)],
    ["Candles", `${esc(r.timeframe || "")}${isNum(r.bars) ? `${r.timeframe ? " · " : ""}${r.bars.toLocaleString("en-US")} of them` : ""}` || DASH],
    ["Dates", isNum(r.from_ts) && isNum(r.to_ts)
      ? `${esc(fmtDay(r.from_ts, true))} to ${esc(fmtDay(r.to_ts, true))}`
      : `<span class="jar" data-tip="This run was made before the window was written down. The candle count beside it still stands.">not recorded</span>`],
    ["Unseen from", isNum(o.from_ts) ? esc(fmtDay(o.from_ts, true)) : DASH],
    ["Costs charged", fee || slip
      ? `${(fee / 100).toFixed(2)}% fee + ${(slip / 100).toFixed(2)}% slippage per side <span class="dnote">(${fee} + ${slip} bps)</span>`
      : `<span class="jar" data-tip="A result with no costs is the best case, not the likely one. Ask Claude to re-run it with fees.">no fees or slippage</span>`],
    ["Starting money", `${esc(fmtUsd(PRACTICE_USD, 0))}, the practice account`],
    ["Entries skipped", isNum(r.skipped_entries)
      ? `${r.skipped_entries}${r.skipped_entries ? ` <span class="dnote">- the stop would have sat on the wrong side of the price</span>` : ""}` : DASH],
    ["Price source", esc(r.data_source || DASH)],
    ["Strategy version", esc(r.version || DASH)],
    ["Settings", Object.keys(r.params || {}).length
      ? `<code>${esc(Object.entries(r.params).map(([k, v]) => `${k} ${v}`).join(" · "))}</code>` : DASH],
  ];
  return `<div class="dcard"><div class="dhead"><h2>Tested on</h2></div>
    <div class="dbody"><dl class="kv">${kv.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl></div></div>`;
}

function spread(trades){
  const wins = trades.filter(t => t.pnl > 0).map(t => t.pnl).sort((a, b) => a - b);
  const losses = trades.filter(t => t.pnl <= 0).map(t => t.pnl).sort((a, b) => a - b);
  const mid = a => a.length ? a[Math.floor(a.length / 2)] : null;
  return [["biggest win", wins[wins.length - 1], "up"], ["biggest loss", losses[0], "down"],
          ["typical win", mid(wins), "up"], ["typical loss", mid(losses), "down"]];
}

export function btDetail(r, runs){
  const m = r.metrics || {}, pass = r.verdict === "pass";
  const curve = r.equity_curve || [], trades = r.trades || [];
  const tries = runs.length, stage = (D.stages || []).find(s => s.strategy === r.strategy) || {};
  const onPaper = stage.stage === "paper" || stage.stage === "live";
  const W = chartW(true);
  const oosFrom = (r.out_of_sample || {}).from_ts;
  return `${crumb(1, "Step 2 · Backtest")}
  <div class="dethead">
    <div class="who"><div class="nmtop"><h1><a class="stratlink" href="${stratHref(r.strategy)}"
        title="Open the ${esc(r.strategy)} strategy page">${esc(r.strategy)}<span class="mxgo" aria-hidden="true">→</span></a></h1>
      ${pass ? `<span class="dtag good">passed</span>` : `<span class="dtag bad">failed</span>`}
      ${tries > 1 ? `<select class="trypick" data-dettry aria-label="Which try">
          ${runs.slice().sort((a, b) => b.n - a.n).map(x => `<option value="${x.n}" ${x.n === r.n ? "selected" : ""}>try #${x.n} of ${tries} · ${x.verdict === "pass" ? "passed" : "failed"}</option>`).join("")}
        </select>` : `<span class="dtag">try #${r.n}</span>`}</div>
      <div class="sub">${testedOn({...stage, latest_run: r, markets: r.symbols, timeframe: r.timeframe})}
        ${isNum(r.started_at) ? ` · ran ${esc(fmtDT(r.started_at * 1000))}` : ""}</div></div>
    <div class="act">
      ${onPaper ? `<button class="dbtn done">${stage.stage === "live" ? "Trading real money" : "On paper · step 3"}</button>`
        : pass ? `<button class="dbtn primary" data-topaper="${esc(r.strategy)}">Try it on paper</button>`
        : `<button class="dbtn" disabled>Try it on paper</button>
           <p class="dnote">Unlocks when it passes your rules. The list below says which it missed, in your numbers.</p>`}</div>
  </div>

  <div class="dcard"><div class="dbody">${statStrip(BT_STATS, {...m, rules: r.rules, all_trades: trades}, r.missed, r.says, true)}</div></div>

  ${variantsCard(r)}

  <div class="dcard"><div class="dhead"><h2>How ${esc(fmtUsd(PRACTICE_USD, 0))} would have grown</h2>
      <span class="dnote">${isNum(r.bars) ? `${r.bars.toLocaleString("en-US")} candles` : ""}</span></div>
    ${curve.length > 1 ? `<div class="dbody">
      <div class="legend"><span><i class="ln"></i>practice account</span>
        <span><i class="ds"></i>${esc(fmtUsd(PRACTICE_USD, 0))} to start</span>
        ${isNum(oosFrom) ? `<span><i class="bd"></i>unseen part - Claude tuned the rules without looking at these months</span>` : ""}</div>
      ${eqChart(curve, {w: W, band: isNum(oosFrom) ? [oosFrom, curve[curve.length - 1][0]] : null,
                        bandSay: W < 600 ? "unseen" : `unseen from ${fmtDay(oosFrom, true)}`})}
      <p class="dnote" style="margin-top:8px">The shaded part is the honest part: the rules were
        written and adjusted on the months before it, then run on these without changes. If the
        line only climbs on the left, the rules learned the past rather than a pattern.</p></div>`
      : `<div class="dempty">This try was run before curves were kept.<br>
        <span class="dnote">Re-run the strategy and the next result draws it. The numbers above still stand.</span></div>`}</div>

  <div class="g2"><div>${rulesVerdict(r)}</div><div>${oosCard(r)}</div></div>

  ${edgeReal(r)}
  ${walkForwardCard(r)}

  <div class="g2">
    <div class="dcard"><div class="dhead"><h2>How the trades went</h2>
        <span class="dnote">${isNum(m.trades) ? `${m.trades} round trips` : ""}</span></div>
      ${trades.length > 1 ? `<div class="dbody">${histChart(trades, {w: chartW(false)})}
        <p class="dnote" style="margin-top:6px">Each bar is a group of trades by how much they made
          or lost. A healthy shape is many small losses on the left and a longer tail of wins on
          the right.</p>
        <div class="hist">${spread(trades).map(([label, v, tone]) => `<div class="btstat">
          <b class="${isNum(v) ? tone : ""}">${esc(fmtUsdS(v, 0))}</b><span>${esc(label)}</span></div>`).join("")}</div></div>`
        : `<div class="dempty">The trades themselves were not kept for this try.<br>
          <span class="dnote">Only the totals above were recorded. Run it again and every trade is kept.</span></div>`}</div>
    <div class="dstack">${changedCard(r, runs)}${testedCard(r)}</div>
  </div>

  <div class="dcard">${trades.length
    ? tradeTable(trades, {title: "Every trade", oosFrom})
    : `<div class="dhead"><h2>Every trade</h2></div><div class="dempty">The trade list was not kept
       for this try.<br><span class="dnote">Only the totals were recorded. Run it again and every
       trade is kept.</span></div>`}</div>`;
}

/* ── the paper page ───────────────────────────────────────────────────────── */

function liveRow(t){
  const rows = (S.data && S.data.active) || [];
  return rows.find(x => x.strategy === t.strategy && x.symbol === t.symbol) || null;
}

/** What it is holding at this second and what finished last. A running thing is about the
 *  trade it is in, which the track cannot know: the position lives in the live state. */
function nowCard(t){
  const r = liveRow(t), o = r && r.open_trade, lt = t.last_trade;
  const side = o ? String(o.side).toUpperCase() : "";
  return `<div class="dcard"><div class="now2">
    <div><div class="nowline"><i class="${o ? (o.side === "short" ? "short" : "on") : ""}"></i>Holding right now</div>
      <div class="nowbig ${o ? (o.side === "short" ? "down" : "up") : ""}">${o
        ? `${esc(side)}<small>from ${esc(fmtUsd(o.entry, 0))}</small>`
        : `<span class="flat faint">${r ? "Nothing" : "Not reporting"}</span>`}</div>
      <div class="nowsub">${o
        ? `Opened ${esc(ago(o.entry_ts))}${isNum(o.unrealized_pct)
            ? ` · <b class="${o.unrealized_pct >= 0 ? "up" : "down"}">${esc(fmtPct(o.unrealized_pct, 2))}</b> so far,` : ","}
           which is not counted in the numbers below until it closes.`
        : r ? `Not in a trade. ${esc(r.state || "Watching")}, last price ${esc(fmtUsd(r.price, 0))}.
               A candle where nothing changes is not news.`
            : `Nothing is reporting on this one right now. The numbers below are still the track.`}</div></div>
    <div><div class="nowline"><i></i>Last closed trade</div>
      <div class="nowbig ${lt ? (lt.pnl >= 0 ? "up" : "down") : ""}">${lt
        ? `${esc(fmtUsdS(lt.pnl, 0))}<small>${esc(fmtPct(lt.pnl_pct, 1))} · ${isNum(lt.r) ? esc((lt.r > 0 ? "+" : "−") + Math.abs(lt.r).toFixed(1) + "R") : DASH}</small>`
        : `<span class="flat faint">None yet</span>`}</div>
      <div class="nowsub">${lt
        ? `A ${esc(lt.side)}, closed ${esc(ago(lt.exit_ts))} on <b>${esc(REASON[lt.exit_reason] || lt.exit_reason)}</b>.
           Round trips are counted the moment they close.`
        : `Nothing has closed since this went on paper. The first line appears when a trade opens
           and then closes.`}</div></div>
  </div></div>`;
}

const PAPER_CMP = [["win_rate", "Trades that won", "win rate", v => Math.round(v * 100) + "%", true],
                   ["avg_r", "Made per dollar risked", "average R", v => fmtUsd(v, 2), true],
                   ["profit_factor", "Wins outweigh losses by", "profit factor", v => v.toFixed(2) + "x", true],
                   ["max_drawdown_pct", "Worst drop", "max drawdown", v => pct1(v), false],
                   ["sharpe", "Steadiness", "Sharpe ratio", v => v.toFixed(2), true],
                   ["trades", "Trades", "", v => String(v), null],
                   ["return_pct", "Made", "return", v => fmtUsdS(PRACTICE_USD * v / 100, 0), null]];

/** One honest line about the win rate gap: is paper inside the range the backtest implies for
 *  this many trades, or worse than it beyond luck, and how many more trades would settle it.
 *  All of the maths is server side (dashboard/stats.py); this only renders the verdict. */
export function vsBacktestVerdict(v){
  if (!v) return "";
  const obs = Math.round(v.observed * 100), lo = Math.floor(v.lo * 100), hi = Math.ceil(v.hi * 100);
  const band = `${lo} to ${hi}%`, more = v.more_trades_needed;
  const moreSay = isNum(more) && more > 0
    ? ` About ${more} more trade${more === 1 ? "" : "s"} would tell a ${Math.round(v.gap * 100)} point gap apart.` : "";
  if (v.verdict === "worse") return `<p class="dnote vsbt bad" style="margin-top:12px">Win rate ${obs}% is
    below the ${band} the backtest implies for ${v.n} trades, so worse than the backtest beyond what
    ${v.n} trades could do by luck.${moreSay}</p>`;
  if (v.verdict === "better") return `<p class="dnote vsbt" style="margin-top:12px">Win rate ${obs}% is
    above the ${band} the backtest implies for ${v.n} trades.${moreSay}</p>`;
  return `<p class="dnote vsbt" style="margin-top:12px">Win rate ${obs}% is inside the ${band} the backtest
    implies for ${v.n} trades, so too close to call it worse yet.${moreSay}</p>`;
}

/** Paper against the backtest, which is the only reason paper runs at all: same rules, same
 *  engine, today's prices. The lines that do not depend on how long it ran come first, and
 *  the dollar line last with the warning that it is not a fair fight. */
export function paperVsBacktest(t, run){
  const p = t.metrics, b = run && run.metrics;
  if (!p || !b) return `<div class="dcard"><div class="dhead"><h2>Paper against the backtest</h2>
      <span class="dnote">same rules, same engine, today's prices</span></div>
    <div class="dempty">${!b ? "No backtest on record to compare with." : "Nothing to compare yet."}<br>
      <span class="dnote">${!b ? "Ask Claude to backtest this strategy and the two sit side by side here."
        : "Once 50 candles have passed, paper's numbers appear here next to the backtest's, line for line."}</span></div></div>`;
  return `<div class="dcard"><div class="dhead"><h2>Paper against the backtest</h2>
      <span class="dnote">same rules, same engine, today's prices</span></div>
    <div class="dbody"><div class="cmpkv">
      <span></span><span class="n dnote">paper · ${esc(String(t.days))} days</span>
      <span class="n dnote">backtest</span>
      ${PAPER_CMP.map(([k, label, sub, fmt, higher]) => {
        const a = p[k], c = b[k];
        const cmp = higher === null || !isNum(a) || !isNum(c) || a === c ? ""
                  : (higher ? a > c : a < c) ? "a" : "b";
        // The win rate line carries its honest range as a hover on each side, so a short
        // paper run is never read as more certain than it is.
        const aTip = k === "win_rate" ? p.win_rate_says : "", cTip = k === "win_rate" ? b.win_rate_says : "";
        return `<span class="lab">${esc(label)}${sub ? `<small>${esc(sub)}</small>` : ""}</span>
          <span class="n ${cmp === "a" ? "best" : ""}${aTip ? " jar" : ""}"${aTip ? ` data-tip="${esc(aTip)}"` : ""}>${isNum(a) ? esc(fmt(a)) : DASH}</span>
          <span class="n ${cmp === "b" ? "best" : ""}${cTip ? " jar" : ""}"${cTip ? ` data-tip="${esc(cTip)}"` : ""}>${isNum(c) ? esc(fmt(c)) : DASH}</span>`;
      }).join("")}
    </div>
    ${vsBacktestVerdict(t.vs_backtest)}
    <p class="dnote" style="margin-top:12px">Green is the better of the two. The dollar line is not
      a fair fight - ${esc(String(t.days))} days against the whole test - so read the lines above it,
      which do not depend on how long it ran. Paper behind the backtest on them is the first sign
      the edge was fitted to the past.</p></div></div>`;
}

function gatesCard(t){
  const r = t.readiness || {}, live = t.also_live_on || [];
  const bar = (have, need, label, note) => {
    const pct = isNum(have) && need ? Math.max(0, Math.min(100, have / need * 100)) : 0;
    return `<div class="gate ${pct >= 100 ? "ok" : ""}"><span>${isNum(have) ? have : DASH} of ${need} ${label}
      ${note ? `<small>${esc(note)}</small>` : ""}</span><i><b style="width:${pct.toFixed(1)}%"></b></i></div>`;
  };
  if (!isNum(r.days_need)) return `<div class="dcard"><div class="dhead"><h2>Ready for real money?</h2></div>
    <div class="dbody"><p class="dnote">${esc(r.says || "")}</p></div></div>`;
  // "0 more" under a bar that is already full reads as a gate that is still open
  const short = (have, need) => Math.max(0, need - (have || 0));
  const more = (have, need) => short(have, need) ? `${short(have, need)} more` : "";
  return `<div class="dcard"><div class="dhead"><h2>Ready for real money?</h2>
      ${r.ready ? `<span class="dtag good">ready</span>` : `<span class="dtag">not yet</span>`}</div>
    <div class="dbody">
      <div class="gates big">
        ${bar(r.days, r.days_need, r.days_need === 1 ? "day" : "days", more(r.days, r.days_need))}
        ${bar(t.trades, r.trades_need, "trades", isNum(t.trades) ? more(t.trades, r.trades_need) : "not counted yet")}
      </div>
      <p class="dnote" style="margin-top:12px">${r.ready
        ? `Ready for real money.${live.length ? ` Taken live on <b style="color:var(--text)">${esc(live.join(", "))}</b>.` : ""}
           Paper keeps running here as the control: if live falls behind paper, the exchange is
           costing you more than the strategy is making.`
        : `${esc(r.says || "")} Both, not either: enough days without trades means it barely fires,
           enough trades in few days means it has only seen one kind of market.`}</p></div>
    <div class="dbody" style="border-top:1px solid var(--line);display:flex;gap:10px;align-items:center;flex-wrap:wrap">
      ${live.length ? `<button class="dbtn done">Live · paper continues</button>
        <button class="dbtn" data-step="3">Step 4 · Live</button>`
        : `<button class="dbtn ${r.ready ? "primary" : ""}" data-golive="${esc(t.strategy)}|${esc(t.symbol)}" ${r.ready ? "" : "disabled"}>Go live</button>
           <span class="dnote">${r.ready ? "Only you can switch an exchange on." : "Unlocks when both bars fill. Only you can switch an exchange on."}</span>`}</div></div>`;
}

function fromCard(run){
  if (!run) return `<div class="dcard"><div class="dhead"><h2>Where it came from</h2></div>
    <div class="dempty">No backtest on record for this strategy.</div></div>`;
  const pass = run.verdict === "pass";
  return `<div class="dcard"><div class="dhead"><h2>Where it came from</h2>
      ${pass ? `<span class="dtag good">passed</span>` : `<span class="dtag bad">failed</span>`}</div>
    <div class="dbody">
      <div class="dnote" style="margin-bottom:10px">Try #${run.n}${isNum(run.started_at) ? ` · tested ${esc(fmtDay(run.started_at * 1000, true))}` : ""}
        · ${esc((run.symbols || []).filter(Boolean).join(", "))} · ${esc(run.timeframe || "")}</div>
      ${statStrip(BT_STATS, run.metrics || {}, run.missed, run.says)}
      <p class="dnote" style="margin-top:12px"><button class="dbtn" data-detbt="${esc(run.strategy)}|${run.n}"
        style="padding:2px 8px">See the backtest</button></p></div></div>`;
}

/** The candles paper is still waiting for. Five dashes under five labels cannot be told from
 *  a broken data source, and for a 4-hour strategy the wait is days, which is the one thing
 *  this state has to say. */
const TF_MS = {m: 60e3, h: 36e5, d: 864e5, w: 6048e5};
export function warmUp(t){
  const need = t.bars_need || 50, have = t.bars || 0;
  const m = /^(\d+)([mhdw])$/.exec(t.timeframe || "");
  const ms = m ? +m[1] * TF_MS[m[2]] * Math.max(0, need - have) : 0;
  const when = !ms ? "" : ms < 36e5 ? `about ${Math.round(ms / 6e4)} more minutes`
    : ms < 864e5 ? `about ${Math.round(ms / 36e5)} more hours` : `about ${Math.round(ms / 864e5)} more days`;
  return `<div style="padding:28px 20px 24px;text-align:center">
    <div style="color:var(--text);font-size:14px;font-weight:500">${esc(t.says || "Too early to say anything yet.")}</div>
    <div class="gates big" style="max-width:360px;margin:16px auto 0"><div class="gate">
      <span>${have} / ${need} candles${when ? `<small>${esc(when)}</small>` : ""}</span>
      <i><b style="width:${Math.min(100, have / need * 100).toFixed(1)}%"></b></i></div></div>
    <p class="dnote" style="margin:14px auto 0;max-width:52ch">Paper keeps every number back until
      ${need} candles have passed. A return computed from ${have} would be a claim, not a result -
      and the first few days of any strategy look like luck either way.</p></div>`;
}

export function paperDetail(t, run){
  const live = t.also_live_on || [], r = t.readiness || {}, curve = t.equity_curve || [];
  const closed = t.closed || [];
  const W = chartW(true);
  const partial = t.complete === false && isNum(t.from_ts);
  return `${crumb(2, "Step 3 · Paper")}
  <div class="dethead">
    <div class="who"><div class="nmtop"><h1><a class="stratlink" href="${stratHref(t.strategy, t.symbol)}"
        title="Open the ${esc(t.strategy)} strategy page">${esc(t.strategy)}<span class="mxgo" aria-hidden="true">→</span></a></h1>
      ${r.ready ? `<span class="dtag good">ready</span>` : ""}
      ${live.length ? `<span class="dtag live">live on ${esc(live.join(", "))}</span>` : ""}
      <span class="dtag paper">on paper · ${esc(String(t.days))} day${t.days === 1 ? "" : "s"}</span></div>
      <div class="sub"><b>${esc(t.symbol)}</b> · <b>${esc(t.timeframe || "")} candles</b> ·
        on paper since ${esc(fmtDay(t.since * 1000, true))}${afterCosts(t)}
        ${partial ? ` · <span class="jar" data-tip="Paper has been running longer than the price history on hand, so these figures start later than the day it began.">measured from ${esc(fmtDay(t.from_ts))} - part of the run</span>` : ""}</div></div>
    <div class="act">
      ${live.length ? `<button class="dbtn done">Live · paper continues</button>`
        : `<button class="dbtn ${r.ready ? "primary" : ""}" data-golive="${esc(t.strategy)}|${esc(t.symbol)}" ${r.ready ? "" : "disabled"}>Go live</button>
           <p class="dnote">${esc(r.says || "")}</p>`}</div>
  </div>

  ${nowCard(t)}

  <div class="dcard"><div class="dbody">${statStrip(PAPER_STATS, t, [], [], true)}</div></div>

  <div class="dcard"><div class="dhead"><h2>${esc(fmtUsd(PRACTICE_USD, 0))} on paper, so far</h2>
      <span class="dnote">${isNum(t.bars) ? `${t.bars.toLocaleString("en-US")} candles` : ""}</span></div>
    ${curve.length > 1 ? `<div class="dbody">
      <div class="legend"><span><i class="ln"></i>practice account</span>
        <span><i class="ds"></i>${esc(fmtUsd(PRACTICE_USD, 0))} to start</span>
        ${partial ? `<span><i class="bd"></i>before ${esc(fmtDay(t.from_ts))} - no price history on hand</span>` : ""}</div>
      ${eqChart(curve, {w: W, from: partial ? t.since * 1000 : null,
                        band: partial ? [t.since * 1000, curve[0][0]] : null, bandFill: "var(--band)"})}
      <p class="dnote" style="margin-top:8px">Marked to market every candle, so the line moves while
        a trade is open.${partial ? ` The first stretch is missing: the price source keeps a fixed
        number of candles and paper has outrun them.` : ""}</p></div>`
      : t.metrics ? `<div class="dempty">No curve for this run yet.</div>` : warmUp(t)}</div>

  <div class="g2"><div>${paperVsBacktest(t, run)}</div>
    <div class="dstack">${gatesCard(t)}${fromCard(run)}</div></div>

  <div class="dcard">${closed.length
    ? tradeTable(closed, {title: "Every trade on paper"})
    : `<div class="dhead"><h2>Every trade on paper</h2><span class="dnote">none yet</span></div>
       <div class="dempty">No trade has opened and closed yet.<br><span class="dnote">The strategy is
       watching every ${esc(t.timeframe || "")} candle. The first line appears when its rules fire.</span></div>`}</div>`;
}

/* ── the page ─────────────────────────────────────────────────────────────── */

/** The backtest a paper track is the forward test of. Nothing records which run a
 *  deployment came from, so it is the last one that passed, or simply the last one. */
function pickRun(runs){
  const passed = runs.filter(x => x.verdict === "pass");
  return (passed.length ? passed : runs).slice(-1)[0] || null;
}

export function detailHTML(){
  if (!DET.kind) return "";
  const step = DET.kind === "paper" ? 2 : 1;
  const back = crumb(step, DET.kind === "paper" ? "Step 3 · Paper" : "Step 2 · Backtest");
  if (DET.err) return `<div class="det">${back}<div class="dcard"><div class="dempty">Could not read it:
    ${esc(DET.err)}<br><span class="dnote">The dashboard is still running; this is the server
    not answering. Nothing has been changed.</span></div></div></div>`;
  if (!DET.data) return `<div class="det">${back}<div class="dcard"><div class="dempty">Loading…</div></div></div>`;
  const runs = ((D.runs && D.runs.runs) || []).filter(x => x.strategy === DET.strategy)
                                              .sort((a, b) => a.n - b.n);
  const body = DET.kind === "paper"
    ? paperDetail(DET.data, pickRun(runs))
    : btDetail(DET.data, runs.length ? runs : [DET.data]);
  return `<div class="det">${body}</div>`;
}
