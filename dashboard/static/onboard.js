/** First run: the six questions, one step at a time, before the desk opens. */
import {$, esc} from "./util.js";
import {RULE_ROWS} from "./desk.js";
import {P, profLoad, profAnswer, profControl} from "./profile.js";

/* The profile page and this screen ask the same six questions, from the same
   backend list. Only the shape differs: a first run has an order, a revisit
   does not. Nothing here has its own copy of a question, an option or a word. */
const FR = {step: 0, open: false, msg: ""};

const steps = () => [...new Set((P.data.questions || []).map(q => q.step))].sort((a, b) => a - b);
const atStep = n => P.data.questions.filter(q => q.step === n);
const answered = key => !(P.data.missing || []).includes(key);

function badge(qs){
  if (qs.every(q => answered(q.key)))
    return qs.some(q => q.from_chat)
      ? `<span class="synced"><svg viewBox="0 0 24 24"><path d="M4 12a8 8 0 0113.7-5.7L20 8M20 12a8 8 0 01-13.7 5.7L4 16"/></svg>Answered in chat · in sync</span>`
      : `<span class="synced"><svg viewBox="0 0 24 24"><path d="M4 12a8 8 0 0113.7-5.7L20 8M20 12a8 8 0 01-13.7 5.7L4 16"/></svg>Saved · your agent sees this</span>`;
  return `<span class="dnote">Not yet answered in chat</span>`;
}

export function paintFirstRun(){
  const card = $("#frCard");
  if (!card || !FR.open || !P.data) return;
  const all = steps(), n = all.length;
  if (FR.step >= n){
    const a = P.data.answers, money = v => "$" + Number(v || 0).toLocaleString("en-US", {maximumFractionDigits: 0});
    card.innerHTML = `<div class="q"><h2>You're set up.</h2>
      <p class="help">Your agent will talk to someone who has <b>${esc(label("experience", a.experience))}</b>
        and trades like a <b>${esc(label("trader_type", a.trader_type))}</b>, risking at most
        <b>${money(a.risk_per_trade_usd)}</b> on a trade out of <b>${money(a.capital)}</b>,
        and stopping everything at <b>${money(a.max_total_loss_usd)}</b> lost. Change any answer
        on Your profile, or just tell your agent in the chat.</p>
      <div class="guard"><svg viewBox="0 0 24 24" style="width:15px;height:15px;stroke:currentColor;fill:none;stroke-width:1.7"><path d="M4 12a8 8 0 0113.7-5.7L20 8M20 12a8 8 0 01-13.7 5.7L4 16"/></svg>
        <div>The dashboard and the chat are the same profile - edit either one.</div></div></div>
      <div class="onbfoot"><button class="dbtn" data-fr="back">Back</button>
        <div class="right"><button class="dbtn primary" data-fr="done">Open my desk</button></div></div>`;
    return;
  }
  const step = all[FR.step], qs = atStep(step);
  card.innerHTML = `<div class="prog">${all.map((_, i) => `<i class="${i <= FR.step ? "on" : ""}"></i>`).join("")}</div>
    ${qs.map((q, i) => `<div class="q">
      ${i ? "" : `<div class="eyebrow" style="margin-bottom:8px">Question ${FR.step + 1} of ${n}</div>`}
      <h2>${esc(q.ask)}</h2><p class="help">${esc(q.why)}</p>
      ${profControl(q, P.data.answers[q.key])}</div>`).join("")}
    ${FR.msg ? `<p class="dnote" style="padding:0 24px 14px;color:var(--warn)">${esc(FR.msg)}</p>` : ""}
    <div class="onbfoot">${badge(qs)}<div class="right">
      ${FR.step > 0 ? `<button class="dbtn" data-fr="back">Back</button>` : ""}
      <button class="dbtn primary" data-fr="next">${FR.step === n - 1 ? "Finish" : "Next"}</button>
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
    if (q.kind === "money"){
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
  if (sub) sub.textContent = `Local desk · ${location.host}`;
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

/* The gate: unanswered questions, and the desk waits. Answered, and it never
   appears again - the backend remembers, so a reload does not re-interview. */
profLoad().then(() => { if (P.data && (P.data.missing || []).length) openFirstRun(); });
