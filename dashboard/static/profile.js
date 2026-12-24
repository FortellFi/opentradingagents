/** Your profile: the chat's interview, on screen. */
import {$, esc, setHTML} from "./util.js";
import {getJSON, post} from "./app.js";
import {RULE_ROWS} from "./desk.js";
import {connect} from "./live.js";
import {S, fmtUsd, now} from "./state.js";
import {askConfirm, conns} from "./trading.js";

/* ── your profile ───────────────────────────────────────────────────────────
   The same six questions the chat asks, defined once in the backend and served
   to both. A user who answered in the chat sees their own answers here; a user
   who answers here has told Claude, and it will not ask again.

   Not a wizard. The first run is a wizard because there is an order to it; this
   is where somebody comes back to change one thing, and making them click
   through six steps to do that would be the wrong shape.                     */
export const P = {data: null, loading: false, err: null, msg: ""};

export async function profLoad(){
  P.loading = true;
  try { P.data = await getJSON("/api/profile"); P.err = null; }
  catch (e){ P.err = e.message; }
  P.loading = false; paintProfile(true);
}
export async function profAnswer(key, value){
  try {
    // the answer comes back as the whole interview, so there is nothing to re-fetch
    P.data = await post("/api/profile", {answers: {[key]: value}});
    P.msg = "Saved. Your agent sees this on its next turn.";
  } catch (e){ P.msg = `Not saved: ${e.message}`; }
  paintProfile(true);
  // the first-run screen asks these same questions and listens for this
  document.dispatchEvent(new CustomEvent("profile-saved"));
}

// The goal in the user's own words plus a kind. The text is escaped on the way in (it is
// data, never markup and never an instruction), capped to match state.GOAL_MAX_LEN, and the
// example chips fill the box. A kind must be picked for the goal to count as answered.
export const GOAL_MAX = 280;
export function goalControl(q, answer){
  const a = answer || {}, kind = a.kind || "", text = a.text || "";
  const kinds = (q.kinds || []).map(([v, label, note]) => `
    <button class="opt goalkind" data-goalkind="${esc(v)}" aria-pressed="${kind === v}">
      <b>${esc(label)}</b><small>${esc(note)}</small></button>`).join("");
  const chips = (q.examples || []).map(ex => `
    <button type="button" class="goalchip" data-goalex="${esc(ex)}" title="Use this as a starting point">${esc(ex)}</button>`).join("");
  // chips a connected venue offers for the goal box (dormant until a venue populates them). The
  // label and example are the venue's own words, escaped as data.
  const vg = (typeof S !== "undefined" && S.data && S.data.next && S.data.next.venue_goals) || [];
  const venueChips = vg.flatMap(v => (v.goals || []).map(g => `
    <button type="button" class="goalchip venue" data-goalex="${esc(g.example)}" title="From ${esc(v.venue)}">${esc(g.label)}</button>`)).join("");
  return `<div class="goalbox">
      <textarea class="goaltext" data-goaltext maxlength="${GOAL_MAX}" rows="2"
        placeholder="In your own words, what do you want to do here?"
        aria-label="Your goal, in your own words">${esc(text)}</textarea>
      ${chips || venueChips ? `<div class="goalchips">${chips}${venueChips}</div>` : ""}
      <div class="opts goalkinds">${kinds}</div>
      <p class="dnote" style="margin-top:7px">Pick the closest fit to save. Your agent reads your goal before it builds anything.</p>
    </div>`;
}
export function profControl(q, answer){
  if (q.kind === "goal") return goalControl(q, answer);
  if (q.kind === "one")
    return `<div class="opts">${q.options.map(([v, label, note]) => `
      <button class="opt" data-prof="${esc(q.key)}" data-val="${esc(v)}" aria-pressed="${answer === v}">
        <b>${esc(label)}</b><small>${esc(note)}</small></button>`).join("")}</div>`;
  if (q.kind === "many"){
    const on = Array.isArray(answer) ? answer : [];
    return `<div class="opts">${q.options.map(([v, label, note]) => `
      <button class="opt" data-profmany="${esc(q.key)}" data-val="${esc(v)}" aria-pressed="${on.includes(v)}">
        <b>${esc(label)}</b><small>${esc(note)}</small></button>`).join("")}</div>
      <p class="dnote" style="margin-top:8px">Pick as many as you like. Nothing is connected
        until you connect it yourself, with your own login.</p>`;
  }
  if (q.kind === "money")
    return `<div class="money"><span class="cur">$</span>
      <input type="number" min="0" step="any" data-profmoney="${esc(q.key)}"
        value="${answer == null ? "" : esc(String(answer))}" aria-label="${esc(q.ask)}"
        placeholder="0"></div>
      <p class="dnote" style="margin-top:7px">Press Enter to save.</p>`;
  if (q.kind === "rules"){
    const r = answer || {};
    return `${RULE_ROWS.map(([k, label, pre, tip, step, unit]) => `<div class="crit2">
        <div class="l">${esc(label)} - ${esc(pre)} <b>${esc(String(r[k]))}${esc(unit)}</b>
          <small><span class="jar" data-tip="${esc(tip)}">${esc(tip.split(" - ")[0])}</span></small></div>
        <div class="critval"><input type="number" data-rule="${k}" value="${esc(String(r[k]))}"
          step="${step}" min="0" aria-label="${esc(label)}">${esc(unit)}</div></div>`).join("")}
      <button type="button" class="dbtn" data-rulesrecommend style="margin-top:10px">Use the recommended rules</button>
      <p class="dnote" style="margin:10px 0 0 16px">Not sure? One tap keeps the shipped numbers;
        that is a real choice and it is recorded. You can also move any of them on step 2 of the
        Desk and watch a strategy stop qualifying as you do.</p>`;
  }
  return "";
}

// safe in the node render harness, where document has no documentElement
function themeIsLight(){
  const el = typeof document !== "undefined" && document.documentElement;
  return !!(el && el.getAttribute && el.getAttribute("data-theme") === "light");
}

export function paintProfile(force){
  const el = $("#profile");
  if (!el) return;
  if (!P.data && !P.loading && !P.err) profLoad();
  const d = P.data;
  let html;
  if (P.err) html = `<div class="dcard"><div class="dempty">${esc(P.err)}</div></div>`;
  else if (!d) html = `<div class="dcard"><div class="dempty">Loading…</div></div>`;
  else {
    const missing = d.missing || [];
    // the risk per-trade, loss floor, pass rules and venues are edited where they take effect (your
    // limits on Connections, the pass rules on the Desk, a venue on Connections). The Profile only
    // edits the two questions that are about you -- experience and trader type -- and links out for the
    // rest, so there is one place for each, not two editors that can disagree.
    const EDIT_AT = {
      rules: {view: "desk", lab: "Set the pass rules on the Desk"},
      venues: {view: "connections", lab: "Add a venue on Connections"},
      risk_per_trade_usd: {view: "connections", lab: "Set your limits on Connections"},
      max_total_loss_usd: {view: "connections", lab: "Set your limits on Connections"},
    };
    // summary() is interpolated into innerHTML, and profile answers can be written from the CLI
    // (profile --set), so every value must be escaped exactly once -- an unknown venue value is
    // attacker-controlled text, not markup.
    const summary = (q, answer) => {
      if (q.key === "venues") return Array.isArray(answer) && answer.length
        ? answer.map(v => { const o = (q.options || []).find(x => x[0] === v); return esc(o ? o[1] : String(v)); }).join(", ") : "none chosen";
      if (q.key === "rules") return answer && typeof answer === "object" ? "set" : "not set";
      return answer == null || answer === "" ? "not set" : `$${esc(String(answer))}`;
    };
    // A question applies (``applies !== false``) when the current goal needs it. For a learn or
    // test goal the money and venue questions do not apply yet, so they read "asked when you
    // trade" rather than nag as "not answered". ``missing`` already counts only applicable ones.
    const applies = q => q.applies !== false;
    const byKey = {}; d.questions.forEach(q => { byKey[q.key] = q; });
    const tagFor = q => !applies(q) ? `<span class="dnote profwhen">asked when you trade</span>`
      : missing.includes(q.key) ? `<span class="unset">not answered</span>` : "";
    const renderQ = q => {
      const answer = d.answers[q.key];
      const why = `<button type="button" class="qwhy" title="${esc(q.why)}" aria-label="Why this is asked: ${esc(q.why)}">i</button>`;
      const head = `<div class="qh"><h3>${esc(q.ask)}</h3>${why}${tagFor(q)}</div>`;
      // the limits editor lives with a connected account ("Review limits"); until one exists
      // there is nothing to open there, so the answer stays editable here
      const dest = q.kind === "money" && !conns().length ? null : EDIT_AT[q.key];
      if (dest) return `<div class="profq">${head}
        <div class="proflink"><span class="profval">${summary(q, answer)}</span>
          <a class="dbtn" data-view="${dest.view}" role="button" tabindex="0">${esc(dest.lab)} →</a></div></div>`;
      return `<div class="profq compact">${head}${profControl(q, answer)}</div>`;
    };
    const group = (title, keys, note) => {
      const qs = keys.map(k => byKey[k]).filter(Boolean);
      if (!qs.length) return "";
      return `<div class="dcard"><div class="profgrp">${esc(title)}</div>
        ${note ? `<p class="help">${esc(note)}</p>` : ""}${qs.map(renderQ).join("")}</div>`;
    };
    html = `<p class="lsay">Your goal shapes everything your agent does; the rest shapes how it
        talks to you and how careful it is with your money. Change any of it here, or just tell
        your agent.</p>
      ${missing.length ? `<div class="guard"><div><b>${missing.length} still unanswered.</b>
          Your agent will ask about ${missing.length === 1 ? "it" : "those"} and nothing else -
          it never re-asks something you have already told it.</div></div>` : ""}
      ${P.msg ? `<div class="guard" ${P.msg.startsWith("Not saved") ? 'style="border-color:var(--down)"' : ""}>
          <div>${esc(P.msg)}</div><button class="dbtn" data-profmsg="x">Dismiss</button></div>` : ""}
      ${group("Your goal", ["goal"])}
      ${group("About you", ["experience", "trader_type"])}
      ${group("Where you trade", ["venues"])}
      ${group("Limits and rules", ["rules", "risk_per_trade_usd", "max_total_loss_usd"])}
      <div class="dcard"><div class="profq">
        <div class="qh"><h3>Appearance</h3></div>
        <p class="help">Dark is the design; light is here for anyone who prefers it, and is
          remembered on this computer.</p>
        <button class="opt" data-themetoggle style="max-width:260px">
          <b>${themeIsLight() ? "Switch to dark" : "Switch to light"}</b>
          <small>Theme is currently ${themeIsLight() ? "light" : "dark"}</small></button>
        ${(typeof S !== "undefined" && S.data && S.data.version) ? `<p class="help prof-ver">Open Trading Agents v${esc(S.data.version)} · runs on this computer</p>` : ""}
      </div></div>
      <p class="dnote">Nothing here is sent anywhere. It lives on this computer, next to your
        strategies, and only your agent running on this machine can read it.</p>`;
  }
  if (force) el._h = null;
  setHTML(el, html);
}

document.addEventListener("click", e => {
  const t = e.target.closest("[data-prof],[data-profmany],[data-profmsg]");
  if (!t) return;
  if (t.dataset.profmsg !== undefined){ P.msg = ""; paintProfile(true); return; }
  if (t.dataset.prof !== undefined){ profAnswer(t.dataset.prof, t.dataset.val); return; }
  const key = t.dataset.profmany, val = t.dataset.val;
  const now = (P.data && P.data.answers[key]) || [];
  const next = now.includes(val) ? now.filter(x => x !== val) : [...now, val];
  if (!next.length){ P.msg = "Pick at least one - choose \"Decide later\" if you have not."; paintProfile(true); return; }
  profAnswer(key, next);
});
/* The goal control: example chips fill the box; picking a kind saves {kind, text}; editing the
   text re-saves once a kind is picked. The text is never read as anything but data. The rules
   one-tap saves the shipped numbers currently shown, recorded as a real choice. */
export function goalSave(box, kind){
  const ta = box && box.querySelector("[data-goaltext]");
  profAnswer("goal", {kind, text: ta ? ta.value : ""});
}
export function readRuleInputs(scope){
  const r = {};
  for (const [k] of RULE_ROWS){ const el = (scope || document).querySelector(`input[data-rule="${k}"]`); if (el) r[k] = el.value; }
  return r;
}
document.addEventListener("click", e => {
  const chip = e.target.closest("[data-goalex]");
  if (chip){ const ta = chip.closest(".goalbox") && chip.closest(".goalbox").querySelector("[data-goaltext]");
    if (ta){ ta.value = chip.dataset.goalex; ta.focus(); } return; }
  const k = e.target.closest("[data-goalkind]");
  if (k){ goalSave(k.closest(".goalbox"), k.dataset.goalkind); return; }
  const rr = e.target.closest("[data-rulesrecommend]");
  if (rr){ profAnswer("rules", readRuleInputs(rr.closest(".profq") || document)); return; }
});
document.addEventListener("change", e => {
  const ta = e.target.closest && e.target.closest("[data-goaltext]");
  if (!ta) return;
  const box = ta.closest(".goalbox"), sel = box && box.querySelector("[data-goalkind][aria-pressed='true']");
  if (sel) profAnswer("goal", {kind: sel.dataset.goalkind, text: ta.value});   // only persist once a kind is chosen
});
/* Any change that LOOSENS a hard limit or the loss floor from the dashboard asks first, with a
   "was X, now Y" dialog and what it allows. These two money questions both write config limits and
   both loosen when raised: a larger per-trade risk, and a larger total-loss floor, each permit more
   loss. Tightening (a smaller number) and setting the floor for the first time save in one step. The
   dialog is the product's own danger dialog (askConfirm), the same one Auto and Stop-all use. */
const LOOSEN = {   // keyed by the onboarding question, which is what data-profmoney carries
  risk_per_trade_usd: {writes: "config:limits.max_risk_per_trade_usd",
    allows: "a single trade will be allowed to risk more"},
  max_total_loss_usd: {writes: "config:limits.max_total_loss_usd",
    allows: "the account will be allowed to lose more before everything stops and open positions close"},
};
function saveMoney(key, raw){
  const prev = P.data && P.data.answers[key];
  const rule = LOOSEN[key], now_ = Number(raw), was = prev == null || prev === "" ? NaN : Number(prev);
  // not a hard limit, not a number, no previous value, or a tightening/equal change: save directly
  if (!rule || !isFinite(now_) || !isFinite(was) || now_ <= was) return profAnswer(key, raw);
  askConfirm({title: "Loosen this limit?", danger: true, ok: "Loosen it",
    body: `<p>Was <b>${fmtUsd(was)}</b>, now <b>${fmtUsd(now_)}</b>. ${esc(rule.allows[0].toUpperCase() + rule.allows.slice(1))}.</p>
      <p class="dnote">Tightening a limit does not ask; only loosening one does.</p>`,
    onOk: () => profAnswer(key, raw),
    onCancel: () => paintProfile(true)});   // restore the input to the saved value
}
document.addEventListener("keydown", e => {
  const m = e.target.closest && e.target.closest("input[data-profmoney]");
  if (m && e.key === "Enter"){ e.preventDefault(); saveMoney(m.dataset.profmoney, m.value); }
});
document.addEventListener("change", e => {
  const m = e.target.closest && e.target.closest("input[data-profmoney]");
  if (m) saveMoney(m.dataset.profmoney, m.value);
});

/* Dark is the design; light is there for anyone who wants it, and is remembered. */
(function theme(){
  const KEY = "opentradingagents-theme";
  let t = null;
  try { t = localStorage.getItem(KEY); } catch (e){ /* private window */ }
  if (t) document.documentElement.setAttribute("data-theme", t);
  document.addEventListener("click", e => {
    // the top-bar button (#themeBtn, hidden on phones) and the Profile-page control both toggle;
    // the Profile one is why the theme stays reachable at every width once the top bar gives its
    // slot to the kill switch
    if (!e.target.closest("#themeBtn") && !e.target.closest("[data-themetoggle]")) return;
    const now = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", now);
    try { localStorage.setItem(KEY, now); } catch (e2){ /* not remembered */ }
    const prof = document.getElementById("profile");
    if (prof && !prof.hidden) paintProfile(true);   // refresh the control's label
  });
})();
