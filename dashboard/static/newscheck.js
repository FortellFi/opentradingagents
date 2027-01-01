/** The optional news check, on the pages.
 *
 *  A strategy whose strategy.md has `news_check: true` is held between backtest and paper, and
 *  between paper and live, until the news has been looked at. The core does all the deciding; this
 *  file only draws where each market stands and sends the user's own answer. Headlines, reasons and
 *  titles come from strangers, so everything here is escaped with the page's own esc(), and a link
 *  is kept only when its address parses as http or https.
 *
 *  Each market's status object (from /api/stages, in `stage.news`) is:
 *    {strategy, symbol, step, ok, state, says, decide, check}
 *  where state is one of off | needed | clear | go | wait | rejected | waiting_user, and check is
 *  null or {at, result, decision, by, reason, found, sources, recheck_at, source, id}. */
import {esc, isNum, PART_SEP} from "./util.js";
import {assetMark} from "./assetmark.js";
import {getJSON, post, setPane, writeHash} from "./app.js";
import {D, agentOf, deskLoad} from "./desk.js";
import {S, ago, idOf, paint} from "./state.js";
import {STRAT, stratOpen} from "./strategy.js";
import {alertOnce} from "./alerts.js";

/* busy: the market whose answer is in flight; err: the last refusal, shown by its market; held: the
   "what it would have done since" rows, fetched only on demand; heldBusy: the one being fetched. */
export const NEWS = {busy: "", err: null, held: {}, heldBusy: "", filings: {}, filBusy: ""};
const nkey = (strategy, symbol, step) => `${strategy}|${symbol}|${step}`;

/* The states that ask for something, most urgent first. A clear or go check asks for nothing. */
const MATTER = {waiting_user: 4, needed: 3, wait: 2, rejected: 1};
const ORDER = {waiting_user: 5, needed: 4, wait: 3, rejected: 2, clear: 1, go: 1};

export const newsRows = s => (s && s.news) || [];

/* The most urgent market that needs something, and how many markets need something. */
export function newsTop(s){
  const m = newsRows(s).filter(r => MATTER[r.state]);
  if (!m.length) return null;
  m.sort((a, b) => (MATTER[b.state] - MATTER[a.state]) || String(a.symbol).localeCompare(String(b.symbol)));
  return {top: m[0], n: m.length};
}

/* How many checks, across every strategy, are waiting on the user right now. Folded into the
   dashboard's "waiting for you" count. */
export function newsWaitingCount(){
  return (D.stages || []).reduce((n, s) =>
    n + newsRows(s).filter(r => r.state === "waiting_user").length, 0);
}

/* ── the desk card: one short line, only when it matters ── */
const NC_ICON = '<svg viewBox="0 0 14 14" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><rect x="2" y="2.5" width="10" height="9" rx="1.3"/><path d="M4.2 5.2h5.6M4.2 7.2h5.6M4.2 9.2h3.3"/></svg>';
const CARD_WORD = {waiting_user: "News found: your answer needed", needed: "Needs a news check",
                   rejected: "Held back over the news"};
const CARD_TONE = {waiting_user: "warn", needed: "accent", wait: "mut", rejected: "down"};

export function newsCardLine(s){
  if (!s || !s.news_check) return "";   // no news check: the card looks exactly as it does today
  const picked = newsTop(s);
  if (!picked) return "";
  const r = picked.top, tone = CARD_TONE[r.state] || "mut";
  const word = r.state === "wait" ? `Waiting on news, looks again ${whenAgain(r.check)}` : CARD_WORD[r.state];
  const more = picked.n > 1 ? ` <span class="nc-n">+${picked.n - 1}</span>` : "";
  const tip = `${r.symbol}, ${r.step === "live" ? "before live" : "before paper"}: ${r.says || word}`;
  // Only the one that needs the user's answer keeps a filled box. The rest are one quiet line, so a
  // desk of cards does not read as a wall of coloured boxes.
  const cls = r.state === "waiting_user" ? `nc-card nc-${tone} nc-strong` : `nc-line nc-${tone}`;
  return `<div class="${cls}" title="${esc(tip)}">${NC_ICON}<span>${esc(word)}</span>${more}</div>`;
}

function whenAgain(check){
  const ts = check && isNum(check.recheck_at) ? check.recheck_at * 1000 : 0;
  if (!ts) return "later";
  const mins = Math.round((ts - Date.now()) / 60000);
  if (mins <= 0) return "soon";
  if (mins < 60) return `in ${mins} min${mins === 1 ? "" : "s"}`;
  const h = Math.round(mins / 60);
  if (h < 24) return `in ${h} hr${h === 1 ? "" : "s"}`;
  const d = Math.round(h / 24);
  return `in ${d} day${d === 1 ? "" : "s"}`;
}

/* ── the strategy page card ── */
const stepWord = step => step === "live" ? "before live" : "before paper";
const STATE_PILL = {needed: ["Needs a check", "accent"], waiting_user: ["Your answer needed", "warn"],
                    wait: ["Waiting", "mut"], rejected: ["Held back", "down"],
                    clear: ["Clear", "up"], go: ["Cleared", "up"]};
function statePill(state){
  const p = STATE_PILL[state];
  return p ? `<span class="rpill nc-pill nc-${p[1]}">${esc(p[0])}</span>` : "";
}

/* Only an http or https address becomes a link; anything else (javascript:, data:, a bare word) is
   shown as plain text, never as a clickable or raw href. */
function webURL(url){
  const s = String(url == null ? "" : url).trim();
  return /^https?:\/\/\S+$/i.test(s) ? s : null;
}
function hostOf(url){ try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e){ return ""; } }
function sourceHTML(src){
  const url = webURL(src && src.url), title = esc((src && src.title) || "source");
  const date = src && src.published ? esc(src.published) : "";
  const meta = [url ? esc(hostOf(url)) : "", date].filter(Boolean).join(PART_SEP);
  const metaHTML = meta ? `<span class="nc-srcm">${meta}</span>` : "";
  return url
    ? `<li class="nc-src"><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${title}</a>${metaHTML}</li>`
    : `<li class="nc-src"><span class="nc-noln">${title}</span>${metaHTML}</li>`;
}
/* The two-source rule, on a concern recorded while it was on: how many independent sources counted,
   which sites, and why the others did not. The server looks only at where a source is, never at what
   it says. Addresses and names are strangers' text, so all of it is escaped. */
export function confirmBlock(check){
  const c = check && check.confirm;
  if (!c) return "";
  const line = c.confirmed
    ? ((c.official || []).length ? `Confirmed by an official source (${esc(c.official[0])})` : `Confirmed by ${esc(c.independent)} independent sources`)
    : `Not confirmed: ${esc(c.independent)} of ${esc(c.needed)} independent sources`;
  const not = (c.not_counted || []).map(n => `<p>${esc(hostOf(n.url) || n.url || "A source")} does not count: ${esc(n.why || "")}.</p>`).join("");
  return `<div class="nc-confirm ${c.confirmed ? "ok" : "no"}"><p><b>${line}</b></p>
    ${(c.sites || []).length ? `<p>Counted: ${c.sites.map(esc).join(", ")}.</p>` : ""}${not}
    ${!c.confirmed && c.missing ? `<p>Missing: ${esc(c.missing)}.</p>` : ""}</div>`;
}
function whoLine(check){
  const who = check.by === "user" ? "You" : esc(agentOf(check.source).name);
  const dec = {go: "chose to go on", wait: "chose to wait", reject: "held it back",
               recheck: "asked for a fresh check"}[check.decision] || esc(check.decision || "");
  const when = isNum(check.at) ? ago(check.at * 1000) : "";
  const via = check.by === "user" && check.via ? ` passed on by ${esc(agentOf(check.via).name)}` : "";
  return `<p class="nc-who">${who} ${dec}${via}${when ? `${PART_SEP}${esc(when)}` : ""}</p>`;
}

/* One market and step, with its plain-words state, the agent's reason, the headlines, who decided,
   and the buttons the state allows. Also the content shown instead of a raw error when a click to
   run on paper or to switch trading on is held by the news check (its 409 carries this status). */
/* The status line with its reason taken off the end: `says` already ends with the reason for a go,
   wait or reject, and the reason is shown once on its own below. */
function saysPlain(r){
  // how well it is confirmed has its own block below, so that sentence is taken off too
  const says = (r.says || "").replace(r.confirmed === false ? / Not confirmed: [^.]*\.$/ : "", ""), reason = (r.check && r.check.reason) || "";
  return reason && says.endsWith(reason) ? says.slice(0, -reason.length).trim() : says;
}

export function newsRowCard(r){
  if (!r || r.state === "off") return "";
  const {strategy, symbol, step, state} = r, check = r.check || null;
  const key = nkey(strategy, symbol, step), busy = NEWS.busy === key, paper = step === "paper";
  const id = check && check.id ? check.id : "";
  const btn = (ans, label, extra) =>
    `<button class="dbtn${extra || ""}" type="button"${busy ? " disabled" : ""}`
    + ` data-newsans="${esc(strategy)}|${esc(symbol)}|${esc(step)}|${ans}" data-newsid="${esc(id)}"`
    + `${paper && ans === "go" ? ' data-newsstart="1"' : ""}>${esc(label)}</button>`;
  // Every button says what it does. On the live step nothing starts trading: "go" only opens the step.
  const goPrimary = paper ? "Continue to paper" : "Open the live step";   // waiting_user
  const goQuiet = paper ? "Start paper without a check" : "Open it without a check";   // needed
  const goAnyway = paper ? "Start paper anyway" : "Open it anyway";   // wait / rejected
  let ask = "", acts = "";
  if (state === "waiting_user")
    acts = btn("go", goPrimary) + btn("reject", "Reject") + btn("recheck", "Check again");
  else if (state === "needed"){
    // No raw command: a plain sentence the user copies and sends to their agent.
    const msg = `Check the news for ${strategy} on ${symbol} ${stepWord(step)}.`;
    ask = `<div class="nc-ask"><span>Ask your agent to look at the news. Copy this and send it:</span>
      <div class="nc-cmd"><code>${esc(msg)}</code><button class="dbtn nc-copy" type="button" data-copy="${esc(msg)}" aria-label="Copy the message">Copy</button></div></div>`;
    acts = btn("go", goQuiet, " nc-quiet");
  }
  else if (state === "wait" || state === "rejected") acts = btn("go", goAnyway) + btn("recheck", "Check again");
  const liveNote = (!paper && MATTER[state])
    ? `<p class="nc-note dnote">This only opens the live step. It does not switch trading on.</p>` : "";
  // The agent's finding, once: their own reason, or (after the user answered, when reason is empty)
  // the finding kept in `found`, so the headlines stay explained.
  const explain = check ? (check.reason || check.found || "") : "";
  const reason = explain ? `<p class="nc-reason">${esc(explain)}</p>` : "";
  const srcs = check && (check.sources || []).length
    ? `<ul class="nc-srcs">${check.sources.map(sourceHTML).join("")}</ul>` : "";
  const confirm = confirmBlock(check);
  const who = check && check.decision ? whoLine(check) : "";
  const held = (state === "wait" || state === "rejected") ? heldToggle(strategy, symbol, step, key) : "";
  const filings = filToggle(symbol, key);
  const err = NEWS.err && NEWS.err.key === key ? `<div class="nc-err" role="alert">${esc(NEWS.err.msg)}</div>` : "";
  return `<div class="nc-row" data-newsrow="${esc(key)}">
    <div class="nc-rh"><span class="nc-mkt">${assetMark(symbol)}${esc(symbol)}</span><span class="nc-step">${esc(stepWord(step))}</span>${statePill(state)}</div>
    <p class="nc-says">${esc(saysPlain(r))}</p>
    ${reason}${srcs}${confirm}${who}${ask}${liveNote}
    ${acts ? `<div class="nc-acts${state === "needed" ? " nc-acts-own" : ""}">${acts}</div>` : ""}
    <div class="nc-tools">${held}${filings}</div>${err}</div>`;
}

/* Recent SEC filings for this market, from SEC EDGAR, loaded only on this click (never on a poll).
   Filings are data: every field is escaped and only an http(s) link is kept. Shown as a quiet
   disclosure, so the agent and the user can see the scheduled or material events behind a check. */
/* One filing's time, read once as "22 Dec 2026, 21:05 UTC" (or just the day when there is no
   acceptance time), from the SEC's acceptance timestamp or the filing date. */
const NC_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function filingWhen(f){
  const iso = String((f && (f.accepted_utc || f.filed)) || "");
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/);
  if (!m) return esc(iso);
  const day = `${parseInt(m[3], 10)} ${NC_MON[parseInt(m[2], 10) - 1] || m[2]} ${m[1]}`;
  return m[4] != null ? `${day}, ${m[4]}:${m[5]} UTC` : day;
}

function filToggle(symbol, key){
  const row = NEWS.filings[key];
  if (NEWS.filBusy === key) return `<div class="nc-held dnote">Reading SEC EDGAR…</div>`;
  if (!row) return `<button class="nc-held-b" type="button" data-newsfilings="${esc(symbol)}" data-fkey="${esc(key)}">Recent SEC filings</button>`;
  if (row.error) return `<div class="nc-held nc-err">Could not read SEC EDGAR: ${esc(row.error)}</div>`;
  if (row.on === false || row.ready === false || row.matched === false || !(row.filings || []).length)
    return `<div class="nc-held dnote">${esc(row.says || "No filings to show.")}</div>`;
  const items = row.filings.slice(0, 6).map(f => {
    const url = webURL(f.url), title = esc(f.form) + PART_SEP + esc(f.meaning || "");
    const when = filingWhen(f);
    const head = url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${title}</a>` : `<span class="nc-noln">${title}</span>`;
    return `<li class="nc-src">${head}<span class="nc-srcm">${when}</span></li>`;
  }).join("");
  return `<div class="nc-filings"><p class="nc-fil-h">Recent SEC filings${row.company ? PART_SEP + esc(row.company) : ""}
      <span class="dnote">your agent decides; nothing is blocked by a filing</span></p>
    <ul class="nc-srcs">${items}</ul></div>`;
}

function heldToggle(strategy, symbol, step, key){
  const row = NEWS.held[key];
  if (NEWS.heldBusy === key) return `<div class="nc-held dnote">Working it out…</div>`;
  if (!row) return `<button class="nc-held-b" type="button" data-newsheld="${esc(strategy)}|${esc(symbol)}|${esc(step)}">What it would have done since</button>`;
  if (row.error) return `<div class="nc-held nc-err">Could not read it: ${esc(row.error)}</div>`;
  if (row.none) return `<div class="nc-held dnote">Nothing to compare yet.</div>`;
  const nums = isNum(row.return_pct)
    ? `, ${row.trades} trade${row.trades === 1 ? "" : "s"} over ${row.days} day${row.days === 1 ? "" : "s"}` : "";
  return `<div class="nc-held">${esc(nums ? String(row.says || "").replace(/\.$/, "") : row.says || "")}${esc(nums)}</div>`;
}

/* The whole "News check" card for a strategy's own page, one block per market that matters, most
   urgent first. Empty when the strategy has no news check or nothing to show. */
/* The subtitle follows the strategy's own setting: which steps the check guards, and who answers a
   concern when that is the user. */
function detailNote(conf){
  const before = (conf && conf.before) || [];
  const steps = before.filter(x => x === "paper" || x === "live").map(x => `before ${x}`);
  const when = steps.length ? steps.join(" and ") : "on this strategy";
  // before live the answer is always the user's; before paper it is only when the strategy says so
  const youDecide = conf && conf.decide === "user" ? ". You answer a concern."
    : before.includes("live") ? ". Before live, you answer a concern." : "";
  return `looked at ${when}${youDecide}`;
}

export function newsDetailCard(s){
  if (!s || !s.news_check) return "";
  const rows = newsRows(s).filter(r => r.state !== "off");
  if (!rows.length) return "";
  rows.sort((a, b) => (ORDER[b.state] || 0) - (ORDER[a.state] || 0) || String(a.symbol).localeCompare(String(b.symbol)));
  return `<section class="dcard nc-detail" id="newscard"><div class="dhead"><h2>News check</h2>
      <span class="dnote">${esc(detailNote(s.news_check))}</span></div>
    <div class="dbody">${rows.map(newsRowCard).join("")}</div></section>`;
}

/* ── the activity line (the timeline and the agents feed read this) ── */
export function newsActivityLine(e){
  // the strategy and market are shown in the row's own sub-line, so the sentence leaves them out
  if (e.event === "news_answer"){
    const d = {go: "go on", reject: "hold it back", recheck: "look again"}[e.decision] || esc(e.decision || "");
    const by = e.said ? ` (passed on by ${esc(agentOf(e.source).name)})` : "";
    return `You answered the news check: ${d}${by}`;
  }
  const who = esc(agentOf(e.source).name), where = e.step === "live" ? "before live" : "before paper";
  const what = e.result === "clear" ? "nothing in the way"
    : e.decision === "reject" ? "found news and held it back"
    : e.decision === "wait" ? "found news and chose to wait"
    : e.decision === "go" ? "found news and chose to go on"
    : "found news, waiting for you";
  return `${who} checked the news ${where}: ${what}`;
}

/* ── keep an open page current ──
   D.stages is loaded when the desk opens and after clicks, not when an agent records a check from the
   command line. The server watches the news file and pushes a fresh snapshot; here we read that
   snapshot's journal, and when a news_check or news_answer newer than the last one seen arrives, we
   re-load the desk once. That refreshes the stages, the waiting count and the one-time alert, from any
   view, even when the desk was never opened in this tab. */
let lastNewsAt = -1;
export function newsOnState(d){
  const j = (d && d.trading && d.trading.journal) || [];
  let max = 0;
  for (const e of j)
    if ((e.event === "news_check" || e.event === "news_answer") && isNum(e.at) && e.at > max) max = e.at;
  if (lastNewsAt < 0){ lastNewsAt = max; return; }   // first snapshot: the desk's own first load covers it
  if (max > lastNewsAt){ lastNewsAt = max; deskLoad(); }   // a new check or answer: refresh stages + alert
}

/* ── a desktop alert, once, when a check starts waiting for the user ── */
export function newsAlerts(){
  for (const s of (D.stages || [])){
    for (const r of newsRows(s)){
      if (r.state !== "waiting_user" || !r.check) continue;
      const key = `news|${r.strategy}|${r.symbol}|${r.step}|${r.check.id || r.check.at || ""}`;
      alertOnce(key, `News check, ${r.symbol}`,
        `${r.strategy} needs your answer before ${r.step === "live" ? "going live" : "paper"}.`,
        key, idOf(r.strategy, r.symbol));
    }
  }
}

/* ── actions ── */
async function refresh(strategy){
  await deskLoad();                 // refreshes stage.news, the waiting count and the desk
  if (STRAT.name === strategy) paint();   // the strategy page reads stage.news too
}
export async function newsAnswer(strategy, symbol, step, answer, checkId, start){
  const key = nkey(strategy, symbol, step);
  NEWS.busy = key; NEWS.err = null; paint();
  try {
    await post("/api/news-check/answer",
      {strategy, symbol, step, answer, check: checkId || null, ...(start ? {start: true} : {})});
    NEWS.busy = "";
    await refresh(strategy);
  } catch (e){
    NEWS.busy = "";
    // a stale check: the server answers 409 with the fresh status. Show the new content and the
    // message; never resend on the user's behalf.
    NEWS.err = {key, msg: e.message};
    // the answer is saved, and the sceptic check holds the start that was asked for with it
    if (e.data && (e.data.news_hold || e.data.sceptic_hold)) await refresh(strategy); else paint();
  }
}
export async function newsHeld(strategy, symbol, step){
  const key = nkey(strategy, symbol, step);
  NEWS.heldBusy = key; paint();
  try {
    const j = await getJSON("/api/news-checks");   // reads prices: fetched only on this click
    const row = (j.held_back || []).find(r => r.strategy === strategy
      && String(r.symbol || "").toUpperCase() === String(symbol).toUpperCase() && r.step === step);
    NEWS.held[key] = row || {none: true};
  } catch (e){ NEWS.held[key] = {error: e.message}; }
  NEWS.heldBusy = ""; paint();
}

export async function newsFilings(symbol, key){
  NEWS.filBusy = key; paint();
  try {
    // POST through the page token: a filing lookup makes an outside request, so it must not be
    // reachable by a plain GET from another web page.
    NEWS.filings[key] = await post("/api/filings", {symbol, days: 14});
  } catch (e){ NEWS.filings[key] = {error: e.message}; }
  NEWS.filBusy = ""; paint();
}

/* A click to run on paper or to switch trading on was held by the news check. Take the user to the
   strategy's own News check card (the full content) rather than showing a raw error. */
export function goToNewsHold(err){
  const st = (err && err.data && err.data.status) || {};
  if (!st.strategy) return;
  // the card already says why and what to do, so this only says what did not happen
  NEWS.err = {key: nkey(st.strategy, st.symbol, st.step),
    msg: st.step === "live" ? "Live was not switched on. The news check comes first." : "Paper was not started. The news check comes first."};
  S.view = "strategy"; stratOpen(st.strategy, st.symbol); setPane("list"); writeHash(); paint();
  setTimeout(() => {
    const el = document.getElementById("newscard");
    if (el){ el.scrollIntoView({block: "center", behavior: "smooth"}); el.classList.add("nc-flash");
      setTimeout(() => el.classList.remove("nc-flash"), 1600); }
  }, 80);
}

document.addEventListener("click", e => {
  const a = e.target.closest("[data-newsans]");
  if (a){ const [strategy, symbol, step, answer] = a.dataset.newsans.split("|");
    newsAnswer(strategy, symbol, step, answer, a.dataset.newsid || null, a.dataset.newsstart === "1"); return; }
  const h = e.target.closest("[data-newsheld]");
  if (h){ const [strategy, symbol, step] = h.dataset.newsheld.split("|"); newsHeld(strategy, symbol, step); }
  const f = e.target.closest("[data-newsfilings]");
  if (f){ newsFilings(f.dataset.newsfilings, f.dataset.fkey); }
});
