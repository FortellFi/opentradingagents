/* The first-run gate, lifted from onboard.js and checked both ways.
 *
 * The wizard asks the chat-unanswerable questions (the loss floor). A genuine new user has
 * answered experience/trader type/capital in the chat already, so gating on "nothing answered
 * yet" would never show it to the people who need it. The gate opens whenever a
 * question is missing UNLESS the user is clearly set up (a connection or an open position).
 */
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname, join} from "node:path";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "dashboard", "static", "onboard.js");
const src = readFileSync(SRC, "utf8");

function lift(name){
  const at = src.indexOf(`export function ${name}(`);
  if (at < 0) throw new Error(`${name} is no longer exported from onboard.js`);
  let depth = 0;
  for (let j = src.indexOf("{", at); j < src.length; j++){
    if (src[j] === "{") depth++;
    else if (src[j] === "}" && !--depth) return src.slice(at + "export ".length, j + 1);
  }
  throw new Error(`${name} never closes`);
}

const shouldOpenFirstRun = (0, eval)("(" + lift("shouldOpenFirstRun").replace(/^function\s+\w+/, "function") + ")");

let fails = 0;
const ok = (cond, msg) => { if (!cond){ fails++; console.error("FAIL:", msg); } };

// A genuine new user: the loss floor is still missing and nothing is set up yet -> open the wizard.
ok(shouldOpenFirstRun({missing: ["max_total_loss_usd"]}, false) === true,
   "a missing question with no connection/position must open the wizard");

// A returning, set-up user: a question is missing but a connection or a position exists ->
// never trap them behind the blocking overlay; the Profile nudge handles it.
ok(shouldOpenFirstRun({missing: ["max_total_loss_usd"]}, true) === false,
   "a set-up user (connection or open position) must NOT be trapped behind the overlay");

// Set up before the goal question existed, or has something deployed: not asked again.
ok(shouldOpenFirstRun({missing: ["goal"], returning: true}, false) === false,
   "a returning user must not get the wizard again after an upgrade");
ok(shouldOpenFirstRun({missing: ["goal"], returning: false}, false) === true,
   "a truly new user must still get it");

// Nothing missing: never open, regardless of setup.
ok(shouldOpenFirstRun({missing: []}, false) === false, "an answered profile must not open the wizard");
ok(shouldOpenFirstRun({}, false) === false, "no missing list must not open the wizard");

if (fails){ console.error(`${fails} assertion(s) failed`); process.exit(1); }
console.log("ok");
