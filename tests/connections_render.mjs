/* The connection cards, rendered for real and checked.
 *
 * A card is the page's only statement of whether an exchange spends real money, so the
 * LIVE / TESTNET line and the loss floor are worth a check that fails if they drift. The
 * two renderers are lifted out of trading.js rather than imported: importing the module
 * graph boots the whole app (app.js does, at import time), and the two functions need
 * nothing from it but eight small helpers.
 */
import {readFileSync, existsSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname, join} from "node:path";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "dashboard", "static", "trading.js");
const src = readFileSync(SRC, "utf8");

function lift(name){
  const at = src.indexOf(`export function ${name}(`);
  if (at < 0) throw new Error(`${name} is no longer in trading.js`);
  let depth = 0;
  for (let j = src.indexOf("{", at); j < src.length; j++){
    if (src[j] === "{") depth++;
    else if (src[j] === "}" && !--depth) return src.slice(at + "export ".length, j + 1);
  }
  throw new Error(`${name} never closes`);
}

/* the real ones, from util.js / state.js / trading.js */
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const isNum = v => typeof v === "number" && isFinite(v);
// The floor-odds line reads the background-computed report for a connection. This harness does
// not boot the live snapshot, so floorOdds returns null here and the row shows no odds line --
// exactly what the page does before the first compute. So DASH is never reached in this harness;
// a plain "-" stub keeps it in scope with no assertion depending on it. The line's own rendering
// is covered in test_floor_odds.py.
const DASH = "-";
const floorOdds = () => null;
const rulesOdds = () => null;   // the same background report; test_odds.py renders it
const fmtUsd = v => "$" + Number(v).toLocaleString("en-US", {maximumFractionDigits: 0});
const fmtDay = ms => new Date(ms).toDateString();
const tsMs = v => v * 1000;
const exName = c => c.exchange || c.adapter || c.name;
const isLive = c => !!c && c.testnet === false;
const ago = () => "just now";   // deterministic stand-in for the "as of" relative time
const T = {connBusy: {}, connMsg: {}, formMsg: null};
// whether a strategy already trades on a connection; stubbed false so the card reads
// "Finish setup" (the real one reads the active set, which this harness does not boot).
const tradesHere = () => false;

const VENUES = JSON.parse(/VENUES = (\[[\s\S]*?\n\];)/.exec(src)[1].slice(0, -1)
  .replace(/(\w+):/g, '"$1":').replace(/,(\s*[\]}])/g, "$1"));
// lifted from the source so the test and the app can never drift on how a connection is matched to a venue
const venueOf = new Function("VENUES", "return " + /venueOf = (c => .*);/.exec(src)[1])(VENUES);
const VENUE_LOGOS = JSON.parse(/VENUE_LOGOS = (\{[\s\S]*?\n\};)/.exec(src)[1].slice(0, -1)
  .replace(/,(\s*[\]}])/g, "$1"));
const evalSrc = /const isEvaluation[^\n]*\nconst EVAL_TAG = `[^`]*`;/.exec(src)[0];
const expSrc = /const EXP_TAG = `[^`]*`;/.exec(src)[0];   // lifted so the tree helpers see the Experimental tag
const plugSrc = /const PLUG_ICON = `[^`]*`;/.exec(src)[0];   // the neutral plug glyph for "Other connections"
const fmtDT = ms => new Date(ms).toISOString().slice(0, 16).replace("T", " ");
const sideOf = v => /short|sell/i.test(String(v || "")) ? "short" : "long";
const vcSrc = /export const VENUE_COSTS = \{[\s\S]*?\};/.exec(src)[0].replace(/^export /, "");  // the info modal's cost rows
const active = () => [];   // the cards read trade modes from the active set, not booted here
const tradingStub = () => ({});  // the snapshot trading block; a row given its own tr does not read it
const link = {can: true};   // state.js remoteCan: this computer's own page may do everything
const itip = () => "";      // the info tooltip adds nothing to tag balance; its content is plain text
// item 6: the shared Details helpers live in details.js; faithful stand-ins so the lifted renderers run
const detailsButton = (detail, title) => { const d = detail == null ? "" : String(detail);
  return d.trim() ? `<button type="button" class="detbtn" data-detailsopen="${esc(d)}" data-detailstitle="${esc(title || "Details")}">Details</button>` : ""; };
const detailsNotice = (text, detail, opts = {}) => { const t = String(text == null ? "" : text);
  const tone = opts.tone ? ` ${opts.tone}` : "";
  return `<div class="detnote${tone}" role="${opts.role || "note"}"><span class="detnote-t">${esc(t)}</span>${detailsButton(detail, opts.title)}</div>`; };
const {connRowHTML, connectionsHTML, canDoHTML, brokerRowHTML, brandGroupHTML, brandsOf, markHTML, connCard, offCard, venueInfoBody, accountStanding, standingLineHTML, estimateValue, checkHTML, pausesHTML, seedPauses} = new Function(
  "esc", "isNum", "fmtUsd", "fmtDay", "fmtDT", "sideOf", "tsMs", "ago", "exName", "isLive", "T", "venueOf", "VENUES", "VENUE_LOGOS", "tradesHere", "active", "DASH", "floorOdds", "rulesOdds", "itip", "trading", "detailsButton", "detailsNotice", "remoteCan", "remoteWhy",
  `${evalSrc}\n${lift("toldSteps")}\n${lift("toldHTML")}\n${lift("floorFor")}\n${lift("floorOf")}\n${lift("floorStopped")}\n${lift("floorNoteHTML")}\n${lift("floorBtnHTML")}\n${expSrc}\n${plugSrc}\n${vcSrc}\n${lift("markHTML")}\n${lift("venueKeyHelp")}\n${lift("estimateValue")}\n${lift("endedAccount")}\n${lift("accountStanding")}\n${lift("standFig")}\n${lift("standFigsHTML")}\n${lift("standCap")}\n${lift("standingLineHTML")}\n${lift("floorOddsHTML")}\n${lift("rulesOddsHTML")}\n${lift("checkHTML")}\n${lift("checkNoticeHTML")}\n${lift("connRowHTML")}\n${lift("canDoHTML")}\n${lift("brandsOf")}\n${lift("brokerRowHTML")}\n${lift("brandGroupHTML")}\n${lift("venueInfoBody")}\n${lift("connCard")}\n${lift("offCard")}\n${lift("pageLimitsHTML")}\n${lift("seedPauses")}\n${lift("pauseDirty")}\n${lift("pausesHTML")}\n${lift("connectionsHTML")}\nreturn {connRowHTML, connectionsHTML, canDoHTML, brokerRowHTML, brandGroupHTML, brandsOf, markHTML, connCard, offCard, venueInfoBody, accountStanding, standingLineHTML, estimateValue, checkHTML, pausesHTML, seedPauses};`
)(esc, isNum, fmtUsd, fmtDay, fmtDT, sideOf, tsMs, ago, exName, isLive, T, venueOf, VENUES, VENUE_LOGOS, tradesHere, active, DASH, floorOdds, rulesOdds, itip, tradingStub, detailsButton, detailsNotice, () => link.can, () => "enter your passphrase under Manage.");
const connCardHTML = connRowHTML;

const tr = {keys_stored_in: "the macOS keychain", limits: {max_total_loss_usd: 50}};
const real = {name: "binance-live", exchange: "binanceusdm", kind: "ccxt", testnet: false, leverage: 25, margin_mode: "cross", added_at: 1765000000, baseline_equity: 1240.5};
const paper = {name: "fortell-eval", exchange: "fortell", kind: "fortell", testnet: true, leverage: 1, margin_mode: "isolated", added_at: 1765400000};
const local = {name: "my-adapter", kind: "local", adapter: "my-adapter", testnet: false};
const demoConn = {name: "binance-demo", exchange: "binanceusdm", kind: "ccxt", testnet: true, leverage: 1, margin_mode: "isolated"};
// how a Fortell connection is saved today: no exchange, testnet false
const evalSaved = {name: "fortell-eval", exchange: null, kind: "fortell", testnet: false, leverage: 1};

const fail = [];
const ok = (cond, what) => cond ? console.log(`ok  ${what}`) : fail.push(what);

/* An unclosed tag swallows the rest of the card, and innerHTML does it silently. */
function balanced(html){
  const stack = [], VOID = new Set(["br", "hr", "img", "input", "meta", "link"]);
  for (const [, close, tag] of html.matchAll(/<(\/?)([a-zA-Z][\w-]*)\b[^>]*?>/g)){
    if (VOID.has(tag.toLowerCase())) continue;
    if (close){ if (stack.pop() !== tag) return false; }
    else stack.push(tag);
  }
  return !stack.length;
}
ok(balanced(connectionsHTML([], tr)), "the empty state's tags balance");
ok(balanced(connectionsHTML([real, paper], tr)), "two cards' tags balance");
ok(balanced(connCardHTML(local, {limits: {}})), "a row with no loss floor balances");

/* real money must never be mistakable for practice money */
ok(connCardHTML(real, tr).includes("LIVE"), "a live connection says LIVE");
ok(!connCardHTML(real, tr).includes("TESTNET"), "a live connection never also says TESTNET");
// the loss floor was reached: the row says so and offers the re-measure, an untouched one does not
const latched = {...tr, floor_latched: {"binance-live": {floor: 50, loss: 52.5, equity: 1188, baseline: 1240.5}}};
ok(/Loss floor reached: down \$53 of your \$50 floor/.test(connCardHTML(real, latched)), "a reached floor is stated in numbers");
ok(/your agent closed what it opened here/i.test(connCardHTML(real, latched)), "and says what your agent did");
ok(/data-tr="conn-rebaseline"/.test(connCardHTML(real, latched)), "and offers the re-measure");
ok(balanced(connCardHTML(real, latched)), "a latched row's tags balance");
ok(standingLineHTML(real, latched).includes("Stopped at its loss floor") && !/left before this account stops/.test(standingLineHTML(real, latched)),
   "a latched row leads with stopped, never with money left");
ok(!/conn-rebaseline|Loss floor reached/.test(connCardHTML(real, tr)), "a row below its floor shows neither");
link.can = false;
ok(!/data-tr="conn-rebaseline"/.test(connCardHTML(real, latched)) && /To re-measure: enter your passphrase/.test(connCardHTML(real, latched)),
  "over a remote link without full control there is no re-measure button, and the reason stands in its place");
link.can = true;
// a floor the user set for one account counts when it is the tighter one, and is named as its own
const accts = (floor_usd, hold) => ({accounts: [{key: "a2", floor_usd}], connections: {[real.name]: {current: "a2", hold}}});
const roomAt = (acc, shared) => accountStanding({...real, baseline_equity: 500}, {...tr, accounts: acc, limits: {max_total_loss_usd: shared},
  live_accounts: {[real.name]: {balance: 490, as_of: 1, loss_room: null}}}).roomToFloor;
ok(roomAt(accts(30), 400) === 20 && roomAt(accts(30), null) === 20, "room is counted to the account's own tighter floor");
ok(roomAt(accts(30), 25) === 15 && roomAt(accts(null), 400) === 390, "and to the shared one when that is tighter, or the only one");
ok(roomAt(accts(30, {kind: "changed"}), 400) === null, "a new account waiting for a start has no room yet");
const ownLatch = {...tr, floor_latched: {[real.name]: {floor: 30, loss: 31, own: true}}};
ok(/this account's own \$30 floor/.test(connCardHTML(real, ownLatch)) && !/raise the floor/.test(connCardHTML(real, ownLatch)),
   "raising the shared floor is not offered for an account stopped at its own");
// a loss that cannot be measured until the account is re-measured: said, with the button
const unmeasured = {...real, remeasure: true};
ok(/cannot measure this account's loss/.test(connCardHTML(unmeasured, tr)), "an unmeasurable loss is stated");
ok(/data-tr="conn-rebaseline"/.test(connCardHTML(unmeasured, tr)), "and offers the re-measure");
ok(standingLineHTML(unmeasured, tr).includes("Stopped: loss not measured") && !/left before this account stops/.test(standingLineHTML(unmeasured, tr)),
   "an unmeasurable row leads with stopped, never with an amount");
ok(standingLineHTML({...unmeasured, baseline_equity: null, capital_usd: null}, tr).includes("Stopped: loss not measured"),
   "and says so with no value to show");
ok(balanced(connCardHTML(unmeasured, tr)), "an unmeasured row's tags balance");
// connected while empty, then funded: a start of 0 gives no room to the floor, live or estimated
const empty = {...real, baseline_equity: 0, remeasure: true};
const funded = {...tr, live_accounts: {[real.name]: {balance: 1000, as_of: 1, loss_room: null}}};
ok(accountStanding(empty, funded).roomToFloor === null && accountStanding(empty, funded).value === 1000, "a start of 0 gives no room");
ok(estimateValue(empty, tr) === null, "and no estimate");
ok(/data-tr="conn-rebaseline"/.test(connCardHTML(empty, funded)), "and its row offers the re-measure");
ok(connCardHTML(demoConn, tr).includes("Paper"), "a practice connection says Paper");
ok(!connCardHTML(demoConn, tr).includes("LIVE"), "a practice connection never says LIVE");
/* an evaluation is paper money bought with real money: its own kind, never "Paper" or LIVE */
for (const c of [paper, evalSaved]){
  const h = connCardHTML(c, tr);
  ok(h.includes("Evaluation") && !h.includes(">Paper<") && !h.includes("LIVE"), `an evaluation says Evaluation (testnet ${c.testnet})`);
}
ok(brokerRowHTML(VENUES.find(v => v.k === "fortell-eval"), [], tr).includes("Evaluation"),
   "the Fortell row in the list says Evaluation before it is connected");
ok(connCardHTML(local, tr).includes("LIVE"), "a local adapter counts as real money");

/* ---- the brand tree: one group per brand, environments and accounts nested under it ---- */
const brands = brandsOf(VENUES);
ok(brands.length === 9, "the twelve venues group into nine brands");
ok(brands.map(b => b.name).join(",") === "Fortell,Binance,Hyperliquid,trade.xyz,Phoenix,Pacifica,Imperial,Bullet,Jupiter Perps",
   "the brands are named and kept in VENUES order");
const brandBy = k => brands.find(b => b.key === k);
/* item 3 (second round): each experimental venue card carries the small Experimental tag, and a
   non-experimental venue card never does. */
for (const k of ["pacifica", "imperial", "bullet", "jupiter-perps"]){
  ok(brandGroupHTML(brandBy(k), [], tr).includes("Experimental"),
     `the ${k} card carries its own Experimental tag`);
}
for (const k of ["fortell", "binance", "hyperliquid"]){
  ok(!brandGroupHTML(brandBy(k), [], tr).includes("Experimental"),
     `the ${k} card is not marked Experimental`);
}
const expPage = connectionsHTML([], tr);
ok(/Experimental venues/.test(expPage) && /Not yet tried with a live order\. Use only money you can lose\./.test(expPage),
   "the page has one always-open Experimental section with a soft one-line warning");
/* the long brand description moved into the "i" info modal; the group header no longer carries it,
   but the Pacifica 2FA warning and Jupiter dedicated-wallet warning are kept in the info modal body */
ok(!/2FA/.test(brandGroupHTML(brandBy("pacifica"), [], tr)) && brandGroupHTML(brandBy("pacifica"), [], tr).includes('data-tr="veninfo"'),
   "the brand header shows an info button, not the long description");
ok(/2FA/.test(venueInfoBody(brandBy("pacifica"))),
   "the Pacifica info modal keeps its withdrawal 2FA warning");
ok(/dedicated wallet/.test(venueInfoBody(brandBy("jupiter-perps"))),
   "the Jupiter Perps info modal keeps its dedicated-wallet warning");
/* the info modal is built only from facts the venue data holds: money type and what the key needs */
ok(/Evaluation/.test(venueInfoBody(brandBy("fortell"))) && /Fortell API key/.test(venueInfoBody(brandBy("fortell"))),
   "the Fortell info modal states its money type and what it needs");
ok(/Real money/.test(venueInfoBody(brandBy("pacifica"))) && /cannot withdraw|can/.test(venueInfoBody(brandBy("imperial"))),
   "money type and the key's withdraw ability are shown where known");
ok(brandGroupHTML(brandBy("fortell"), [], tr).includes('src="/static/venues/fortell.svg"'),
   "a brand group header carries the brand logo");
ok(brandGroupHTML(brandBy("binance"), [], tr).includes("<b>demo</b>") &&
   brandGroupHTML(brandBy("binance"), [], tr).includes("<b>live</b>"),
   "a brand's environments read as short child labels (demo, live) under the brand");

/* an account built only from page data: the name you typed and the connect-time balance */
const evalXyz = {name: "eval-xyz", exchange: null, kind: "fortell", testnet: true, leverage: 1, baseline_equity: 100};
ok(connCardHTML(evalXyz, tr).includes("Evaluation") && connCardHTML(evalXyz, tr).includes("$100"),
   "an evaluation's label shows its kind and its connect-time size ($100) from page data alone");

/* a connected Fortell account appears once under Fortell, with no duplicate catalogue row,
   and the brand still offers Connect another */
const fg = brandGroupHTML(brandBy("fortell"), [evalXyz], tr);
ok((fg.match(/<b>eval-xyz<\/b>/g) || []).length === 1, "a connected Fortell account appears under Fortell");
ok(fg.includes("Connect another evaluation") && fg.includes('data-tr="connect-venue"'),
   "and Connect another is offered under the brand");
const fpage = connectionsHTML([evalXyz], tr);
ok((fpage.match(/<b>eval-xyz<\/b>/g) || []).length === 1,
   "the page shows the connected Fortell account once, not duplicated at the bottom");

/* several accounts on the same venue must all show, each with its own size */
const e1 = {...evalXyz, name: "eval-abc", baseline_equity: 100};
const e2 = {...evalXyz, name: "eval-123", baseline_equity: 500};
const fg2 = brandGroupHTML(brandBy("fortell"), [e1, e2], tr);
ok(fg2.includes("<b>eval-abc</b>") && fg2.includes("<b>eval-123</b>"), "two accounts on the same venue both appear");
ok(fg2.includes("$500"), "and each shows its own connect-time size");

/* a non-ccxt venue is saved without an exchange, so it must still be matched to its own row
   by kind, not left to show Connect while also appearing as a stray "Connected" line */
const pxSaved = {name: "phoenix", exchange: null, kind: "phoenix", testnet: false, leverage: 1};
ok(venueOf(evalSaved) === VENUES.find(v => v.k === "fortell-eval"),
   "a saved Fortell connection (no exchange) still maps to the Fortell row");
ok(venueOf(pxSaved) === VENUES.find(v => v.k === "phoenix"),
   "a saved Phoenix connection (no exchange) still maps to the Phoenix row");
for (const [saved, k, label] of [[evalSaved, "fortell-eval", "Fortell"], [pxSaved, "phoenix", "Phoenix"]]){
  const vrow = VENUES.find(v => v.k === k);
  const row = brokerRowHTML(vrow, [saved], tr);
  ok(row.includes(`<b>${saved.name}</b>`) && !/>Connect<\/button>/.test(row),
     `${label}, once connected, shows the account and no bare Connect, even with no exchange saved`);
  ok(row.includes("Connect another"), `${label} offers Connect another once connected`);
  const page = connectionsHTML([saved], tr);
  ok((page.match(new RegExp(`<b>${saved.name}</b>`, "g")) || []).length === 1,
     `a connected ${label} shows as one row, not duplicated at the bottom`);
}

/* the floor is the one limit nobody should leave unset, so its absence has to show */
/* the hard limits are one global set, shown once for the whole page (not repeated per account row,
   where they read as per-account limits that do not exist); the row shows the account's own room to
   the floor in its standing line, never the global limit labels */
ok(!/Loss floor/.test(connCardHTML(real, tr)) && !/Max open positions/.test(connCardHTML(real, tr)),
   "the global limit labels are not on the account row");
ok(connectionsHTML([real], tr).includes("Loss floor") && connectionsHTML([real], tr).includes("$50"),
   "the loss floor shows once at page level");
ok(/no loss floor/.test(connectionsHTML([real], {limits: {}})), "an unset floor is called out at page level");
ok(VENUES.length === 12 && VENUES.every(v => /^(fortell|binanceusdm|hyperliquid|phoenix|pacifica|imperial|bullet|jupiter-perps)$/.test(v.exchange)),
   "only Fortell, Binance, Hyperliquid (with trade.xyz), Phoenix, Pacifica, Imperial, Bullet and Jupiter Perps can be connected");
ok(canDoHTML().includes("Connect a broker"), "the page says Claude cannot connect a broker");

/* ---- the merged venue grid: a rich card per connected account ---- */
const cc = connCard(real, tr);
ok(balanced(cc), "a connected card balances");
ok(cc.includes("Trading mode") && cc.includes("Loss floor") && cc.includes("$50") && cc.includes("25×"),
   "a connected card shows its overview (mode, floor, leverage)");
ok(cc.includes('data-tr="conn-setup"') && cc.includes('data-tr="conn-test"') && cc.includes('data-tr="conn-remove"'),
   "and the existing actions: Finish setup / Test / Remove");
ok(cc.includes("LIVE") && !cc.includes(">Paper<"), "a live connected card says LIVE, never Paper");
ok(connCard(paper, tr).includes("Evaluation") && !connCard(paper, tr).includes("LIVE"), "an evaluation card says Evaluation");
/* an evaluation is saved testnet-off, so isLive() alone would call it real money: the card must
   still say Evaluation, never LIVE, or paper is mistaken for real stakes */
ok(connCard(evalSaved, tr).includes("Evaluation") && !connCard(evalSaved, tr).includes("LIVE"),
   "an evaluation saved testnet-off still says Evaluation, never LIVE");
ok(connCard(real, tr).includes("LIVE") && !connCard(real, tr).includes("Evaluation"),
   "and a genuinely live account says LIVE, never Evaluation");
ok(!/not wired yet/.test(connCard({...paper, baseline_equity: 100}, tr)), "no 'not wired yet' where real data exists");
ok(connCard({...real, leverage: 1}, tr).includes("1× (no borrowing)"),
   "leverage of 1 reads '1x (no borrowing)', as the code means it");
const ccId = connCard({...paper, account_id: "AB12"}, tr);
ok(ccId.includes("#AB12") && !/private_key|data-ff="secret"/.test(ccId),
   "the account hint is the redacted suffix only, never a secret or full key");
/* ---- a compact card for a venue with no connection ---- */
const fortellBrand = brandsOf(VENUES).find(b => b.key === "fortell");
const oc = offCard(fortellBrand);
ok(balanced(oc) && /needs a Fortell key/.test(oc), "an unconnected venue card says what it needs");
ok(/data-tr="connect-venue"/.test(oc) && />Connect<\/button>/.test(oc), "and offers Connect (the existing flow)");

/* one merged grid: no separate overview or brokers section; every venue is reachable */
const page0 = connectionsHTML([], tr);
ok(brandsOf(VENUES).every(b => page0.includes(`data-v="${b.venues[0].k}"`)),
   "with nothing connected, every venue is offered a Connect");
ok(!/Brokers &amp; exchanges/.test(page0) && !/read-only overview/.test(page0),
   "the duplicate overview and brokers sections are gone");
ok(connectionsHTML([real], tr).includes('data-tr="conn-remove"'), "a connected card offers Remove");
ok(cc.includes("Finish setup"), "a connected card offers to finish its setup");
/* a connected venue no longer loses its Connect -- it offers Connect another instead, so the
   total number of connect actions holds even once an account is on the venue */
ok(brokerRowHTML(VENUES.find(v => v.k === "binance-live"), [real], tr).includes("Connect another") &&
   !/>Connect<\/button>/.test(brokerRowHTML(VENUES.find(v => v.k === "binance-live"), [real], tr)),
   "a venue you have connected offers Connect another, not a bare Connect");
ok(/>Connect<\/button>/.test(brokerRowHTML(VENUES.find(v => v.k === "binance-demo"), [real], tr)),
   "and a venue you have not keeps a plain Connect");
ok((connectionsHTML([real], tr).match(/data-tr="connect-venue"/g) || []).length === VENUES.length,
   "the count of connect actions holds: Connect another replaces the bare Connect on a used venue");
ok(connectionsHTML([real], tr).includes("the macOS keychain"), "the page says where keys are kept");

T.connMsg = {"binance-live": {ok: false, text: "Invalid API key"}};
ok(connectionsHTML([real], tr).includes("Invalid API key"), "a failed Test shows its reason");
T.connMsg = {};

ok(!connCardHTML({...paper, name: '<img src=x onerror=alert(1)>'}, tr).includes("<img src=x"),
   "a connection name cannot inject markup");

/* ---- the live account standing: value and room, preferring the venue's own numbers ---- */
/* real + a live read: the value is the venue's balance, not the connect-time estimate, the
   room is measured from it, and the "as of" time is shown. */
const liveTr = {...tr, live_accounts: {"binance-live": {balance: 1300, loss_room: null, as_of: 1765000000, error: null}}};
const liveStand = standingLineHTML(real, liveTr);
ok(liveStand.includes("$1,300") && !liveStand.includes("$1,241"),
   "the value prefers the live balance over the baseline-plus-pnl estimate");
ok(!liveStand.includes("Value (estimate)") && liveStand.includes("as of"),
   "a live read is not labelled an estimate and shows an as-of time");
ok(liveStand.includes("left before this account stops"), "and the room to the floor leads in bold");
ok(accountStanding(real, liveTr).live === true && accountStanding(real, liveTr).value === 1300,
   "accountStanding reports the live value when a live balance is present");

/* a venue with its OWN loss room shows it, labelled as the venue's, separate from your floor */
const evalLive = {name: "eval-xyz", exchange: null, kind: "fortell", testnet: true, leverage: 1, baseline_equity: 100};
const evalTr = {...tr, live_accounts: {"eval-xyz": {balance: 96.01, loss_room: 2.01, as_of: 1765000000, error: null}}};
const evalStand = standingLineHTML(evalLive, evalTr);
ok(evalStand.includes("venue loss room"), "the venue's own loss room is shown and labelled as the venue's");
ok(evalStand.includes("left before this account stops"), "and the room to the floor leads in bold alongside it");

/* a failed live read falls back to the estimate, clearly labelled, and says it could not read */
const errTr = {...tr, live_accounts: {"binance-live": {balance: null, loss_room: null, as_of: 1765000000, error: "rate limited"}}};
const errStand = standingLineHTML(real, errTr);
ok(errStand.includes("Value (estimate)") && errStand.includes("could not read"),
   "a failed live read shows the estimate, labelled, and says it could not read the live account");
ok(accountStanding(real, errTr).live === false,
   "accountStanding reports it is not live when the read failed");

/* before the first live read, the estimate is shown and plainly called one */
const noneStand = standingLineHTML(real, tr);
ok(noneStand.includes("Value (estimate)") && /not read yet/.test(noneStand),
   "before any live read the value is an estimate and says so");

/* the estimate is baseline + booked profit/loss + the open position's profit/loss */
const estTr = {...tr, journal: [{event: "closed", connection: "binance-live", pnl: 20}, {event: "closed", connection: "other", pnl: 999}],
               positions: [{connection: "binance-live", live: {unrealized_pnl: 5}}]};
ok(estimateValue(real, estTr) === 1240.5 + 20 + 5,
   "the estimate adds this connection's booked and open profit/loss to its baseline, ignoring other connections");

/* ---- the venue logo, with the two-letter mark as the fallback ---- */
const bnMark = markHTML("binance-live", "BN");
ok(bnMark.includes('<img') && bnMark.includes('src="/static/venues/binance.png"'),
   "a known venue shows its own logo image");
ok(bnMark.includes("BN"), "and keeps the two-letter mark behind it as a fallback");
ok(bnMark.includes("onerror"), "the logo drops back to the text mark if it fails to load");
const unknownMark = markHTML(null, "AB");
ok(!unknownMark.includes("cmark-logo") && unknownMark.includes("AB"),
   "an unknown venue shows only the two-letter text mark, no image");
ok(brandGroupHTML(brandBy("phoenix"), [], tr).includes('src="/static/venues/phoenix.svg"'),
   "the Phoenix brand group header renders its logo");
ok(!connCardHTML(local, tr).includes("cmark-logo"),
   "a local adapter with no known venue shows its text mark, not a logo");
ok(balanced(connectionsHTML([real, paper], tr)),
   "the cards' tags still balance with logo images present");
/* every logo filename the lookup points at must actually be in /static/venues */
ok(Object.values(VENUE_LOGOS).every(f => existsSync(join(dirname(fileURLToPath(import.meta.url)), "..", "dashboard", "static", "venues", f))),
   "every logo file the lookup names exists on disk");

/* ---- the connect form, which is where real money gets switched on ---- */
const trading = () => ({keys_stored_in: "macOS Keychain", local_adapters: []});
const ccxtState = () => ({installed: true});
const connsOf = [];
const formHTML = new Function("esc", "isNum", "T", "VENUES", "trading",
  `${lift("venueKeyHelp")}\n${lift("formHTML")}\nreturn formHTML;`)(esc, isNum, T, VENUES, trading);

T.form = {kind: "ccxt", exchange: "binanceusdm", testnet: true, leverage: "1", margin_mode: "isolated",
          api_key: "", secret: "", floor: "", name: "", adapter: "", adv: false};
const demo = formHTML();
ok(balanced(demo), "the demo form's tags balance");
ok(!/real money/i.test(demo), "a demo account is never called real money");
ok(demo.includes('data-ff="secret"'), "Binance asks for a secret");

T.form.testnet = false;
ok(balanced(formHTML()), "the live form's tags balance");
const live = VENUES.find(v => v.k === "binance-live");
ok(live && !live.testnet && /real money/i.test(live.say), "the live venue row says it spends real money");

T.form = {...T.form, kind: "fortell", exchange: "fortell", testnet: true};
const fortell = formHTML();
ok(!fortell.includes('data-ff="secret"'), "Fortell, which has one key, is not asked for a secret");
ok(/fortell\.finance/.test(fortell), "and is pointed at its own key page");

/* Hyperliquid signs with a wallet: the form must ask for what it really needs, by name */
T.form = {...T.form, kind: "ccxt", exchange: "hyperliquid", dex: "", testnet: true};
const hl = formHTML();
ok(hl.includes('data-ff="wallet_address"') && hl.includes('data-ff="private_key"'),
   "Hyperliquid asks for a wallet address and a private key");
ok(!hl.includes('data-ff="api_key"') && !hl.includes('data-ff="secret"'), "and not for an API key and secret");
ok(/API wallet/.test(hl) && /cannot withdraw/.test(hl), "and says the key must be an API wallet, which cannot withdraw");
ok(hl.includes("hyperliquid-testnet.xyz"), "a testnet connection points at the testnet's API wallet page");
T.form = {...T.form, dex: "xyz", testnet: false};
ok(formHTML().includes('data-ff="private_key"'), "trade.xyz is Hyperliquid too, so it asks the same");
ok(!formHTML().includes("hyperliquid-testnet.xyz"), "and a live one points at the live page");
const xyzLive = {name: "tradexyz-live", exchange: "hyperliquid", dex: "xyz", kind: "ccxt", testnet: false, leverage: 1};
const hlPaper = {name: "hyperliquid-testnet", exchange: "hyperliquid", kind: "ccxt", testnet: true, leverage: 1};
ok(venueOf(xyzLive).k === "tradexyz-live" && venueOf(hlPaper).k === "hyperliquid-testnet",
   "a trade.xyz connection is never mistaken for a plain Hyperliquid one");
ok(connCardHTML(xyzLive, tr).includes("LIVE") && connCardHTML(hlPaper, tr).includes("Paper"),
   "and its row says whether it spends real money");
ok(!/>Connect<\/button>/.test(brokerRowHTML(VENUES.find(v => v.k === "tradexyz-live"), [xyzLive], tr)) &&
   />Connect<\/button>/.test(brokerRowHTML(VENUES.find(v => v.k === "hyperliquid-live"), [xyzLive], tr)),
   "connecting trade.xyz leaves Hyperliquid's own perps still on offer with a plain Connect");

T.form = {...T.form, kind: "phoenix", exchange: "phoenix", dex: "", testnet: false};
const px = formHTML();
ok(balanced(px), "the Phoenix form's tags balance");
ok(/Wallet address/.test(px) && /Trading key/.test(px), "Phoenix asks for the wallet address and a trading key");
ok(/position authority/.test(px) && /is refused/.test(px), "and says the main wallet's key, which can withdraw, is refused");
ok(/id="ff-key"[^>]*type="text"/.test(px), "a public wallet address is not hidden like a secret");
ok(/id="ff-sec"[^>]*type="password"/.test(px), "but the trading key is");
const pxv = VENUES.find(v => v.k === "phoenix");
ok(pxv && !pxv.testnet && /real money/i.test(pxv.say), "the Phoenix row says it spends real money");
const pxConn = {name: "phoenix", exchange: "phoenix", kind: "phoenix", testnet: false, leverage: 1, margin_mode: "isolated", added_at: 1765500000};
ok(connCardHTML(pxConn, tr).includes("LIVE"), "a Phoenix connection is LIVE");
ok(!/>Connect<\/button>/.test(brokerRowHTML(pxv, [pxConn], tr)) && brokerRowHTML(pxv, [pxConn], tr).includes("Connect another"),
   "and, once connected, it offers Connect another in place of a bare Connect");

T.form = {...T.form, kind: "jupiter_perps", exchange: "jupiter-perps", dex: "", testnet: false, confirm: false};
const jup = formHTML();
ok(balanced(jup), "the Jupiter Perps form's tags balance");
ok(/Dedicated wallet address/.test(jup) && /Trading key/.test(jup),
   "Jupiter Perps asks for the dedicated wallet address and its trading key");
ok(/dedicated wallet/i.test(jup) && /never your main wallet/i.test(jup),
   "and tells the user to use a dedicated wallet, never their main one");
ok(/data-ff="confirm"/.test(jup) && /only money/i.test(jup),
   "and makes the user confirm the wallet holds only trading money");
const jupv = VENUES.find(v => v.k === "jupiter-perps");
ok(jupv && !jupv.testnet && /real money/i.test(jupv.say), "the Jupiter Perps row says it spends real money");
ok(/best-effort/i.test(jupv.say), "and warns that its stops are best-effort");

T.form = {...T.form, kind: "ccxt", exchange: "binanceusdm", dex: "", testnet: true, floor: "", leverage: "25"};
ok(/wipes out the whole position/.test(formHTML()), "25x leverage spells out what it costs");
ok(/nobody should leave empty/.test(formHTML()), "an empty loss floor is pushed back on");

/* ---- whether positions were checked at the venue, said plainly (issue #55) ---- */
const at = Date.UTC(2026, 11, 17, 13, 0) / 1000;
const withCheck = ck => connCardHTML(paper, {...tr, checks: {"fortell-eval": ck}});
const goodCheck = withCheck({ok: true, checked_at: at, foreign: []});
ok(goodCheck.includes("Positions checked") && goodCheck.includes("2026-12-17 13:00"),
   "a good check shows when it was made, as a labelled figure");
ok(/Could not check positions \(last checked 2026-12-17 13:00\): Fortell has rate-limited this key/.test(
     withCheck({ok: false, checked_at: at, error: "Fortell has rate-limited this key", foreign: null})),
   "a failed check says it could not check, and why");
ok(withCheck({ok: true, checked_at: at, stale: true}).includes("Nothing is checked while the dashboard is stopped"),
   "an old check says nothing is being checked");
ok(withCheck({ok: null, checked_at: null, note: "not checked yet: positions are only checked while the dashboard runs"})
     .includes("not checked yet"), "a connection never checked says so");
const fh = withCheck({ok: true, checked_at: at, foreign: [{symbol: "ARM", side: "long"}, {symbol: "SOL", side: "short"}]});
ok(fh.includes("Positions opened elsewhere on this account: ARM long, SOL short"),
   "positions opened elsewhere on the account are listed as a warning");
ok(balanced(fh), "a row with a check and a warning balances");
ok(!connCardHTML(paper, tr).includes("checked"), "no check status: the row says nothing about checks");

/* ---- the optional entry-pause control (both off, both on, a pause running, hostile text) ---- */
const seed = tr => { T.pauses = null; return pausesHTML(tr); };   // null so seedPauses rebuilds from these limits
const offH = seed({limits: {}});
ok(balanced(offH), "the pauses control (both off) has balanced tags");
ok(/After stops/.test(offH) && /After a loss/.test(offH), "both pause rows are shown");
ok(/role="switch"/.test(offH) && /aria-checked="false"/.test(offH), "a row off has an unchecked switch (role=switch)");
ok(/aria-label="Pause after stops"/.test(offH) && /aria-label="Pause after a loss"/.test(offH), "each switch has a name for screen readers");
ok(/New entries are never paused by stop-outs/.test(offH), "a row off says plainly it does nothing");
ok(!/data-pf=/.test(offH), "a row off shows no number fields");
const onH = seed({limits: {pause_after_stops: 3, pause_stops_window_hours: 24, pause_stops_hours: 24, pause_after_loss_candles: 2}});
ok(balanced(onH), "the pauses control (both on) has balanced tags");
ok((onH.match(/aria-checked="true"/g) || []).length === 2, "both rows on show checked switches");
ok(/data-pf="stops.n"/.test(onH) && /data-pf="stops.win"/.test(onH) && /data-pf="stops.pause"/.test(onH) && /data-pf="loss.n"/.test(onH),
   "an on row shows its number fields with labels");
ok(/aria-label="/.test(onH), "the number fields carry aria-labels");
// just seeded = nothing edited yet: Save is disabled and the "Not saved yet" note is hidden
ok(/data-tr="pause-save" data-row="stops"[^>]*disabled/.test(onH), "Save is disabled when nothing changed");
ok(/data-unsaved="stops"[^>]*hidden/.test(onH), "the Not saved yet note is hidden when nothing changed");
// a row flipped but not saved: Save enabled and the note shows
T.pauses = null; seed({limits: {pause_after_stops: 3, pause_stops_window_hours: 24, pause_stops_hours: 24}});
T.pauses.stops.on = false;   // user switched the running pause off, has not saved
const flipped = pausesHTML({limits: {pause_after_stops: 3, pause_stops_window_hours: 24, pause_stops_hours: 24}});
ok(!/data-unsaved="stops"[^>]*hidden/.test(flipped), "a flipped-not-saved row shows the Not saved yet note");
ok(!/data-tr="pause-save" data-row="stops"[^>]*disabled/.test(flipped), "a flipped-not-saved row enables Save");
const runH = seed({limits: {pause_after_stops: 3}, pauses: {
  stops: {"my-conn": {until: 1700000000, count: 4, window_hours: 24, reason: "x"}},
  losses: [{strategy: "sample-trend", symbol: "ETHUSDT", side: "long", until: 1700000000, reason: "x"}]}});
ok(/my-conn: new trades paused until/.test(runH), "a running stops pause shows the connection and its end time");
ok(/4 stops within 24 hours/.test(runH), "the stops line carries how many stops, within how many hours");
ok(/sample-trend, ETHUSDT long: paused until/.test(runH) && /after a loss/.test(runH),
   "a running loss pause names the strategy, market and side");
ok(!/·/.test(runH), "the running lines are not a chain of middle dots");
const hostile = seed({limits: {pause_after_stops: 3}, pauses: {
  stops: {"<script>x</script>": {until: 1700000000, count: 1, window_hours: 24}},
  losses: [{strategy: "s", symbol: "<img src=x onerror=1>", side: "long", until: 1700000000}]}});
ok(!/<script>/.test(hostile) && !/<img /.test(hostile), "hostile connection and market text is escaped");
ok(/&lt;script&gt;/.test(hostile), "the hostile text survives as escaped characters");
T.pauses = null;

/* an account that has ended: its last real value, never an estimate, no room left, one calm line */
{
  const over = {limits: {max_total_loss_usd: 5}, live_accounts: {[real.name]: {balance: null, error: "No active account.", detail: "raw"}},
    accounts: {connections: {[real.name]: {current: "a1"}}, accounts: [{key: "a1", label: "Account 1", state: "ended", final_equity: 93.83, final_equity_at: 1700000000, reason: "x"}]}};
  const st = accountStanding(real, over);
  ok(st.value === 93.83 && st.ended && !st.live && st.roomToFloor === null && !st.error, "an ended account stands at its last real value with no room");
  const h = connRowHTML(real, over);
  ok(/Final value/.test(h) && /\$9[34]/.test(h) && !/estimate/i.test(h) && !/Room left/.test(h), "the row shows the final value, no estimate and no room");
  ok(/>Ended</.test(h) && /Waiting for a new account/.test(h) && !/Could not/.test(h), "the row says it ended, in one calm line");
  const alive = {...over, accounts: {...over.accounts, accounts: [{...over.accounts.accounts[0], state: "active"}]}};
  ok(!accountStanding(real, alive).ended, "an active account is not shown as ended");
}

if (fail.length){
  console.error("\nFAILED:\n  " + fail.join("\n  "));
  process.exit(1);
}
