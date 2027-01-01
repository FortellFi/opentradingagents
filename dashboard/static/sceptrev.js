/** The sceptic check on a strategy's own page: a different reviewer's verdict (Pass, Fix first or
 *  Reject) with their reasons and the next test to run, the user's buttons to accept it, overrule it or
 *  ask for a new review, the plain facts a reviewer argues from, and the message to hand to another agent.
 *
 *  Names are only labels: the app records the reviewer's name and model beside the builder's and warns
 *  when they match, but it cannot prove the reviewer was really someone else. The card says so.
 *
 *  It reads GET /api/sceptic/detail?strategy=&symbol= ({status, history, facts, setting}) and writes the
 *  user's answer with POST /api/sceptic/answer. /api/strategy says whether there is anything to ask for
 *  (`it.sceptic`, the markets it may speak about): with the check off and never used the card does not exist and nothing is fetched. */
import {esc, isNum} from "./util.js";
import {getJSON, post} from "./app.js";
import {S, ago, fmtUsd, hereOnly, itip, paint} from "./state.js";
import {strategyTyped} from "./strategy.js";

/* key is strategy|symbol; it the page data the detail was read for, so a page that is read again reads
   this again. over is the open overrule (pass or reject), reason its words, all the rest of the facts. */
export const SV = {key: "", it: null, data: null, loading: "", err: "", busy: false, msg: "", over: "", reason: "", all: false};

async function svLoad(){
  const key = SV.key, [strategy, symbol] = key.split("|");
  if (SV.loading === key) return;
  SV.loading = key;
  let data = null, err = "";
  try { data = await getJSON(`/api/sceptic/detail?strategy=${encodeURIComponent(strategy)}&symbol=${encodeURIComponent(symbol)}`); }
  catch (e){ err = e.message; }
  if (SV.loading === key) SV.loading = "";
  if (SV.key !== key) return;                  // the page moved on: this answer is about another strategy
  SV.data = data || SV.data; SV.err = err;
  if (S.view === "strategy") paint();
}

const SV_VERDICT = {pass: ["Pass", "good"], fix: ["Fix first", "warn"], reject: ["Reject", "bad"]};
const svSteps = list => list.map(x => x === "live" ? "going live" : "paper").join(" and ");
const svRow = (k, v) => v ? `<div class="tprow"><span class="cakey">${k}</span><span class="cawhat">${v}</span></div>` : "";

/* ── the facts: one row a question, the figure the fact worked out, and where it can mislead on hover ── */
const SV_LABEL = {best_trades: "Without the best 5 trades", quarters: "Best quarter taken away", costs_doubled: "Costs doubled",
  costs_doubled_rerun: "Costs doubled", nearby: "Settings moved 20%", untuned: "Newest part, never tuned", baselines: "Against holding",
  sides: "Long and short", span: "Trades and years", tries: "Ideas tried", overlap: "Same bet as another",
  late_entry: "If you enter late"};
const SV_ORDER = Object.keys(SV_LABEL);
/* A result in R said in dollars at the user's usual risk, the percent beside it. Null without both. */
function svMoney(r, pct){
  const risk = svRisk();
  if (!isNum(r) || !risk) return null;
  const v = r * risk;
  return [`${v < 0 ? "-" : "+"}${fmtUsd(Math.abs(v))}`, isNum(pct) ? `${pct}%` : ""];
}
function svRisk(){
  const x = ((S.data && S.data.trading && S.data.trading.limits) || {}).max_risk_per_trade_usd;
  return isNum(x) && x > 0 ? x : 0;
}
/* [the figure, what is beside it], or null: then the fact's own sentence stands. */
function svResult(f){
  const n = f.numbers || {}, k = f.key, was = isNum(n.return_pct) ? `was ${n.return_pct}%` : "";
  if (k === "best_trades" && isNum(n.without_best_5_return_pct))
    return svMoney(n.without_best_5_r, n.without_best_5_return_pct) || [`${n.without_best_5_return_pct}%`, was];
  if (k === "quarters" && isNum(n.without_best_return_pct))
    return svMoney(n.without_best_r, n.without_best_return_pct) || [`${n.without_best_return_pct}%`, n.best ? `best ${n.best}` : ""];
  if (k === "costs_doubled" && isNum(n.estimated_return_pct)) return [`${n.estimated_return_pct}%`, was];
  if (k === "costs_doubled_rerun" && isNum(n.doubled_return_pct)) return [`${n.doubled_return_pct}%`, `was ${n.base_return_pct}%`];
  if (k === "late_entry" && Array.isArray(n.rows) && n.rows.length){
    const row = n.rows.find(x => x.key === "candle") || n.rows[0];
    return [row.word || "", isNum(row.left_pct) ? `${row.left_pct}% left` : ""];
  }
  if (k === "nearby" && n.counts && n.counts.ran) return [`${n.counts.held} of ${n.counts.ran} hold up`, ""];
  if (k === "untuned" && isNum(n.untuned_return_pct))
    return svMoney(n.untuned_r, n.untuned_return_pct) || [`${n.untuned_return_pct}%`, isNum(n.untuned_trades) ? `${n.untuned_trades} trades` : ""];
  if (k === "sides" && n.long && n.short) return [`long ${n.long.return_pct}%`, `short ${n.short.return_pct}%`];
  if (k === "baselines" && isNum(n.return_pct)) return [`${n.return_pct}%`, isNum(n.buy_and_hold_return_pct) ? `holding ${n.buy_and_hold_return_pct}%` : ""];
  if (k === "span" && isNum(n.trades)) return [`${n.trades} trades`, isNum(n.years) ? `${n.years} years` : ""];
  if (k === "tries" && isNum(n.this_version)) return [`version ${n.this_version} of ${n.versions_tried}`, `${n.passed_on_this_market} passed`];
  if (k === "overlap" && Array.isArray(n.running)){
    const same = n.running.filter(x => x.measured && x.same_market && x.same_side_time_pct > 0).sort((a, b) => b.same_side_time_pct - a.same_side_time_pct)[0];
    return same ? [`${same.same_side_time_pct}% same side`, `as ${same.strategy}`] : [n.running.length ? "no overlap" : "none running", ""];
  }
  return null;
}
function svFacts(d){
  const f = d.facts || {}, re = ((f.reruns || {}).facts || []).filter(svResult);
  const list = [...(f.facts || []).filter(x => !(x.key === "costs_doubled" && re.some(r => r.key === "costs_doubled_rerun"))), ...re]
    .filter(x => SV_ORDER.includes(x.key)).sort((a, b) => SV_ORDER.indexOf(a.key) - SV_ORDER.indexOf(b.key));
  if (!list.length) return `<p class="dnote">${esc((f.says || [])[0] || "No backtest to check yet. Run one with costs first.")}</p>`;
  const risk = svRisk();
  const row = x => { const r = svResult(x); return `<tr><th scope="row">${esc(SV_LABEL[x.key])}${itip(x.note)}</th>
    <td>${r ? `<b>${esc(r[0])}</b>${r[1] ? ` <small>${esc(r[1])}</small>` : ""}` : `<small>${esc(x.says || "")}</small>`}</td></tr>`; };
  return `<div class="svfacts"><p class="cakey">The facts a reviewer argues from</p>
    ${risk ? `<p class="dnote">Dollars are at your usual risk of ${esc(fmtUsd(risk))} a trade.</p>` : ""}
    <table><tbody>${(SV.all ? list : list.slice(0, 4)).map(row).join("")}</tbody></table>
    ${list.length > 4 ? `<button type="button" class="dbtn ghost" data-svall="1" aria-expanded="${SV.all}">${SV.all ? "Show fewer" : `Show all ${list.length}`}</button>` : ""}</div>`;
}

/* ── the user's own buttons. A verdict on another version can only be asked again: the server refuses the rest. ── */
function svActions(rev, state, answered){
  if (!rev || state === "recheck") return "";
  const dis = SV.busy ? "disabled" : "", b = (attr, word) => `<button type="button" class="dbtn" ${attr} ${dis}>${word}</button>`;
  const said = answered ? answered.choice : rev.verdict, other = said === "pass" ? "reject" : "pass";
  const now = state === "out_of_date" ? "" : `${!answered && rev.verdict !== "fix" ? b(`data-svans="${esc(rev.verdict)}"`, `Accept this ${esc(rev.verdict)}`) : ""}
    ${b(`data-svover="${other}"`, `Overrule: ${other}`)}`;
  const editor = SV.over ? `<label class="svwhy">Why you overrule, in a few words
      <textarea data-svreason rows="2" maxlength="500">${esc(SV.reason)}</textarea></label>
    <div class="tpacts"><button type="button" class="dbtn" data-svsubmit="${esc(SV.over)}" ${SV.busy || SV.reason.trim().length < 3 ? "disabled" : ""}>Save: ${esc(SV.over)}</button>
      <button type="button" class="dbtn" data-svcancel="1">Cancel</button></div>` : "";
  return `<div class="tpacts">${now}${b(`data-svans="recheck"`, "Ask for a new review")}</div>${editor}`;
}

const svShell = (inner, tag, sym) => `<section class="dcard caseagainst testplan sceptic" id="sceptcard"><div class="dhead"><h2>Sceptic check</h2>
    ${sym ? `<span class="dnote">${esc(sym)}</span>` : ""}${tag || ""}</div><div class="dbody">${inner}</div></section>`;

/** The whole card. "" while the check is off and was never used on this strategy and market. */
export function svCard(it, symbol){
  const sym = String(symbol || "").toUpperCase();
  if (!it || !(it.sceptic || []).includes(sym)) return "";      // off, or not a market this strategy has
  const key = `${it.name}|${sym}`;
  if (SV.key !== key) Object.assign(SV, {key, it: null, data: null, err: "", msg: "", over: "", reason: "", all: false});
  if (SV.it !== it){ SV.it = it; svLoad(); }
  if (SV.err) return svShell(`<p class="dnote">Could not read the sceptic check: ${esc(SV.err)}. Nothing was changed. Open the page again to retry.</p>`, "", sym);
  if (!SV.data) return svShell(`<p class="dnote">Reading the sceptic check…</p>`, "", sym);

  const d = SV.data, setting = d.setting || {}, hist = d.history || [], st = d.status || {};
  const rev = hist.filter(r => r.kind === "review").pop();
  if (setting.mode === "off" && !rev) return "";
  // both steps read the same record; only what they hold differs. "off" says nothing about the version
  const one = st.live || {}, last = hist[hist.length - 1];
  const answered = last && last.kind === "answer" && last.choice !== "recheck" ? last : one.answer && one.answer.choice !== "recheck" ? one.answer : null;
  const fp = (d.facts || {}).fingerprint;
  const state = last && last.kind === "answer" && last.choice === "recheck" ? "recheck"
    : rev && fp && ((answered || rev).fingerprint !== fp || one.state === "out_of_date") ? "out_of_date" : rev ? "reviewed" : "none";
  const now = state === "reviewed" ? (answered ? answered.choice : rev.verdict) : "";
  // a pass that opens no held step by itself, and why (sceptic.waits_for_the_user)
  const waits = !answered && now === "pass" ? rev.waits_for_user || ["the record does not say who reviewed it"] : [];
  const tag = waits.length ? `<span class="dtag warn">${(rev.not_shown || []).length ? "Pass on incomplete code" : "Pass, needs your yes"}</span>`
    : now ? `<span class="dtag ${SV_VERDICT[now][1]}">${SV_VERDICT[now][0]}</span>`
    : `<span class="dtag">${{none: "No review yet", recheck: "New review asked", out_of_date: "Out of date"}[state]}</span>`;
  const held = Object.keys(st).filter(k => st[k].applies && !st[k].ok);
  const notes = [
    held.length ? `<b>Held before ${svSteps(held)}</b> until ${waits.length ? "you accept this pass" : "a different reviewer records a pass for this version"}.` : "",
    waits.length ? `This pass opens nothing by itself: ${waits.map(esc).join("; ")}.` : "",
    d.facts && d.facts.run && d.facts.run.same_version === false ? "The files changed since the backtest below. Run it again before a review." : "",
    state === "out_of_date" ? esc(one.state === "out_of_date" ? one.says : "This verdict is for another version of the files, so it no longer counts.") : "",
  ].filter(Boolean).map(n => `<p class="tpnote">${n}</p>`).join("");
  const by = rev && (rev.reviewer || {});
  const verdict = rev ? `${svRow("Verdict", `${esc(SV_VERDICT[rev.verdict][0])}, by ${esc(by.name || "unnamed")}${rev.claimed ? " (name only claimed)" : ""}${by.model ? ` on ${esc(by.model)}` : ""}${isNum(rev.at) ? `, ${esc(ago(rev.at * 1000))}` : ""}`)}
      ${svRow("Why", (rev.reasons || []).map(esc).join("<br>"))}${svRow("Next test", esc(rev.next_test || ""))}
      ${answered && state === "reviewed" ? svRow("You said", `${esc(SV_VERDICT[answered.choice][0])}${answered.reason ? `. ${esc(answered.reason)}` : ""}`) : ""}
      ${(rev.warnings || []).map(w => `<p class="dnote">${esc(w)}</p>`).join("")}` : "";
  const msg = `Be the sceptic for ${it.name} on ${sym}: try to prove it wrong. Read the brief with "opentradingagents sceptic brief ${it.name} --symbol ${sym}", then record your verdict with "opentradingagents sceptic record". You must be a different agent or session than the one that built it.`;
  return svShell(`${notes}${verdict}${hereOnly(svActions(rev, state, answered), "To answer")}
    ${SV.msg ? `<p class="down" role="alert">${esc(SV.msg)}</p>` : ""}
    ${svFacts(d)}
    <div class="svhand"><p class="dnote">Hand the review to a different agent. Copy this and send it. An agent sets its own name, so the app cannot check that the reviewer was really someone else. Your own yes is the part that counts.</p>
      <code>${esc(msg)}</code><button class="dbtn" type="button" data-copy="${esc(msg)}">Copy</button></div>
    <p class="dnote">${esc(setting.not_luck || "")}</p>`, tag, sym);
}

async function svAnswer(choice, reason){
  const key = SV.key, [strategy, symbol] = key.split("|"), hist = (SV.data || {}).history || [];
  SV.busy = true; SV.msg = ""; paint();
  let msg = "";
  try { await post("/api/sceptic/answer", {strategy, symbol, answer: choice, reason, about: (hist[hist.length - 1] || {}).id}); }
  catch (err){ msg = `Not saved: ${err.message}`; }
  SV.busy = false;
  if (SV.key !== key) return;
  SV.msg = msg;
  if (!msg){ SV.over = ""; SV.reason = ""; }
  await svLoad();                              // also after a refusal: another review may have come in
}

document.addEventListener("click", e => {
  const t = e.target.closest("#sceptcard button");
  if (!t || SV.busy) return;
  const d = t.dataset;
  if (d.svans) return void svAnswer(d.svans, "");
  if (d.svsubmit) return void svAnswer(d.svsubmit, SV.reason);
  if (d.svover) Object.assign(SV, {over: d.svover, reason: "", msg: ""});
  else if (d.svcancel) Object.assign(SV, {over: "", reason: ""});
  else if (d.svall) SV.all = !SV.all;
  else return;
  paint();
});
document.addEventListener("input", e => {
  if (!e.target.closest("[data-svreason]")) return;
  SV.reason = e.target.value;
  const b = document.querySelector("#sceptcard [data-svsubmit]");
  if (b) b.disabled = SV.reason.trim().length < 3;
  strategyTyped();
});
