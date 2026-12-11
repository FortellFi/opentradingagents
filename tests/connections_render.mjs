/* The connection cards, rendered for real and checked.
 *
 * A card is the page's only statement of whether an exchange spends real money, so the
 * LIVE / TESTNET line and the loss floor are worth a check that fails if they drift. The
 * two renderers are lifted out of trading.js rather than imported: importing the module
 * graph boots the whole app (app.js does, at import time), and the two functions need
 * nothing from it but eight small helpers.
 */
import {readFileSync} from "node:fs";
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
const fmtUsd = v => "$" + Number(v).toLocaleString("en-US", {maximumFractionDigits: 0});
const fmtDay = ms => new Date(ms).toDateString();
const tsMs = v => v * 1000;
const exName = c => c.exchange || c.adapter || c.name;
const isLive = c => !!c && c.testnet === false;
const T = {connBusy: {}, connMsg: {}, formMsg: null};

const {connCardHTML, connectionsHTML} = new Function(
  "esc", "isNum", "fmtUsd", "fmtDay", "tsMs", "exName", "isLive", "T",
  `${lift("connCardHTML")}\n${lift("connectionsHTML")}\nreturn {connCardHTML, connectionsHTML};`
)(esc, isNum, fmtUsd, fmtDay, tsMs, exName, isLive, T);

const tr = {keys_stored_in: "the macOS keychain", limits: {max_total_loss_usd: 50}};
const real = {name: "binance", exchange: "binance", kind: "ccxt", testnet: false, leverage: 25, margin_mode: "cross", added_at: 1765000000, baseline_equity: 1240.5};
const paper = {name: "bybit-testnet", exchange: "bybit", kind: "ccxt", testnet: true, leverage: 1, margin_mode: "isolated", added_at: 1765400000};
const local = {name: "my-adapter", kind: "local", adapter: "my-adapter", testnet: false};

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
ok(balanced(connectionsHTML([], tr, true)), "the empty state's tags balance");
ok(balanced(connectionsHTML([real, paper], tr, true)), "two cards' tags balance");
ok(balanced(connCardHTML(local, {limits: {}})), "a card with no loss floor balances");

/* real money must never be mistakable for practice money */
ok(connCardHTML(real, tr).includes("LIVE"), "a live connection says LIVE");
ok(!connCardHTML(real, tr).includes("TESTNET"), "a live connection never also says TESTNET");
ok(connCardHTML(paper, tr).includes("TESTNET"), "a testnet connection says TESTNET");
ok(!connCardHTML(paper, tr).includes("LIVE"), "a testnet connection never says LIVE");
ok(connCardHTML(local, tr).includes("LIVE"), "a local adapter counts as real money");

/* the floor is the one limit nobody should leave unset, so its absence has to show */
ok(connCardHTML(real, tr).includes("$50"), "the loss floor is on the card");
ok(connCardHTML(real, tr).includes("$1,241"), "so is the balance it is measured from");
ok(/no loss floor/.test(connCardHTML(real, {limits: {}})), "an unset floor is called out");

/* the empty state is the only thing that explains the page when nothing is connected */
ok(connectionsHTML([], tr, false).includes('data-tr="form-open"'), "the empty state offers the form");
ok(connectionsHTML([real], tr, true).includes('data-tr="conn-remove"'), "a card offers Remove");
ok(connectionsHTML([real], tr, true).includes("the macOS keychain"), "the page says where keys are kept");

T.connMsg = {binance: {ok: false, text: "Invalid API key"}};
ok(connectionsHTML([real], tr, false).includes("Invalid API key"), "a failed Test shows its reason");
T.connMsg = {};

ok(!connCardHTML({...paper, name: '<img src=x onerror=alert(1)>'}, tr).includes("<img"),
   "a connection name cannot inject markup");

if (fail.length){
  console.error("\nFAILED:\n  " + fail.join("\n  "));
  process.exit(1);
}
