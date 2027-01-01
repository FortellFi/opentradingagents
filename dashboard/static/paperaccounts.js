/** Paper accounts under a rule set, read from /api/paper-account (saved files only).
 *
 * Two places show them: the What if page (`paperAccountsSection`: the shared accounts and the saved
 * replays) and the Desk's Paper step (`paperTestSection`: a group of many solo accounts). Nothing
 * here can send an order or change an account: the command line starts and stops them, the dashboard's
 * background thread keeps the accounts fresh, and a group has a refresh process of its own.
 * Top-level names start with pa or pt, so the render tests can inline this beside other modules. */
import {MINUS, esc, isNum, pct1, fmtPct} from "./util.js";
import {fmtP, fmtUsd, fmtUsdS, itip, now, render} from "./state.js";
import {getJSON} from "./app.js";

/* ── shared by both ──────────────────────────────────────────────────────── */

// data: the last answer; open: which "Trades" lists the user opened, kept over a repaint; plots:
// what each equity chart drew, for the pointer
export const PA = {data: null, err: null, busy: false, at: 0, open: {}, plots: {}};
const PA_EVERY_MS = 30000;

/** Ask again at most every 30 seconds, and repaint only when something changed. */
export async function ensurePaperAccounts(){
  if (PA.busy || (PA.at && now() - PA.at < PA_EVERY_MS)) return;
  PA.busy = true;
  let data = null, err = null;
  try { data = await getJSON("/api/paper-account"); } catch (e){ err = e.message || "no answer"; }
  const same = err === PA.err && (err || JSON.stringify(data) === JSON.stringify(PA.data));
  if (data) PA.data = data;
  PA.err = err; PA.at = now(); PA.busy = false;
  if (!same) render();
}

const PA_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const paDay = ms => { const d = new Date(ms); return `${d.getUTCDate()} ${PA_MON[d.getUTCMonth()]}`; };
const paTime = ms => { const d = new Date(ms), p = n => String(n).padStart(2, "0"); return `${paDay(ms)}, ${p(d.getUTCHours())}:${p(d.getUTCMinutes())} UTC`; };
const paTone = v => !isNum(v) || v === 0 ? "" : v > 0 ? "up" : "down";
const paR = v => isNum(v) ? `${v > 0 ? "+" : v < 0 ? MINUS : ""}${Math.abs(v).toFixed(2)} R` : "n/a";
const paShare = v => isNum(v) ? `${Math.round(100 * v)}%` : "n/a";
const paMarket = leg => { const s = String(leg || ""), i = s.lastIndexOf(":"); return i < 0 ? s : s.slice(i + 1); };
const PA_ENDED = {target: "hit target", stop: "hit stop", trailing_stop: "trailing stop", stop_gap: "gapped through stop",
  signal: "exit signal", time_limit: "time limit", breach: "loss limit reached", passed: "target reached"};
const paWhy = r => PA_ENDED[r] || String(r || "").replace(/_/g, " ");
const paNote = (text, cls) => `<div class="pa-note${cls ? " " + cls : ""}">${text}</div>`;
const paFact = (k, v, tip) => `<div class="pa-fact"><span class="k">${esc(k)}${tip ? itip(tip) : ""}</span><span class="v">${v}</span></div>`;

/** The equity line between its target and its loss limit. Words and values sit in HTML around the
 *  stretched SVG, so no text is stretched. */
function paChart(id, curve, target, limit, start){
  const pts = (curve || []).filter(p => Array.isArray(p) && isNum(p[0]) && isNum(p[1]));
  if (pts.length < 2){ delete PA.plots[id]; return paNote("The equity line starts after two candles."); }
  const x0 = pts[0][0], x1 = pts[pts.length - 1][0];
  const all = pts.map(p => p[1]).concat([target, limit, start].filter(isNum));
  const pad = (Math.max(...all) - Math.min(...all)) * .06 || 1, lo = Math.min(...all) - pad, hi = Math.max(...all) + pad;
  const x = t => (x1 === x0 ? 50 : (t - x0) / (x1 - x0) * 100).toFixed(2), y = v => (100 - (v - lo) / (hi - lo) * 100).toFixed(2);
  const rule = (v, cls) => isNum(v) ? `<line x1="0" x2="100" y1="${y(v)}" y2="${y(v)}" class="${cls}" vector-effect="non-scaling-stroke"/>` : "";
  const label = (v, word, cls) => isNum(v) ? `<span class="${cls}" style="top:${y(v)}%">${esc(fmtUsd(v, 0))}<i>${word}</i></span>` : "";
  PA.plots[id] = {pts, x0, x1, lo, hi};
  return `<div class="pa-plot" data-paplot="${esc(id)}">
    <div class="pa-y">${label(target, "target", "up")}${label(start, "start", "")}${label(limit, "limit", "down")}</div>
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Equity between the loss limit and the target">
      ${rule(target, "t")}${rule(start, "s")}${rule(limit, "l")}
      <path d="M${pts.map(p => `${x(p[0])},${y(p[1])}`).join(" L")}" fill="none" vector-effect="non-scaling-stroke"/></svg>
    <span class="pa-hair" hidden></span><span class="pa-read" role="status" hidden></span>
    <div class="pa-x"><span>${paDay(x0)}</span><span>${paDay(x1)}</span></div></div>`;
}
function paPointer(e){
  const plot = e.target && e.target.closest ? e.target.closest("[data-paplot]") : null;
  document.querySelectorAll(".pa-hair,.pa-read").forEach(el => { if (!plot || !plot.contains(el)) el.hidden = true; });
  const p = plot && PA.plots[plot.dataset.paplot];
  if (!p) return;
  const box = plot.querySelector("svg").getBoundingClientRect(), own = plot.getBoundingClientRect();
  const t = p.x0 + Math.max(0, Math.min(1, (e.clientX - box.left) / (box.width || 1))) * (p.x1 - p.x0);
  const near = p.pts.reduce((a, b) => Math.abs(b[0] - t) < Math.abs(a[0] - t) ? b : a);
  const left = box.left - own.left + (p.x1 === p.x0 ? .5 : (near[0] - p.x0) / (p.x1 - p.x0)) * box.width;
  const hair = plot.querySelector(".pa-hair"), read = plot.querySelector(".pa-read");
  hair.hidden = read.hidden = false; hair.style.left = `${left}px`;
  read.textContent = `${paTime(near[0])}: ${fmtUsd(near[1], 2)}`;
  read.style.left = `${Math.max(0, Math.min(left - read.offsetWidth / 2, own.width - read.offsetWidth))}px`;
}

/** Closed trades under column names; each cell carries its own name for a narrow screen. */
function paTrades(id, rows, withR){
  if (!rows.length) return paNote("No closed trade yet.");
  const shown = rows.slice(-100).reverse();
  const cell = (k, v, cls) => `<span data-k="${k}"${cls ? ` class="${cls}"` : ""}>${v}</span>`;
  return `<details class="pa-more" data-paopen="${esc(id)}"${PA.open[id] ? " open" : ""}><summary>Closed trades (${rows.length})</summary>
    <div class="pa-trades"><div class="pa-tr head"><span>Market</span><span>Side</span><span>Entry</span><span>Exit</span><span>Ended</span><span class="num">Result</span></div>
    ${shown.map(t => `<div class="pa-tr">${cell("Market", esc(paMarket(t.leg || id)))}${cell("Side", esc(t.side || ""))}${cell("Entry", fmtP(t.entry))}${cell("Exit", fmtP(t.exit))}${cell("Ended", esc(paWhy(t.exit_reason)))}${
      cell("Result", withR ? paR(t.r) : fmtUsdS(t.pnl, 2), "num " + paTone(t.pnl))}</div>`).join("")}
    ${rows.length > shown.length ? paNote(`The newest ${shown.length} of ${rows.length}.`) : ""}</div></details>`;
}

/* ── the What if page: shared accounts and saved replays ─────────────────── */

export function paperAccountsSection(data, st){
  st = st || PA;
  const accounts = (data && data.accounts) || [], waiting = (data && data.waiting) || [], damaged = (data && data.damaged) || [];
  const replays = ((data && data.replays) || []).filter(r => (r.results || []).length), groups = (data && data.groups) || [];
  let body;
  if (!data) body = paNote(st.err ? `Could not load the paper accounts: ${esc(st.err)}. This page tries again by itself.` : "Loading the paper accounts…");
  else {
    body = (accounts.length ? `<div class="pa-cards">${accounts.map(paCard).join("")}</div>` : "")
      + (waiting.length ? paNote(`Not worked out yet: ${waiting.map(esc).join(", ")}. The first result comes within a few minutes.`) : "")
      + (damaged.length ? paNote(`Cannot be read, the file is damaged: ${damaged.map(esc).join(", ")}.`, "warn") : "")
      + replays.map(paReplay).join("")
      + (groups.length ? `<p class="pa-link"><a data-view="desk" data-stage="paper" role="button" tabindex="0">Paper test: ${groups.reduce((n, g) => n + (g.pairs || 0), 0).toLocaleString("en-US")} solo accounts on the Desk's Paper step</a></p>` : "");
    if (!body) body = `<div class="pa-empty"><b>No paper account yet</b>
      <span>See what your strategies would do together on an account with a profit target and loss limits. Ask your agent: "Replay my strategies on the example evaluation rules".</span>
      <code>opentradingagents paper-account replay --rules example-evaluation --strategies NAME:SYMBOL --save first-look</code></div>`;
  }
  return `<section class="pa" aria-label="Paper accounts">
    <header class="pa-head"><h2>Paper accounts</h2>${itip("Several strategies on one paper account that follows a set of rules. No real money and no order: nothing here is part of your real account.")}<span class="pa-tag">Paper</span>${
      data && data.refreshed_at ? `<span class="pa-when">Updated ${paTime(data.refreshed_at)}</span>` : ""}</header>${body}</section>`;
}

function paStatus(a){
  if (a.status === "passed") return ["Passed", "up"];
  if (a.status === "failed") return [a.reason === "daily_loss" ? "Failed at the daily loss limit" : "Failed at the max loss limit", "down"];
  return a.stopped_at ? ["Stopped", ""] : a.as_of < a.start_ts ? ["Not started", ""] : ["Running", ""];
}

function paCard(a){
  const [word, tone] = paStatus(a), f = a.floors || {}, value = a.final_equity, live = a.status === "running" && !a.stopped_at;
  const profit = isNum(value) && isNum(a.start_balance) ? value - a.start_balance : null;
  const held = live && a.best_day && a.best_day.held_bars, skipped = Object.entries(a.skipped || {});
  const best = a.best_day ? paFact("Best day", `${isNum(a.best_day.share_pct) ? Math.round(a.best_day.share_pct) + "%" : "n/a"} <small>max ${esc(a.best_day.max_pct)}%</small>`,
    "The best day as a share of all profitable days together. Over the maximum, the target does not count as a pass yet.") : "";
  return `<article class="pa-card">
    <header><div><h3>${esc(a.id)}</h3><span class="mut">Rules: ${esc(a.rules)}</span></div><span class="pa-st ${tone}">${word}</span></header>
    <div class="pa-legs">${(a.legs || []).map(l => `<span>${esc(l.strategy)} <b>${esc(paMarket(l.symbol))}</b></span>`).join("")}</div>
    <div class="pa-big"><span class="v">${fmtUsd(value, 2)}</span><span class="${paTone(profit)}">${fmtUsdS(profit, 2)} (${fmtPct(a.return_pct)})</span></div>
    ${live ? `<div class="pa-facts two">${paFact("Room to the max loss", fmtUsd(value - f.max_loss, 2))}${paFact("Room to today's limit", isNum(f.daily_loss) ? fmtUsd(value - f.daily_loss, 2) : "no daily limit")}</div>` : ""}
    ${held ? paNote("The target was reached, but the best day is too large a share. Not a pass yet.", "warn") : ""}
    ${paChart(a.id, a.curve, a.target_equity, f.max_loss, a.start_balance)}
    <div class="pa-facts">${paFact("Days", a.days)}${paFact("Trades", a.trades)}${paFact("Wins", a.wins)}${paFact("Worst drop", pct1(a.worst_drop_pct), "From the highest equity, as a share of the start balance.")}${
      paFact("Fees", fmtUsd(a.fees_usd, 2))}${paFact("Funding", fmtUsd(a.funding_usd, 2), "What open trades paid. Below zero: they earned it.")}${best}</div>
    ${skipped.length ? `<div class="pa-line"><span class="k">Entries that did not fit${itip("The account had no room for them: too little margin, the most open positions, or under the smallest order.")}</span>${skipped.map(([k, n]) => `<span>${esc(k)} <b>${esc(n)}</b></span>`).join("")}</div>` : ""}
    ${(a.open_positions || []).length ? `<div class="pa-line"><span class="k">Open now</span>${a.open_positions.map(p => `<span>${esc(p.side)} ${esc(paMarket(p.leg))} <b class="${paTone(p.unrealized)}">${fmtUsdS(p.unrealized, 2)}</b></span>`).join("")}</div>` : ""}
    ${(a.notes || []).length ? paNote(a.notes.map(esc).join("<br>")) : ""}
    ${paTrades(a.id, a.trade_list || [])}</article>`;
}

function paReplay(rep){
  const legs = Object.keys(rep.markets || {}), several = (rep.results || []).some(r => r.split);
  const rows = rep.results.map(r => {
    const sh = r.share || {}, ne = r.no_edge || {}, cell = (k, v) => `<span data-k="${k}">${v}</span>`;
    const after = several ? cell("After the split", r.split ? paShare(r.split.after.passed) : "n/a") : "";
    return `<div class="pa-rr">${cell("Rules", `<b>${esc(r.rules)}</b>`)}${cell("Risk a trade", `${esc(r.risk_pct)}%`)}${cell("Fee", r.fees ? "by market" : `${Math.round(r.fee_bps * 100) / 10000}%`)}${
      cell("Passed", `<b class="up">${paShare(sh.passed)}</b>`)}${cell("Failed", `<b class="down">${paShare(sh.failed)}</b>`)}${cell("Not decided", paShare(sh.running))}${
      cell("Days to pass", isNum((r.median_days || {}).passed) ? Math.round(r.median_days.passed) : "n/a")}${after}${
      cell("Pass in 90 days", ne.ok ? `${paShare(ne.pass_yours)} <small>no edge ${paShare(ne.pass_no_edge)}</small>` : `<small>too few trades</small>`)}${
      cell("Luck", ne.ok ? (ne.could_be_luck ? `<span class="warn">could be luck</span>` : "above luck") : "n/a")}</div>`;
  }).join("");
  const r0 = rep.results[0], ov = rep.results.map(r => r.overlap).filter(isNum), low = Math.min(...ov), high = Math.max(...ov);
  return `<div class="pa-replay${several ? " split" : ""}">
    <header><h3>Replay ${esc(rep.name || "")}</h3><span class="mut">${legs.map(esc).join(", ")}</span></header>
    <p><b>Past data flatters strategies that were picked on it.</b> ${esc(r0.starts)} start dates, one every ${esc(r0.every_days)} days, are not ${esc(r0.starts)} separate tries:
      they overlap${ov.length ? ` by ${paShare(low) === paShare(high) ? "" : paShare(low) + " to "}${paShare(high)}` : ""}. The more strategies and rule sets you try, the more of them pass by luck.</p>
    <div class="pa-rr head"><span>Rules</span><span>Risk a trade</span><span>Fee</span><span>Passed</span><span>Failed</span>
      <span>Not decided${itip("Still running when the prices ended.")}</span><span>Days to pass${itip("The middle one of the starts that passed.")}</span>${several ? `<span>After the split${itip("The share that passed among the starts after the split date.")}</span>` : ""}
      <span>Pass in 90 days${itip("The replay's own trades drawn at random, and the same trades moved to an average of zero: what a trader with no edge would reach.")}</span>
      <span>Luck${itip("Could be luck: the likely range of your chance reaches the no-edge chance.")}</span></div>${rows}</div>`;
}

/* ── the Desk's Paper step: a group of many solo accounts ────────────────── */

export const PT = {gid: null, mode: "strategies", open: null, q: "", f: {}, more: false, sort: "", order: "", page: 1,
  data: null, err: null, key: "", at: 0, ask: 0};
const PT_EVERY_MS = 60000;
const PT_LABEL = {"worth a closer look": ["worth a closer look", "up"], "no": ["no edge shown", "down"], "too early": ["too early", ""],
  "holds up": ["holds up", "up"], "does not hold up": ["does not hold up", "down"]};
const ptLabel = l => PT_LABEL[l] || [l || "no label", ""];
const ptGroups = () => (PA.data && PA.data.groups) || [];
const ptGroup = () => ptGroups().find(g => g.id === PT.gid) || ptGroups()[0] || null;
export const paperTestCount = () => ptGroups().reduce((n, g) => n + (g.pairs || 0), 0);

function ptQuery(){
  const g = ptGroup(), p = {group: g && g.id};
  if (PT.open && PT.open.kind === "strategy") Object.assign(p, {view: "strategy", strategy: PT.open.name});
  else {
    if (PT.open) Object.assign(p, {view: "family", family: PT.open.name});
    else { Object.assign(p, {q: PT.q}, PT.f); if (PT.mode === "families") p.view = "families"; }
    Object.assign(p, {sort: PT.sort, order: PT.order, page: PT.page > 1 ? PT.page : ""});
  }
  return Object.entries(p).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
}
async function ensurePaperTest(){
  if (!ptGroup()) return;
  const key = ptQuery();
  if (key === PT.key && now() - PT.at < PT_EVERY_MS) return;
  if (key !== PT.key && (PT.data || {}).view !== ptView()) PT.data = null;   // another kind of view: never drawn with this one's rows
  PT.key = key; PT.at = now();
  const ask = ++PT.ask;
  let data = null, err = null;
  try { data = await getJSON("/api/paper-account?" + key); } catch (e){ err = e.message || "no answer"; }
  if (ask !== PT.ask) return;      // asked again since: that answer counts
  if (data) PT.data = data;
  PT.err = err;
  render();
}
const ptView = () => PT.open ? PT.open.kind : PT.mode;

export function paperTestSection(){
  const groups = ptGroups(), g = ptGroup();
  if (!g) return "";
  ensurePaperTest();
  const tabs = groups.length > 1 ? `<div class="pt-tabs" role="group" aria-label="Paper tests">${groups.map(x => `<button type="button" aria-pressed="${x === g}" data-ptgroup="${esc(x.id)}">${esc(x.id)}</button>`).join("")}</div>` : "";
  const d = PT.data && PT.data.group === g.id && PT.data.view === ptView() ? PT.data : null;
  const body = PT.err ? paNote(`Could not load the paper test: ${esc(PT.err)}. This page tries again by itself.`) : !d ? paNote("Loading the paper test…")
    : d.error ? ptBack() + paNote(esc(d.error)) : PT.open ? ptBack() + (PT.open.kind === "strategy" ? ptStrategy(d) : ptFamily(d))
    : ptControls(d) + (PT.mode === "families" ? ptFamilies(d) : ptTable(d)) + ptPager(d);
  return `<section class="pt" aria-label="Paper test">
    <header class="pa-head"><h2>Paper test ${esc(g.id)}</h2>${itip("Many solo paper accounts, one strategy on one market each, under one set of rules. No real money and no order. Nothing here switches a strategy on.")}<span class="pa-tag">Paper</span></header>
    ${tabs}${ptSummary(g)}${body}</section>`;
}

function ptSummary(s){
  const n = s.pair_status || {}, ran = s.as_of >= s.start_ts, ref = s.refresh || {}, luck = s.luck || {};
  const late = !s.stopped_at && isNum(ref.due_by) && now() > ref.due_by;
  const when = s.stopped_at ? `Stopped ${paTime(s.stopped_at)}` : late ? `Last updated ${paTime(ref.at)}. Its refresh is not running: ask your agent to start it again` : `Updated ${paTime(ref.at)}`;
  return `<div class="pt-sum"><div class="pa-facts">${paFact("Accounts", (s.pairs || 0).toLocaleString("en-US"), "One account is one strategy on one market.")}${
    paFact("Strategies", (s.strategies || 0).toLocaleString("en-US"))}${paFact("Families", (s.families || 0).toLocaleString("en-US"), "A family is one idea and its variations.")}${
    ran ? paFact("Passed", `<span class="up">${n.passed || 0}</span>`) + paFact("Failed", `<span class="down">${n.failed || 0}</span>`) + paFact("Running", n.running || 0)
      + (n.error ? paFact("With an error", n.error) : "") + paFact("Trades", (s.trades || 0).toLocaleString("en-US")) : paFact("Starts", `${esc(s.start)} 00:00 UTC`)}</div>
    ${s.past_data ? `<p class="warn">Past data: these strategies were picked on this same history, so it flatters them.</p>` : ""}
    ${ran && isNum(luck.expected) ? `<p><b>Luck check:</b> ${luck.actual} passed, and about ${Math.round(luck.expected * 10) / 10} would pass with no edge at all (up to ${Math.max(luck.high_independent || 0, luck.high_related || 0)} in 9 of 10 cases). ${(luck.trials || 0).toLocaleString("en-US")} strategies were tried, so some look good by chance.</p>` : ""}
    <p class="${late ? "warn" : "mut"}">Rules: ${esc(s.rules)}, ${esc(s.risk_pct)}% risk a trade. ${when}.${(ref.no_funding || []).length ? ` No funding known for ${ref.no_funding.map(paMarket).map(esc).join(", ")}, so none is charged there.` : ""}</p></div>`;
}

const PT_FILTERS = [["status", "Status"], ["label", "Label"], ["timeframe", "Timeframe"]], PT_MORE = [["asset_class", "Asset class"], ["kind", "Kind"]];
function ptControls(d){
  const pick = (k, name, opts) => `<select data-ptf="${k}" aria-label="${name}"><option value="">${name}: all</option>${opts.map(([v, l]) => `<option value="${esc(v)}"${PT.f[k] === v ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
  const from = ([k, name]) => ((d.facets || {})[k] || []).length ? pick(k, name, d.facets[k].map(v => [v, k === "label" ? ptLabel(v)[0] : v])) : "";
  const strategies = PT.mode !== "families";
  return `<div class="pt-ctl"><input type="text" inputmode="search" data-ptsearch placeholder="Search strategy, family or market" aria-label="Search the paper test" value="${esc(PT.q)}">
    ${strategies ? PT_FILTERS.map(from).join("") + (PT.more ? PT_MORE.map(from).join("") + pick("variation", "Variations", [["false", "originals only"], ["true", "variations only"]]) : "")
      + `<button type="button" class="dbtn" data-ptmore aria-expanded="${PT.more}">${PT.more ? "Fewer filters" : "More filters"}</button>` : ""}
    <div class="pt-tabs" role="group" aria-label="Show"><button type="button" aria-pressed="${strategies}" data-ptmode="strategies">Strategies</button><button type="button" aria-pressed="${!strategies}" data-ptmode="families">Families</button></div></div>`;
}
function ptHead(d, cols){
  return `<div class="pt-row head">${cols.map(([key, name, cls, tip]) => { const on = d && d.sort === key;
    return `<span class="${cls || ""}">${key ? `<button type="button" data-ptsort="${key}"${on ? ` class="on" aria-label="${name}, sorted ${d.order === "asc" ? "low" : "high"} first"` : ""}>${name}${on ? (d.order === "asc" ? " ↑" : " ↓") : ""}</button>` : name}${tip ? itip(tip) : ""}</span>`; }).join("")}</div>`;
}
const ptCell = (k, v, cls) => `<span data-k="${k}"${cls ? ` class="${cls}"` : ""}>${v}</span>`;
function ptRow(r){
  const [word, tone] = ptLabel(r.label), st = r.status === "passed" ? "up" : r.status === "failed" || r.status === "error" ? "down" : "";
  return `<button type="button" class="pt-row" data-ptopen="${esc(r.strategy)}">${ptCell("Strategy", `<b>${esc(r.strategy)}</b>${r.variation ? `<small>variation of ${esc(r.family)}</small>` : ""}`)}${
    ptCell("Markets", esc((r.markets || []).map(paMarket).join(", ")))}${ptCell("Status", esc(r.status), st)}${ptCell("Trades", `${r.trades || 0} <small>${r.effective_trades || 0} days</small>`, "num")}${
    ptCell("Mean result", paR(r.mean_r), "num " + paTone(r.mean_r))}${ptCell("Return", r.status === "not started" ? "n/a" : fmtPct(r.return_pct), "num " + paTone(r.return_pct))}${
    ptCell("Label", `<span class="${tone}">${esc(word)}</span>${r.label_why ? `<small>${esc(r.label_why)}</small>` : ""}`)}</button>`;
}
function ptTable(d, inFamily){
  if (!(d.rows || []).length) return paNote(inFamily ? "No strategy in this family." : "No strategy matches. Clear a filter or the search.");
  return `<div class="pt-table">${ptHead(d, [["strategy", "Strategy"], ["", "Markets"], ["status", "Status"], ["trades", "Trades", "num", "Closed trades, and the days with one. Trades that close on the same day count once in the test."],
    ["mean_r", "Mean result", "num", "Per trade, after costs. 1 R is what the trade risked."], ["return_pct", "Return", "num"], ["label", "Label", "", "From a rule fixed before the start: enough trade days, a mean result above zero, a test that counts every strategy tried, and a family that holds up."]])}${d.rows.map(ptRow).join("")}</div>`;
}
function ptFamilies(d){
  if (!(d.rows || []).length) return paNote("No family matches. Clear the search.");
  return `<div class="pt-table fam">${ptHead(d, [["family", "Family"], ["members", "Strategies", "num"], ["positive", "Above zero", "num", "Strategies with a mean result above zero, of those with a closed trade."],
    ["median_mean_r", "Middle result", "num"], ["passed", "Passed", "num"], ["failed", "Failed", "num"], ["label", "Label"]])}${d.rows.map(r => { const [word, tone] = ptLabel(r.label);
    return `<button type="button" class="pt-row" data-ptfam="${esc(r.family)}">${ptCell("Family", `<b>${esc(r.family)}</b>`)}${ptCell("Strategies", r.members, "num")}${ptCell("Above zero", `${r.positive} of ${r.with_trades}`, "num")}${
      ptCell("Middle result", paR(r.median_mean_r), "num " + paTone(r.median_mean_r))}${ptCell("Passed", r.passed, "num")}${ptCell("Failed", r.failed, "num")}${ptCell("Label", `<span class="${tone}">${esc(word)}</span>`)}</button>`; }).join("")}</div>`;
}
function ptPager(d){
  const to = (n, name, on) => `<button type="button" class="dbtn" data-ptpage="${n}"${on ? "" : " disabled"}>${name}</button>`;
  return `<div class="pt-foot"><span class="mut">${(d.total || 0).toLocaleString("en-US")} ${PT.mode === "families" && !PT.open ? "families" : "strategies"}</span>${d.pages > 1 ? `<span>${to(d.page - 1, "Previous", d.page > 1)}<span class="mut">Page ${d.page} of ${d.pages}</span>${to(d.page + 1, "Next", d.page < d.pages)}</span>` : ""}</div>`;
}
const ptBack = () => `<button type="button" class="dbtn pt-back" data-ptback>Back to the list</button>`;

function ptStrategy(d){
  const r = d.strategy || {}, [word, tone] = ptLabel(r.label);
  return `<div class="pt-one"><header><div><h3>${esc(r.strategy)}</h3><span class="mut">${r.variation ? `Variation of <button type="button" class="pt-fam" data-ptfam="${esc(r.family)}">${esc(r.family)}</button>, ` : ""}${esc(r.timeframe)}, ${esc(r.kind)}</span></div>
    <div class="pt-lab"><b class="${tone}">${esc(word)}</b><small>${esc(r.label_why || "")}</small></div></header>
    ${d.idea ? `<p>${esc(d.idea)}</p>` : ""}<div class="pa-cards">${(d.pairs || []).map(ptAccount).join("")}</div></div>`;
}
function ptAccount(p){
  const pr = p.progress || {}, [word, tone] = p.status === "error" ? ["Error", "down"] : p.status === "not started" ? ["Not started", ""] : paStatus(p);
  const head = `<header><h3>${esc(paMarket(p.symbol))}</h3><span class="pa-st ${tone}">${word}</span></header>`;
  if (p.status === "error" || p.status === "not started") return `<article class="pa-card">${head}${paNote(p.error ? esc(p.error) : "It starts with the group.")}</article>`;
  return `<article class="pa-card">${head}<div class="pa-big"><span class="v">${fmtUsd(pr.equity, 2)}</span><span class="${paTone(p.return_pct)}">${fmtPct(p.return_pct)}</span></div>
    ${p.stale ? paNote(`No new prices: ${esc(p.stale)}`, "warn") : ""}${p.note ? paNote(esc(p.note)) : ""}
    ${paChart(p.id, p.curve, pr.target_equity, pr.max_loss_floor, pr.start_balance)}
    <div class="pa-facts">${paFact("Trades", p.trades)}${paFact("Wins", p.wins)}${paFact("Worst drop", pct1(p.worst_drop_pct))}</div>${paTrades(p.id, p.trade_list || [], true)}</article>`;
}
function ptFamily(d){
  const f = d.family || {}, m = d.members || {}, [word, tone] = ptLabel(f.label);
  return `<div class="pt-one"><header><div><h3>${esc(f.family)}</h3><span class="mut">${esc(f.members)} strategies, ${esc(f.positive)} of ${esc(f.with_trades)} above zero</span></div>
    <div class="pt-lab"><b class="${tone}">${esc(word)}</b></div></header>${ptTable(m, true)}${ptPager(m)}</div>`;
}

/* ── one set of handlers ─────────────────────────────────────────────────── */
function ptClick(e){
  const t = e.target.closest ? e.target.closest("[data-ptgroup],[data-ptmode],[data-ptsort],[data-ptpage],[data-ptopen],[data-ptfam],[data-ptback],[data-ptmore]") : null;
  if (!t || (e.target.closest(".itip") && !t.classList.contains("itip"))) return;
  const d = t.dataset;
  if (d.ptmore !== undefined) PT.more = !PT.more;
  else {
    if (d.ptgroup) Object.assign(PT, {gid: d.ptgroup, open: null, f: {}, q: ""});
    else if (d.ptmode) Object.assign(PT, {mode: d.ptmode, open: null, sort: "", order: ""});
    else if (d.ptsort){ const cur = (PT.open ? (PT.data || {}).members : PT.data) || {}; PT.order = cur.sort === d.ptsort ? (cur.order === "asc" ? "desc" : "asc") : ""; PT.sort = d.ptsort; }
    else if (d.ptopen) PT.open = {kind: "strategy", name: d.ptopen, from: PT.open};
    else if (d.ptfam) Object.assign(PT, {open: {kind: "family", name: d.ptfam}, sort: "", order: ""});
    else if (d.ptback !== undefined) PT.open = (PT.open || {}).from || null;
    PT.page = d.ptpage ? Number(d.ptpage) : 1;
  }
  render();
}
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", ptClick);
  document.addEventListener("change", e => { const k = e.target.dataset && e.target.dataset.ptf; if (k){ PT.f[k] = e.target.value; PT.page = 1; render(); } });
  document.addEventListener("input", e => { if (e.target.dataset && e.target.dataset.ptsearch !== undefined){ PT.q = e.target.value; PT.page = 1; render(); } });
  document.addEventListener("toggle", e => { const k = e.target.dataset && e.target.dataset.paopen; if (k) PA.open[k] = e.target.open; }, true);
  document.addEventListener("pointermove", paPointer, {passive: true});
  document.addEventListener("pointerdown", paPointer, {passive: true});
}
