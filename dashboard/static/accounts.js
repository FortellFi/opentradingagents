/** Accounts on a connection: which one the Desk shows, the card when one ends, and the choice to
 *  start on the next one. The data is trading.accounts from /api/state (dashboard/accounts.py):
 *  a short local key and label per account, never the venue's own id.
 *
 *  The account menu sits next to the venue menu. "current" (the default) shows each connection's
 *  account now; an ended account is read only; "All accounts" may add up P&L but never joins
 *  floors, room or equity into one line. Starting on a new account is the user's choice, made in
 *  the dialog here, with its own loss floor and nothing preselected. */
import {esc, isNum, friendlyError, PART_SEP} from "./util.js";
import {S, remoteCan, remoteWhy, fmtDT, fmtUsd, fmtUsdS, render} from "./state.js";
import {post, writeHash} from "./app.js";
import {detailsNotice} from "./details.js";
import {loadState} from "./live.js";

const AC_PAGES = ["overview", "positions", "activity", "whatif"];   // the pages that carry the Account menu
// `lookback` is the account key being looked back at: it forces the ended, read-only view (name,
// Ended tag, dates, start and final value, result, trades, chart, positions) even when that
// account is still the connection's only, current one, and it is cleared by "Back to now".
const AC = {scope: "current", menu: false, dlg: null, floor: {}, pick: {}, ans: {}, busy: false, err: null, lookback: null, done: null, _doneT: 0,
            key: null,    // the account the open window shows: every choice made in it is sent with this key
            typed: {}};   // per connection, the account its floor, picks and answers were given for
try { const s = localStorage.getItem("desk.acct"); if (s) AC.scope = s; } catch (e) { /* no store */ }

const AC_CHEV = '<svg class="tsel-chev" viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
const AC_MARK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><rect x="3.5" y="6" width="17" height="12" rx="2.4"/><path d="M3.5 10h17"/></svg>';

function acData(){ return ((S.data && S.data.trading) || {}).accounts || {accounts: [], connections: {}}; }
function acList(){ return acData().accounts || []; }
function acConns(){ return acData().connections || {}; }
function acByKey(k){ return acList().find(a => a.key === k) || null; }
function acDay(sec){ if (!isNum(sec)) return ""; const d = new Date(sec * 1000); return d.toLocaleDateString("en-GB", {day: "numeric", month: "short"}); }
function acResult(a){ return isNum(a.result_usd) ? a.result_usd : (a.trades ? a.trades_pnl : null); }

/** The scope in force, normalised: a key that no longer exists falls back to the current view. */
export function acctScope(){
  if (AC.scope !== "current" && AC.scope !== "all" && !acByKey(AC.scope)) AC.scope = "current";
  return AC.scope;
}
export function acctParam(){ return encodeURIComponent(acctScope()); }
/** What the Desk needs about the account a connection trades now: held (a new one waiting for your
 *  OK), its own start balance and its own loss floor. */
export function acctOf(name){
  const c = acConns()[name] || {}, a = acByKey(c.current) || {};
  return {held: !!(c.hold && c.hold.kind === "changed"), start: a.start_equity, floor: a.floor_usd, key: c.current || null, label: a.label || null};
}
/** Whether the Desk is showing the accounts trading now (the normal view). */
export function acctIsCurrent(){ return acctScope() === "current"; }

function acCurrentKeys(){ return new Set(Object.values(acConns()).map(c => c.current).filter(Boolean)); }
function acKeep(row, keys, scope){
  if (!row || !row.connection) return true;            // not about an account
  if (scope === "all") return true;
  if (!row.account) return scope === "current" && !(acConns()[row.connection] || {}).current;
  return keys.has(row.account);
}
let acCache = {src: null, scope: null, out: null};
/** The same account view as acctTrading, on any page (the Now panel follows the view the pages use). */
export function acctScoped(t){
  const scope = acctScope();
  if (scope === "all" || !t || !(acList().length > 1)) return t;
  const keys = scope === "current" ? acCurrentKeys() : new Set([scope]);
  return {...t, journal: (t.journal || []).filter(r => acKeep(r, keys, scope)),
          positions: (t.positions || []).filter(r => acKeep(r, keys, scope))};
}
/** The trading snapshot as the chosen account view sees it: its journal and positions only. */
export function acctTrading(t){
  if (!AC_PAGES.includes(S.view)) return t;   // the menu is on these pages only
  const scope = acctScope();
  if (scope === "all" || !t || !(acList().length > 1)) return t;
  if (acCache.src === t && acCache.scope === scope) return acCache.out;
  const keys = scope === "current" ? acCurrentKeys() : new Set([scope]);
  const out = {...t, journal: (t.journal || []).filter(r => acKeep(r, keys, scope)),
               positions: (t.positions || []).filter(r => acKeep(r, keys, scope))};
  acCache = {src: t, scope, out};
  return out;
}

/* ── the account menu, next to the venue menu ─────────────────────────── */
// a short second line to tell two accounts apart: two connections of one venue can each
// label their account "Account 1", so the connection's own name, and its size when known, disambiguate.
function acSize(a){ const v = isNum(a.last_equity) ? a.last_equity : isNum(a.start_equity) ? a.start_equity : null; return isNum(v) ? fmtUsd(v) : ""; }
function acMenuItems(names){
  const all = acList().filter(a => !names || names.includes(a.connection));
  const cur = all.filter(a => a.current);
  const items = [{key: "current", label: cur.length === 1 ? cur[0].label : "Accounts trading now", tag: "Now", tagCls: "gv-connected"}];
  // more than one account trades now (two connections of one venue): list each so the user can narrow
  // to just one, each with the connection name (and size) to tell two same-named accounts apart
  if (cur.length > 1) cur.slice().sort((x, y) => String(x.connection).localeCompare(String(y.connection)))
    .forEach(a => { const sz = acSize(a);
      items.push({key: a.key, label: a.label, sub: `${a.connection}${sz ? ", " + sz : ""}`, tag: "Now", tagCls: "gv-connected"}); });
  all.filter(a => !a.current).sort((x, y) => (y.ended_at || 0) - (x.ended_at || 0)).forEach(a => {
    const r = acResult(a);
    const when = a.legacy ? "Before accounts were kept" : a.state === "ended" ? `Ended ${acDay(a.ended_at)}` : "Not read";
    items.push({key: a.key, label: a.label, sub: `${a.connection}, ${when}${isNum(r) ? ", " + fmtUsdS(r) : ""}`, tag: a.state === "ended" ? "Ended" : "", tagCls: ""});
  });
  items.push({key: "all", label: "All accounts"});
  return items;
}
/** The account menu. Hidden while there is only one account: nothing to choose between. */
/** A clear "Back to now" button, shown whenever an ended account is being looked at (single
 *  account or many), so there is always a way out of the read-only view. */
function acBackBtn(){
  const v = acctViewed();
  if (!v) return "";
  return `<button type="button" class="gv-back ac-back" data-acbacknow title="Return to the account trading now">`
    + `<span class="ac-back-ar" aria-hidden="true">\u2039</span>Back to now</button>`;
}
export function acctBar(names){
  const back = acBackBtn();
  const n = acList().filter(a => !names || names.includes(a.connection)).length;
  if (n < 2) return back;   // one account: no menu to choose from, but keep the way back
  const items = acMenuItems(names), scope = acctScope();
  const cur = items.find(i => i.key === scope) || items[0];
  const item = i => `<button class="gv-item${i.key === scope ? " on" : ""}" role="option" aria-selected="${i.key === scope}" data-acscope="${esc(i.key)}">
      <span class="gv-pmk">${AC_MARK}</span><span class="gv-nm">${esc(i.label)}${i.sub ? `<small class="gv-sub">${esc(i.sub)}</small>` : ""}</span>${i.tag ? `<span class="gv-tag ${i.tagCls}">${esc(i.tag)}</span>` : ""}</button>`;
  return `${back}<div class="gv ac-menu${AC.menu ? " open" : ""}">
    <button class="gv-cur" data-acmenu aria-haspopup="listbox" aria-expanded="${AC.menu}" title="Show one account, an ended one, or all of them"><span class="gv-k">Account</span><span class="gv-nm">${esc(cur.label)}</span>${AC_CHEV}</button>
    <div class="gv-menu" role="listbox"${AC.menu ? "" : " hidden"}>${items.map(item).join("")}</div></div>`;
}

/* ── the notice, pinned at the bottom of the sidebar (a slim bar on narrow screens) ── */
const AC_WARN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><rect x="3.5" y="6" width="17" height="12" rx="2.4"/><path d="M3.5 10h17"/></svg>';
/** Every connection waiting for the user, as small notices: {name, kind, title, value, tone, line, btn, open, back}. */
function acNotices(){
  const cs = acConns(), out = [];
  const asks = n => (((S.data && S.data.trading) || {}).positions || []).filter(p => p.connection === n && p.account_ask).length;
  Object.keys(cs).filter(n => cs[n].hold).forEach(n => {
    const h = cs[n].hold, from = acByKey(h.from) || {}, to = h.to && h.to !== h.from ? acByKey(h.to) : null, r = acResult(from);
    const q = asks(n), qline = q ? `Stop all skips ${q} trade${q === 1 ? "" : "s"}` : "";
    if (h.kind === "balance") out.push({name: n, kind: "balance", label: "Balance", verb: "rose", value: h.rise, tone: "",
      line: `${from.label || n} not profit yet`, btn: "Check it", hover: `The balance of ${from.label || n} on ${n} rose with nothing open`});
    // A new account is already started at the venue: what is LEFT is to set it up. The old
    // account's result is a quiet second line (prev) with Look back, not the headline.
    else if (to) out.push({name: n, kind: "changed", head: `${to.label} is ready`, label: to.label,
      line: "Choose what trades on it", line2: qline, btn: `Set up ${to.label}`, to: to.label,
      prev: from.key ? {label: from.label || "The old account", value: r, tone: acTone(r), key: from.key} : null,
      hover: `${to.label} on ${n} is ready. Choose what trades on it. ${from.label || "The old account"} ended${from.reason ? ": " + from.reason : ""}.`});
    else out.push({name: n, kind: "ended", label: from.label || "Account", verb: "ended", value: r, tone: acTone(r),
      line: "Waiting for a new account", line2: qline, btn: "", back: from.key,
      hover: `${from.label} on ${n} ended${from.reason ? ": " + from.reason : ""}. Nothing new opens on it.`});
  });
  if (!remoteCan("full")) out.forEach(x => { x.btn = ""; });   // a remote link that may not choose gets Details only
  return out;
}
function acNoticeHTML(list, narrow){
  const bad = acData().unreadable;
  if (bad) return `<div class="ac-note bad" role="alert" title="${esc(bad)}"><div class="ac-nr"><span class="ac-nic">${AC_WARN}</span><b class="ac-nn"><span class="ac-nl">Account record unreadable</span></b></div>
      <div class="ac-nm">Nothing new opens</div></div>`;
  if (!list.length) return "";
  if (list.length > 1) return `<div class="ac-note"><div class="ac-nr"><span class="ac-nic">${AC_WARN}</span><b class="ac-nn"><span class="ac-nl">${list.length} accounts need you</span></b></div>
      <button type="button" class="btn sm primary ac-nbtn" data-acopen="__list">Open</button></div>`;
  const x = list[0];
  // the headline: a plain title (changed uses `head`, e.g. "Account 2 is ready"); otherwise the
  // account label and what it did, with the result beside it
  const val = isNum(x.value) ? `<span class="ac-nv ${x.tone}">${esc(x.kind === "balance" ? "+" + fmtUsd(x.value) : fmtUsdS(x.value))}</span>` : "";
  // the headline: a plain title for the changed case (x.head), else the label and what it did
  const headInner = x.head ? `<span class="ac-nl">${esc(x.head)}</span>` : `<span class="ac-nl">${esc(x.label)}</span>${x.verb ? "&nbsp;" + esc(x.verb) : ""}`;
  if (narrow) return `<div class="ac-note ac-bar" title="${esc(x.hover)}"><span class="ac-nic">${AC_WARN}</span>
      <span class="ac-nn">${headInner}</span>${x.head ? "" : val}
      <button type="button" class="btn sm ${x.btn ? "primary" : ""} ac-nbtn" data-acopen="${esc(x.name)}">${x.btn ? esc(x.kind === "changed" ? "Set up" : x.btn) : "Details"}</button></div>`;
  // the old account's result as a quiet second line with Look back (changed only)
  const prev = x.prev ? `<div class="ac-prevline"><span class="ac-prevl"><span class="ac-nl">${esc(x.prev.label)}</span> ended</span>${isNum(x.prev.value) ? ` <b class="${x.prev.tone}">${esc(fmtUsdS(x.prev.value))}</b>` : ""}${x.prev.key ? ` <button type="button" class="ac-nlink sm" data-aclookback="${esc(x.prev.key)}">Look back</button>` : ""}</div>` : "";
  return `<div class="ac-note" title="${esc(x.hover)}"><div class="ac-nr"><span class="ac-nic">${AC_WARN}</span>
      <b class="ac-nn">${headInner}</b>${x.head ? "" : val}</div>
    <div class="ac-nm">${esc(x.line)}</div>${x.line2 ? `<div class="ac-nm">${esc(x.line2)}</div>` : ""}${prev}
    ${x.btn ? `<button type="button" class="btn sm primary ac-nbtn" data-acopen="${esc(x.name)}"><span class="ac-nl">${esc(x.btn)}</span></button>` : ""}
    <div class="ac-nlinks">${x.btn ? "" : `<button type="button" class="ac-nlink" data-acopen="${esc(x.name)}">Details</button>`}${x.back ? `<button type="button" class="ac-nlink" data-aclookback="${esc(x.back)}">Look back</button>` : ""}</div></div>`;
}
const AC_CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
/** The short confirmation shown after an account is set up: the floor that applies, how many Ask
 *  and Auto strategies are on, whether trading runs, and any that the venue refused (with the full
 *  text behind Details, never dropped). Dismissible; it clears itself unless something was refused. */
function acDoneHTML(d, narrow){
  const hasRefused = (d.refused || []).length > 0;
  const bits = [];
  // a stop VALUE (balance minus the floor), not the loss amount
  if (isNum(d.stop)) bits.push(`Stops at ${fmtUsd(d.stop)}`);
  else if (isNum(d.applied)) bits.push(`Floor ${fmtUsd(d.applied)}`);
  bits.push(d.auto || d.ask ? [d.auto ? `${d.auto} on Auto` : "", d.ask ? `${d.ask} on Ask` : ""].filter(Boolean).join(", ") : "Nothing trades yet");
  bits.push(d.running ? "Trading is running" : "Trading is stopped");
  const line = esc(bits.join(". ") + ".");
  const edge = hasRefused ? " ac-refused" : "";
  if (narrow) return `<div class="ac-note ac-done${edge}"><span class="ac-nic ${hasRefused ? "" : "ac-okic"}">${hasRefused ? AC_WARN : AC_CHECK}</span>
      <span class="ac-nn"><span class="ac-nl">${esc(d.label || "Account")} set up</span></span>
      <button type="button" class="btn sm ac-nbtn" data-acdonex>OK</button></div>`;
  const refused = (d.refused || []).map(r => {
    const who = `${r.strategy || ""}${r.symbol ? " " + r.symbol : ""}`.trim();
    const short = friendlyError(r.error || r);
    return detailsNotice(`${who ? who + ": " : ""}${short}`, String(r.error || ""), {tone: "warn", title: "Why it was refused"});
  }).join("");
  return `<div class="ac-note ac-done${edge}"><div class="ac-nr"><span class="ac-nic ${hasRefused ? "" : "ac-okic"}">${hasRefused ? AC_WARN : AC_CHECK}</span>
      <b class="ac-nn"><span class="ac-nl">${esc(d.label || "Account")} set up</span></b>
      <button type="button" class="ac-x ac-donex" data-acdonex aria-label="Dismiss">×</button></div>
    <div class="ac-nm">${line}</div>
    ${refused ? `<div class="ac-donerefused"><div class="ac-nm">These did not go live:</div>${refused}</div>` : ""}</div>`;
}
/** The one icon the closed sidebar shows for all of this: its colour says what kind, its label says it
 *  in words, a click opens the window (or the sidebar, for a card that has no window). */
function acRailHTML(list){
  const bad = acData().unreadable, refused = !!(AC.done && (AC.done.refused || []).length);
  if (!bad && !list.length && !AC.done) return "";
  const x = list[0], many = list.length > 1;
  const tone = bad ? "bad" : list.length || refused ? "warn" : "ok";
  const say = bad ? "Account record unreadable. Nothing new opens." : many ? `${list.length} accounts need you`
    : x ? `${x.head || `${x.label} ${x.verb}`}. ${x.line}` : refused ? `${AC.done.label || "The account"} is set up. Some strategies did not go live.` : `${AC.done.label || "The account"} is set up.`;
  const act = list.length && !bad ? `data-acopen="${esc(many ? "__list" : x.name)}"` : "data-acexpand";
  return `<button type="button" class="ac-rail ${tone}" ${act} title="${esc(say)}" aria-label="${esc(say)}">${AC_WARN}${many ? `<span class="ac-railn">${list.length}</span>` : ""}</button>`;
}
/** Paint the notice into the sidebar (#acSide) and the narrow-screen bar (#acTop). */
export function acctPaintSide(){
  const list = acNotices();
  const put = (id, html) => { const el = document.getElementById(id); if (!el || el._h === html) return; el.innerHTML = html; el._h = html; el.hidden = !html; };
  const done = AC.done ? acDoneHTML(AC.done, false) : "";
  const doneN = AC.done ? acDoneHTML(AC.done, true) : "";
  put("acSide", acRailHTML(list) + done + acNoticeHTML(list, false));
  put("acTop", doneN || acNoticeHTML(list, true));
  if (acMoved() && !AC.busy && !AC.told){ AC.told = true; acPaintDialog(); }   // an open window never goes on about an account that is gone
}
/** The key of the account a connection's notice is about: the new one waiting to start, else the ended one. */
function acKey(name){ const h = (acConns()[name] || {}).hold; return h ? h.to || h.from || null : null; }
/** Whether the open window shows another account than the one its connection is on now. */
function acMoved(){ return !!AC.dlg && AC.dlg !== "__list" && !!acKey(AC.dlg) && acKey(AC.dlg) !== AC.key; }
/** The short summary at the top of the window: what ended, when and why, what started, what waits. */
function acSummary(name){
  const h = (acConns()[name] || {}).hold || {}, from = acByKey(h.from) || {}, to = h.to && h.to !== h.from ? acByKey(h.to) : null, r = acResult(from);
  if (h.kind === "balance") return `<ul class="ac-sum"><li><b>${esc(name)}</b>, ${esc(from.label || "")}</li>
      <li>Balance ${esc(fmtUsd(h.before))} to ${esc(fmtUsd(h.after))}, nothing open, no trade booked</li>
      <li>A top-up or a reset is not profit. Nothing new opens until you choose.</li></ul>`;
  return `<ul class="ac-sum"><li><b>${esc(name)}</b>${PART_SEP}${esc(from.label || "Account")} ended ${esc(acDay(from.ended_at))}${from.reason ? PART_SEP + esc(from.reason) : ""}${isNum(r) ? `${PART_SEP}<b class="${acTone(r)}">${esc(fmtUsdS(r))}</b>` : ""}${from.result ? PART_SEP + esc(from.result) : ""}</li>
      ${to ? `<li>${esc(to.label)} started${isNum(to.size_usd) ? `${PART_SEP}size ${esc(fmtUsd(to.size_usd, 0))}` : ""}${isNum(to.last_equity) ? `${PART_SEP}balance ${esc(fmtUsd(to.last_equity))}` : ""}</li>
      <li>Nothing trades on it until you set its loss floor and choose its strategies.</li>`
      : `<li>Waiting for a new account. Nothing new opens; closing and stops still work.</li>
      ${!remoteCan("full") ? "" : `<li>Marked ended by mistake? <b>It has not ended</b> asks the venue again and undoes it if the venue says it is active. The loss count and limits stay as they are, and its strategies stay off.</li>`}`}</ul>${to ? "" : acHeldNote(name)}`;
}
/** Trades held for your answer on this connection, and that Stop all trading leaves them open. */
function acHeldNote(name){
  const asks = acAsks(name);
  return asks.length ? `<p class="ac-warn"><b>Stop all trading does not close ${asks.map(p => `the ${esc(p.side || "")} ${esc(p.symbol || "")}`).join(", ")}.</b> The app cannot tell if ${asks.length === 1 ? "this trade is" : "these trades are"} its own. Close ${asks.length === 1 ? "it" : "them"} on the exchange.</p>` : "";
}

/* ── what the existing account card and chart need in an account view ───── */
/** The ended (or no longer read) account being looked back at, or null in the normal view. When
 *  "Look back" set a lookback key, that account is shown even if it is still the connection's
 *  current one (the single-account case, where the menu is hidden). */
export function acctViewed(){
  if (!AC_PAGES.includes(S.view)) return null;
  if (AC.lookback){ const la = acByKey(AC.lookback); if (la) return la; }
  const a = acByKey(acctScope());
  return a && !a.current ? a : null;
}
/** Take the user to the Overview, looking back at an ended account: its filter, its read-only
 *  view, and a "Back to now" button. Works whether or not the account menu is shown. */
export function acctLookBack(key){
  if (!key) return;
  AC.lookback = key; AC.scope = key; AC.menu = false; AC.dlg = null;
  acPaintDialog();
  try { localStorage.setItem("desk.acct", AC.scope); } catch (x) { /* no store */ }
  S.view = "overview";
  if (typeof writeHash === "function") writeHash();
  acReload(); render();
}
/** Leave the look-back view and return to the account trading now. */
export function acctBackToNow(){
  AC.lookback = null; AC.scope = "current"; AC.menu = false;
  try { localStorage.setItem("desk.acct", AC.scope); } catch (x) { /* no store */ }
  acReload(); render();
}
/** For the top-bar Trading window (wt-r3a): the accounts still waiting for the user, and a function
 *  that opens the setup / review window for one of them. `needSetup` is the new accounts started at
 *  the venue that are not set up yet (so the Trading page can say "Account 2 still needs setting up.
 *  Nothing can trade on it yet."). */
export function acWaiting(){
  const list = acNotices();
  return {
    accounts: list,
    needSetup: list.filter(x => x.kind === "changed"),
    waiting: list.filter(x => x.kind === "changed" || x.kind === "ended"),
    open: name => acctOpenDialog(name || (list[0] && list[0].name)),
  };
}
/** Whether the view is All accounts (with more than one account to show). */
export function acctIsAll(){ return AC_PAGES.includes(S.view) && acctScope() === "all" && acList().length > 1; }
/** Every account, for the All accounts chart and list: label, connection, start, end and result. */
export function acctAll(){ return acList(); }
/** Run ``fn`` as if the view were ``scope`` (the limit alerts are always about the accounts trading now). */
export function acctWith(scope, fn){ const was = AC.scope; AC.scope = scope; try { return fn(); } finally { AC.scope = was; } }
function acNum(k, v, cls, tip){ return `<div class="d3-n ac-n"${tip ? ` title="${esc(tip)}"` : ""}><span class="k">${esc(k)}</span><span class="v ${cls || ""}">${v}</span></div>`; }
function acTone(v){ return !isNum(v) ? "" : v > 0 ? "up" : v < 0 ? "down" : ""; }
/** The extra row under an ended account's usual four numbers: its start, end, result and trades. */
export function acctEndedExtras(a){
  const r = acResult(a);
  const won = a.trades_wins + a.trades_losses ? Math.round(100 * a.trades_wins / (a.trades_wins + a.trades_losses)) + "% won" : "";
  const when = a.legacy ? "Before accounts were kept" : `${acDay(a.started_at || a.first_seen)} to ${acDay(a.ended_at)}`;
  return `<div class="d3-nums ac-extra">${acNum("Started with", isNum(a.start_equity) ? esc(fmtUsd(a.start_equity)) : "n/a", isNum(a.start_equity) ? "" : "na")}
      ${acNum("Ended at", isNum(a.final_equity) ? esc(fmtUsd(a.final_equity)) : "n/a", isNum(a.final_equity) ? "" : "na", isNum(a.final_equity_at) ? `The last value read from the venue, on ${fmtDT(a.final_equity_at * 1000)}` : undefined)}
      ${acNum("Result", isNum(r) ? esc(fmtUsdS(r)) : "n/a", isNum(r) ? acTone(r) : "na", "From its start to its end; trades with no known result are not in it")}
      ${acNum("Trades", `${a.trades}${won ? `<small class="ac-sm">, ${esc(won)}</small>` : ""}`)}</div>
    <div class="d3-standing ac-endnote">Read only${PART_SEP}${esc(when)}${a.reason ? PART_SEP + esc(a.reason) : ""}${a.result ? PART_SEP + esc(a.result) : ""}${a.trades_unknown_pnl ? `${PART_SEP}${a.trades_unknown_pnl} trade${a.trades_unknown_pnl === 1 ? "" : "s"} with the result not known` : ""}. Nothing trades on an ended account.</div>`;
}
/** The extra row in All accounts: how many accounts, how many ended, all their trades. */
export function acctAllExtras(names){
  const list = acList().filter(a => !names || names.includes(a.connection));
  const trades = list.reduce((s, a) => s + (a.trades || 0), 0);
  return `<div class="d3-nums ac-extra">${acNum("Accounts", String(list.length))}${acNum("Trading now", String(list.filter(a => a.current).length))}
      ${acNum("Ended", String(list.filter(a => !a.current).length))}${acNum("Trades", String(trades), "", "Closed trades of every account here")}</div>`;
}
/** Per account, its own line under the chart in All accounts: label, connection, when, result. */
export function acctAllRows(names){
  const list = acList().filter(a => !names || names.includes(a.connection));
  const rows = list.map(a => { const r = a.current ? a.trades_pnl : acResult(a);
    return `<div class="hb-row"><span class="hv-pmk">${AC_MARK}</span><span class="hb-nm">${esc(a.label)}</span><span class="hb-v mut">${esc(a.connection)}, ${a.current ? "now" : a.state === "ended" ? "ended " + esc(acDay(a.ended_at)) : "earlier"}</span><span class="hb-p ${acTone(r)}">${isNum(r) ? esc(fmtUsdS(r)) : "n/a"}</span></div>`; }).join("");
  return `<div class="hb"><div class="hb-cap">Each account on its own line, from its own start. Loss floors and room are per account, so they are not added up.</div>${rows}</div>`;
}
/** The P&L of the accounts that are not trading now (their results), added to the headline P&L in All accounts. */
export function acctEndedPnl(names){
  return acList().filter(a => !a.current && (!names || names.includes(a.connection))).reduce((s, a) => { const r = acResult(a); return s + (isNum(r) ? r : 0); }, 0);
}
/** Whether the view is read only (an ended account): nothing in it can trade. */
export function acctReadOnly(){ return !!acctViewed(); }

/* ── the setup window (a new account is ready): one calm, structured window ───────── */
const AC_SEG = ["off", "ask", "auto"];
function acBase(sym){ return String(sym || "").replace(/(USDT|USDC|USD|PERP)$/i, "") || String(sym || ""); }
/** The new account's balance, as the venue reported it. */
function acBal(to){ return isNum(to.last_equity) ? to.last_equity : isNum(to.size_usd) ? to.size_usd : isNum(to.start_equity) ? to.start_equity : null; }
/** The venue's live summary for a connection (loss room, capital, profit target), or {}. */
function acVenueSummary(name){ return ((((S.data && S.data.trading) || {}).live_accounts || {})[name] || {}).summary || {}; }
/** The account facts as small labelled tiles; only what the venue reported, unknown left out:
 *  Balance, the Venue limit (what the venue itself closes it at) and the profit Target when the
 *  venue summary carries them, and when it ends. */
function acAcctTop(name, to, from){
  const bal = acBal(to), v = acVenueSummary(name);
  const tiles = [];
  if (isNum(bal)) tiles.push(["Balance", fmtUsd(bal)]);
  if (isNum(v.loss_room_usd)) tiles.push(["Venue limit", fmtUsd(Math.abs(v.loss_room_usd))]);
  if (isNum(v.profit_target_usd)) tiles.push(["Target", fmtUsd(v.profit_target_usd)]);
  if (isNum(to.ends_at)) tiles.push(["Ends", acDay(to.ends_at)]);
  const tileHTML = tiles.map(([k, val]) => `<div class="ac-tile"><span class="k">${esc(k)}</span><b>${esc(val)}</b></div>`).join("");
  const r = acResult(from);
  const prev = from.key
    ? `<div class="ac-prevline"><span class="ac-prevl">${esc(from.label || "The old account")} ended</span>${isNum(r) ? ` <b class="${acTone(r)}">${esc(fmtUsdS(r))}</b>` : ""} <button type="button" class="ac-nlink sm" data-aclookback="${esc(from.key)}">Look back</button></div>`
    : "";
  return `<div class="ac-top2"><div class="ac-topn"><span class="ac-nic">${AC_MARK}</span><b>${esc(to.label || "New account")}</b><span class="ac-ready">ready</span></div>
    ${tileHTML ? `<div class="ac-tiles">${tileHTML}</div>` : ""}${prev}</div>`;
}
/** The floor that really applies: the tightest of this account's own floor, the shared floor and
 *  the venue's own limit. `next` is the next floor out (looser), with whose number it is. */
function acFloorApplies(floor, shared, venue){
  const own = Number(floor);
  if (!(isFinite(own) && own > 0)) return null;
  // venue before shared so that on an equal bound the venue's own limit is the one named
  const parts = [{by: "own", amt: own}];
  if (isNum(venue) && Math.abs(venue) > 0) parts.push({by: "venue", amt: Math.abs(venue)});
  if (isNum(shared) && Math.abs(shared) > 0) parts.push({by: "shared", amt: Math.abs(shared)});
  parts.sort((a, b) => a.amt - b.amt);
  const applied = parts[0], next = parts.find(p => p.amt > applied.amt) || null;
  return {applied: applied.amt, appliedBy: applied.by, next};
}
const AC_FLOOR_NAME = {own: "this account's floor", shared: "your shared floor", venue: "the venue's limit"};
/** One line stating the amount that applies (the tightest floor), as a stop level when the balance
 *  is known, and naming the next floor out by whose it is. */
function acFloorLine(floor, shared, venue, bal){
  const a = acFloorApplies(floor, shared, venue);
  if (!a) return "";
  if (isNum(bal)){
    const s1 = fmtUsd(bal - a.applied);
    if (a.next) return `Stops at ${esc(s1)}, before ${esc(AC_FLOOR_NAME[a.next.by])} at ${esc(fmtUsd(bal - a.next.amt))}.`;
    return `Stops at ${esc(s1)}.`;
  }
  if (a.next) return `${esc(fmtUsd(a.applied))} applies, tighter than ${esc(AC_FLOOR_NAME[a.next.by])} at ${esc(fmtUsd(a.next.amt))}.`;
  return `${esc(fmtUsd(a.applied))} applies.`;
}
/** This strategy's result on the earlier account, summed from the journal (read only). */
function acEarlierPnl(o, from){
  if (!from.key) return null;
  const j = ((S.data && S.data.trading) || {}).journal || [];
  let sum = 0, seen = false;
  for (const e of j){
    if (e.event === "closed" && e.strategy === o.strategy && e.account === from.key && isNum(e.pnl)
        && (!e.symbol || String(e.symbol).toUpperCase() === String(o.symbol).toUpperCase())){ sum += e.pnl; seen = true; }
  }
  return seen ? sum : null;
}
/** The strategy's latest saved test result (from the offer when the server sends it): Passed, or
 *  the rule it missed. Neutral, no recommendation. */
function acOfferTest(o){
  const t = o.last_test || o.test;
  if (!t) return null;
  if (t === "pass" || t.pass === true) return {cls: "ok", text: "Passed"};
  const missed = (t.missed || t.rule || (typeof t === "string" ? t : ""));
  return {cls: "warn", text: missed ? `Missed ${missed}` : "Not passed"};
}
/** Short reasons the server already knows a strategy cannot go live yet (news check, version lock,
 *  and so on). It can still be chosen; the footer counts it apart. */
function acOfferBlockers(o){
  if (Array.isArray(o.blockers)) return o.blockers.filter(Boolean).map(String);
  if (o.not_ready) return [String(o.not_ready)];
  return [];
}
/** The Off | Ask | Auto segment for one strategy (colour comes from the shared CSS). */
function acSeg(k, cur){
  return `<div class="seg ac-seg seg-mode" role="group">${AC_SEG.map(m =>
    `<button type="button" aria-pressed="${cur === m}" data-acpick="${esc(k)}" data-acmode="${m}">${m === "off" ? "Off" : m === "ask" ? "Ask" : "Auto"}</button>`).join("")}</div>`;
}
/** The "set every strategy" row at the top of the table. It only shows a mode as chosen once the
 *  user has actually picked (so Off is never highlighted before any choice is made). */
function acSegAll(picks, offer){
  const touched = offer.some(o => picks[`${o.strategy}|${o.symbol}`]);
  const all = m => touched && offer.length && offer.every(o => (picks[`${o.strategy}|${o.symbol}`] || "off") === m);
  return `<div class="seg ac-seg seg-mode" role="group" aria-label="Set every strategy">${AC_SEG.map(m =>
    `<button type="button" aria-pressed="${all(m)}" data-acsetall="${m}">${m === "off" ? "Off" : m === "ask" ? "Ask" : "Auto"}</button>`).join("")}</div>`;
}
/** One strategy row: name with its market as a tag, last test, earlier-account result, the switch,
 *  and (when the server already knows) one short "cannot go live yet" line. */
function acStratRow(o, picks, from){
  const k = `${o.strategy}|${o.symbol}`, cur = picks[k] || "off";
  const test = acOfferTest(o);
  const r = acEarlierPnl(o, from);
  const was = o.approval === "auto" ? "Auto" : o.approval === "ask" ? "Ask" : "";
  const earlier = (was ? `<span class="ac-wasmk" title="Was ${esc(was)} on ${esc(from.label || "the earlier account")}">${esc(was)}</span>` : "")
    + (isNum(r) ? ` <span class="${acTone(r)}">${esc(fmtUsdS(r))}</span>` : "");
  const block = acOfferBlockers(o);
  const notReady = block.length ? `<div class="ac-notready">${esc(block[0])}</div>` : "";
  return `<div class="ac-strow">
    <div class="ac-sc-name"><b>${esc(o.strategy)}</b> <span class="ac-mkt">${esc(acBase(o.symbol))}</span>${notReady}</div>
    <div class="ac-sc-test">${test ? `<span class="ac-tchip ${test.cls}">${esc(test.text)}</span>` : `<span class="mut">not run</span>`}</div>
    <div class="ac-sc-earlier">${earlier || `<span class="mut">none</span>`}</div>
    <div class="ac-sc-mode">${acSeg(k, cur)}</div></div>`;
}
/** The strategies as a clean table with a set-all row; nothing is preselected. */
function acStratTable(offer, picks, from){
  if (!offer.length) return `<p class="ac-quiet">No strategy was trading on ${esc(from.label || "the old account")}. Add one from the Desk once it has started.</p>`;
  const head = `<div class="ac-strow ac-sthead"><div class="ac-sc-name">Strategy</div><div class="ac-sc-test">Last test</div><div class="ac-sc-earlier">Earlier account</div><div class="ac-sc-mode">Trading</div></div>`;
  const setAll = `<div class="ac-strow ac-setall"><div class="ac-sc-name">Set all</div><div class="ac-sc-test"></div><div class="ac-sc-earlier"></div><div class="ac-sc-mode">${acSegAll(picks, offer)}</div></div>`;
  return `<div class="ac-stable">${head}${setAll}${offer.map(o => acStratRow(o, picks, from)).join("")}</div>`;
}
/** The limits as small tiles with a link to Connections; a tile far out of scale for the account
 *  is marked amber with a hover, without changing it. */
function acLimitTiles(bal){
  const l = ((S.data && S.data.trading) || {}).limits || {};
  const defs = [["Risk per trade", l.max_risk_per_trade_usd, "usd"], ["Daily loss", l.max_daily_loss_usd, "usd"],
                ["Open positions", l.max_open_positions, "n"], ["Biggest position", l.max_notional_usd, "usd"],
                ["Shared loss floor", l.max_total_loss_usd, "usd"]];
  const tiles = defs.filter(d => d[1] != null).map(([k, v, u]) => {
    const big = u === "usd" && isNum(bal) && isNum(v) && Math.abs(v) > bal * 3;
    const tip = big ? ` title="${esc(fmtUsd(Math.abs(v)))} is large next to this account's ${esc(fmtUsd(bal))}. Change it on Connections if it does not fit this size."` : "";
    return `<div class="ac-tile${big ? " warn" : ""}"${tip}><span class="k">${esc(k)}</span><b>${u === "usd" ? esc(fmtUsd(v)) : esc(String(v))}</b></div>`;
  }).join("");
  return `<div class="ac-tiles ac-limtiles">${tiles}</div>`;
}
/** The footer summary in words: how many on Auto and Ask, how many are not ready yet, the floor
 *  that applies, and whether trading runs. */
function acFooterSummary(offer, picks, floor, shared, venue, bal, running){
  const chosen = offer.filter(o => (picks[`${o.strategy}|${o.symbol}`] || "off") !== "off");
  const nAuto = chosen.filter(o => picks[`${o.strategy}|${o.symbol}`] === "auto").length;
  const nAsk = chosen.filter(o => picks[`${o.strategy}|${o.symbol}`] === "ask").length;
  const notReady = chosen.filter(o => acOfferBlockers(o).length).length;
  const a = acFloorApplies(floor, shared, venue);
  const parts = [];
  if (nAuto) parts.push(`${nAuto} on Auto`);
  if (nAsk) parts.push(`${nAsk} on Ask`);
  if (!nAuto && !nAsk) parts.push("nothing trades yet");
  if (notReady) parts.push(`${notReady} not ready yet`);
  if (a) parts.push(isNum(bal) ? `stops at ${fmtUsd(bal - a.applied)}` : `floor ${fmtUsd(a.applied)}`);
  let s = parts.join(", ");
  s = s.charAt(0).toUpperCase() + s.slice(1);   // the summary is a sentence
  if (running && nAuto) s += ". Auto strategies can place orders from the next candle.";
  else if (!running) s += ". Trading is stopped, so nothing trades until you resume it.";
  return {text: esc(s), nAuto, nAsk, notReady};
}
function acShell(title, body, foot){
  return `<div class="ac-scrim" data-acclose></div><div class="ac-dlg" role="dialog" aria-modal="true" aria-labelledby="acDlgT">
    <div class="ac-dhd"><b id="acDlgT">${title}</b><button type="button" class="ac-x" data-acclose aria-label="Close">×</button></div>
    <div class="ac-dbody">${body}${AC.err ? `<p class="ac-err" role="alert">${esc(AC.err)}</p>` : ""}</div><div class="ac-dft">${foot}</div></div>`;
}
function acDialog(){
  if (AC.dlg === "__list"){
    const rows = acNotices().map(x => `<div class="ac-strat"><div class="ac-sn"><b>${esc(x.head || `${x.label}${x.verb ? " " + x.verb : ""}`)}</b><small>${esc(x.name)}, ${esc(x.line)}</small></div>
      <button type="button" class="btn sm${x.btn ? " primary" : ""}" data-acopen="${esc(x.name)}">${esc(x.btn || "Details")}</button></div>`).join("");
    return acShell("Accounts that need you", rows, `<button type="button" class="btn sm" data-acclose>Close</button>`);
  }
  const name = AC.dlg, c = acConns()[name];
  if (!c || !c.hold) return "";
  const h = c.hold, from = acByKey(h.from) || {}, to = acByKey(h.to) || {};
  if (acMoved()) AC.err = null;   // the window below says it
  if (acMoved()) return acShell("The account changed", `<ul class="ac-sum"><li><b>${esc(name)}</b> moved to another account while this window was open.</li>
      <li>Nothing was changed. Your choices here were for ${esc((acByKey(AC.key) || {}).label || "the account before it")}, so they were cleared.</li></ul>`,
    `<button type="button" class="btn sm" data-acclose>Close</button><button type="button" class="btn sm primary" data-acopen="${esc(name)}">Look again</button>`);
  // over the remote link these choices need full control: the window then only says what happened
  if (!remoteCan("full")) return acShell(h.kind === "balance" ? `The balance of ${esc(from.label || name)} rose by ${esc(fmtUsd(h.rise))}` : `${esc(from.label || "The account")} ended`,
    `${acSummary(name)}<p class="ac-quiet">To choose what happens next: ${esc(remoteWhy())}</p>`, `<button type="button" class="btn sm" data-acclose>Close</button>`);
  if (h.kind === "balance") return acShell(`The balance of ${esc(from.label || name)} rose by ${esc(fmtUsd(h.rise))}`, acSummary(name),
    `<button type="button" class="btn sm" data-ackeep="${esc(name)}">Keep the old start</button>
     <button type="button" class="btn sm primary" data-acremeasure="${esc(name)}">Count from ${esc(fmtUsd(h.after))}</button>`);
  if (!h.to || h.to === h.from) return acShell(`${esc(from.label || "The account")} ended`, acSummary(name),
    `<button type="button" class="btn sm" data-acclose>Close</button><button type="button" class="btn sm" data-acreopen="${esc(name)}"${AC.busy ? " disabled" : ""}>${AC.busy ? "Checking…" : "It has not ended"}</button>${from.key ? `<button type="button" class="btn sm primary" data-aclookback="${esc(from.key)}">Look back at ${esc(from.label)}</button>` : ""}`);
  // ── a new account is ready: set it up ──
  const offer = h.offer || [], picks = AC.pick[name] || {}, floor = AC.floor[name] ?? "";
  const kill = ((S.data && S.data.trading) || {}).kill_switch, running = !kill;
  const toLabel = to.label || "the new account";
  const bal = acBal(to);
  const shared = (((S.data && S.data.trading) || {}).limits || {}).max_total_loss_usd;
  const venue = acVenueSummary(name).loss_room_usd;
  const sug = isNum(h.suggested_floor) ? `<button type="button" class="btn sm ac-sug" data-acsuggest="${esc(String(h.suggested_floor))}">Use ${esc(fmtUsd(h.suggested_floor))}</button>` : "";
  const sum = acFooterSummary(offer, picks, floor, shared, venue, bal, running);
  const allOff = sum.nAuto + sum.nAsk === 0;
  const mainLabel = AC.busy ? "Starting…" : allOff ? "Save, trade nothing yet" : `Start trading on ${toLabel}`;
  return `<div class="ac-scrim" data-acclose></div><div class="ac-dlg ac-dlg-wide" role="dialog" aria-modal="true" aria-labelledby="acDlgT">
    <div class="ac-dhd"><b id="acDlgT">Set up ${esc(toLabel)}</b>
      <button type="button" class="ac-x" data-acclose aria-label="Close">×</button></div>
    <div class="ac-dbody">
      ${acAcctTop(name, to, from)}
      <div class="ac-sec"><div class="ac-sh2">Loss floor</div>
        <div class="ac-hint">The most ${esc(toLabel)} may lose before everything on it stops.</div>
        <div class="ac-floorrow"><span class="ac-floor"><span class="ac-cur">$</span><input id="acFloor" type="number" inputmode="decimal" min="0" step="0.5" placeholder="Amount" value="${esc(String(floor))}" data-acfloor="${esc(name)}" data-acshared="${isNum(shared) ? esc(String(shared)) : ""}" data-acvenue="${isNum(venue) ? esc(String(venue)) : ""}" data-acbal="${isNum(bal) ? esc(String(bal)) : ""}"></span>${sug}</div>
        <div class="ac-hint ac-fnote" id="acFloorNote">${acFloorLine(floor, shared, venue, bal)}</div></div>
      <div class="ac-sec"><div class="ac-sh2">Strategies</div>
        <div class="ac-hint">Nothing is chosen for you. Pick how each trades on ${esc(toLabel)}.</div>
        ${acStratTable(offer, picks, from)}</div>
      <div class="ac-sec"><div class="ac-sh2">Limits</div>
        <div class="ac-hint">Shared by every account. <a class="ac-link" href="#connections">Change on Connections</a></div>
        ${acLimitTiles(bal)}</div>
      ${acAskRows(name)}
      ${kill ? `<p class="ac-warn">Trading is stopped. It stays stopped until you resume it; nothing trades meanwhile.</p>` : ""}
      ${AC.err ? `<p class="ac-err" role="alert">${esc(AC.err)}</p>` : ""}
    </div>
    <div class="ac-dft ac-dft-sticky">
      <div class="ac-ftsum">${sum.text}</div>
      <div class="ac-ftbtns"><button type="button" class="btn sm" data-acclose>Not now</button>
        <button type="button" class="btn sm primary" data-acgo="${esc(name)}"${AC.busy ? " disabled" : ""}>${esc(mainLabel)}</button></div></div></div>`;
}
/* positions the app cannot tell apart from what the venue shows: you say whether each is the app's */
function acAsks(name){ return (((S.data && S.data.trading) || {}).positions || []).filter(p => p.connection === name && p.account_ask); }
function acAskRows(name){
  const asks = acAsks(name);
  if (!asks.length) return "";
  const ans = AC.ans[name] || {};
  const rows = asks.map(p => { const k = `${p.connection}:${p.symbol}`, cur = ans[k] || "";
    return `<div class="ac-strat"><div class="ac-sn"><b>${esc(p.side || "")} ${esc(p.symbol || "")}</b><small>shows on the venue; its fill was never read</small></div>
      <div class="seg ac-seg" role="group" aria-label="Is the ${esc(p.symbol || "")} trade this app's?">${[["mine", "This app's"], ["not_mine", "Not this app's"]].map(([m, l]) =>
        `<button type="button" aria-pressed="${cur === m}" data-acans="${esc(k)}" data-acansv="${m}">${l}</button>`).join("")}</div></div>`; }).join("");
  return `<div class="ac-sec"><div class="ac-sh2">A trade to check</div><span class="ac-hint">The app cannot tell whether this trade is the one it opened. <b>Until you answer, Stop all trading does not close it.</b> Not this app's: it is left alone and its record is closed with the result not known.</span>${rows}</div>`;
}
function acPaintDialog(){
  let host = document.getElementById("acDlgHost");
  if (!AC.dlg){ if (host) host.remove(); return; }
  if (!host){ host = document.createElement("div"); host.id = "acDlgHost"; document.body.appendChild(host); }
  host.innerHTML = acDialog();
}
export function acctOpenDialog(name){
  AC.dlg = name; AC.err = null; AC.told = false; AC.key = acKey(name);
  if (AC.typed[name] !== AC.key){   // a floor typed for one account is never offered for the next
    delete AC.floor[name]; delete AC.pick[name]; delete AC.ans[name]; AC.typed[name] = AC.key;
  }
  acPaintDialog(); const f = document.getElementById("acFloor"); if (f) f.focus(); }

async function acStart(name, floor){
  const picks = AC.pick[name] || {};
  const choices = Object.entries(picks).filter(([, m]) => m !== "off").map(([k, m]) => { const [strategy, symbol] = k.split("|"); return {strategy, symbol, approval: m}; });
  const positions = AC.ans[name] || {};
  const c = acConns()[name], to = c && c.hold ? acByKey(c.hold.to) || {} : {};
  const bal = acBal(to);
  const shared = (((S.data && S.data.trading) || {}).limits || {}).max_total_loss_usd;
  const venue = acVenueSummary(name).loss_room_usd;
  AC.busy = true; AC.err = null; acPaintDialog();
  try {
    const res = await post("/api/accounts/start", {connection: name, account: AC.key, floor_usd: floor, choices, positions});
    AC.dlg = null; AC.lookback = null; AC.scope = "current";
    const started = res.started || [], refused = res.refused || [];
    const a = acFloorApplies(floor, shared, venue);
    // the server reports the floor that applies; fall back to the client calc only if it is absent
    const applied = isNum(res.floor_applied) ? res.floor_applied : a ? a.applied : (isNum(res.floor_usd) ? res.floor_usd : null);
    const stop = isNum(bal) && isNum(applied) ? bal - applied : null;   // the stop VALUE, not the amount
    AC.done = {name, label: res.label || "", applied, stop,
      ask: started.filter(s => s.approval === "ask").length, auto: started.filter(s => s.approval === "auto").length,
      running: !((S.data && S.data.trading) || {}).kill_switch, refused};
    // the card clears itself unless something was refused (that stays until dismissed)
    clearTimeout(AC._doneT);
    if (!refused.length) AC._doneT = setTimeout(() => { if (AC.done && !(AC.done.refused || []).length){ AC.done = null; acctPaintSide(); } }, 12000);
  } catch (e){ AC.err = e.message; await loadState(); }   // refused: show the account as it is now
  AC.busy = false; acPaintDialog(); render();
}

document.addEventListener("input", e => {
  const t = e.target.closest && e.target.closest("[data-acfloor]");
  if (!t) return;
  AC.floor[t.dataset.acfloor] = t.value;
  const shared = t.dataset.acshared === "" ? null : Number(t.dataset.acshared);
  const venue = t.dataset.acvenue === "" ? null : Number(t.dataset.acvenue);
  const bal = t.dataset.acbal === "" ? null : Number(t.dataset.acbal);
  const note = document.getElementById("acFloorNote");
  if (note) note.innerHTML = acFloorLine(t.value, shared, venue, bal);
  // the footer summary ("3 on Auto, 1 on Ask, stops at ...") also follows the floor
  const ft = document.querySelector(".ac-ftsum");
  const n = AC.dlg, c = n && acConns()[n], h = c && c.hold;
  if (ft && h && h.to)
    ft.innerHTML = acFooterSummary(h.offer || [], AC.pick[n] || {}, t.value, shared, venue, bal, !((S.data && S.data.trading) || {}).kill_switch).text;
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && AC.dlg){ AC.dlg = null; acPaintDialog(); } });
document.addEventListener("click", async e => {
  const t = e.target.closest("[data-acexpand],[data-acmenu],[data-acscope],[data-aclookback],[data-acbacknow],[data-acopen],[data-acclose],[data-acpick],[data-acsetall],[data-acdonex],[data-acans],[data-acsuggest],[data-acgo],[data-ackeep],[data-acremeasure],[data-acreopen]");
  if (!t){ if (AC.menu && !e.target.closest(".ac-menu")){ AC.menu = false; render(); } return; }
  if (t.dataset.acmenu !== undefined){ AC.menu = !AC.menu; render(); return; }
  if (t.dataset.acexpand !== undefined){ const b = document.querySelector(".side-toggle"); if (b) b.click(); return; }
  if (t.dataset.acdonex !== undefined){ AC.done = null; clearTimeout(AC._doneT); acctPaintSide(); return; }
  if (t.dataset.acsetall !== undefined){ const n = AC.dlg, c = n && acConns()[n], off = (c && c.hold && c.hold.offer) || [];
    const next = {...(AC.pick[n] || {})}; off.forEach(o => { next[`${o.strategy}|${o.symbol}`] = t.dataset.acsetall; }); AC.pick[n] = next; acPaintDialog(); return; }
  if (t.dataset.aclookback !== undefined){ acctLookBack(t.dataset.aclookback); return; }
  if (t.dataset.acbacknow !== undefined){ acctBackToNow(); return; }
  if (t.dataset.acscope !== undefined){ AC.scope = t.dataset.acscope; AC.lookback = null; AC.menu = false; AC.dlg = null; acPaintDialog(); try { localStorage.setItem("desk.acct", AC.scope); } catch (x) {} acReload(); render(); return; }
  if (t.dataset.acopen !== undefined){ acctOpenDialog(t.dataset.acopen); return; }
  if (t.dataset.acclose !== undefined){ AC.dlg = null; acPaintDialog(); return; }
  if (t.dataset.acpick !== undefined){ const n = AC.dlg; AC.pick[n] = {...(AC.pick[n] || {}), [t.dataset.acpick]: t.dataset.acmode}; acPaintDialog(); return; }
  if (t.dataset.acans !== undefined){ const n = AC.dlg; AC.ans[n] = {...(AC.ans[n] || {}), [t.dataset.acans]: t.dataset.acansv}; acPaintDialog(); return; }
  if (t.dataset.acsuggest !== undefined){ AC.floor[AC.dlg] = t.dataset.acsuggest; acPaintDialog(); return; }
  if (t.dataset.acgo !== undefined){
    const raw = String(AC.floor[t.dataset.acgo] ?? "").trim(), v = Number(raw);
    if (!raw || !isFinite(v) || v <= 0){ AC.err = "Set a loss floor above zero first."; acPaintDialog(); return; }
    const open = acAsks(t.dataset.acgo).filter(p => !(AC.ans[t.dataset.acgo] || {})[`${p.connection}:${p.symbol}`]);
    if (open.length){ AC.err = "Say whether the trade to check is this app's first."; acPaintDialog(); return; }
    acStart(t.dataset.acgo, v); return;
  }
  if (t.dataset.acreopen !== undefined){
    AC.busy = true; AC.err = null; acPaintDialog();
    try { await post("/api/accounts/reopen", {connection: t.dataset.acreopen, account: AC.key}); AC.dlg = null; }
    catch (x){ AC.err = x.message; await loadState(); }
    AC.busy = false; acPaintDialog(); render(); return;
  }
  if (t.dataset.ackeep !== undefined || t.dataset.acremeasure !== undefined){
    const name = t.dataset.ackeep ?? t.dataset.acremeasure;
    t.disabled = true;
    try { await post(t.dataset.ackeep !== undefined ? "/api/accounts/keep" : "/api/accounts/start", {connection: name, account: AC.key, floor_usd: null, choices: []}); AC.dlg = null; }
    catch (x){ t.disabled = false; AC.err = x.message; await loadState(); }
    acPaintDialog();
    render(); return;
  }
});

/* Close the account menu. Called when the page changes, so a dropdown never stays open across a
   move to another page (item 7). */
export function acCloseMenu(){ AC.menu = false; AC.dlg = null; }

/* the per-account scorecards follow the scope: desk.js loads them with acctParam(); a change of
   scope asks for them again */
let acReloader = null;
export function acctOnScope(fn){ acReloader = fn; }
function acReload(){ if (acReloader) try { acReloader(); } catch (e) { /* the Desk repaints anyway */ } }
