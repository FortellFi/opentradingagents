/** Your profile: the chat's interview, on screen. */
import {$, esc, setHTML} from "./util.js";
import {getJSON, post} from "./app.js";
import {RULE_ROWS} from "./desk.js";
import {connect} from "./live.js";
import {S, fmtUsd, now} from "./state.js";
import {motionSetting, setMotion} from "./motion.js";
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

export function profControl(q, answer){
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
      <p class="dnote" style="margin:10px 0 0 16px">Also on step 2 of the Desk, where you can
        watch a strategy stop qualifying as you move one.</p>`;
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
    html = `<p class="lsay">Your answers shape how your agent talks to you and how careful it is with
        your money - change them here or just tell your agent.</p>
      ${missing.length ? `<div class="guard"><div><b>${missing.length} still unanswered.</b>
          Your agent will ask about ${missing.length === 1 ? "it" : "those"} and nothing else -
          it never re-asks something you have already told it.</div></div>` : ""}
      ${P.msg ? `<div class="guard" ${P.msg.startsWith("Not saved") ? 'style="border-color:var(--down)"' : ""}>
          <div>${esc(P.msg)}</div><button class="dbtn" data-profmsg="x">Dismiss</button></div>` : ""}
      <div class="dcard">${d.questions.map((q) => {
        const answer = d.answers[q.key];
        const unanswered = missing.includes(q.key);
        const why = `<button type="button" class="qwhy" title="${esc(q.why)}" aria-label="Why this is asked: ${esc(q.why)}">i</button>`;
        const head = `<div class="qh"><h3>${q.step} · ${esc(q.ask)}</h3>${why}${unanswered ? `<span class="unset">not answered</span>` : ""}</div>`;
        // the limits editor lives with a connected account ("Review limits"); until one exists
        // there is nothing to open there, so the answer stays editable here
        const dest = q.kind === "money" && !conns().length ? null : EDIT_AT[q.key];
        if (dest) return `<div class="profq">${head}
          <div class="proflink"><span class="profval">${summary(q, answer)}</span>
            <a class="dbtn" data-view="${dest.view}" role="button" tabindex="0">${esc(dest.lab)} →</a></div></div>`;
        return `<div class="profq compact">${head}${profControl(q, answer)}</div>`;
      }).join("")}</div>
      <div class="dcard"><div class="profq">
        <div class="qh"><h3>Appearance</h3></div>
        <p class="help">Dark is the design; light is here for anyone who prefers it, and is
          remembered on this computer.</p>
        <button class="opt" data-themetoggle style="max-width:260px">
          <b>${themeIsLight() ? "Switch to dark" : "Switch to light"}</b>
          <small>Theme is currently ${themeIsLight() ? "light" : "dark"}</small></button>
        <p class="help" style="margin-top:12px">Numbers, new rows and charts move when something changes. Also off when your system asks for reduced motion.</p>
        <button class="opt" data-motiontoggle style="max-width:260px">
          <b>${motionSetting() === "off" ? "Turn motion on" : "Turn motion off"}</b>
          <small>Motion is currently ${motionSetting() === "off" ? "off" : "on"}</small></button>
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

/* The Motion switch: live animation on or off, remembered on this computer (default on), and read
   as body[data-motion] so automated screenshots can turn it off too. */
document.addEventListener("click", e => {
  if (!e.target.closest("[data-motiontoggle]")) return;
  setMotion(motionSetting() === "off");               // off -> on, on -> off
  const prof = document.getElementById("profile");
  if (prof && !prof.hidden) paintProfile(true);        // refresh the control's label
});
