/** Your profile: the chat's interview, on screen. */
import {$, esc, PART_SEP, setHTML} from "./util.js";
import {getJSON, post} from "./app.js";
import {RULE_ROWS} from "./desk.js";
import {epPaint} from "./eventpause.js";
import {connect} from "./live.js";
import {S, fmtUsd, hereOnly, info, now, remoteCan, remoteWhy} from "./state.js";
import {bcPaint} from "./bookcheck.js";
import {askConfirm, conns} from "./trading.js";
import {amMount} from "./agentmodels.js";

/* ── your profile ───────────────────────────────────────────────────────────
   The same six questions the chat asks, defined once in the backend and served
   to both. A user who answered in the chat sees their own answers here; a user
   who answers here has told Claude, and it will not ask again.

   The first run asks only the goal and the venue; everything else is answered
   here, or where it takes effect.                                            */
export const P = {data: null, plan: null, late: null, news: null, scept: null, loading: false, err: null, msg: "", goalAcct: null, goalText: null};
// An answered question shows as one row; "Change" opens its control in place. OPEN holds the keys
// the user has opened to change. Unanswered applicable questions are always open.
const OPEN = new Set();
const GOAL_WORD = {learn: "See how it works", test: "Test an idea", trade: "Trade an account"};

export async function profLoad(){
  P.loading = true;
  try { [P.data, P.plan, P.late, P.news, P.scept] = await Promise.all([getJSON("/api/profile"), getJSON("/api/test-plan").catch(() => null),
      getJSON("/api/late-signal").catch(() => ({failed: true})), getJSON("/api/news-sources").catch(() => null),
      getJSON("/api/sceptic").then(j => j.setting).catch(() => null)]); P.err = null; }
  catch (e){ P.err = e.message; }
  P.loading = false; paintProfile(true);
}
export async function profAnswer(key, value, opts){
  // quiet: the first screens save these same answers and show the result in their own window, so
  // nothing is said here, and an error goes back to them so they stay open with what was typed.
  const quiet = opts && opts.quiet;
  try {
    // the answer comes back as the whole interview, so there is nothing to re-fetch
    P.data = await post("/api/profile", {answers: {[key]: value}});
    if (key === "goal" && P.goalText === value.text) P.goalText = null;   // saved, unless more was typed meanwhile
    if (!quiet) P.msg = "Saved. Your agent sees this on its next turn.";
  } catch (e){ if (quiet) throw e; P.msg = `Not saved: ${e.message}`; }
  paintProfile(true);
  // the first-run screen asks these same questions and listens for this
  document.dispatchEvent(new CustomEvent("profile-saved"));
}

/* The test plan (dashboard/testplan.py): whether a backtest needs what will be tested written down and
   locked first. Your agent may make it stricter; making it looser is your step, here. */
const PLAN_MODES = [["off", "Off", "A plan is optional."], ["advice", "Advice", "A run without a plan, or not as planned, gets a warning."],
  ["required", "Required", "A run passes only as planned. A test added after a result needs your yes."]];
export function planSetting(st){
  if (!st) return "";
  return `<div class="dcard"><div class="profgrp">Test plan</div>
    <div class="profq"><div class="qh"><h3>Must a test be written down before the first result?</h3></div>
      <p class="help">Your agent can try many ideas fast, and the more it tries, the more pass by luck. A plan locks the idea, the markets, the costs and every setting it will try.</p>
      ${st.problem ? `<p class="help down" role="alert">${esc(st.problem)}.</p>` : ""}
      <div class="opts">${PLAN_MODES.map(([v, label, note]) => `
        <button type="button" class="opt" data-planmode="${v}" aria-pressed="${st.mode === v}" ${remoteCan("full") ? "" : "disabled"}><b>${label}</b><small>${note}</small></button>`).join("")}</div>
      ${remoteCan("full") ? "" : `<p class="dnote" style="margin-top:8px">To change it: ${esc(remoteWhy())}</p>`}
      <p class="dnote" style="margin-top:8px">Runs already saved keep their result. ${esc(st.honest || "")}</p></div></div>`;
}
async function planSave(mode){
  try { P.plan = await post("/api/test-plan/setting", {mode}); P.msg = "Saved. It counts for the next backtest."; }
  catch (e){ P.msg = `Not saved: ${e.message}`; }
  paintProfile(true);
}

/* Late signals (dashboard/late_signal.py): what happens to an entry signal whose candle closed while the
   app was off or asleep. Your agent may make it stricter; making it looser is your step, here. */
const LATE_CHOICES = [["enter", "Enter it", "Placed at the price now, with the usual checks. The default."],
  ["ask", "Ask me", "Waits for your approval, with its age and the price then and now."],
  ["skip", "Skip it", "Not placed, and noted in the activity."]];
export function lateSetting(st){
  if (!st) return "";
  const by = st.is_default ? "Not chosen by you yet." : st.chosen_by_you ? "Chosen by you." : st.set_by ? `Set by ${st.set_by}.` : "";
  return `<div class="dcard"><div class="profgrp">Late signals</div>
    <div class="profq"><div class="qh"><h3>What if a signal came while the app was off or asleep?</h3></div>
      ${st.failed ? `<p class="help down" role="alert">This setting could not be read. Open this page again to retry.</p></div></div>` : `
      <p class="help">For a new entry on Auto that is still valid when the app is back. Never an exit or a stop, and your limits always apply.</p>
      ${st.problem ? `<p class="help down" role="alert">${esc(st.problem)}.</p>` : ""}
      ${hereOnly(`<div class="opts">${LATE_CHOICES.map(([v, label, note]) => `
        <button type="button" class="opt" data-latechoice="${v}" aria-pressed="${st.choice === v}"><b>${label}</b><small>${note}</small></button>`).join("")}</div>`)}
      <p class="dnote" style="margin-top:8px">${esc(by)}</p></div></div>`}`;
}
async function lateSave(choice){
  try { P.late = await post("/api/late-signal", {choice}); P.msg = "Saved. It counts from the next signal."; }
  catch (e){ P.msg = `Not saved: ${e.message}`; }
  paintProfile(true);
}

/* The news check's source rule (dashboard/news_sources.py). Your agent may switch it on or take a site off
   the list; back to one source, and a new official site, are your steps, here. */
const NEWS_MIN = [[1, "One source", "The news check works as it always did. Sources are not counted."],
  [2, "Two sources", "Two independent sites, or one official one. Your agent cannot reject on less."]];
export function newsSetting(st){
  if (!st) return "";
  return `<div class="dcard"><div class="profgrp">News check</div>
    <div class="profq"><div class="qh"><h3>How many sources does a news finding need?</h3></div>
      <p class="help">Only for strategies with a news check. One made-up story on one site should not decide what runs. Before live, a finding waits for your answer either way.</p>
      ${st.problem ? `<p class="help down" role="alert">${esc(st.problem)}.</p>` : ""}
      ${hereOnly(`<div class="opts">${NEWS_MIN.map(([v, label, note]) => `
        <button type="button" class="opt" data-newsmin="${v}" aria-pressed="${st.min_sources === v}"><b>${label}</b><small>${note}</small></button>`).join("")}</div>
      ${st.min_sources === 2 ? `<p class="help" style="margin-top:14px">Official sites: one of these is enough on its own.</p>
      ${st.official.length ? `<ul class="nr-sites">${st.official.map(d => `<li>${esc(d)}<button type="button" data-newsdrop="${esc(d)}" aria-label="Take ${esc(d)} off the list">×</button></li>`).join("")}</ul>` : `<p class="dnote">None on the list.</p>`}
      <div class="nr-add"><input type="text" id="newssite" maxlength="80" placeholder="such as your exchange's own notice site" aria-label="A site to add to the official list" autocomplete="off" spellcheck="false">
        <button type="button" class="dbtn" data-newsadd="1">Add site</button></div>` : ""}`)}
      <p class="dnote" style="margin-top:8px">${esc(st.cannot_judge || "")}</p></div></div>`;
}
async function newsSave(change){
  try { P.news = await post("/api/news-sources", change); P.msg = "Saved. It counts for the next news check."; }
  catch (e){ P.msg = `Not saved: ${e.message}`; }
  paintProfile(true);
}

/* The sceptic check (dashboard/sceptic.py): after a pass, a reviewer who did not build the strategy tries
   to prove it wrong. Required needs the version lock, or an edit would run without a review. */
const SCEPT_MODES = [["off", "Off", "No check. Nothing is held."], ["advice", "Advice", "The verdict is shown on the strategy's page. It stops nothing."],
  ["required", "Required", "A strategy without a pass for this exact version and market is held."]];
const SCEPT_BEFORE = [["live", "Before going live", "Paper starts without a review."], ["paper,live", "Before paper and live", "Nothing starts without a pass."]];
export function scepticSetting(st){
  if (!st) return "";
  const lockOff = st.version_lock === false, both = st.before.includes("paper");
  return `<div class="dcard"><div class="profgrp">Sceptic check</div>
    <div class="profq"><div class="qh"><h3>Must someone else try to prove a strategy wrong?</h3></div>
      <p class="help">After a backtest passes, a different agent, session or person argues against it and records a verdict. A strategy already running is never stopped by it.</p>
      ${st.problem ? `<p class="help down" role="alert">${esc(st.problem)}.</p>` : ""}
      ${hereOnly(`<div class="opts">${SCEPT_MODES.map(([v, label, note]) => `
        <button type="button" class="opt" data-sceptmode="${v}" aria-pressed="${st.mode === v}" ${v === "required" && lockOff && st.mode !== v ? "disabled" : ""}><b>${label}</b><small>${note}</small></button>`).join("")}</div>
      ${st.mode === "required" ? `<p class="help" style="margin-top:14px">When is it held?</p><div class="opts">${SCEPT_BEFORE.map(([v, label, note]) => `
        <button type="button" class="opt" data-sceptbefore="${v}" aria-pressed="${both === (v !== "live")}"><b>${label}</b><small>${note}</small></button>`).join("")}</div>` : ""}`)}
      ${lockOff ? `<p class="dnote" style="margin-top:8px">Required needs the version lock, or an edit would run without a review. Switch it on with <code>${esc(st.version_lock_cmd)}</code>.</p>` : ""}
      <p class="dnote" style="margin-top:8px">${esc(st.limit || "")}</p></div></div>`;
}
async function scepticSave(change){
  try { P.scept = (await post("/api/sceptic/setting", change)).setting; P.msg = "Saved. It counts for the next start."; }
  catch (e){ P.msg = `Not saved: ${e.message}`; }
  paintProfile(true);
}

// The goal in the user's own words plus a kind. The text is escaped on the way in (it is
// data, never markup and never an instruction), capped to match state.GOAL_MAX_LEN, and the
// example chips fill the box. A kind must be picked for the goal to count as answered.
export const GOAL_MAX = 280;
// How much to make on each account, under the words of the goal. The accounts and their numbers come from
// the server ({connection, label, make_usd, lose_usd}); the loss shown is that account's own limit and is
// never typed here. Without an account there is nothing to show.
export function goalTargets(){
  const list = (P.data || {}).goal_targets;
  return Array.isArray(list) ? list : [];
}
// How much to make, said before there is an account (goal_make_usd): the first account connected takes it over.
export function goalAmountBlock(){
  const a = (P.data || {}).answers || {}, kind = (a.goal || {}).kind;
  if (conns().length || (kind !== "trade" && a.goal_make_usd == null)) return "";
  return `<div class="goaltgt"><div class="profgrp2">How much to make</div>
    ${hereOnly(`<div class="goaltgt-row"><label class="goaltgt-make"><span class="goaltgt-l">Make $</span>
      <input class="goaltgt-num" type="number" min="0" step="any" inputmode="decimal" data-goalamount
        value="${a.goal_make_usd == null ? "" : esc(String(a.goal_make_usd))}" aria-label="How much to make"></label></div>`)}
    <p class="dnote" style="margin-top:7px">Auto ideas aims at this. The first account you connect takes it over. Press Enter to save; empty means just grow.</p></div>`;
}
export function goalTargetBlock(){
  const list = goalTargets();
  if (!list.length) return goalAmountBlock();
  const sel = list.find(a => a.connection === P.goalAcct) || list[0];
  const seg = list.length > 1
    ? `<div class="goaltgt-seg" role="group">${list.map(a => `<button type="button" class="goaltgt-segb${a.connection === sel.connection ? " on" : ""}" data-look data-goalacct="${esc(a.connection)}" aria-pressed="${a.connection === sel.connection}">${esc(a.label || a.connection)}</button>`).join("")}</div>`
    : `<span class="goaltgt-seg"><span class="goaltgt-segb on">${esc(sel.label || sel.connection)}</span></span>`;
  const loss = sel.lose_usd == null ? "" : `<div class="goaltgt-limit">
    <span>Most I can lose: <b>$${esc(String(sel.lose_usd))}</b>, from your limits</span>
    <a class="goaltgt-link" data-view="connections" data-at="your-limits" role="button" tabindex="0">See your limits</a></div>`;
  return `<div class="goaltgt"><div class="profgrp2">Target per account</div>
    ${hereOnly(`<div class="goaltgt-row"><span class="goaltgt-l">Account</span>${seg}
      <label class="goaltgt-make"><span class="goaltgt-l">Make $</span>
      <input class="goaltgt-num" type="number" min="0" step="any" inputmode="decimal"
        data-goalmake data-goalconn="${esc(sel.connection)}" value="${sel.make_usd == null ? "" : esc(String(sel.make_usd))}"
        aria-label="Target for ${esc(sel.label || sel.connection)}"></label></div>`)}
    ${loss}
    <p class="dnote" style="margin-top:7px">Auto ideas aims at this. Press Enter to save; empty means just grow.</p></div>`;
}
export function goalControl(q, answer){
  // P.goalText: what is typed and not saved yet, so a repaint keeps it
  const a = answer || {}, kind = a.kind || "", text = P.goalText == null ? a.text || "" : P.goalText;
  const kinds = (q.kinds || []).map(([v, label, note]) => `
    <button class="opt goalkind" data-goalkind="${esc(v)}" aria-pressed="${kind === v}">
      <b>${esc(label)}</b><small>${esc(note)}</small></button>`).join("");
  // A short chip (2 to 4 words); a tap drops its full sentence in the box and picks its kind.
  const chips = (q.examples || []).map(([label, full, k]) => `
    <button type="button" class="goalchip" data-goalex="${esc(full)}" data-goalexkind="${esc(k || "")}"
      title="Use this as a starting point">${esc(label)}</button>`).join("");
  // chips a connected venue offers for the goal box (dormant until a venue populates them). The
  // label and example are the venue's own words, escaped as data.
  const vg = (typeof S !== "undefined" && S.data && S.data.next && S.data.next.venue_goals) || [];
  const venueChips = vg.flatMap(v => (v.goals || []).map(g => `
    <button type="button" class="goalchip venue" data-goalex="${esc(g.example)}" data-goalexkind="${esc(g.kind || "")}"
      title="From ${esc(v.venue)}">${esc(g.label)}</button>`)).join("");
  return `<div class="goalbox">
      <textarea class="goaltext" data-goaltext maxlength="${GOAL_MAX}" rows="2"
        placeholder="In your own words, what do you want to do here?"
        aria-label="Your goal, in your own words">${esc(text)}</textarea>
      ${chips || venueChips ? `<div class="goalchips">${chips}${venueChips}</div>` : ""}
      <div class="opts goalkinds">${kinds}</div>
      <p class="dnote" style="margin-top:7px">Pick the closest fit to save. Your agent reads your goal before it builds anything.</p>
      ${goalTargetBlock()}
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
    const optLabel = (q, v) => { const o = (q.options || []).find(x => x[0] === v); return esc(o ? o[1] : String(v)); };
    // The pass rules as their numbers (item 4), not a bare "set".
    const rulesSummary = r => esc(RULE_ROWS.filter(([k]) => r && r[k] != null)
      .map(([k, label, pre, , , unit]) => `${label} ${pre} ${r[k]}${unit}`).join(", ")) || "set";
    const summary = (q, answer) => {
      if (q.key === "venues") return Array.isArray(answer) && answer.length
        ? answer.map(v => optLabel(q, v)).join(", ") : "none chosen";
      if (q.key === "rules") return answer && typeof answer === "object" ? rulesSummary(answer) : "not set";
      return answer == null || answer === "" ? "not set" : `$${esc(String(answer))}`;
    };
    // A question applies (``applies !== false``) when the current goal needs it. For a learn or
    // test goal the money and venue questions do not apply yet, so they read "asked when you
    // trade" rather than nag as "not answered". ``missing`` already counts only applicable ones.
    const applies = q => q.applies !== false;
    const byKey = {}; d.questions.forEach(q => { byKey[q.key] = q; });
    const tagFor = q => !applies(q) ? `<span class="dnote profwhen">asked when you trade</span>`
      : (d.unanswered || missing).includes(q.key) ? `<span class="unset">not answered</span>` : "";
    // Whether a question has an answer at all (independent of whether it currently applies).
    const answered = (q, a) => q.kind === "goal" ? !!(a && a.kind)
      : q.kind === "many" ? Array.isArray(a) && a.length > 0
      : q.kind === "rules" ? !!(a && typeof a === "object")
      : a != null && a !== "";
    // One escaped line for a collapsed, answered row.
    const shownAnswer = (q, a) => q.kind === "goal"
        ? `${esc(a.text || GOAL_WORD[a.kind] || "")}${a.kind && a.text && a.text !== GOAL_WORD[a.kind] ? ` <span class="goalkindtag">${esc(GOAL_WORD[a.kind] || a.kind)}</span>` : ""}`
        : q.kind === "one" ? optLabel(q, a)
        : q.kind === "money" ? `$${esc(String(a))}` : esc(String(a));
    // Each item reads as a short label with the answer as the main thing; the full question lives in
    // the info button. While a question is open for editing, the full question shows as the heading.
    const SHORT = {goal: "Goal", experience: "Experience", trader_type: "Trading style",
      venues: "Venue", risk_per_trade_usd: "Loss per trade", max_total_loss_usd: "Stop everything at"};
    const why = q => info(q.ask + (q.why ? "  " + q.why : ""), q.ask);
    const canAnswer = remoteCan("full");   // over the remote link an answer needs full control
    const renderQ = q => {
      const answer = d.answers[q.key];
      const has = answered(q, answer);
      const lab = SHORT[q.key] || q.ask;
      // over the remote link below full control the profile is read only: the answer, no control
      if (!canAnswer)
        return `<div class="profrow"><div class="profrow-l"><span class="profrow-lab">${esc(lab)}${why(q)}</span>
          ${has ? `<span class="profrow-ans">${["goal", "one"].includes(q.kind) ? shownAnswer(q, answer) : summary(q, answer)}</span>` : ""}</div>${tagFor(q)}</div>`;
      // a question that does not apply yet and has no answer is one quiet row, not a form
      if (!has && !applies(q))
        return `<div class="profrow muted"><div class="profrow-l"><span class="profrow-lab">${esc(lab)}${why(q)}</span></div>
          ${tagFor(q)}</div>`;
      // venues (and, once an account exists, the money limits) are edited where they take effect, so
      // they keep a single row with the value and a link out.
      const dest = q.kind === "money" && !conns().length ? null : EDIT_AT[q.key];
      if (dest) return `<div class="profrow"><div class="profrow-l"><span class="profrow-lab">${esc(lab)}${why(q)}</span>
          <span class="profrow-ans">${summary(q, answer)}</span></div>
          <a class="dbtn profrow-chg" data-view="${esc(dest.view)}" role="button" tabindex="0">${esc(dest.lab)} →</a></div>`;
      // answered and not opened for a change: one row with the answer and "Change"
      if (has && !OPEN.has(q.key))
        return `<div class="profrow"><div class="profrow-l"><span class="profrow-lab">${esc(lab)}${why(q)}</span>
            <span class="profrow-ans">${shownAnswer(q, answer)}</span></div>
            <button type="button" class="dbtn profrow-chg" data-profopen="${esc(q.key)}">Change</button></div>`;
      // unanswered (or opened to change): the control, open in place, with the full question
      const head = `<div class="qh"><h3>${esc(q.ask)}</h3>${why(q)}${tagFor(q)}</div>`;
      // the goal text is only saved when a kind is chosen, so an open goal gets an explicit Save
      const save = q.kind === "goal" ? `<button type="button" class="dbtn profgoalsave" data-goalsavebtn style="margin-top:9px">Save goal</button>` : "";
      return `<div class="profq compact">${head}${profControl(q, answer)}${save}</div>`;
    };
    const group = (title, keys, note) => {
      const qs = keys.map(k => byKey[k]).filter(Boolean);
      if (!qs.length) return "";
      return `<div class="dcard"><div class="profgrp">${esc(title)}</div>
        ${note ? `<p class="help">${esc(note)}</p>` : ""}${qs.map(renderQ).join("")}</div>`;
    };
    // Limits and rules as figure tiles, in the style of the Data page summary tiles: four pass-rule
    // tiles and two money tiles, each group with one small coloured icon and one link. The money
    // group stays editable here until an account exists (the one place a first loss floor is set),
    // then links to Connections like everything else.
    const PASS_IC = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2l5 2v4c0 3-2 5-5 6-3-1-5-3-5-6V4z"/><path d="M6 8l1.4 1.4L10.4 6"/></svg>';
    const MONEY_IC = '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="5.6"/><path d="M8 4.8v6.4M6.6 6.3h2.1a1.1 1.1 0 010 2.2H6.7a1.1 1.1 0 000 2.2h2.2"/></svg>';
    const tile = (k, v, s, set) => `<div class="prof-tile${set ? "" : " prof-tile-ns"}"><span class="prof-tk">${k}</span>
      <span class="prof-tv">${v}</span>${s ? `<span class="prof-ts">${s}</span>` : ""}</div>`;
    const ruleTile = ([k, label, pre, , , unit], r) => {
      const set = !!(r && r[k] != null);
      return tile(esc(label), set ? esc(`${r[k]}${unit}`) : "not set", set ? esc(pre) : "add on the Desk", set);
    };
    const moneyTile = q => {
      const a = d.answers[q.key], has = a != null && a !== "";
      const s = applies(q) ? (has ? "" : "not answered") : "asked when you trade";
      return tile(esc(SHORT[q.key]) + why(q), has ? `$${esc(String(a))}` : "not set", s, has);
    };
    const rulesAns = d.answers.rules;
    const moneyQs = ["risk_per_trade_usd", "max_total_loss_usd"].map(k => byKey[k]).filter(Boolean);
    const hasAccount = conns().length > 0;
    const moneyBody = (!hasAccount && moneyQs.some(applies))
      ? `<div class="prof-moneyedit">${moneyQs.map(renderQ).join("")}</div>`
      : `<div class="prof-tiles">${moneyQs.map(moneyTile).join("")}</div>`;
    const moneyLink = hasAccount
      ? `<a class="dbtn profrow-chg" data-view="connections" role="button" tabindex="0">Set your limits on Connections →</a>` : "";
    const limitsCard = byKey.rules || moneyQs.length ? `<div class="dcard prof-full"><div class="profgrp">Limits and rules</div>
      ${byKey.rules ? `<div class="prof-limgrp">
        <div class="prof-limhd"><span class="prof-ic prof-ic-pass">${PASS_IC}</span>
          <div class="prof-limlab"><b>Pass rules</b>${why(byKey.rules)}<small>what an idea must clear before paper</small></div>
          <a class="dbtn profrow-chg" data-view="desk" role="button" tabindex="0">Set the pass rules on the Desk →</a></div>
        <div class="prof-tiles">${RULE_ROWS.map(r => ruleTile(r, rulesAns)).join("")}</div></div>` : ""}
      ${moneyQs.length ? `<div class="prof-limgrp">
        <div class="prof-limhd"><span class="prof-ic prof-ic-money">${MONEY_IC}</span>
          <div class="prof-limlab"><b>Your money limits</b><small>how much one trade, and the account, may lose</small></div>
          ${moneyLink}</div>
        ${moneyBody}</div>` : ""}
    </div>` : "";
    // Appearance (theme, motion) moved to Settings -> Appearance. Profile keeps one quiet link row.
    const appearanceCard = `<div class="dcard prof-full"><div class="profrow"><div class="profrow-l">
        <span class="profrow-lab">Appearance</span><span class="profrow-ans">Theme and motion</span></div>
      <a class="dbtn profrow-chg" href="#settings/appearance" role="button">Open appearance in Settings →</a></div></div>`;
    const ver = (typeof S !== "undefined" && S.data && S.data.version) ? `Open Trading Agents v${esc(S.data.version)}${PART_SEP}runs on this computer` : "";
    const introWhy = "Your goal shapes everything your agent does; the rest shapes how it talks to "
      + "you and how careful it is with your money. Change any of it here, or just tell your agent.";
    html = `<p class="lsay prof-full prof-intro">What your agent knows about you and how careful it is
        with your money. ${info(introWhy, "More about your profile")}</p>
      ${canAnswer ? "" : `<div class="prof-full"><div class="guard"><div><b>You can read your answers here, not change them.</b> To change them: ${esc(remoteWhy())}</div></div></div>`}
      ${missing.length ? `<div class="prof-full"><div class="guard" style="border-color:var(--warn)">
          <div><b>${missing.length} still unanswered.</b>
          Your agent will ask about ${missing.length === 1 ? "it" : "those"} and nothing else,
          it never re-asks something you have already told it.</div></div></div>` : ""}
      ${P.msg ? `<div class="prof-full"><div class="guard" ${P.msg.startsWith("Not saved") ? 'style="border-color:var(--down)"' : ""}>
          <div>${esc(P.msg)}</div><button class="dbtn" data-profmsg="x">Dismiss</button></div></div>` : ""}
      ${group("Your goal", ["goal"])}
      ${group("About you", ["experience", "trader_type"])}
      ${group("Where you trade", ["venues"])}
      ${limitsCard}
      <div class="prof-full" id="bookcheck"></div>
      <div class="prof-full" id="eventpause"></div>
      ${P.plan ? `<div class="prof-full">${planSetting(P.plan)}</div>` : ""}
      <div class="prof-full">${lateSetting(P.late)}</div>
      <div class="prof-full">${newsSetting(P.news)}</div>
      <div class="prof-full">${scepticSetting(P.scept)}</div>
      ${preferredModelsCard()}
      ${appearanceCard}
      <div class="prof-full prof-foot">${ver ? `<span>${ver}</span>` : ""}
        <span>Nothing here is sent anywhere; it lives on this computer, and only your agent on this machine can read it.</span></div>`;
  }
  if (force) el._h = null;
  setHTML(el, html);
  bcPaint();   // the order book check paints its own card into its holder
  epPaint();   // the event pause paints its own card into its holder
  // The preferred-model card paints itself (agentmodels.js) into #set-models, after the profile
  // markup above is in the DOM. Mounting after setHTML keeps it a clean add: nothing else on the
  // profile moves, and the shared picker's body-level panel is unaffected by this repaint.
  const mm = document.getElementById("set-models");
  if (mm) amMount(mm);
}

/* Preferred model per kind of work (agentmodels.js), a card on the profile beside Test plan: both
   are preferences your agent reads, not the app doing the work. The card's own body is painted into
   #set-models; this is only its frame and the one-line "what it is". */
function preferredModelsCard(){
  return `<div class="dcard prof-full"><div class="profgrp">Preferred models</div>
    <div class="profq"><p class="help">Which model your agent uses for which kind of work, if it can
      choose. This app runs no model itself; your agent does.</p>
    <div id="set-models"><p class="help">Loading your model preferences…</p></div></div></div>`;
}

document.addEventListener("click", e => {
  const op = e.target.closest("[data-profopen]");
  if (op){ OPEN.add(op.dataset.profopen); paintProfile(true); return; }   // "Change": open the control in place
  const t = e.target.closest("[data-prof],[data-profmany],[data-profmsg]");
  if (!t) return;
  if (t.dataset.profmsg !== undefined){ P.msg = ""; paintProfile(true); return; }
  if (t.dataset.prof !== undefined){ OPEN.delete(t.dataset.prof); profAnswer(t.dataset.prof, t.dataset.val); return; }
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
  if (chip){ const box = chip.closest(".goalbox"), ta = box && box.querySelector("[data-goaltext]");
    if (ta){ P.goalText = ta.value = chip.dataset.goalex; ta.focus(); }
    const k = chip.dataset.goalexkind;
    if (k){ OPEN.delete("goal"); goalSave(box, k); }   // a chip carries its kind: fill the box and pick the kind in one tap
    return; }
  const sb = e.target.closest("[data-goalsavebtn]");
  if (sb){ const box = sb.closest(".profq, .card") && sb.closest(".profq, .card").querySelector(".goalbox");
    const pressed = box && box.querySelector("[data-goalkind][aria-pressed='true']");
    const kind = pressed ? pressed.dataset.goalkind : ((P.data && P.data.answers.goal && P.data.answers.goal.kind) || "");
    if (!kind){ P.msg = "Pick the closest fit to save your goal."; paintProfile(true); return; }
    OPEN.delete("goal"); goalSave(box, kind); return; }
  const k = e.target.closest("[data-goalkind]");
  if (k){ OPEN.delete("goal"); goalSave(k.closest(".goalbox"), k.dataset.goalkind); return; }
  const rr = e.target.closest("[data-rulesrecommend]");
  if (rr){ profAnswer("rules", readRuleInputs(rr.closest(".profq") || document)); return; }
});
document.addEventListener("input", e => { if (e.target.matches && e.target.matches("[data-goaltext]")) P.goalText = e.target.value; });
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
/* The theme and Motion controls moved to Settings -> Appearance (settings.js), which also applies
   the saved theme on load and owns the toggle handlers. */
document.addEventListener("click", e => {
  const t = e.target.closest("[data-latechoice]");
  // the same choice again only matters while it is the default (it then becomes yours) or cannot be read
  if (!t || !P.late || (t.dataset.latechoice === P.late.choice && !P.late.is_default && !P.late.problem)) return;
  const choice = t.dataset.latechoice, at = v => LATE_CHOICES.findIndex(c => c[0] === v);
  if (at(choice) >= at(P.late.choice)) return lateSave(choice);
  askConfirm({title: "Loosen this setting?", danger: true, ok: "Loosen it",
    body: choice === "enter" ? `<p>A signal missed while the app was off will be placed without asking you.</p>`
      : `<p>A signal missed while the app was off will wait for your approval instead of being skipped.</p>`,
    onOk: () => lateSave(choice)});
});
document.addEventListener("click", e => {
  const t = e.target.closest("[data-planmode]");
  if (!t || !P.plan || t.dataset.planmode === P.plan.mode) return;
  const mode = t.dataset.planmode, at = v => PLAN_MODES.findIndex(m => m[0] === v);
  if (at(mode) > at(P.plan.mode)) return planSave(mode);
  askConfirm({title: "Ask for less than now?", ok: `Set to ${PLAN_MODES[at(mode)][1]}`,
    body: `<p>From the next backtest on, a result can count without a plan locked before it.</p>`, onOk: () => planSave(mode)});
});
document.addEventListener("click", e => {
  const t = e.target.closest("[data-newsmin],[data-newsdrop],[data-newsadd]");
  if (!t || !P.news) return;
  const d = t.dataset, on = P.news.official;
  if (d.newsdrop) return newsSave({official: on.filter(x => x !== d.newsdrop)});
  if (d.newsadd){
    const site = document.getElementById("newssite").value.trim();
    if (!site) return;
    return askConfirm({title: "Trust one source from this site?", ok: "Add site",
      body: `<p>A finding from <b>${esc(site)}</b> will then count on its own. Add only a site that speaks for itself: an exchange's own notices, a regulator, the project's own site.</p>`,
      onOk: () => newsSave({official: [...on, site]})});
  }
  const n = Number(d.newsmin);
  if (n === P.news.min_sources) return;
  if (n === 2) return newsSave({min_sources: 2});
  askConfirm({title: "Go back to one source?", ok: "One source is enough",
    body: "<p>From the next news check on, your agent can reject or hold a strategy on a single story.</p>", onOk: () => newsSave({min_sources: 1})});
});
document.addEventListener("click", e => {
  const t = e.target.closest("[data-sceptmode],[data-sceptbefore]");
  if (!t || !P.scept || t.getAttribute("aria-pressed") === "true") return;
  const mode = t.dataset.sceptmode, change = mode ? {mode} : {before: t.dataset.sceptbefore.split(",")};
  const at = v => SCEPT_MODES.findIndex(m => m[0] === v);
  if (mode ? at(mode) > at(P.scept.mode) : change.before.length > 1) return scepticSave(change);
  askConfirm({title: "Hold less than now?", ok: mode ? `Set to ${SCEPT_MODES[at(mode)][1]}` : "Hold only before going live",
    body: `<p>From the next start on, a strategy can ${mode ? "start" : "go on paper"} without a pass from a different reviewer.</p>`, onOk: () => scepticSave(change)});
});
/* The target per account: saved on its own as soon as it is entered (POST /api/goal), like the money fields above. */
export async function saveTarget(connection, raw){
  const make = String(raw == null ? "" : raw).trim() === "" ? null : Number(raw);
  try {
    if (make != null && !isFinite(make)) throw new Error("the target must be an amount, or empty to just grow");
    const got = await post("/api/goal", {connection, make_usd: make});
    const a = goalTargets().find(x => x.connection === connection); if (a) a.make_usd = got.make_usd;
    P.msg = make == null ? "Saved. The goal is to grow." : "Saved. Auto ideas aims at it from the next idea on.";
  } catch (e){ P.msg = `Not saved: ${e.message}`; }
  paintProfile(true);
}
// "See your limits" leaves the page. A goal typed without a kind is not saved by itself, so ask first.
let goalLeave = false;
document.addEventListener("click", e => {
  const a = e.target.closest && e.target.closest(".goaltgt-link");
  const saved = ((P.data || {}).answers || {}).goal || {};
  if (!a || goalLeave || saved.kind || P.goalText == null || P.goalText === (saved.text || "")) return;
  e.stopPropagation(); e.preventDefault();
  askConfirm({title: "Leave without saving?", ok: "Leave", body: `<p>Your goal is not saved yet. Pick the closest fit to save it.</p>`,
    onOk: () => { const l = document.querySelector(".goaltgt-link"); goalLeave = true; if (l) l.click(); goalLeave = false; }});
}, true);
document.addEventListener("click", e => {
  const acc = e.target.closest && e.target.closest("[data-goalacct]");
  if (acc){ P.goalAcct = acc.dataset.goalacct; paintProfile(true); }
});
document.addEventListener("change", e => {
  const m = e.target.closest && e.target.closest("input[data-goalmake]");
  if (m) saveTarget(m.dataset.goalconn, m.value);
  const amt = e.target.closest && e.target.closest("input[data-goalamount]");
  if (amt) profAnswer("goal_make_usd", amt.value.trim() === "" ? null : amt.value.trim());
});
// "Set an amount" in the settings of Auto ideas: this page, with the goal open
document.addEventListener("ai-open-goal", () => {
  OPEN.add("goal");
  if (S.view !== "profile") location.hash = "#profile";
  paintProfile(true);
});
