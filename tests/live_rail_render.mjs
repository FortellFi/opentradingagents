/* The Live sidebar's model, lifted from feed.js and run against a real-shaped snapshot.
 *
 * railModel() reads only S.data and groups it: Needs you, Open now, Just happened, Running.
 * Importing feed.js boots the whole app (app.js runs at import), so the function is lifted out
 * of the source text and run with faithful stubs of the eight helpers it leans on. A renamed
 * field or a dropped group breaks this, not only the live page. */
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname, join} from "node:path";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "dashboard", "static", "feed.js");
const src = readFileSync(SRC, "utf8");
function lift(name){
  const at = src.indexOf(`export function ${name}(`);
  if (at < 0) throw new Error(`${name} is no longer in feed.js`);
  let depth = 0;
  for (let j = src.indexOf("{", at); j < src.length; j++){
    if (src[j] === "{") depth++;
    else if (src[j] === "}" && !--depth) return src.slice(at + "export ".length, j + 1);
  }
  throw new Error(`${name} never closes`);
}

/* faithful stubs of the helpers feed.js imports, passed into the lifted function's scope */
const isNum = v => typeof v === "number" && isFinite(v);
const idOf = (s, sym) => `${s}:${sym}`;
const now = () => Date.now();
const S = {data: null};   // mutated between cases (never reassigned, so the lifted fn keeps the reference)
const active = () => (S.data && S.data.active) || [];
const sigLog = () => (S.data && S.data.signal_log) || [];
const actWord = a => a === "long" ? "LONG" : a === "short" ? "SHORT" : a === "flat" ? "EXIT" : "";
const actCls = a => a === "long" ? "up" : a === "short" ? "down" : "";
const ago = () => "2 days ago";
const fmtP = n => String(n);
// module-local helpers of feed.js that railModel calls
const stripSym = s => String(s || "").replace(/(USDT|USDC|USD|PERP)$/i, "") || String(s || "");
const stripUsd = n => (n >= 0 ? "+" : "\u2212") + "$" + Math.abs(n).toFixed(2);
const approvalSub = a => isNum(a.price) ? "at " + fmtP(a.price) : "";
const shortReason = e => (Array.isArray(e.reasons) ? e.reasons[0] : null) || e.reason || e.error || "";
// stop distance by symbol, so near/no-stop logic has a deterministic input
const positionStopDist = p => p.symbol === "NODEUSDT" ? 0.8 : p.symbol === "ZEPHUSDT" ? 5.0 : null;

// the account view and the venue menu (accounts.js acctScoped, desk-v3.js gvHas): every row by default;
// a scenario below narrows them to check that Needs you never narrows with the view
let VIEW = t => t, VENUE = () => true;
const acctScoped = t => VIEW(t), gvHas = name => VENUE(name);
// the shipped rule itself, with a watched price for LUMA only: no figure from the venue there
const v3 = readFileSync(new URL("../dashboard/static/desk-v3.js", import.meta.url), "utf8");
const pf = v3.slice(v3.indexOf("export function positionOpenPnl"), v3.indexOf("function openPositions()")).replace("export ", "");
const positionOpenPnl = new Function("isNum", "priceOf", pf + "\nreturn positionOpenPnl;")(isNum, (s, sym) => sym === "LUMAUSDT" ? 12.85 : null);
if (Math.abs(positionOpenPnl({symbol: "LUMAUSDT", side: "long", entry: 12.3, qty: 60}) - 33) > 1e-9) throw new Error("no venue figure: use the watched price");
if (Math.abs(positionOpenPnl({symbol: "LUMAUSDT", side: "short", entry: 12.3, qty: 60}) + 33) > 1e-9) throw new Error("a short loses when the price rises");
if (positionOpenPnl({symbol: "LUMAUSDT", side: "long", entry: 12.3, qty: 60, live: {unrealized_pnl: 5}}) !== 5) throw new Error("the venue's own figure comes first");
if (positionOpenPnl({symbol: "OTHER", side: "long", entry: 1, qty: 1}) !== null) throw new Error("unknown stays unknown");
const railModel = new Function("S", "now", "isNum", "idOf", "positionStopDist", "positionOpenPnl", "active", "sigLog",
  "actWord", "actCls", "ago", "fmtP", "stripSym", "stripUsd", "approvalSub", "shortReason", "acctScoped", "gvHas",
  `${lift("railModel")}\nreturn railModel;`)(S, now, isNum, idOf, positionStopDist, positionOpenPnl, active, sigLog,
  actWord, actCls, ago, fmtP, stripSym, stripUsd, approvalSub, shortReason, acctScoped, gvHas);

const fail = [];
const ok = (c, m) => { if (!c) fail.push(m); };
const nowS = Math.floor(Date.now() / 1000);
S.data = {
  active: [{strategy: "sample-trend", symbol: "ZEPHUSDT", price: 120, candle: {close_ts: nowS + 600, open_ts: nowS - 600}}],
  running: [{strategy: "range-fade", symbol: "GLIDUSDT", phase: "scoring", progress: 0.62}],
  signal_log: [],
  trading: {
    approvals: [{symbol: "NODEUSDT", side: "short", strategy: "momentum-pullback", qty: 20, price: 52, stop: 52.6, requested_at: nowS}],
    positions: [
      {strategy: "sample-trend", symbol: "ZEPHUSDT", side: "long", stop: 114, stop_order_id: "s1", opened_at: nowS - 2 * 86400, live: {unrealized_pnl: 61}},
      {strategy: "momentum-pullback", symbol: "NODEUSDT", side: "short", stop: 51.4, stop_order_id: "s2", opened_at: nowS - 5 * 3600, live: {unrealized_pnl: 20}},
      {strategy: "range-fade", symbol: "GLIDUSDT", side: "long", stop: null, stop_order_id: null, opened_at: nowS - 26 * 3600, live: {unrealized_pnl: 18}}],
    journal: [
      {event: "closed", symbol: "ZEPHUSDT", strategy: "sample-trend", pnl: 14.2, at: nowS - 70},
      {event: "opened", symbol: "ORBTUSDT", strategy: "vwap-breakout", side: "long", at: nowS - 180},
      {event: "failed", symbol: "LUMAUSDT", strategy: "momentum-pullback", error: "needs more margin", at: nowS - 60},
      {event: "stop_moved", symbol: "ZEPHUSDT", strategy: "sample-trend", stop_to: 114, at: nowS - 420}]},
  ws: {streams: ["ZEPHUSDT"]}};
const BASE_DATA = JSON.parse(JSON.stringify(S.data));   // the scoped scenario at the end starts from it

const m = railModel();
ok(m.state === "urgent", "a desk with an approval and a near/no stop reads as urgent");
const ids = m.groups.map(g => g.id);
ok(JSON.stringify(ids) === JSON.stringify(["needs", "open", "happened", "running"]), "groups are ordered needs, open, happened, running; got " + ids);
const needs = m.groups.find(g => g.id === "needs");
ok(needs.items.length === 4, "Needs you holds the approval, the near stop, the no stop and the failed order; got " + needs.items.length);
ok(needs.items.some(i => i.key.startsWith("appr")), "an approval is in Needs you");
ok(needs.items.some(i => i.key.startsWith("nostop") && /no stop/i.test(i.line)), "a no-stop position is flagged in Needs you");
ok(needs.items.some(i => i.key.startsWith("near") && /0\.8%/.test(i.line)), "a near-stop position shows its distance in Needs you");
ok(needs.items.every(i => !!i.action), "every Needs-you row carries its one action");
ok(needs.items.some(i => i.key.startsWith("failed")), "a failed order is in Needs you");
const open = m.groups.find(g => g.id === "open");
ok(open.items.length === 3, "Open now holds every open position; got " + open.items.length);
ok(open.items.every(i => i.chip && (i.right || isNum(i.dist))), "each open position carries a side chip and its P&L or stop distance");
ok(open.items.some(i => i.flag), "an open position that also needs you is flagged for the link");
const happ = m.groups.find(g => g.id === "happened");
ok(happ.items.length === 3, "Just happened holds the recent close, open and stop move; got " + happ.items.length);
ok(happ.items.some(i => i.verb === "Closed" && i.right && /14/.test(i.right.v)), "a recent close shows its P&L on the right");
ok(happ.items.every(i => !!i.bucket), "every timeline row carries a Today/Earlier bucket");
const run = m.groups.find(g => g.id === "running");
ok(run.items.some(i => i.key.startsWith("bt") && isNum(i.progress)), "a running backtest shows its progress");
ok(run.items.some(i => i.key === "candle" && i.cd), "the next candle is a live countdown row");

// quiet: nothing live reads as quiet with no groups
S.data = {active: [], running: [], signal_log: [], trading: {positions: [], approvals: [], journal: []}, ws: {streams: ["ZEPHUSDT"]}};
const q = railModel();
ok(q.state === "quiet" && q.groups.length === 0, "an empty desk reads as quiet with no groups");
ok(q.watch.length === 1, "the quiet state still names what is watched");

// hostile symbol text is only ever quoted as data by the row renderer, but the model must keep it intact
S.data = {active: [], running: [], signal_log: [], trading: {positions: [
  {strategy: "s", symbol: "<img src=x>", side: "long", stop: null, stop_order_id: null, opened_at: nowS - 100, live: {unrealized_pnl: 1}}], approvals: [], journal: []}, ws: {}};
const h = railModel();
ok(h.groups.find(g => g.id === "needs").items[0].title.includes("<img src=x>"), "the model keeps raw symbol text (the renderer escapes it)");

// a view that shows only ZEPH (another account or venue selected): Open now and Just happened narrow
// to it, Needs you still holds the no-stop GLID and the near-stop NODE (every account trading now)
S.data = JSON.parse(JSON.stringify(BASE_DATA));
VIEW = t => ({...t, positions: (t.positions || []).filter(p => p.symbol === "ZEPHUSDT"),
                    journal: (t.journal || []).filter(e => e.symbol === "ZEPHUSDT")});
const ms = railModel();
const sOpen = ms.groups.find(g => g.id === "open"), sNeeds = ms.groups.find(g => g.id === "needs");
ok(sOpen && sOpen.items.length === 1 && sOpen.items[0].title === "ZEPH", "Open now follows the view");
ok(sNeeds && sNeeds.items.some(i => i.key.startsWith("nostop")) && sNeeds.items.some(i => i.key.startsWith("near")),
   "Needs you covers every account trading now, whatever the view");
const sHap = ms.groups.find(g => g.id === "happened");
ok(!sHap || sHap.items.every(i => i.title === "ZEPH"), "Just happened follows the view");
VIEW = t => t;

if (fail.length){ console.error("\nFAILED:\n  " + fail.join("\n  ")); process.exit(1); }
console.log("live_rail_render: all checks passed");
