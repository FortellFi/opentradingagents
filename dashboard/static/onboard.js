/** Short onboarding: three screens before the desk opens -- the goal, the venue, then the Auto
 *  ideas offer. The goal is the only one that blocks setup; the venue is optional and the offer
 *  adds no question. Experience, trader type and the pass rules are answered on Your profile, and the
 *  loss per trade before going live, not here. */
import {$, esc} from "./util.js";
import {post, getJSON} from "./app.js";
import {P, profLoad, profAnswer} from "./profile.js";
import {VENUE_LOGOS, conns, positions} from "./trading.js";
import {loadState} from "./live.js";
import {S, hereOnly} from "./state.js";

// "Clearly set up" means the user has gone past onboarding: a connection exists, or a position is
// open. Those users are never dropped back onto the first screen.
const clearlySetUp = () => conns().length > 0 || positions().length > 0;

// Typed values live here, not only in the DOM, so Back brings everything back. FR.offer and
// FR.settings hold the Auto ideas offer (its cost and whether it is ready) and the real schedule.
const FR = {open: false, screen: "goal", goalKind: "", idea: "", make: "", stop: "",
  venue: "", moreOpen: false, more: [], costs: null, offer: null, settings: null, msg: "", busy: false};

const IC = {
  eye: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="2.5"/></svg>`,
  flask: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3"/></svg>`,
  trend: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 17l6-6 4 4 7-7"/><path d="M14 7h6v6"/></svg>`,
  tick: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg>`,
  plus: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M12 5v14"/></svg>`,
  clock: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 8v4l3 2"/></svg>`,
  bolt: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M13 2L3 14h7l-1 8 10-12h-7l1-8z"/></svg>`,
  paper: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3v18"/><path d="M5 8l7-5 7 5"/><path d="M5 8v8l7 5 7-5V8"/></svg>`,
  shield: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"/><path d="M9 12l2 2 4-4"/></svg>`,
  // a plain pass-or-fail test mark (a tick over a cross), for "most ideas fail, that is the point of testing"
  test: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7l3 3 5-5"/><path d="M15 6l5 5M20 6l-5 5"/><path d="M4 17l3 3 5-5"/></svg>`,
};
// true on a remote link (never a local session): there how much to make is refused, so its field is left out, and
// starting ideas is too, so the last screen is
const onRemote = () => !!(S && S.remote && S.remote.access);
// Binance and Fortell ship logos; the others show their initials, as letters.
const VENUES = [
  {id: "binance", nm: "Binance", logo: "binance.png"},
  {id: "bybit", nm: "Bybit", txt: "By"},
  {id: "okx", nm: "OKX", txt: "OK"},
  {id: "fortell", nm: "Fortell", logo: "fortell.svg"},
  {id: "more", nm: "More", plus: true},
  {id: "later", nm: "Decide later", clock: true},
];
// venue slugs already on the main row, so "More" only adds the rest the app knows
const MAIN_IDS = new Set(["binance", "bybit", "okx", "fortell", "more", "later"]);

// "Go to dashboard" leaves setup and sits top-right on every screen, where "Skip" used to be.
const head = () => `<div class="ob-hd">
  <div class="ob-brand"><span class="ob-dot">OTA</span>Open Trading Agents</div>
  <span class="ob-sub">Runs on your computer</span>
  <button type="button" class="ob-skip" data-ob="godash">Go to dashboard</button></div>`;
const total = () => onRemote() ? 2 : 3;
// The last screen is the third locally (start) and the second over a remote link (venue). There
// moving one screen and leaving setup are the same thing, so "Skip this step" is not offered.
const isLast = () => FR.screen === (onRemote() ? "venue" : "start");
const prog = n => `<div class="prog" aria-hidden="true">${[0, 1, 2].slice(0, total()).map(i => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</div>`;
const note = () => FR.msg ? `<p class="ob-note" role="alert">${esc(FR.msg)}</p>` : "";
const footBtn = (act, label, primary, dis) =>
  `<button type="button" class="dbtn ${primary ? "primary" : "ghost"}" data-ob="${act}"${dis ? " disabled" : ""}>${esc(label)}</button>`;
// "Skip this step" moves one screen; it joins the right group just left of Next, on every screen
// but the last (where it would be the same as leaving).
const footSkip = () => isLast() ? "" : footBtn("skip", "Skip this step", false, FR.busy);

function goalScreen(){
  const k = FR.goalKind;
  const tile = (kind, ic, nm, ln, sub) => `<button type="button" class="choice${k === kind ? " sel" : ""}" data-obkind="${kind}" aria-pressed="${k === kind}"${sub ? ` data-obsub="sub-${kind}"` : ""}>
      <span class="choice-ic">${ic}</span>
      <span class="choice-tx"><span class="choice-nm">${nm}</span><span class="choice-ln">${ln}</span></span>
      <span class="choice-tick">${IC.tick}</span></button>${sub || ""}`;
  const testSub = `<div class="sub${k === "test" ? " on" : ""}" id="sub-test">
      <div class="fieldrow"><label for="ob-idea">Your idea</label><input class="inp wide" id="ob-idea" data-obin="idea" value="${esc(FR.idea)}" placeholder="Buy strong trends, sell when they stall"></div></div>`;
  // The amount to make is refused over a remote link, so its field is left out there; the loss floor stays.
  const makeRow = onRemote() ? "" :
      `<div class="fieldrow"><label for="ob-make">Make</label><input class="inp money" id="ob-make" data-obin="make" inputmode="decimal" value="${esc(FR.make)}" placeholder="$"></div>`;
  const tradeSub = `<div class="sub${k === "trade" ? " on" : ""}" id="sub-trade">
      ${makeRow}
      <div class="fieldrow"><label for="ob-stop">Stop if I lose</label><input class="inp money" id="ob-stop" data-obin="stop" inputmode="decimal" value="${esc(FR.stop)}" placeholder="$"></div>
      <div class="subnote">Leave ${onRemote() ? "it" : "both"} empty if unsure.</div></div>`;
  return `${head()}${prog(0)}
    <div class="ob-body"><div class="eyebrow">Step 1 of ${total()}</div><h2 id="ob-title">What do you want to do?</h2>
      <div class="choices" role="group" aria-labelledby="ob-title">
        ${tile("learn", IC.eye, "See how it works", "Watch, no money.", "")}
        ${tile("test", IC.flask, "Test an idea", "You have one in mind.", testSub)}
        ${tile("trade", IC.trend, "Trade an account", "With your own limits.", tradeSub)}
      </div></div>${note()}
    <div class="ob-foot"><div class="right">${footSkip()}${footBtn("next", "Next", true, FR.busy)}</div></div>`;
}

function venueScreen(){
  const picked = FR.venue;
  const tile = v => {
    const ic = v.logo ? `<img src="/static/venues/${v.logo}" alt="" onerror="this.remove()">`
      : v.plus ? IC.plus : v.clock ? IC.clock : esc(v.txt);
    const cls = v.plus ? "venue-ic plus" : "venue-ic";
    const on = v.id === "more" ? FR.moreOpen : picked === v.id;
    return `<button type="button" class="venue${on ? " sel" : ""}" data-obvenue="${v.id}" aria-pressed="${on}">
      <span class="${cls}">${ic}</span><span class="venue-nm">${esc(v.nm)}</span></button>`;
  };
  // the logo this app ships for a venue, else its first letters
  const mark = x => { const l = VENUE_LOGOS[x.id]; return l ? `<img src="/static/venues/${esc(l)}" alt="" onerror="this.remove()">` : esc((x.name || x.id).slice(0, 2)); };
  const moreTile = x => `<button type="button" class="venue${picked === x.id ? " sel" : ""}" data-obvenue="${esc(x.id)}" aria-pressed="${picked === x.id}">
      <span class="venue-ic">${mark(x)}</span>
      <span class="venue-nm">${esc(x.name || x.id)}</span></button>`;
  // the other venues join the SAME grid (one grid, aligned), not a second narrower block below
  const moreTiles = FR.moreOpen && FR.more.length ? FR.more.map(moreTile).join("") : "";
  const moreNote = FR.moreOpen && !FR.more.length
    ? `<div class="vnote">No other venue is known on this computer. Pick one above, or Decide later.</div>` : "";
  // only a venue with known costs changes the tests; for another one that is said, not left to be found out
  const known = !FR.costs || !picked || picked === "later" || FR.costs.includes(picked);
  const costNote = known ? "Its costs are used in your tests. The key is added later on Connections. Decide later uses typical costs."
    : "Its usual costs are not known here yet, so your tests use typical costs and say so. The key is added later on Connections.";
  return `${head()}${prog(1)}
    <div class="ob-body"><div class="eyebrow">Step 2 of ${total()}</div><h2 id="ob-title">Where will you trade?</h2>
      <div class="venues" role="group" aria-labelledby="ob-title">${VENUES.map(tile).join("")}${moreTiles}</div>${moreNote}
      <div class="vnote">${costNote}</div>
    </div>${note()}
    <div class="ob-foot">${footBtn("back", "Back", false, FR.busy)}
      <div class="right">${footSkip()}${footBtn("next", "Next", true, FR.busy)}</div></div>`;
}

function startScreen(){
  const row = (cls, ic, tx) => `<div class="srow${cls ? " " + cls : ""}"><span class="srow-ic">${ic}</span><span class="srow-tx">${esc(tx)}</span></div>`;
  const of = FR.offer;
  const hours = (FR.settings && Number(FR.settings.every_hours)) || 4;
  const count = (of && of.count) || 5;
  const ready = !of || of.ready !== false;      // until the offer loads, assume ready
  const sched = `Your agent tries ${count} ideas now, then one every ${hours === 1 ? "hour" : hours + " hours"}.`;
  // the cost sentence may end with a note about paper; drop it here, the safe row below says it once
  const costFull = (of && of.cost) || "Uses your own AI plan to write and test each idea.";
  const cost = costFull.split(/(?<=\.)\s+/).filter(s => !/\bpaper\b|real money/i.test(s)).join(" ").trim() || costFull;
  const rows = `<div class="srows">
      ${row("", IC.bolt, sched)}
      ${row("warn", IC.clock, cost)}
      ${row("paper", IC.test, "Most ideas fail. That is the point of testing.")}
    </div>`;
  const blocked = of && of.ready === false
    ? `<div class="ob-note" role="alert">${esc(of.problem || "Your agent is not ready to run yet.")}</div>` : "";
  return `${head()}${prog(2)}
    <div class="ob-body"><div class="eyebrow">Step 3 of 3</div><h2 id="ob-title">Find ideas for you?</h2>
      ${rows}
      <p class="ob-xnote">A simple example starts on paper too, so there is something to watch.</p>
      <div class="safe">${IC.shield}Paper only. Never real money.</div>
    </div>${blocked}${note()}
    <div class="ob-foot">${hereOnly(`${footBtn("notnow", "Not now", false, FR.busy)}
      <div class="right">${footBtn("start", "Start", true, FR.busy || !ready)}</div>`)}</div>`;
}

export function paintFirstRun(){
  const card = $("#frCard");
  if (!card || !FR.open) return;
  card.innerHTML = `<div class="ob" role="dialog" aria-modal="true" aria-labelledby="ob-title">${
    FR.screen === "venue" ? venueScreen() : FR.screen === "start" ? startScreen() : goalScreen()}</div>`;
}

// read what the user typed into FR, so a re-render (selecting a tile, Back) never loses it
function captureInputs(){
  document.querySelectorAll("#frCard [data-obin]").forEach(el => { FR[el.dataset.obin] = el.value; });
}

async function loadOffer(){
  try { const d = await getJSON("/api/auto-ideas");
    FR.offer = d && d.first_offer || null; FR.settings = d && d.settings || null; }
  catch (e){ /* the offer screen falls back to plain words */ }
}
async function loadMore(){
  try { const d = await getJSON("/api/exchanges");
    FR.costs = d && d.costs_known || null;
    FR.more = (d && d.exchanges || []).filter(x => x && x.id && !MAIN_IDS.has(x.id));
    if (FR.open && FR.screen === "venue") paintFirstRun(); }
  catch (e){ FR.more = []; }
}

export function openFirstRun(){
  Object.assign(FR, {open: true, screen: "goal", msg: "", busy: false, moreOpen: false});
  $("#firstrun").hidden = false;
  document.body.classList.add("fr-open");
  paintFirstRun();
  focusFirst();
  // the offer and the schedule drive the last screen; the other venues drive "More"
  loadOffer().then(() => { if (FR.open && FR.screen === "start") paintFirstRun(); });
  loadMore();
  pollOffer();
}
// While the last screen is open, re-read the offer: readiness (an agent program, a sandbox) can turn
// false a moment after the page first asked, and Start must disable itself then.
function pollOffer(){
  if (FR._poll) return;
  FR._poll = setInterval(() => {
    if (!FR.open){ clearInterval(FR._poll); FR._poll = 0; return; }
    if (FR.screen !== "start") return;
    const was = FR.offer && FR.offer.ready;
    loadOffer().then(() => { if (FR.open && FR.screen === "start" && (FR.offer && FR.offer.ready) !== was) paintFirstRun(); });
  }, 4000);
}
function focusFirst(){
  const el = document.querySelector("#frCard .choice, #frCard .venue, #frCard .dbtn");
  if (el) try { el.focus(); } catch (e){ /* ignore */ }
}
// mark the flow as seen so it never opens by itself again (remembered in the profile), then close
async function dismiss(){
  try { await profAnswer("onboarding_seen", true, {quiet: true}); } catch (e){ /* best effort */ }
  if (P.data) P.data.onboarding_seen = true;
  FR.open = false;
  if (FR._poll){ clearInterval(FR._poll); FR._poll = 0; }
  $("#firstrun").hidden = true;
  document.body.classList.remove("fr-open");
}

// an amount as typed: empty is allowed (null), a non-number is a mistake the screen reports
function amount(raw){
  const s = String(raw || "").trim().replace(/[,$\s]/g, "");
  if (!s) return {ok: true, val: null};
  const n = Number(s);
  if (!isFinite(n) || n <= 0) return {ok: false};
  return {ok: true, val: n};
}

async function saveGoal(){
  const k = FR.goalKind;
  if (!k){ FR.msg = "Pick one to continue."; return false; }
  let mk = {val: null}, st = {val: null};
  if (k === "trade"){
    mk = amount(FR.make); st = amount(FR.stop);
    if (!mk.ok){ FR.msg = "Type the Make amount as a number, or leave it empty."; return false; }
    if (!st.ok){ FR.msg = "Type the Stop amount as a number, or leave it empty."; return false; }
  }
  try {
    // the words are only the person's own: the kind has its own name everywhere, and a copy of it would stay when the kind changes
    await profAnswer("goal", {kind: k, text: k === "test" ? FR.idea.trim() : ""}, {quiet: true});
    if (k === "trade"){
      // numbers only: the floor is the enforced limit, goal_make_usd the amount to make. The goal
      // line is built from the two numbers, never from a words phrase that would go stale.
      if (st.val != null) await profAnswer("max_total_loss_usd", st.val, {quiet: true});
      if (mk.val != null) await profAnswer("goal_make_usd", mk.val, {quiet: true});
    }
  } catch (e){ FR.msg = (e && e.message) || "Could not save. Try again."; return false; }
  FR.msg = "";
  return true;
}

async function saveVenue(){
  const v = FR.venue;
  if (!v || v === "more") return true;      // nothing picked, or "More" was only expanded
  try {
    // "Decide later" is a real answer (["later"]); any other pick saves that venue slug. Picking a
    // venue is not connecting it; keys are entered later on Connections.
    await profAnswer("venues", [v], {quiet: true});
  } catch (e){ FR.msg = (e && e.message) || "Could not save. Try again."; return false; }
  return true;
}

async function firstRun(action){
  try { await post("/api/auto-ideas/first-run", {action}); }
  catch (e){ FR.msg = (e && e.message) || "Could not reach your agent. Try again."; return false; }
  return true;
}

// kept as it is typed too: a repaint for any other reason never drops it
document.addEventListener("input", e => {
  const k = FR.open && e.target.dataset && e.target.dataset.obin;
  if (k) FR[k] = e.target.value;
});
document.addEventListener("click", async e => {
  if (!FR.open) return;
  const choice = e.target.closest(".ob .choice");
  if (choice){
    captureInputs();
    FR.goalKind = choice.dataset.obkind; FR.msg = "";
    paintFirstRun();
    return;
  }
  const venue = e.target.closest(".ob .venue");
  if (venue){
    const id = venue.dataset.obvenue;
    if (id === "more"){ FR.moreOpen = !FR.moreOpen; FR.msg = ""; paintFirstRun(); return; }
    FR.venue = id; FR.msg = "";
    paintFirstRun();
    return;
  }
  const b = e.target.closest(".ob [data-ob]");
  if (!b || b.disabled) return;
  const act = b.dataset.ob;
  if (FR.busy) return;                 // a second press while the first is in flight is ignored
  if (act === "back"){
    captureInputs();
    FR.screen = FR.screen === "start" ? "venue" : "goal"; FR.msg = ""; paintFirstRun(); focusFirst(); return;
  }
  if (act === "skip"){
    // "Skip this step" (footer, never shown on the last screen) goes to the next screen without an
    // answer. The last-screen branches below stay as a safety net, matching "Go to dashboard".
    captureInputs();
    if (FR.screen === "goal"){ FR.screen = "venue"; FR.msg = ""; paintFirstRun(); focusFirst(); return; }
    if (FR.screen === "venue" && onRemote()){ await dismiss(); return; }
    if (FR.screen === "venue"){ FR.screen = "start"; FR.msg = ""; paintFirstRun(); focusFirst(); loadOffer().then(() => { if (FR.open && FR.screen === "start") paintFirstRun(); }); return; }
    FR.busy = true; paintFirstRun();
    try { await firstRun("not_now"); } finally { FR.busy = false; }
    await dismiss(); return;
  }
  if (act === "godash"){
    // "Go to dashboard" leaves setup from any screen. Locally it does what Not now does on the last
    // screen: tell the engine not_now so the later offer can still come, then close. Over a remote
    // link starting ideas is refused, so it only closes, as Skip does on the last remote screen.
    // Either way the person gets out, even if the not_now call fails; nothing typed is saved.
    captureInputs();
    if (onRemote()){ await dismiss(); return; }
    FR.busy = true; paintFirstRun();
    try { await firstRun("not_now"); } finally { FR.busy = false; }
    await dismiss(); return;
  }
  captureInputs();                     // before the repaint below, which draws the fields from what is kept
  FR.busy = true; paintFirstRun();
  try {
    if (act === "next"){
      if (FR.screen === "goal"){ if (await saveGoal()){ FR.screen = "venue"; } }
      else if (FR.screen === "venue" && onRemote()){ if (await saveVenue()){ FR.busy = false; await dismiss(); return; } }
      else if (FR.screen === "venue"){ if (await saveVenue()){ FR.screen = "start"; FR.msg = ""; loadOffer().then(() => { if (FR.open && FR.screen === "start") paintFirstRun(); }); } }
    } else if (act === "notnow"){ if (await firstRun("not_now")){ FR.busy = false; await dismiss(); return; } }
    else if (act === "start"){ if (await firstRun("start")){ FR.busy = false; await dismiss(); return; } }
  } finally {
    FR.busy = false; paintFirstRun(); focusFirst();
  }
});

// keep Tab inside the open window
document.addEventListener("keydown", e => {
  if (!FR.open || e.key !== "Tab") return;
  const items = Array.from(document.querySelectorAll("#frCard button, #frCard input, #frCard [tabindex]"))
    .filter(el => !el.disabled && el.offsetParent !== null);
  if (!items.length) return;
  const first = items[0], last = items[items.length - 1], a = document.activeElement;
  if (e.shiftKey && (a === first || !$("#frCard").contains(a))){ e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && a === last){ e.preventDefault(); first.focus(); }
});

/* The gate: open the three screens for a genuinely new user (the goal is not set and the flow was
   not already gone through or skipped), unless they are clearly set up (a connection or an open
   position) or were set up before (``returning``). A view-only remote session is never stopped. */
export function shouldOpenFirstRun(data, setUp){
  return !!data && !data.onboarded && !data.onboarding_seen && !setUp && !data.returning;
}
Promise.resolve().then(() => Promise.all([profLoad(), loadState().catch(() => {})])).then(() => {
  if (!P.data || (S.remote && S.remote.access !== "full")) return;
  if (shouldOpenFirstRun(P.data, clearlySetUp())) openFirstRun();
});
