/** First run: the six questions, one step at a time, before the desk opens. */
import {$, esc} from "./util.js";
import {RULE_ROWS} from "./desk.js";
import {P, profLoad, profAnswer, profControl} from "./profile.js";
import {conns, positions} from "./trading.js";
import {loadState} from "./live.js";
import {S} from "./state.js";

// "Clearly set up" means the user has gone past onboarding: a connection exists, or a position
// is open. Those users are never trapped behind the blocking wizard when a new, chat-unanswerable
// question (the loss floor) appears later; the Profile page carries the nudge for them instead.
const clearlySetUp = () => conns().length > 0 || positions().length > 0;

/* The profile page and this screen ask the same six questions, from the same
   backend list. Only the shape differs: a first run has an order, a revisit
   does not. Nothing here has its own copy of a question, an option or a word. */
const FR = {step: 0, open: false, msg: ""};

// Only the questions this goal needs: the goal is step 1 and decides which of the rest apply,
// so a learn or test user never steps through venue or money questions. The applicable set
// grows the moment a goal kind is chosen (the list reloads and repaints the wizard).
const applicableQs = () => (P.data.questions || []).filter(q => q.applies !== false);
const steps = () => [...new Set(applicableQs().map(q => q.step))].sort((a, b) => a - b);
const atStep = n => applicableQs().filter(q => q.step === n);
const answered = key => !(P.data.missing || []).includes(key);

function badge(qs){
  if (qs.every(q => answered(q.key)))
    return qs.some(q => q.from_chat)
      ? `<span class="synced"><svg viewBox="0 0 24 24"><path d="M4 12a8 8 0 0113.7-5.7L20 8M20 12a8 8 0 01-13.7 5.7L4 16"/></svg>Answered in chat, in sync</span>`
      : `<span class="synced"><svg viewBox="0 0 24 24"><path d="M4 12a8 8 0 0113.7-5.7L20 8M20 12a8 8 0 01-13.7 5.7L4 16"/></svg>Saved, your agent sees this</span>`;
  return `<span class="dnote">Not yet answered in chat</span>`;
}

export function paintFirstRun(){
  const card = $("#frCard");
  if (!card || !FR.open || !P.data) return;
  const all = steps(), n = all.length;
  if (FR.step >= n){
    const a = P.data.answers, gk = P.data.goal_kind;
    const money = v => "$" + Number(v || 0).toLocaleString("en-US", {maximumFractionDigits: 0});
    const goalText = (a.goal && a.goal.text) || "";
    const who = `someone who <b>${esc(label("experience", a.experience))}</b> and trades like a
      <b>${esc(label("trader_type", a.trader_type))}</b>`;
    const line = gk === "trade"
      ? `Your agent will build for ${who}, risking at most <b>${money(a.risk_per_trade_usd)}</b> on a
         trade and closing what your agent opened at <b>${money(a.max_total_loss_usd)}</b> lost.`
      : `Your agent will build for ${who}. No money is involved yet - that is asked when you decide to trade.`;
    card.innerHTML = `<div class="q"><h2>You're set up.</h2>
      ${goalText ? `<p class="frgoal">Your goal: <b>${esc(goalText)}</b></p>` : ""}
      <p class="help">${line} Change any answer on Your profile, or just tell your agent in the chat.</p>
      <div class="guard"><svg viewBox="0 0 24 24" style="width:15px;height:15px;stroke:currentColor;fill:none;stroke-width:1.7"><path d="M4 12a8 8 0 0113.7-5.7L20 8M20 12a8 8 0 01-13.7 5.7L4 16"/></svg>
        <div>The dashboard and the chat are the same profile - edit either one.</div></div></div>
      <div class="onbfoot"><button class="dbtn" data-fr="back">Back</button>
        <div class="right"><button class="dbtn primary" data-fr="done">Open my desk</button></div></div>`;
    return;
  }
  const step = all[FR.step], qs = atStep(step);
  // Until a goal kind is picked only the goal applies, so the real number of questions is not known
  // yet: show "First, your goal" and "Next", not "Question 1 of 1" and "Finish". The count and the
  // Finish button appear once the kind is chosen and the rest of the questions are known.
  const goalPending = qs.some(q => q.kind === "goal") && !P.data.goal_kind;
  const eyebrow = goalPending ? "First, your goal" : `Question ${FR.step + 1} of ${n}`;
  const nextLabel = (!goalPending && FR.step === n - 1) ? "Finish" : "Next";
  card.innerHTML = `<div class="prog">${all.map((_, i) => `<i class="${i <= FR.step ? "on" : ""}"></i>`).join("")}</div>
    ${qs.map((q, i) => `<div class="q">
      ${i ? "" : `<div class="eyebrow" style="margin-bottom:8px">${esc(eyebrow)}</div>`}
      <h2>${esc(q.ask)}</h2><p class="help">${esc(q.why)}</p>
      ${profControl(q, P.data.answers[q.key])}</div>`).join("")}
    ${FR.msg ? `<p class="dnote" style="padding:0 24px 14px;color:var(--warn)">${esc(FR.msg)}</p>` : ""}
    <div class="onbfoot">${badge(qs)}<div class="right">
      ${FR.step > 0 ? `<button class="dbtn" data-fr="back">Back</button>` : ""}
      <button class="dbtn primary" data-fr="next">${nextLabel}</button>
    </div></div>`;
}

function label(key, value){
  const q = P.data.questions.find(x => x.key === key);
  const opt = q && (q.options || []).find(o => o[0] === value);
  return opt ? opt[1].toLowerCase() : "no answer yet";
}

/* Next commits whatever is on screen. A number somebody typed and did not press
   Enter on is still their answer, and a rules step nobody touched is a choice
   to keep the shipped numbers - but only once they have been shown them. */
async function commit(qs){
  for (const q of qs){
    if (q.kind === "goal"){
      // the goal saves the moment a kind is picked (goalSave), so by Next it is answered; if a
      // kind was never chosen, stay on the step and say so
      if (!answered(q.key)){ FR.msg = "Pick the closest fit to continue."; return false; }
    } else if (q.kind === "money"){
      const el = $(`input[data-profmoney="${q.key}"]`);
      const v = el && el.value.trim();
      if (!v){ FR.msg = `Enter an amount for "${q.ask}"`; return false; }
      await profAnswer(q.key, v);
    } else if (q.kind === "rules"){
      const r = {};
      for (const [k] of RULE_ROWS){
        const el = $(`input[data-rule="${k}"]`);
        if (el) r[k] = el.value;
      }
      await profAnswer("rules", r);
    } else if (!answered(q.key)){
      FR.msg = q.kind === "many" ? "Pick at least one to continue." : "Pick one to continue.";
      return false;
    }
  }
  FR.msg = "";
  return true;
}

export function openFirstRun(){
  FR.open = true; FR.step = 0; FR.msg = "";
  $("#firstrun").hidden = false;
  document.body.classList.add("fr-open");
  const sub = $("#frSub");
  if (sub) sub.textContent = "Runs on your computer";
  // The "nothing is connected and nothing can trade" line is only true when it is: hide it once a
  // connection exists or a position is open, so the overlay never states a falsehood over live money.
  const foot = $("#frFoot");
  if (foot) foot.hidden = clearlySetUp();
  paintFirstRun();
}

function closeFirstRun(){
  FR.open = false;
  $("#firstrun").hidden = true;
  document.body.classList.remove("fr-open");
}

document.addEventListener("click", async e => {
  const t = e.target.closest("[data-fr]");
  if (!t) return;
  if (t.dataset.fr === "back"){ FR.step--; FR.msg = ""; paintFirstRun(); return; }
  if (t.dataset.fr === "done"){ closeFirstRun(); return; }
  if (await commit(atStep(steps()[FR.step]))) FR.step++;
  paintFirstRun();
});
// an answer saved from a control repaints this screen too, so the badge and the
// shipped-number inputs never show a stale answer
document.addEventListener("profile-saved", paintFirstRun);

/* The gate. A genuine new user answers experience, trader type and capital in the chat first, so by
   the time the desk loads only the chat-unanswerable questions (the loss floor) are still missing:
   gating on "nothing answered yet" would never show the wizard to the people who need it. So open it
   whenever a question is missing, UNLESS the user is clearly set up (a connection exists or a position
   is open) or was set up before (``returning``: something is deployed, or the profile is older than
   the goal question) - those users are never trapped behind the blocking overlay, and their Profile
   page carries the "still unanswered" nudge instead. The stop button stays reachable either way. */
export function shouldOpenFirstRun(data, setUp){
  const missing = (data && data.missing) || [];
  return missing.length > 0 && !setUp && !(data && data.returning);
}
// Wait for the trading state too, so "clearly set up" is read from a loaded snapshot, not a race.
// Started one microtask later: this module is evaluated before app.js (they import each other), and
// both reads need app.js's TOKEN, which does not exist until app.js has run.
Promise.resolve().then(() => Promise.all([profLoad(), loadState().catch(() => {})])).then(() => {
  // a view-only remote session cannot answer the questions, so it is never stopped by them
  if (!P.data || (S.remote && S.remote.access !== "full")) return;
  if (shouldOpenFirstRun(P.data, clearlySetUp())) openFirstRun();
});
