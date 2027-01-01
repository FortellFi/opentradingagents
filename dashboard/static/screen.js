/** The Screener page (#screen): from the markets you can actually trade, which ones are worth
 *  TESTING a strategy on, and why each one is in or out. It suggests what to test, never what to
 *  buy, and every rule is visible and changeable.
 *
 *  Read only at rest: it shows the last run on this computer (GET /api/screen) and whether one is
 *  running. Pressing Run starts one off the request thread (POST /api/screen); the page then polls
 *  the GET until the run ends. Nothing here places a trade or saves a list.
 *
 *  Top-level names are prefixed `sc`/`SC` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {$, esc, setHTML, copyWithFeedback} from "./util.js";
import {assetMark} from "./assetmark.js";
import {post, getJSON} from "./app.js";
import {S, itip, fmtUsd, ago} from "./state.js";

export const SC = {
  data: null, loading: false, err: null, running: false, poll: 0, busy: false, runErr: null,
  open: null, sources: null,
  openRow: null, openRes: null, back: null, stopping: false, showFull: false, plan: null, planKey: null, at: 0, outOpen: null,
  // the form; filled from the last run when one exists, else sensible defaults
  from: "source", source: "phoenix", universe: "", symbols: "", candles: "",
  classes: [], preset: "", venue: "", order: "", rules: null, touched: false,
  // the page opens on one question; everything else folds under "More options"
  moreOpen: false, layout: "cards",
};

/* The one question up top maps a friendly choice to the asset classes it screens. "Everything"
 * screens them all (an empty class list). The classes still match the chips under More options, so
 * the two stay in step. */
const SC_CHOICES = [
  ["crypto", "Crypto", ["crypto"]],
  ["stocks", "Stocks", ["stocks"]],
  ["funds", "Funds", ["etfs"]],
  ["commodities", "Commodities", ["commodities"]],
  ["currencies", "Currencies", ["fx"]],
  ["all", "Everything", []],
];
function scSameSet(a, b){
  const x = (a || []).slice().sort(), y = (b || []).slice().sort();
  return x.length === y.length && x.every((v, i) => v === y[i]);
}

/* The always-shown measure columns, in order, with a short hover. */
const SC_COLS = [
  ["dollar_volume", "Daily volume", "Average dollars traded a day over the last 20 days."],
  ["volume_vs_order", "× your trade", "A normal day's trading measured in your own order size. 50 means your order is 2% of a day."],
  ["typical_move_pct", "Typical move", "The median size of a daily move over the last 60 days."],
  ["cost_share", "Cost vs move", "A round trip's cost as a share of the typical daily move, shown as a percent. Lower is cheaper to trade."],
  ["history_days", "History", "Days of daily history to test on."],
];

/* Readable names for the shipped presets. An internal key is never shown: an unknown key falls back
   to its words with each word capitalised, so a new preset still reads cleanly. */
const SC_PRESET_LABELS = {
  "liquid-and-cheap": "Easy to trade and cheap",
  "above-200-day-average": "Above its 200-day average",
  "below-200-day-average": "Below its 200-day average",
  "near-one-year-high": "Near its one-year high",
};
function scPresetLabel(key){
  if (SC_PRESET_LABELS[key]) return SC_PRESET_LABELS[key];
  return String(key || "").replace(/[-_]+/g, " ").replace(/\b\w/g, c => c.toUpperCase());
}

/* Short rule labels, with the long sentence in the hover beside each one, so a rule never wraps to
   several lines. A measure not here falls back to the server's own words. */
const SC_RULE_LABELS = {
  volume_vs_order: ["Day's trading vs your trade", "A normal day's trading measured in your own order size. 50 means your order is 2% of a day."],
  cost_share: ["Cost vs typical move", "A round trip's cost as a share of the typical daily move, shown as a percent. Lower is cheaper to trade."],
  history_days: ["Days of history", "Days of daily history to test on."],
  dollar_volume: ["Daily volume", "Average dollars traded a day over the last 20 days."],
  typical_move_pct: ["Typical move", "The median size of a daily move over the last 60 days."],
  trend_vs_200d_pct: ["Against its 200-day average", "How far above or below its 200-day average price it is, as a percent."],
  from_1y_high_pct: ["Against its one-year high", "How far below its highest price of the last year it is, as a percent."],
};
function scRuleLabel(measure, measures){
  if (SC_RULE_LABELS[measure]) return SC_RULE_LABELS[measure];
  const w = (measures && measures[measure] && measures[measure].words) || measure;
  return [w, w];
}
/* One rule in the words of the page: "cost_share<=0.25" is "cost vs typical move, at most 25%". */
function scRuleWords(text, res){
  const m = String(text || "").match(/^([a-z0-9_]+)(>=|<=)(.+)$/);
  if (!m) return String(text || "");
  const v = SC_PCT_MEASURE[m[1]] ? scToPct(m[3]) + "%" : scNum(m[3]);
  return `${scRuleLabel(m[1], res && res.measures)[0].toLowerCase()}, ${m[2] === ">=" ? "at least" : "at most"} ${v}`;
}
/* Replace any raw measure key in a server sentence with its short label, so no internal name shows. */
function scScrubKeys(text){
  let t = String(text || "");
  for (const k of Object.keys(SC_RULE_LABELS)) t = t.split(k).join(SC_RULE_LABELS[k][0].toLowerCase());
  return t;
}
/* A reason sentence, with any internal key scrubbed and a cost share shown as a percent (4%, not
   0.04) to match the rest of the page. Only a cost sentence is touched, so no other number changes. */
function scReasonText(x){
  let t = scScrubKeys(x);
  if (/cost/i.test(t) && /typical move/i.test(t)){
    t = t.replace(/\b\d+(?:\.\d+)?\b/g, m => { const n = parseFloat(m); return n > 0 && n <= 2 ? `${+(n * 100).toFixed(1)}%` : m; });
  }
  // drop a needless trailing ".0" ("50,000.0x" -> "50,000x", "260.0" -> "260")
  return t.replace(/(\d)\.0+(?=\D|$)/g, "$1");
}

/* Measures shown and typed as a percent (4%, not 0.04). The rule value is kept internally as the
   fraction the server wants; only the display and the typed value are the percent. */
const SC_PCT_MEASURE = {cost_share: true};
function scToPct(v){ const n = Number(v); return Number.isFinite(n) ? String(+(n * 100).toFixed(2)) : v; }
function scFromPct(v){ const n = Number(v); return Number.isFinite(n) ? String(+(n / 100).toFixed(6)) : v; }

/* ── load and run ── */
export async function scLoad(){
  if (SC.loading) return;
  SC.loading = true;
  // the running state comes from the server, so a run started elsewhere, or before the page was left,
  // is reflected here
  try { scTake(await getJSON("/api/screen")); scFromLast(); }
  catch (e){ SC.at = Date.now(); if (!SC.data) SC.err = e.message; }
  SC.loading = false;
  if (SC.running) scStartPoll();
  paintScreen(true);
}

/* Fill the form from the last run once, so the controls open on what was last screened. The user's
 * own edits (SC.touched) are never overwritten by a later poll. */
function scFromLast(){
  const last = SC.data && SC.data.last;
  if (SC.order === "" && last && last.order_usd != null) SC.order = String(last.order_usd);
  if (!SC.touched && last){
    if (last.candles) SC.candles = last.candles;
    if (last.venue && !SC.venue) SC.venue = last.venue;
    if (Array.isArray(last.asset_classes)) SC.classes = last.asset_classes.slice();
    if (last.preset && !SC.preset) SC.preset = last.preset;
    // the last run used the connected venue as its price source: open on that, not the built-in default
    if (last.candles && SC.from === "source") SC.source = last.candles;
  }
}

function scPresets(){ return (SC.data && SC.data.presets) || {}; }
function scMeasures(){ return (SC.data && SC.data.measures) || (SC.data && SC.data.last && SC.data.last.measures) || {}; }
function scClassList(){ return (SC.data && SC.data.classes) || ["stocks", "etfs", "crypto", "commodities", "fx"]; }

/* The rules in force on the form: the chosen preset's rules, as editable rows {measure, op, value,
 * on}. Built lazily and kept in SC.rules so edits survive a repaint. */
function scRuleRows(){
  const presets = scPresets();
  const name = SC.preset || (SC.data && SC.data.last && SC.data.last.preset) || Object.keys(presets)[0] || "";
  if (!SC.rules || SC.rules._preset !== name){
    const p = presets[name];
    const rules = (p && p.rules) ? p.rules : [];
    const rows = rules.map(r => {
      const m = String(r).match(/^([a-z0-9_]+)(>=|<=)(.+)$/);
      return m ? {measure: m[1], op: m[2], value: m[3], on: true} : null;
    }).filter(Boolean);
    rows._preset = name;
    SC.rules = rows;
  }
  return SC.rules;
}

async function scRun(rest){
  if (SC.running || SC.busy) return;
  if (rest) return scPost(rest);
  const rows = scRuleRows();
  const body = {
    candles: SC.candles || undefined,
    classes: SC.classes.length ? SC.classes.join(",") : undefined,
    preset: SC.preset || (SC.data && SC.data.last && SC.data.last.preset) || undefined,
    venue: SC.venue || undefined,
    order_usd: SC.order !== "" ? Number(SC.order) : undefined,
    rules: rows.filter(r => r.on).map(r => `${r.measure}${r.op}${r.value}`).join(","),
    drop: rows.filter(r => !r.on).map(r => r.measure).join(","),
  };
  if (SC.from === "source") body.source = SC.source || "";
  else if (SC.from === "universe") body.universe = SC.universe || "";
  else body.symbols = SC.symbols || "";
  return scPost(body);
}
/* The markets the last run did not reach: the same run with room for all of them. Those already read
   are kept, so only the others are read now. */
function scRunRest(){
  const res = (SC.data && SC.data.last) || {}, a = res.asked;
  const body = a ? {...a} : {source: SC.source, classes: (res.asset_classes || []).join(","), preset: res.preset || undefined};
  body.max = Math.min(res.listed || SC_MAX, SC_MAX);
  return scRun(body);
}
/* The same run again after it ended early: what it read is kept, so it goes on from there. */
function scGoOn(){
  const res = ((SC.data && SC.data.part) || {}).result || {};
  if (res.asked) return scRun({...res.asked, max: res.wanted});
}
async function scPost(body){
  SC.showFull = false; SC.busy = true; SC.runErr = null; paintScreen(true);
  try {
    await post("/api/screen", body);
    // a new run: what an earlier one left behind is not shown as this one's
    if (SC.data) SC.data = {...SC.data, part: null, job: {running: true}};
    SC.running = true; SC.busy = false;
    scStartPoll();
  } catch (e){ SC.busy = false; SC.runErr = e.message; }
  paintScreen(true);
}

function scStartPoll(){
  if (SC.poll) return;
  SC.poll = setInterval(async () => {
    try {
      const d = await getJSON("/api/screen");
      scTake(d);
      if (!SC.running){ scStopPoll(); scFromLast(); SC.planKey = null; }   // markets were read: the wait is shorter now
    } catch (e){ /* keep the last good data; the next poll retries */ }
    paintScreen(true);
  }, 2000);
}
function scStopPoll(){ if (SC.poll){ clearInterval(SC.poll); SC.poll = 0; } }

/* What the server says now: the last full result, a run going on (here or on the command line), and a
   run that ended early with what it found. */
function scTake(d){
  SC.data = d; SC.err = null; SC.at = Date.now();
  const part = d && d.part, job = d && d.job;
  SC.running = !!((job && job.running) || (part && part.status === "running"));
  if (!SC.running) SC.stopping = false;
}
/* The result on the page: what a run has found so far, or kept when it ended early, else the last full
   one. A full result is never thrown away for a part of one: a button goes back to it. */
function scPart(){
  const p = SC.data && SC.data.part;
  return p && p.result && !(SC.showFull && !SC.running) ? p : null;
}
function scRes(){ const p = scPart(); return p ? p.result : (SC.data && SC.data.last) || null; }
async function scStop(){
  SC.stopping = true; paintScreen(true);
  try { await post("/api/screen", {stop: true}); }
  catch (e){ SC.stopping = false; SC.runErr = e.message; paintScreen(true); }
}

/* How long a run with the choices on the form would take, worked out on this computer from the
   markets kept here. Asked again only when a choice that matters changed. */
function scPlanArgs(){
  const q = new URLSearchParams({plan: "1"});
  if (SC.from === "source") q.set("source", SC.source || "");
  else if (SC.from === "universe") q.set("universe", SC.universe || "");
  else q.set("symbols", (SC.symbols || "").replace(/\s+/g, ""));
  if (SC.candles && SC.from !== "source") q.set("candles", SC.candles);
  if (SC.classes.length) q.set("classes", SC.classes.join(","));
  return q.toString();
}
function scEnsurePlan(){
  if (SC.running || typeof document === "undefined" || !document.getElementById) return;
  const key = scPlanArgs();
  if (SC.planKey === key) return;
  SC.planKey = key;
  getJSON("/api/screen?" + key).then(r => { if (SC.planKey === key){ SC.plan = r.plan || null; paintScreen(true); } })
    .catch(() => { if (SC.planKey === key) SC.plan = null; });
}
const scMin = sec => Math.max(1, Math.round(sec / 60));
export function scPlanLine(p){
  if (!p || !p.known) return "Markets are read one at a time: a few minutes the first time, seconds after that.";
  const n = p.markets, many = `${n} market${n === 1 ? "" : "s"}`;
  if (!n) return "No market fits this choice.";
  const later = p.later ? ` ${p.later} more can follow after that.` : "";
  if (!p.to_read) return `${many}, all kept from an earlier run: this takes a few seconds.${later}`;
  const kept = n - p.to_read, lo = p.about_s && p.about_s[0], hi = p.about_s && p.about_s[1];
  const time = !lo && !hi ? "a few minutes" : hi < 60 ? "under a minute" : scMin(lo) === scMin(hi) ? `about ${scMin(hi)} min` : `about ${scMin(lo)} to ${scMin(hi)} min`;
  return `${many}${kept ? `, ${kept} of them kept from an earlier run` : ""}: ${time}${p.keeps ? (kept ? "" : " the first time, seconds after that") : ""}.${later}`;
}

/* ── the window of one market ── */
function scRowOf(sym){ const r = scRes(); return ((r && r.rows) || []).find(x => x.symbol === sym) || null; }
function scOpenRow(sym, from){
  const row = scRowOf(sym);
  if (!row) return;
  SC.open = sym; SC.openRow = row; SC.openRes = scRes(); SC.back = from ? scPathOf(from) : null;
  scPaintWindow(true);
}
const scPathOf = n => `[data-scopen="${String(n.dataset.scopen).replace(/["\\]/g, "\\$&")}"]`;
function scClose(){
  const back = SC.back;
  SC.open = SC.openRow = SC.openRes = SC.back = null;
  scPaintWindow();
  let n = null; try { n = back && document.querySelector("#screen " + back); } catch (e){ /* gone */ }
  if (n && n.focus) n.focus({preventScroll: true});
}
function scPaintWindow(first){
  if (typeof document === "undefined" || !document.body) return;
  let h = document.getElementById("sc-overlay-host");
  if (!h){ h = document.createElement("div"); h.id = "sc-overlay-host"; document.body.appendChild(h); }
  if (!SC.open){ h.innerHTML = ""; return; }
  const body = h.querySelector(".d3-modalbody"), at = body ? body.scrollTop : 0, act = document.activeElement;
  const key = !first && act && h.contains(act) ? act.dataset.scw || (act.classList.contains("d3-modalx") ? "close" : "") : "";
  h.innerHTML = scWindow(SC.openRow, SC.openRes);
  const nb = h.querySelector(".d3-modalbody"); if (nb) nb.scrollTop = at;
  ((key && h.querySelector(`[data-scw="${key}"]`)) || h.querySelector(".sc-window")).focus({preventScroll: true});
}
/* ── small format helpers, matching the server's own wording ── */
function scFmt(measure, v){
  if (v == null) return "n/a";
  if (measure === "dollar_volume") return fmtUsd(v, 0);
  if (measure === "history_days") return `${Math.round(v)} d`;
  if (measure === "volume_vs_order") return `${(+v).toLocaleString("en-US", {maximumFractionDigits: 1})}×`;
  if (measure === "typical_move_pct") return `${(+v).toFixed(2)}%`;
  if (measure === "cost_share") return `${(+v * 100).toFixed(1)}%`;
  return (+v).toLocaleString("en-US", {maximumFractionDigits: 2});
}
/* A dollar amount in plain words: cents for the small ones ($0.02), whole dollars with commas for
 * the big ones ($1,200). dp 0 forces whole dollars (used for the trade size). */
function scMoney(v, dp){
  const n = Number(v);
  if (!Number.isFinite(n)) return "n/a";
  if (dp === 0 || Math.abs(n) >= 100) return "$" + Math.round(n).toLocaleString("en-US");
  if (Math.abs(n) >= 1) return "$" + n.toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  return "$" + n.toFixed(2);
}
function scCap(s){ s = String(s || ""); return s ? s[0].toUpperCase() + s.slice(1) : s; }
/* A plain number with no needless trailing zeros: 50000 -> "50,000", 2.5 -> "2.5", 14 -> "14". */
function scNum(v){ const n = Number(v); return Number.isFinite(n) ? n.toLocaleString("en-US", {maximumFractionDigits: 2}) : String(v); }
/* Short dollars for how much changes hands a day: $1.25M, $820,000, $9,000. Millions and up are
 * compact; below a million reads in full so a thin market is obvious ("only $9,000 a day"). */
function scUsdCompact(v){
  const n = Number(v);
  if (!Number.isFinite(n)) return "n/a";
  const a = Math.abs(n);
  if (a >= 1e9) return "$" + (n / 1e9).toFixed(2).replace(/\.?0+$/, "") + "B";
  if (a >= 1e6) return "$" + (n / 1e6).toFixed(2).replace(/\.?0+$/, "") + "M";
  return "$" + Math.round(n).toLocaleString("en-US");
}
/* The shared info button; its label says what it is about. */
const scInfo = (text, label) => itip(text).replace("More information", esc(label || "More information"));
/* One word for an asset class, matching the choices up top (singular on a card). */
const SC_CLASS_LABEL = {crypto: "Crypto", etfs: "Fund", stocks: "Stock", commodities: "Commodity", fx: "Currency"};
function scClassLabel(ac){ return SC_CLASS_LABEL[ac] || scCap(String(ac || "").replace(/s$/, "")); }
/* A cost in dollars for the trade, or "under $0.01" when it rounds to nothing. */
function scCostMoney(cost){ const n = Number(cost); return Number.isFinite(n) && n > 0 && n < 0.01 ? "under $0.01" : scMoney(cost); }
function scTradeCost(m, order){
  const tm = m.typical_move_pct, cs = m.cost_share;
  if (order && Number.isFinite(+order) && tm != null && cs != null) return (+cs) * (+order) * (+tm) / 100;
  return null;
}
function scRulePasses(ru, v){
  if (v == null) return false;
  return ru.op === ">=" ? v >= ru.value : v <= ru.value;
}
/* How full the "easy to trade" bar is, from the daily dollars traded (a log scale, $10k to $100M). */
function scEaseFrac(dv){
  const n = Number(dv);
  if (!Number.isFinite(n) || n <= 0) return 0;
  return Math.max(0.06, Math.min(1, (Math.log10(n) - 4) / 4));
}
/* How full the "cheap" bar is: fuller is cheaper. Measured against the cost rule's own limit. */
function scCheapFrac(m){
  const cs = Number(m.cost_share);
  if (!Number.isFinite(cs)) return 0;
  const rules = (scRes() || {}).rules || [];
  const costRule = rules.find(r => r.measure === "cost_share");
  const limit = (costRule && costRule.value) || 0.25;
  return Math.max(0.06, Math.min(1, 1 - cs / limit));
}
/* A tiny price line from recent closes (oldest first). Fewer than two points draws nothing. */
function scSpark(closes){
  if (!Array.isArray(closes) || closes.length < 2) return "";
  const n = closes.length, lo = Math.min(...closes), hi = Math.max(...closes), rng = (hi - lo) || 1;
  const pts = closes.map((c, i) => `${(i / (n - 1) * 100).toFixed(2)},${(25 - (c - lo) / rng * 22).toFixed(2)}`).join(" ");
  const dir = closes[n - 1] >= closes[0] ? "up" : "down";
  return `<div class="sc-spark ${dir}"><svg viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true">
      <polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>
    <span class="sc-sparklab">last ${n} days</span></div>`;
}
/* The one plain reason a market is out, matched to the rule that actually failed (not the first
 * reason in the list). Falls back to the server's own out reason when nothing matches. */
function scOutReason(r, order){
  const m = r.measures || {};
  if (r.too_little_data || (m.history_days != null && m.history_days < 60)){
    const rules = (scRes() || {}).rules || [];
    const hr = rules.find(x => x.measure === "history_days");
    return `Too new: ${scNum(m.history_days || 0)} days of prices, needs ${scNum((hr && hr.value) || 60)}`;
  }
  const rules = (scRes() || {}).rules || [];
  const fail = rules.find(ru => !scRulePasses(ru, m[ru.measure]));
  if (fail){
    const k = fail.measure;
    if (k === "volume_vs_order" || k === "dollar_volume") return `Too thin: only ${scUsdCompact(m.dollar_volume)} a day`;
    if (k === "cost_share"){
      const cost = scTradeCost(m, order);
      return cost != null ? `Too costly: ${scCostMoney(cost)} to trade ${scMoney(order, 0)}, ${scFmt("cost_share", m.cost_share)} of its usual daily move`
                          : `Too costly: cost is ${scFmt("cost_share", m.cost_share)} of the daily move`;
    }
    if (k === "history_days") return `Too new: ${scNum(m.history_days)} days of prices, needs ${scNum(fail.value)}`;
    if (k === "typical_move_pct") return `Too quiet: the daily move is only ${scFmt("typical_move_pct", m.typical_move_pct)}`;
    if (m[k] != null && k === "trend_vs_200d_pct") return `${Math.abs(m[k]).toLocaleString("en-US", {maximumFractionDigits: 2})}% ${m[k] < 0 ? "below" : "above"} its 200-day average`;
    if (m[k] != null && k === "from_1y_high_pct") return `${fail.op === ">=" ? "Far from" : "Too near"} its one-year high: ${scNum(m[k])}%`;
  }
  const raw = (r.reasons || []).find(x => /^out:/.test(x)) || (r.reasons || [])[0] || "";
  return scReasonText(raw.replace(/^out:\s*/, ""));
}
function scOneAsk(sym){ return `Test a strategy on ${sym}. Backtest it with costs and tell me what passes.`; }
function scMoveTone(m, v){
  if (v == null) return "";
  if (m === "cost_share") return v <= 0.3 ? "tone-up" : v > 0.6 ? "tone-down" : "";
  return "";
}

/* ── the form ── */
function scSourceSelect(){
  const prices = (SC.sources || []).slice();
  // the connected venue that priced the last run is a valid source even if it is not in the list,
  // so it stays selectable rather than being replaced by the first built-in source
  if (SC.source && !prices.includes(SC.source)) prices.unshift(SC.source);
  const opts = prices.length
    ? prices.map(id => `<option value="${esc(id)}"${id === SC.source ? " selected" : ""}>${esc(id)}</option>`).join("")
    : `<option value="phoenix"${SC.source === "phoenix" ? " selected" : ""}>phoenix</option>`;
  return `<label class="sc-fl"><span>Price source</span>
      <select data-scf="source" aria-label="Price source">${opts}</select></label>`;
}

/* ── the one question up top ── */
/* A simple line icon per choice, in the app's own icon style (stroke, no fill), so the first view
 * invites a click without decoration. */
const SC_CHOICE_ICON = {
  crypto: '<circle cx="12" cy="12" r="8"/><path d="M10 8v8M13.5 8v8M9 10.2h4.3a1.9 1.9 0 010 3.8H9"/>',
  stocks: '<path d="M4 16l5-5 3 3 7-8"/><path d="M16 6h4v4"/>',
  funds: '<path d="M12 4l8 4-8 4-8-4 8-4z"/><path d="M4 12l8 4 8-4M4 16l8 4 8-4"/>',
  commodities: '<path d="M12 3c-3 4-5.5 6.7-5.5 10a5.5 5.5 0 0011 0C17.5 9.7 15 7 12 3z"/>',
  currencies: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5v9M14.3 9.6a2.6 2 0 00-2.3-1.3c-1.4 0-2.4.7-2.4 1.7 0 2.4 4.8 1.2 4.8 3.6 0 1-1 1.7-2.4 1.7a2.6 2 0 01-2.3-1.3"/>',
  all: '<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/>',
};
function scChoiceButtons(){
  const have = scClassList();
  // show a choice only when every class it needs is in the list the server offers (Everything always)
  const choices = SC_CHOICES.filter(([, , cl]) => cl.length === 0 || cl.every(c => have.includes(c)));
  return choices.map(([k, label, cl]) => {
    const on = cl.length === 0 ? SC.classes.length === 0 : scSameSet(SC.classes, cl);
    const ic = SC_CHOICE_ICON[k] || "";
    return `<button type="button" class="sc-choice${on ? " on" : ""}" data-scchoice="${k}" aria-pressed="${on}">
      <svg class="sc-choiceic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ic}</svg>
      <span>${esc(label)}</span></button>`;
  }).join("");
}

/* The one plain line of defaults the screen will use, with a link to open More options to change
 * them. Read from what the app already knows: the price source (the connected venue), the usual
 * trade size and, when set, the venue whose costs are charged. */
function scDefaultsLine(){
  const last = SC.data && SC.data.last;
  let src = "";
  if (SC.from === "source") src = SC.source || (last && last.candles) || "";
  else if (SC.from === "universe") src = SC.universe || "a saved list";
  else src = "the markets you typed";
  const known = last && last.order_usd != null ? last.order_usd : SC.plan && SC.plan.order_usd != null ? SC.plan.order_usd : null;
  const orderN = SC.order !== "" ? Number(SC.order) : known;
  const order = orderN != null && Number.isFinite(orderN) ? ` (<b>${esc(scMoney(orderN, 0))}</b>)` : "";
  const venue = SC.venue && SC.venue !== src ? `, costs from <b>${esc(SC.venue)}</b>` : "";
  const on = src ? `On <b>${esc(src)}</b>, ` : "";
  return `${on || ""}${on ? "for" : "For"} a trade of your usual size${order}${venue}.
    <button type="button" class="sc-deflink" data-scmore aria-label="Change what the screen uses">Change</button>`;
}

function scHero(){
  const run = `<button type="button" class="dbtn primary sc-go" data-scrun ${SC.running || SC.busy ? "disabled" : ""}>
        ${SC.running ? "Finding…" : SC.busy ? "Starting…" : "Find markets"}</button>`;
  const job = (SC.data && SC.data.job) || {}, part = SC.data && SC.data.part;
  const broke = !SC.running && job.error && !part ? `The last run did not start: ${job.error}` : "";
  return `<div class="dcard sc-hero">
    <h2 class="sc-q">What do you want to trade?</h2>
    <div class="sc-choices" role="group" aria-label="What do you want to trade">${scChoiceButtons()}</div>
    <div class="sc-herorun">${run}${scLastLine()}</div>
    ${SC.running ? scProgress() : ""}
    <p class="sc-defaults">${scDefaultsLine()}</p>
    ${SC.running ? "" : `<p class="sc-defaults sc-planline">${esc(scPlanLine(SC.plan))}</p>`}
    ${broke ? `<p class="sc-err" role="alert">${esc(broke)}</p>` : ""}
    ${SC.runErr ? `<p class="sc-err" role="alert">${esc(SC.runErr)}</p>` : ""}
  </div>`;
}

/* How far the run is: a count that goes up, a bar, the time left as measured by this very run, the
   market being read, and Stop. */
export function scProgress(){
  const p = (SC.data && SC.data.part) || {}, job = (SC.data && SC.data.job) || {}, live = p.status === "running";
  const total = (live ? p.total : job.total) || 0, done = Math.max((live && p.done) || 0, job.done || 0);
  const what = job.now || (live && p.symbol) || "", stopping = SC.stopping || job.stopping;
  const left = !live || !total ? "" : p.left_s == null ? "working out how long" : p.reads_left === 0 ? "almost done"
    : p.left_s >= 60 ? `about ${scMin(p.left_s)} min left` : "under a minute left";
  const now = stopping ? `Stopping after ${what || "this market"}. What was found is kept.`
    : !total ? "Reading the list of markets."
    : live && p.phase === "running" ? `First the markets your strategies run on, to compare with: ${what}.`
    : what ? `Reading ${what}. You can leave this page, it goes on.` : "You can leave this page, it goes on.";
  const stop = stopping || p.elsewhere ? "" : `<button type="button" class="dbtn sc-stop" data-scstop>Stop</button>`;
  return `<div class="sc-prg">
    <div class="sc-prgtop"><span class="sc-prgn">${total ? `<b>${done}</b> of ${total}` : "<b>Starting</b>"}</span><span class="sc-prgleft">${esc(left)}</span>${stop}</div>
    <div class="sc-prgbar" role="progressbar" aria-label="Markets looked at" aria-valuemin="0" aria-valuemax="${total || 1}" aria-valuenow="${done}"><i style="width:${total ? Math.round(done / total * 100) : 0}%"></i></div>
    <p class="sc-prgnow">${esc(now)}${p.elsewhere ? " It was started from the command line." : ""}</p></div>`;
}

/* ── everything else, folded under More options ── */
function scMore(){
  return `<details class="dcard sc-more"${SC.moreOpen ? " open" : ""}>
    <summary><span class="sc-moretitle">More options</span>
      <span class="sc-moresub">where markets come from, the preset, every rule, your usual trade and costs</span>
      <span class="sc-morecaret" aria-hidden="true"></span></summary>
    <div class="sc-morebody">${scControls()}</div>
  </details>`;
}

function scControls(){
  const classes = scClassList();
  const presets = scPresets();
  const presetNames = Object.keys(presets);
  const curPreset = SC.preset || (SC.data && SC.data.last && SC.data.last.preset) || presetNames[0] || "";
  const fromTabs = [["source", "A price source"], ["universe", "A saved list"], ["symbols", "Markets you type"]]
    .map(([k, l]) => `<button type="button" role="tab" aria-selected="${SC.from === k}" data-scfrom="${k}">${l}</button>`).join("");
  let fromBody = "";
  if (SC.from === "source") fromBody = scSourceSelect();
  else if (SC.from === "universe") fromBody = `<label class="sc-fl"><span>List name</span>
      <input type="text" data-scf="universe" value="${esc(SC.universe)}" placeholder="a saved list name" autocomplete="off"></label>`;
  else fromBody = `<label class="sc-fl"><span>Markets</span>
      <input type="text" data-scf="symbols" value="${esc(SC.symbols)}" placeholder="NVDA, AAPL, BTCUSDT" autocomplete="off"></label>
    <label class="sc-fl"><span>Price source for them</span>
      <input type="text" data-scf="candles" value="${esc(SC.candles)}" placeholder="phoenix" autocomplete="off"></label>`;
  const classChips = classes.map(c =>
    `<button type="button" class="sc-chip${SC.classes.includes(c) ? " on" : ""}" data-scclass="${esc(c)}"
       aria-pressed="${SC.classes.includes(c)}">${esc(c)}</button>`).join("");
  const presetSel = presetNames.map(n =>
    `<option value="${esc(n)}"${n === curPreset ? " selected" : ""}>${esc(scPresetLabel(n))}</option>`).join("");
  const says = presets[curPreset] && presets[curPreset].says ? presets[curPreset].says : "";
  const rows = scRuleRows();
  const measures = scMeasures();
  const ruleRows = rows.map((r, i) => {
    const [label, hover] = scRuleLabel(r.measure, measures);
    const pct = SC_PCT_MEASURE[r.measure];
    const shown = pct ? scToPct(r.value) : r.value;
    return `<div class="sc-rule${r.on ? "" : " off"}">
      <button type="button" class="sc-rtoggle" data-scrule="${i}" aria-pressed="${r.on}"
        aria-label="${r.on ? "Use this rule" : "Ignore this rule"}" title="${r.on ? "In use. Click to ignore." : "Ignored. Click to use."}">
        <span class="sc-rknob"></span></button>
      <span class="sc-rm">${esc(label)} ${scInfo(hover, label)}</span>
      <span class="sc-rop">${r.op === ">=" ? "at least" : "at most"}</span>
      <span class="sc-rvwrap"><input type="text" inputmode="decimal" class="sc-rval" data-scval="${i}" value="${esc(shown)}"
        aria-label="value for ${esc(label)}" ${r.on ? "" : "disabled"}>${pct ? '<i class="sc-rpct">%</i>' : ""}</span>
    </div>`;
  }).join("");
  const orderFrom = SC.data && SC.data.last && SC.data.last.order_from ? SC.data.last.order_from.split(";")[0] : "";
  return `<div class="sc-frow">
      <div class="sc-fblock">
        <div class="sc-flab">Markets from ${scInfo("Where the list of markets to screen comes from. A price source lists its own markets; a saved list or the markets you type also work.", "Markets from")}</div>
        <div class="sc-seg" role="tablist" aria-label="Markets from">${fromTabs}</div>
        <div class="sc-finputs">${fromBody}</div>
        <div class="sc-flab2">Asset class <small>leave empty for all</small></div>
        <div class="sc-chips">${classChips}</div>
      </div>
      <div class="sc-fblock">
        <label class="sc-fl"><span>Preset ${scInfo("A named set of rules. Every rule is shown below and can be changed or ignored.", "Preset")}</span>
          <select data-scf="preset" aria-label="Preset">${presetSel}</select></label>
        ${says ? `<p class="sc-psays">${esc(scScrubKeys(says))}</p>` : ""}
        <div class="sc-rules" aria-label="Rules in force">${ruleRows}</div>
        <button type="button" class="dbtn ghost sc-rreset" data-screset>Reset rules to the preset</button>
      </div>
      <div class="sc-fblock">
        <label class="sc-fl"><span>Your usual trade ${scInfo("Your usual position in US dollars. A market's volume is judged against it. Prefilled from your own recent trades or limits when known.", "Your usual trade")}</span>
          <span class="sc-usd"><i>$</i><input type="text" inputmode="decimal" data-scf="order" value="${esc(SC.order)}" placeholder="1,000" aria-label="Your usual trade in dollars"></span></label>
        ${orderFrom ? `<small class="sc-fnote">From ${esc(orderFrom)}.</small>` : ""}
        <label class="sc-fl"><span>Costs from venue ${scInfo("Which venue's fees and slippage to charge, so the cost share matches trading there. Leave empty for the usual cost.", "Costs from venue")}</span>
          <input type="text" data-scf="venue" value="${esc(SC.venue)}" placeholder="the usual cost" autocomplete="off"></label>
      </div>
    </div>`;
}

function scLastLine(){
  const last = scRes();
  if (SC.running) return `<span class="sc-runst"><span class="sc-spin" aria-hidden="true"></span>One market at a time, slowly on purpose, so your live prices come first</span>`;
  if (last && last.as_of) return `<span class="sc-lastrun">Last run ${esc(ago(last.as_of * 1000))}.</span>`;
  return `<span class="sc-lastrun">No screen has been run here yet.</span>`;
}

/* ── results ── */
function scResultTable(last){
  const rows = last.rows || [];
  const inRows = rows.filter(r => r.in);
  const head = `<tr>
    <th class="sc-thm">Market</th>
    ${SC_COLS.map(([k, l, h]) => `<th>${esc(l)} ${scInfo(h, l)}</th>`).join("")}
    <th class="sc-thx"></th></tr>`;
  const body = inRows.map(scRow).join("");
  return `<div class="sc-tblwrap"><table class="sc-tbl"><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
}

/* says that a click opens a window; the whole card or row is the button */
const SC_OPENS = '<span class="sc-opens" aria-hidden="true">Details</span>';
function scRow(r){
  const m = r.measures || {};
  const cells = SC_COLS.map(([k]) => `<td class="${scMoveTone(k, m[k])}">${esc(scFmt(k, m[k]))}</td>`).join("");
  const warn = r.warning ? `<span class="sc-rwarn" title="${esc(r.warning)}">short history</span>` : "";
  return `<tr class="sc-r" data-scopen="${esc(r.symbol)}" tabindex="0" role="button" aria-haspopup="dialog">
    <td class="sc-thm">${assetMark(r.symbol, {cls: r.asset_class})}<b>${esc(r.symbol)}</b> <span class="sc-rcls">${esc(scClassLabel(r.asset_class))}</span>${warn}</td>
    ${cells}
    <td class="sc-thx">${SC_OPENS}</td></tr>`;
}

/* Every rule and number of one market, one line each: what it is, what this market has, what the rule
   needs, met or not. The rule's exact wording stays in the hover. Pure, so a test can read it. */
export function scWinRows(r, res){
  const m = r.measures || {}, rules = (res && res.rules) || [], order = res && res.order_usd, out = [];
  const num = v => scNum(v), need = (ru, v) => `${v} or ${ru.op === ">=" ? "more" : "less"}`;
  const cost = scTradeCost(m, order);
  const SAY = {   // [what, this market, the rule's number, a second line]
    volume_vs_order: [`Easy to trade`, v => `${v < 10 ? num(+(+v).toFixed(1)) : Math.round(v).toLocaleString("en-US")} times your usual trade`, v => num(v), m.dollar_volume != null ? `${scUsdCompact(m.dollar_volume)} changes hands a day` : ""],
    dollar_volume: ["Traded a day", v => scUsdCompact(v), v => scUsdCompact(v), ""],
    cost_share: ["Cheap to trade", v => `${+(v * 100).toFixed(1)}% of a daily move`, v => `${+(v * 100).toFixed(1)}%`, cost != null ? `${scCostMoney(cost)} for ${scMoney(order, 0)}` : ""],
    typical_move_pct: ["Daily move", v => `about ${(+v).toFixed(2)}%`, v => `${num(v)}%`, ""],
    history_days: ["Enough history", v => `${num(v)} days to test on`, v => num(v), ""],
    trend_vs_200d_pct: ["Against 200-day average", v => `${v > 0 ? "+" : ""}${num(v)}%`, v => `${num(v)}%`, ""],
    from_1y_high_pct: ["Against one-year high", v => `${num(v)}%`, v => `${num(v)}%`, ""],
    alike_running: ["Like a market you run", v => num(v), v => num(v), m.alike_running_market ? `to ${m.alike_running_market}, 1 is the same` : ""],
  };
  const say = k => SAY[k] || [scRuleLabel(k, res && res.measures)[0], v => scFmt(k, v), v => scFmt(k, v), ""];
  const seen = new Set();
  if (r.too_little_data){
    const read = /could not be read/.test((r.reasons || [])[0] || "");
    seen.add("history_days");
    if (!read) out.push({what: "Enough history", got: `${num(m.history_days || 0)} days of prices`, need: `${num(Math.max(60, (rules.find(x => x.measure === "history_days") || {}).value || 0))} or more`, ok: false, exact: (r.reasons || [])[0]});
  } else rules.forEach((ru, i) => {
    const [what, got, want, more] = say(ru.measure), v = m[ru.measure];
    seen.add(ru.measure);
    out.push({what, got: v == null ? "not known" : got(v), need: need(ru, want(ru.value)), ok: scRulePasses(ru, v), more: v == null ? "" : more, exact: (r.reasons || [])[i]});
  });
  // the numbers no rule asks about: shown, not judged
  if (seen.has("volume_vs_order")) seen.add("dollar_volume");       // already in its second line
  for (const k of ["typical_move_pct", "volume_vs_order", "dollar_volume", "cost_share", "history_days", "trend_vs_200d_pct", "from_1y_high_pct", "alike_running"]){
    if (seen.has(k) || m[k] == null) continue;
    if (k === "volume_vs_order") seen.add("dollar_volume");
    const [what, got, , more] = say(k);
    out.push({what, got: got(m[k]), need: "", ok: null, more, exact: ((res && res.measures) || {})[k] ? res.measures[k].words : ""});
  }
  return out;
}

export function scWindow(r, res){
  const tag = r.in ? '<span class="dtag good">Passes</span>' : r.too_little_data ? '<span class="dtag">Too little data</span>' : '<span class="dtag bad">Left out</span>';
  const line = x => `<tr><td><b>${esc(x.what)}</b>${x.exact ? scInfo(scReasonText(String(x.exact).replace(/^(in|out):\s*/, "")), x.what) : ""}</td>
    <td data-label="This market">${esc(x.got)}${x.more ? `<small>${esc(x.more)}</small>` : ""}</td><td data-label="Rule">${x.need ? `needs ${esc(x.need)}` : '<span class="mut">no rule</span>'}</td>
    <td>${x.ok == null ? "" : x.ok ? '<span class="dtag good">Met</span>' : '<span class="dtag bad">Not met</span>'}</td></tr>`;
  const rows = scWinRows(r, res).map(line).join("");
  const failed = r.too_little_data && /could not be read/.test((r.reasons || [])[0] || "");
  const why = r.in ? "" : failed ? "Its prices could not be read, so it was not judged." : scOutReason(r, res && res.order_usd) + ".";
  const safe = typeof r.symbol === "string" && SC_SYM_RE.test(r.symbol);
  return `<div class="d3-modal sc-wmodal" role="dialog" aria-modal="true" aria-label="${esc(r.symbol)}">
    <div class="d3-modalbox sc-window" tabindex="-1">
      <div class="d3-modalhd">${assetMark(r.symbol, {cls: r.asset_class, size: 20})}<h2>${esc(r.symbol)}</h2><span class="sc-rcls">${esc(scClassLabel(r.asset_class))}</span>${tag}
        <button type="button" class="d3-modalx" data-scw="close" aria-label="Close">${esc("✕")}</button></div>
      <div class="d3-modalbody">
        ${why ? `<p class="sc-wwhy">${esc(why)}</p>` : ""}
        ${scSpark(r.closes)}
        ${rows ? `<table class="sc-wtbl"><thead><tr><th>Measure</th><th>This market</th><th>Rule</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
        ${failed ? `<p class="sc-wnote">${esc(scReasonText(String(r.reasons[0]).replace(/^out:\s*/, "")))}</p>` : ""}
        ${r.warning ? `<p class="sc-dwarn">${esc(r.warning)}</p>` : ""}
      </div>
      ${safe && r.in ? `<div class="sc-wfoot"><span>A market to test, not to buy.</span><button type="button" class="dbtn" data-scw="test" data-sccopy="${esc(scOneAsk(r.symbol))}" aria-label="Copy a test request for ${esc(r.symbol)}">Test ${esc(r.symbol)}</button></div>` : ""}
    </div></div>`;
}

/* While a run goes, its rows are marked: more may come, and the order may still change. */
function scTitle(){
  return SC.running && scPart() ? 'Markets that pass <span class="sc-sofar">so far</span> <small class="sc-sofarn">more can still come in between</small>' : "Markets that pass";
}
/* Where the result on the page comes from, when it is not simply the last full one. */
function scPartNote(){
  const p = SC.data && SC.data.part, last = SC.data && SC.data.last;
  if (SC.running){
    return !scPart() && last ? `<p class="sc-partnote">The new run is starting. Below is the last full result.</p>` : "";
  }
  if (!p) return "";
  const n = `${p.done || 0} of ${p.total || 0}`;
  const how = p.status === "failed" ? `The last run failed after ${n} markets${p.error ? `: ${p.error}` : ""}.`
    : p.stopped_by === "you" ? `You stopped the last run after ${n} markets.`
    : p.stopped_by === "restart" ? `The last run was stopped by a restart, ${n} done.`
    : `The last run ended early, ${n} done. ${scCap(p.stopped || "")}.`;
  const shown = !!scPart();
  const kept = !p.result ? (last ? " Below is the last full result." : "") : shown ? " What it found is kept and shown below." : " Below is the last full result.";
  const btn = p.result && last ? `<button type="button" class="dbtn sm" data-scfull="${shown ? 1 : 0}">${shown ? "Show the last full result" : "Show what that run found"}</button>` : "";
  const go = shown && p.result.asked ? `<button type="button" class="dbtn sm" data-scgo${SC.busy ? " disabled" : ""}>Go on</button>` : "";
  return `<div class="sc-partnote" role="status"><span>${esc(how + kept)}</span>${btn || go ? `<span class="sc-partbtns">${btn}${go}</span>` : ""}</div>`;
}
/* The markets the run did not look at, said plainly, with the way to go on. */
function scRest(res){
  const n = res.left_out_by_max || 0;
  if (!n || SC.running || scPart()) return "";      // a run that ended early has its own note and Go on
  const names = (res.rows || []).map(r => r.symbol).sort(), end = names[names.length - 1] || "";
  const full = res.screened >= SC_MAX;
  return `<div class="dcard sc-rest"><div><b>${n} market${n === 1 ? " was" : "s were"} not looked at</b>
      <p class="dnote">A run takes the first ${esc(String(res.wanted || res.screened))} of ${esc(String(res.listed))} by name${end ? `, here up to ${esc(end)}` : ""}. The price source does not say which are the busiest.${full ? " One run cannot take more: choose one kind of market above to reach the rest." : " The ones already read are kept, so only the others are read."}</p></div>
    ${full ? "" : `<button type="button" class="dbtn" data-screst${SC.busy ? " disabled" : ""}>Look at the other ${n}</button>`}</div>`;
}

/* ── the passing markets, as cards (the engaging view) or the table ── */
function scResultsBlock(last){
  if (!last.in_count){
    const why = last.why_few && last.why_few.removed_most
      ? `The rule that removed the most is ${scRuleWords(last.why_few.removed_most.rule, last)}. You can loosen it under More options.`
      : "Loosen a rule under More options and run again.";
    return `<div class="dcard sc-results"><h2>${scTitle()}</h2>
      <div class="dempty">${SC.running && scPart() ? "None so far." : `No market met the rules. ${esc(why)}`}</div></div>`;
  }
  const toggle = `<div class="sc-vtoggle" role="group" aria-label="Choose how to show the markets">
    <button type="button" data-scview="cards" aria-pressed="${SC.layout !== "table"}">Cards</button>
    <button type="button" data-scview="table" aria-pressed="${SC.layout === "table"}">Table</button></div>`;
  const body = SC.layout === "table" ? scResultTable(last) : scResultCards(last);
  return `<div class="dcard sc-results">
    <div class="sc-reshead"><h2>${scTitle()}</h2>${toggle}</div>
    ${body}</div>`;
}

function scResultCards(last){
  const order = last.order_usd;
  const cards = (last.rows || []).filter(r => r.in).map(r => scCard(r, order)).join("");
  return `<div class="sc-cards">${cards}</div>`;
}

/* One fact row on a card: a label, the number once, and a simple bar where fuller is better. */
function scFact(label, value, frac){
  const w = Math.round(Math.max(0, Math.min(1, frac)) * 100);
  return `<div class="sc-cfact">
    <div class="sc-cfhead"><span class="sc-cflabel">${esc(label)}</span><span class="sc-cfval">${esc(value)}</span></div>
    <div class="sc-cbar"><i style="width:${w}%"></i></div>
  </div>`;
}

/* The two facts a card shows at a glance: how easy the market is to trade, and what a trade costs
 * against the usual daily move. Each number appears once; the rest is in the detail that opens. */
function scCardFacts(m, order){
  const facts = [];
  if (m.dollar_volume != null)
    facts.push(scFact("Easy to trade", `${scUsdCompact(m.dollar_volume)} a day`, scEaseFrac(m.dollar_volume)));
  const cost = scTradeCost(m, order);
  if (cost != null){
    // "under $0.01" already reads as an estimate, so it takes no "about"
    const val = cost > 0 && cost < 0.01 ? "under $0.01" : `about ${scMoney(cost)}`;
    facts.push(scFact("Cheap to trade", `${val} for ${scMoney(order, 0)}`, scCheapFrac(m)));   // a fuller bar is better in both facts
  } else if (m.cost_share != null)
    facts.push(scFact("Cost vs daily move", scFmt("cost_share", m.cost_share), scCheapFrac(m)));
  return facts.length ? `<div class="sc-cfacts">${facts.join("")}</div>` : "";
}

function scCard(r, order){
  const m = r.measures || {};
  const warn = r.warning ? `<span class="sc-rwarn" title="${esc(r.warning)}">short history</span>` : "";
  const safe = typeof r.symbol === "string" && SC_SYM_RE.test(r.symbol);
  const test = safe
    ? `<button type="button" class="dbtn ghost sc-ctest" data-sccopy="${esc(scOneAsk(r.symbol))}" aria-label="Copy a test request for ${esc(r.symbol)}">Test ${esc(r.symbol)}</button>`
    : "";
  return `<article class="sc-card" data-scopen="${esc(r.symbol)}" tabindex="0" role="button" aria-haspopup="dialog">
    <div class="sc-chead">
      <div class="sc-cid">${assetMark(r.symbol, {cls: r.asset_class, size: 20})}<b>${esc(r.symbol)}</b><span class="sc-rcls">${esc(scClassLabel(r.asset_class))}</span>${warn}</div>
      ${SC_OPENS}
    </div>
    ${scSpark(r.closes)}
    ${scCardFacts(m, order)}
    ${test ? `<div class="sc-cnext">${test}</div>` : ""}
  </article>`;
}

/* The markets that did not pass, each with one plain reason under its name, so the page teaches and
 * nothing is cut at 390. Each row opens the same window as a card. */
function scLeftOut(last){
  const out = (last.rows || []).filter(r => !r.in);
  if (!out.length) return "";
  const order = last.order_usd;
  const body = out.map(r => {
    return `<div class="sc-outrow" data-scopen="${esc(r.symbol)}" tabindex="0" role="button" aria-haspopup="dialog">
      <div class="sc-outmain">
        <div class="sc-outid">${assetMark(r.symbol, {cls: r.asset_class})}<b>${esc(r.symbol)}</b><span class="sc-rcls">${esc(scClassLabel(r.asset_class))}</span></div>
        <div class="sc-outwhy">${esc(scOutReason(r, order))}</div>
      </div>
      ${SC_OPENS}</div>`;
  }).join("");
  return `<details class="dcard sc-outcard"${(SC.outOpen == null ? out.length <= 12 : SC.outOpen) ? " open" : ""}>
    <summary><b>Left out</b> <span class="sc-ocount">${out.length}</span></summary>
    <div class="sc-outlist">${body}</div></details>`;
}

/* A symbol is safe to place in copy text or a shell command only when it fully matches the same
 * shape the server enforces: a crafted venue name could otherwise carry shell text into the command
 * or extra instructions into the agent request. Anything else is dropped and counted. */
/* the most markets one run looks at (screen.MAX_MARKETS) */
const SC_MAX = 150;
const SC_SYM_RE = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,23}$/;
function scKnownSource(name){
  const known = SC.sources || [];
  return typeof name === "string" && known.indexOf(name) !== -1 ? name : null;
}

function scCopyLine(last){
  const passed = (last.rows || []).filter(r => r.in).map(r => r.symbol);
  const syms = passed.filter(s => typeof s === "string" && SC_SYM_RE.test(s));
  const dropped = passed.length - syms.length;
  const dropNote = dropped ? ` ${dropped} name${dropped === 1 ? "" : "s"} were left out of the copy as they did not look like market symbols.` : "";
  if (!syms.length){
    if (!passed.length) return "";
    return `<div class="dcard sc-copy"><div class="sc-copyrow"><div><b>Hand all of these to your agent</b>
      <p class="dnote">No market name here is safe to copy, so the copy is off.${esc(dropNote)}</p></div>
      <button class="dbtn" disabled>Copy for your agent</button></div></div>`;
  }
  const list = syms.join(", ");
  const src = scKnownSource(last.candles);
  const ask = `Test a strategy on these markets: ${list}. Backtest it with costs and tell me what passes.`;
  const cmd = `opentradingagents backtest STRATEGY --symbols ${syms.join(",")}` + (src ? ` --data ${src}` : "");
  return `<div class="dcard sc-copy">
    <div class="sc-copyrow">
      <div><b>Hand all of these to your agent</b><p class="dnote">${esc(syms.length)} market${syms.length === 1 ? "" : "s"} to test, not to buy.${esc(dropNote)}</p></div>
      <button class="dbtn" data-sccopy="${esc(ask)}">Copy for your agent</button>
    </div>
    <div class="sc-cmd"><code>${esc(cmd)}</code>
      <button class="dbtn ghost sc-cmdcopy" data-sccopy="${esc(cmd)}" aria-label="Copy the command">Copy</button></div>
  </div>`;
}

/* One quiet line, always shown. The two cautions a backtest carries are kept in the hover beside it,
   in plain words, so the page is not a wall of orange text. */
function scWarnings(){
  const hover = "Closed markets are missing, so past results look a little better than they were. "
    + "The more markets you try, the more likely one looks good by luck.";
  return `<div class="sc-warnbar"><p class="sc-warn">A list to test, not to buy. ${scInfo(hover, "Why to be careful")}</p></div>`;
}

function scSummary(last){
  if (!last) return "";
  const left = scPart() ? Math.max(0, last.listed - last.screened) : last.left_out_by_max;   // of a part: everything not reached yet
  const bits = [
    `<span class="sc-sb"><b class="tone-up">${last.in_count}</b> pass</span>`,
    `<span class="sc-sb"><b>${last.screened}</b> screened</span>`,
    last.too_little_data ? `<span class="sc-sb"><b class="mut">${last.too_little_data}</b> too little data</span>` : "",
    left ? `<span class="sc-sb"><b class="mut">${left}</b> not screened</span>` : "",
  ].filter(Boolean).join("");
  const origin = (last.origin || "").replace(/^./, c => c.toUpperCase());
  return `<div class="sc-sum">
    <div class="sc-sumbits">${bits}</div>
    <p class="sc-origin">${esc(origin)}${last.candles ? `, prices from ${esc(last.candles)}` : ""}.
      ${last.costs_says ? esc(last.costs_says) : ""}</p>
    ${last.stopped && !scPart() ? `<p class="sc-stopped" role="status">${esc(last.stopped)}</p>` : ""}
  </div>`;
}

/* Remember what had the focus (and the caret) in the page, and give it back after a repaint. */
function scKeepFocus(el){
  const act = typeof document !== "undefined" ? document.activeElement : null;
  if (!act || act === el || !el.contains || !el.contains(act)) return () => {};
  const a = [...act.attributes].find(x => x.name.startsWith("data-sc"));
  if (!a) return () => {};
  const path = a.value ? `[${a.name}="${a.value.replace(/["\\]/g, "\\$&")}"]` : `[${a.name}]`;
  const caret = typeof act.value === "string" ? [act.selectionStart, act.selectionEnd] : null;
  return () => {
    const now = document.activeElement;
    if (now && now !== document.body && now.isConnected) return;   // something else took the focus on purpose
    const n = el.querySelector(path);
    if (!n) return;
    n.focus({preventScroll: true});
    if (caret && caret[0] != null){ try { n.setSelectionRange(caret[0], caret[1]); } catch (e){ /* no caret here */ } }
  };
}

export function paintScreen(force){
  const el = $("#screen");
  if (!el) return;
  if (!SC.data && !SC.loading && !SC.err) return scLoad();
  scEnsurePlan();
  // back on the page after a while: read again, so a run started or ended meanwhile shows
  if (SC.data && !SC.poll && !SC.loading && SC.at && Date.now() - SC.at > 15000) scLoad();
  const last = scRes();
  let results = "";
  if (SC.err) results = `<div class="dcard sc-state"><div class="dempty">Something went wrong reading the last screen. ${esc(SC.err)}</div></div>`;
  else if (!SC.data) results = `<div class="dcard sc-state"><div class="dempty">Loading…</div></div>`;
  else if (SC.running && !last) results = `<div class="dcard sc-state sc-progress" role="status">
      <span class="sc-spin" aria-hidden="true"></span>
      <div><b>Looking through the markets, one at a time.</b><p class="dnote">The first ones show here as soon as they are read.</p></div></div>`;
  else if (!last) results = `<div class="dcard sc-state"><div class="sc-empty">
      <b>No screen has been run here yet.</b>
      <p class="dnote">Pick what you want to trade above and press Find markets. Everything else uses sensible defaults you can change under More options.</p></div></div>`;
  else if (!(last.rows || []).length) results = `<div class="dcard sc-state"><div class="sc-empty">
      <b>That run looked at no markets.</b>
      <p class="dnote">Try another choice above, or a different source or list under More options.</p></div></div>`;
  else results = `${scSummary(last)}
      ${scRest(last)}
      ${scResultsBlock(last)}
      ${scCopyLine(last)}
      ${scLeftOut(last)}`;
  const html = `<p class="lsay">The screener finds markets worth <b>testing</b> a strategy on, from the ones you can trade.
      ${scInfo("It measures each market from daily candles only, judges it against the rules you choose, and says why each one is in or out. It never says what to buy.", "About the screener")}</p>
    ${scHero()}
    ${scMore()}
    ${scWarnings()}
    ${SC.data ? scPartNote() : ""}
    ${results}`;
  if (force) el._h = null;
  const refocus = scKeepFocus(el);         // a repaint while typing or on Stop
  setHTML(el, html);
  refocus();
}

/* The keyboard in the window: Escape closes, Tab stays inside. */
function scWinKey(e){
  if (e.key === "Escape"){ e.preventDefault(); scClose(); return; }
  const box = e.key === "Tab" && document.querySelector("#sc-overlay-host .sc-window");
  if (!box) return;
  const f = [...box.querySelectorAll("button:not([disabled]),a[href]")], a = document.activeElement;
  if (!f.length){ e.preventDefault(); box.focus(); return; }
  if (e.shiftKey && (a === f[0] || a === box)){ e.preventDefault(); f[f.length - 1].focus(); }
  else if (!e.shiftKey && (a === f[f.length - 1] || !box.contains(a))){ e.preventDefault(); f[0].focus(); }
}

/* ── events ── */
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", e => {
    const run = e.target.closest && e.target.closest("[data-scrun]");
    if (run){ scRun(); return; }
    const choice = e.target.closest && e.target.closest("[data-scchoice]");
    if (choice){
      const key = choice.dataset.scchoice;
      const def = SC_CHOICES.find(c => c[0] === key);
      if (def){ SC.classes = def[2].slice(); SC.touched = true; paintScreen(true); }
      return;
    }
    const view = e.target.closest && e.target.closest("[data-scview]");
    if (view){ SC.layout = view.dataset.scview === "table" ? "table" : "cards"; paintScreen(true); return; }
    const more = e.target.closest && e.target.closest("[data-scmore]");
    if (more){ SC.moreOpen = true; paintScreen(true); const d = $("#screen .sc-more"); if (d && d.scrollIntoView) d.scrollIntoView({block: "nearest"}); return; }
    const reset = e.target.closest && e.target.closest("[data-screset]");
    if (reset){ SC.rules = null; paintScreen(true); return; }
    const from = e.target.closest && e.target.closest("[data-scfrom]");
    if (from){ SC.from = from.dataset.scfrom; SC.touched = true; paintScreen(true); return; }
    const cl = e.target.closest && e.target.closest("[data-scclass]");
    if (cl){ const c = cl.dataset.scclass; SC.classes = SC.classes.includes(c) ? SC.classes.filter(x => x !== c) : SC.classes.concat([c]); SC.touched = true; paintScreen(true); return; }
    const rt = e.target.closest && e.target.closest("[data-scrule]");
    if (rt){ const i = +rt.dataset.scrule; const rows = scRuleRows(); if (rows[i]){ rows[i].on = !rows[i].on; } paintScreen(true); return; }
    const copy = e.target.closest && e.target.closest("[data-sccopy]");
    if (copy){ copyWithFeedback(copy, copy.dataset.sccopy); return; }
    const win = e.target.closest && e.target.closest("#sc-overlay-host");
    if (win){
      const b = e.target.closest("[data-scw]");
      if (b && b.dataset.scw === "close") scClose();
      else if (e.target.classList.contains("sc-wmodal")) scClose();      // a click beside the window
      return;
    }
    if (e.target.closest && e.target.closest("[data-scstop]")){ scStop(); return; }
    if (e.target.closest && e.target.closest("[data-screst]")){ scRunRest(); return; }
    if (e.target.closest && e.target.closest("[data-scgo]")){ scGoOn(); return; }
    const full = e.target.closest && e.target.closest("[data-scfull]");
    if (full){ SC.showFull = full.dataset.scfull === "1"; paintScreen(true); return; }
    const row = e.target.closest && e.target.closest("[data-scopen]");
    if (row){ scOpenRow(row.dataset.scopen, row); return; }
  });
  document.addEventListener("keydown", e => {
    if (SC.open){ scWinKey(e); return; }
    const row = e.target.closest && e.target.closest("[data-scopen]");
    // Enter on the Test button inside a card is that button's own, not the card's
    if (row && (e.key === "Enter" || e.key === " ") && !e.target.closest("button")){ e.preventDefault(); scOpenRow(row.dataset.scopen, row); }
  });
  // keep SC.moreOpen in step when the More options fold is opened or closed by hand, so a later
  // repaint keeps it the way the user left it (toggle does not bubble, so listen in capture)
  document.addEventListener("toggle", e => {
    const d = e.target;
    if (d && d.classList && d.classList.contains("sc-more")) SC.moreOpen = d.open;
    if (d && d.classList && d.classList.contains("sc-outcard") && d.open !== (SC.outOpen == null ? d.querySelectorAll(".sc-outrow").length <= 12 : SC.outOpen)) SC.outOpen = d.open;
  }, true);
  document.addEventListener("input", e => {
    const f = e.target.closest && e.target.closest("[data-scf]");
    if (f){ SC[f.dataset.scf] = f.value; SC.touched = true; if (f.dataset.scf === "preset") SC.rules = null, paintScreen(true); return; }
    const v = e.target.closest && e.target.closest("[data-scval]");
    if (v){ const rows = scRuleRows(); const i = +v.dataset.scval;
      if (rows[i]) rows[i].value = SC_PCT_MEASURE[rows[i].measure] ? scFromPct(v.value) : v.value; return; }
  });
}

/* Fetch the list of price sources once, to fill the source select, without blocking the first
 * paint. A failure just leaves the default single option. */
export async function scLoadSources(){
  if (SC.sources) return;
  try {
    const d = await post("/api/sources", {});
    const prices = (d.by_group && d.by_group.prices) || [];
    SC.sources = prices.map(s => s.id);
    // keep the venue that priced the last run even when it is not a built-in price source,
    // so the line reads "On <the connected venue>", not the first source in the list
    const ran = SC.data && SC.data.last && SC.data.last.candles;
    if (SC.sources.length && !SC.sources.includes(SC.source) && SC.source !== ran)
      SC.source = SC.sources[0];
    if (S.view === "screen") paintScreen(true);
  } catch (e){ SC.sources = []; }
}
