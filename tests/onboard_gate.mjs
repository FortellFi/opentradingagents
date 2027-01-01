/* The first-run gate, lifted from onboard.js and checked both ways.
 *
 * The short flow shows three screens (goal, venue, Auto ideas offer) to a genuinely new user --
 * one who has not onboarded (no goal yet). It opens UNLESS the user is clearly set up (a connection
 * or an open position) or was set up before (``returning``). The goal is the only blocking question,
 * so "onboarded" is the signal, not a list of missing questions.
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

// A genuine new user: not onboarded and nothing is set up yet -> open the three screens.
ok(shouldOpenFirstRun({onboarded: false}, false) === true,
   "a new user with no connection/position must open the screens");

// A set-up user: a connection or an open position exists -> never dropped back onto screen 1.
ok(shouldOpenFirstRun({onboarded: false}, true) === false,
   "a set-up user (connection or open position) must NOT be shown the screens");

// Set up before, or returning: not asked again.
ok(shouldOpenFirstRun({onboarded: false, returning: true}, false) === false,
   "a returning user must not get the screens again");
ok(shouldOpenFirstRun({onboarded: false, returning: false}, false) === true,
   "a truly new user must still get them");

// Onboarded (a goal is set): never open, regardless of setup.
ok(shouldOpenFirstRun({onboarded: true}, false) === false, "an onboarded profile must not open the screens");
ok(shouldOpenFirstRun(null, false) === false, "no profile data must not open the screens");

if (fails){ console.error(`${fails} assertion(s) failed`); process.exit(1); }
console.log("ok");
