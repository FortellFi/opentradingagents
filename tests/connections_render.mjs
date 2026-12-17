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
const fmtDT = ms => new Date(ms).toISOString().slice(0, 16).replace("T", " ");
const sideOf = v => /short|sell/i.test(String(v || "")) ? "short" : "long";
const {connRowHTML, connectionsHTML, canDoHTML, brokerRowHTML, brandGroupHTML, brandsOf, markHTML, accountStanding, standingLineHTML, estimateValue, checkHTML} = new Function(
  "esc", "isNum", "fmtUsd", "fmtDay", "fmtDT", "sideOf", "tsMs", "ago", "exName", "isLive", "T", "venueOf", "VENUES", "VENUE_LOGOS", "tradesHere", "DASH", "floorOdds",
  `${evalSrc}\n${expSrc}\n${lift("markHTML")}\n${lift("estimateValue")}\n${lift("accountStanding")}\n${lift("standingLineHTML")}\n${lift("floorOddsHTML")}\n${lift("checkHTML")}\n${lift("connRowHTML")}\n${lift("canDoHTML")}\n${lift("brandsOf")}\n${lift("brokerRowHTML")}\n${lift("brandGroupHTML")}\n${lift("connectionsHTML")}\nreturn {connRowHTML, connectionsHTML, canDoHTML, brokerRowHTML, brandGroupHTML, brandsOf, markHTML, accountStanding, standingLineHTML, estimateValue, checkHTML};`
)(esc, isNum, fmtUsd, fmtDay, fmtDT, sideOf, tsMs, ago, exName, isLive, T, venueOf, VENUES, VENUE_LOGOS, tradesHere, DASH, floorOdds);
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
/* the four newest venues carry a visible Experimental tag in the tree; the established ones do not */
for (const k of ["pacifica", "imperial", "bullet", "jupiter-perps"]){
  ok(brandGroupHTML(brandBy(k), [], tr).includes("Experimental"),
     `the ${k} group shows the Experimental tag`);
}
ok(!brandGroupHTML(brandBy("binance"), [], tr).includes("Experimental"),
   "an established brand carries no Experimental tag");
/* the Pacifica withdraw/2FA warning and Jupiter dedicated-wallet warning stay visible in the group */
ok(/2FA/.test(brandGroupHTML(brandBy("pacifica"), [], tr)),
   "the Pacifica group keeps its withdrawal 2FA warning");
ok(/dedicated wallet/.test(brandGroupHTML(brandBy("jupiter-perps"), [], tr)),
   "the Jupiter Perps group keeps its dedicated-wallet warning");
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
ok(connCardHTML(real, tr).includes("$50"), "the loss floor is on the row");
ok(/no loss floor/.test(connCardHTML(real, {limits: {}})), "an unset floor is called out");
ok(VENUES.length === 12 && VENUES.every(v => /^(fortell|binanceusdm|hyperliquid|phoenix|pacifica|imperial|bullet|jupiter-perps)$/.test(v.exchange)),
   "only Fortell, Binance, Hyperliquid (with trade.xyz), Phoenix, Pacifica, Imperial, Bullet and Jupiter Perps can be connected");
ok(canDoHTML().includes("Connect a broker"), "the page says Claude cannot connect a broker");

/* the empty state is the only thing that explains the page when nothing is connected */
ok(VENUES.every(v => connectionsHTML([], tr).includes(`data-v="${v.k}"`)),
   "with nothing connected, every broker is still offered");
ok((connectionsHTML([], tr).match(/data-tr="connect-venue"/g) || []).length === VENUES.length,
   "each broker row has its own Connect");
ok(connectionsHTML([real], tr).includes('data-tr="conn-remove"'), "a row offers Remove");
ok(connCardHTML(real, tr).includes('data-tr="conn-setup"') && connCardHTML(real, tr).includes("Finish setup"),
   "a row offers to finish its setup");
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
ok(liveStand.includes("to your floor"), "and the room to the user's floor is shown");
ok(accountStanding(real, liveTr).live === true && accountStanding(real, liveTr).value === 1300,
   "accountStanding reports the live value when a live balance is present");

/* a venue with its OWN loss room shows it, labelled as the venue's, separate from your floor */
const evalLive = {name: "eval-xyz", exchange: null, kind: "fortell", testnet: true, leverage: 1, baseline_equity: 100};
const evalTr = {...tr, live_accounts: {"eval-xyz": {balance: 96.01, loss_room: 2.01, as_of: 1765000000, error: null}}};
const evalStand = standingLineHTML(evalLive, evalTr);
ok(evalStand.includes("venue loss room"), "the venue's own loss room is shown and labelled as the venue's");
ok(evalStand.includes("to your floor"), "and the room to the user's floor is shown alongside it");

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
const itip = () => "";
const trading = () => ({keys_stored_in: "macOS Keychain", local_adapters: []});
const ccxtState = () => ({installed: true});
const connsOf = [];
const formHTML = new Function("esc", "isNum", "T", "VENUES", "trading",
  `${lift("formHTML")}\nreturn formHTML;`)(esc, isNum, T, VENUES, trading);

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
ok(withCheck({ok: true, checked_at: at, foreign: []}).includes("Positions checked 2026-12-17 13:00"),
   "a good check says when it was made");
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

if (fail.length){
  console.error("\nFAILED:\n  " + fail.join("\n  "));
  process.exit(1);
}
