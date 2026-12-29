/** Accounts on a connection: which one the Desk shows, the card when one ends, and the choice to
 *  start on the next one. The data is trading.accounts from /api/state (dashboard/accounts.py):
 *  a short local key and label per account, never the venue's own id.
 *
 *  The account menu sits next to the venue menu. "current" (the default) shows each connection's
 *  account now; an ended account is read only; "All accounts" may add up P&L but never joins
 *  floors, room or equity into one line. Starting on a new account is the user's choice, made in
 *  the dialog here, with its own loss floor and nothing preselected. */
import {esc, isNum} from "./util.js";
import {S, remoteCan, remoteWhy, fmtDT, fmtUsd, fmtUsdS, render} from "./state.js";
import {post} from "./app.js";
import {loadState} from "./live.js";

const AC_PAGES = ["overview", "positions", "activity", "whatif"];   // the pages that carry the Account menu
const AC = {scope: "current", menu: false, dlg: null, floor: {}, pick: {}, ans: {}, busy: false, err: null,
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
  return {held: !!(c.hold && c.hold.kind === "changed"), start: a.start_equity, floor: a.floor_usd, key: c.current || null};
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
function acMenuItems(names){
  const all = acList().filter(a => !names || names.includes(a.connection));
  const cur = all.filter(a => a.current);
  const items = [{key: "current", label: cur.length === 1 ? cur[0].label : "Accounts trading now", tag: "Now", tagCls: "gv-connected"}];
  all.filter(a => !a.current).sort((x, y) => (y.ended_at || 0) - (x.ended_at || 0)).forEach(a => {
    const r = acResult(a);
    const when = a.legacy ? "Before accounts were kept" : a.state === "ended" ? `Ended ${acDay(a.ended_at)}` : "Not read";
    items.push({key: a.key, label: a.label, sub: `${when}${isNum(r) ? " · " + fmtUsdS(r) : ""}`, tag: a.state === "ended" ? "Ended" : "", tagCls: ""});
  });
  items.push({key: "all", label: "All accounts"});
  return items;
}
/** The account menu. Hidden while there is only one account: nothing to choose between. */
export function acctBar(names){
  const n = acList().filter(a => !names || names.includes(a.connection)).length;
  if (n < 2) return "";
  const items = acMenuItems(names), scope = acctScope();
  const cur = items.find(i => i.key === scope) || items[0];
  const item = i => `<button class="gv-item${i.key === scope ? " on" : ""}" role="option" aria-selected="${i.key === scope}" data-acscope="${esc(i.key)}">
      <span class="gv-pmk">${AC_MARK}</span><span class="gv-nm ac-nm">${esc(i.label)}${i.sub ? `<small>${esc(i.sub)}</small>` : ""}</span>${i.tag ? `<span class="gv-tag ${i.tagCls}">${esc(i.tag)}</span>` : ""}</button>`;
  return `<div class="gv ac-menu${AC.menu ? " open" : ""}">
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
      line: `${from.label || n} · not profit yet`, btn: "Check it", hover: `The balance of ${from.label || n} on ${n} rose with nothing open`});
    else if (to) out.push({name: n, kind: "changed", label: from.label || "Account", verb: "ended", value: r, tone: acTone(r),
      line: `${to.label} is ready`, line2: qline, btn: `Start ${to.label}`, back: from.key,
      hover: `${from.label} on ${n} ended${from.reason ? ": " + from.reason : ""}. ${to.label} started.`});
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
  const val = isNum(x.value) ? `<span class="ac-nv ${x.tone}">${esc(x.kind === "balance" ? "+" + fmtUsd(x.value) : fmtUsdS(x.value))}</span>` : "";
  if (narrow) return `<div class="ac-note ac-bar" title="${esc(x.hover)}"><span class="ac-nic">${AC_WARN}</span>
      <span class="ac-nn"><span class="ac-nl">${esc(x.label)}</span>&nbsp;${esc(x.verb)}</span>${val}
      <button type="button" class="btn sm ${x.btn ? "primary" : ""} ac-nbtn" data-acopen="${esc(x.name)}">${x.btn ? esc(x.kind === "changed" ? "Start" : x.btn) : "Details"}</button></div>`;
  return `<div class="ac-note" title="${esc(x.hover)}"><div class="ac-nr"><span class="ac-nic">${AC_WARN}</span>
      <b class="ac-nn"><span class="ac-nl">${esc(x.label)}</span>&nbsp;${esc(x.verb)}</b>${val}</div>
    <div class="ac-nm">${esc(x.line)}</div>${x.line2 ? `<div class="ac-nm">${esc(x.line2)}</div>` : ""}
    ${x.btn ? `<button type="button" class="btn sm primary ac-nbtn" data-acopen="${esc(x.name)}"><span class="ac-nl">${esc(x.btn)}</span></button>` : ""}
    <div class="ac-nlinks">${x.btn ? "" : `<button type="button" class="ac-nlink" data-acopen="${esc(x.name)}">Details</button>`}${x.back ? `<button type="button" class="ac-nlink" data-acscope="${esc(x.back)}">Look back</button>` : ""}</div></div>`;
}
/** Paint the notice into the sidebar (#acSide) and the narrow-screen bar (#acTop). */
export function acctPaintSide(){
  const list = acNotices();
  const put = (id, html) => { const el = document.getElementById(id); if (!el || el._h === html) return; el.innerHTML = html; el._h = html; el.hidden = !html; };
  put("acSide", acNoticeHTML(list, false));
  put("acTop", acNoticeHTML(list, true));
  if (acMoved() && !AC.busy && !AC.told){ AC.told = true; acPaintDialog(); }   // an open window never goes on about an account that is gone
}
/** The key of the account a connection's notice is about: the new one waiting to start, else the ended one. */
function acKey(name){ const h = (acConns()[name] || {}).hold; return h ? h.to || h.from || null : null; }
/** Whether the open window shows another account than the one its connection is on now. */
function acMoved(){ return !!AC.dlg && AC.dlg !== "__list" && !!acKey(AC.dlg) && acKey(AC.dlg) !== AC.key; }
/** The short summary at the top of the window: what ended, when and why, what started, what waits. */
function acSummary(name){
  const h = (acConns()[name] || {}).hold || {}, from = acByKey(h.from) || {}, to = h.to && h.to !== h.from ? acByKey(h.to) : null, r = acResult(from);
  if (h.kind === "balance") return `<ul class="ac-sum"><li><b>${esc(name)}</b> · ${esc(from.label || "")}</li>
      <li>Balance ${esc(fmtUsd(h.before))} to ${esc(fmtUsd(h.after))}, nothing open, no trade booked</li>
      <li>A top-up or a reset is not profit. Nothing new opens until you choose.</li></ul>`;
  return `<ul class="ac-sum"><li><b>${esc(name)}</b> · ${esc(from.label || "Account")} ended ${esc(acDay(from.ended_at))}${from.reason ? " · " + esc(from.reason) : ""}${isNum(r) ? ` · <b class="${acTone(r)}">${esc(fmtUsdS(r))}</b>` : ""}${from.result ? " · " + esc(from.result) : ""}</li>
      ${to ? `<li>${esc(to.label)} started${isNum(to.size_usd) ? ` · size ${esc(fmtUsd(to.size_usd, 0))}` : ""}${isNum(to.last_equity) ? ` · balance ${esc(fmtUsd(to.last_equity))}` : ""}</li>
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
/** The ended (or no longer read) account being looked back at, or null in the normal view. */
export function acctViewed(){ if (!AC_PAGES.includes(S.view)) return null; const a = acByKey(acctScope()); return a && !a.current ? a : null; }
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
      ${acNum("Ended at", isNum(a.final_equity) ? esc(fmtUsd(a.final_equity)) : "n/a", isNum(a.final_equity) ? "" : "na")}
      ${acNum("Result", isNum(r) ? esc(fmtUsdS(r)) : "n/a", isNum(r) ? acTone(r) : "na", "From its start to its end; trades with no known result are not in it")}
      ${acNum("Trades", `${a.trades}${won ? `<small class="ac-sm"> · ${esc(won)}</small>` : ""}`)}</div>
    <div class="d3-standing ac-endnote">Read only · ${esc(when)}${a.reason ? " · " + esc(a.reason) : ""}${a.result ? " · " + esc(a.result) : ""}${a.trades_unknown_pnl ? ` · ${a.trades_unknown_pnl} trade${a.trades_unknown_pnl === 1 ? "" : "s"} with the result not known` : ""}. Nothing trades on an ended account.</div>`;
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
    return `<div class="hb-row"><span class="hv-pmk">${AC_MARK}</span><span class="hb-nm">${esc(a.label)}</span><span class="hb-v mut">${esc(a.connection)} · ${a.current ? "now" : a.state === "ended" ? "ended " + esc(acDay(a.ended_at)) : "earlier"}</span><span class="hb-p ${acTone(r)}">${isNum(r) ? esc(fmtUsdS(r)) : "n/a"}</span></div>`; }).join("");
  return `<div class="hb"><div class="hb-cap">Each account on its own line, from its own start. Loss floors and room are per account, so they are not added up.</div>${rows}</div>`;
}
/** The P&L of the accounts that are not trading now (their results), added to the headline P&L in All accounts. */
export function acctEndedPnl(names){
  return acList().filter(a => !a.current && (!names || names.includes(a.connection))).reduce((s, a) => { const r = acResult(a); return s + (isNum(r) ? r : 0); }, 0);
}
/** Whether the view is read only (an ended account): nothing in it can trade. */
export function acctReadOnly(){ return !!acctViewed(); }

/* ── the dialog: start on the new account ──────────────────────────────── */
function acLimits(){
  const l = ((S.data && S.data.trading) || {}).limits || {};
  const rows = [["Risk per trade", l.max_risk_per_trade_usd, "usd"], ["Daily loss", l.max_daily_loss_usd, "usd"],
                ["Open positions", l.max_open_positions, "n"], ["Biggest position", l.max_notional_usd, "usd"],
                ["Shared loss floor", l.max_total_loss_usd, "usd"]];
  return rows.filter(r => r[1] != null).map(([k, v, u]) => `<div class="ac-lim"><span>${esc(k)}</span><b>${u === "usd" ? esc(fmtUsd(v)) : esc(String(v))}</b></div>`).join("");
}
function acShell(title, body, foot){
  return `<div class="ac-scrim" data-acclose></div><div class="ac-dlg" role="dialog" aria-modal="true" aria-labelledby="acDlgT">
    <div class="ac-dhd"><b id="acDlgT">${title}</b><button type="button" class="ac-x" data-acclose aria-label="Close">×</button></div>
    <div class="ac-dbody">${body}${AC.err ? `<p class="ac-err" role="alert">${esc(AC.err)}</p>` : ""}</div><div class="ac-dft">${foot}</div></div>`;
}
function acDialog(){
  if (AC.dlg === "__list"){
    const rows = acNotices().map(x => `<div class="ac-strat"><div class="ac-sn"><b>${esc(x.label)} ${esc(x.verb)}</b><small>${esc(x.name)} · ${esc(x.line)}</small></div>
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
    `<button type="button" class="btn sm" data-acclose>Close</button><button type="button" class="btn sm" data-acreopen="${esc(name)}"${AC.busy ? " disabled" : ""}>${AC.busy ? "Checking…" : "It has not ended"}</button>${from.key ? `<button type="button" class="btn sm primary" data-acscope="${esc(from.key)}">Look back at ${esc(from.label)}</button>` : ""}`);
  const offer = h.offer || [], picks = AC.pick[name] || {}, floor = AC.floor[name] ?? "";
  const kill = ((S.data && S.data.trading) || {}).kill_switch;
  const seg = (o, i) => { const k = `${o.strategy}|${o.symbol}`, cur = picks[k] || "off";
    return `<div class="seg ac-seg" role="group" aria-label="${esc(o.strategy)} on ${esc(o.symbol)}">${["off", "ask", "auto"].map(m =>
      `<button type="button" aria-pressed="${cur === m}" data-acpick="${esc(k)}" data-acmode="${m}">${m === "off" ? "Off" : m === "ask" ? "Ask" : "Auto"}</button>`).join("")}</div>`; };
  const rows = offer.length ? offer.map((o, i) => `<div class="ac-strat"><div class="ac-sn"><b>${esc(o.strategy)}</b><small>${esc(o.symbol)} · was ${o.approval === "auto" ? "Auto" : "Ask"} on ${esc(from.label || "the old account")}</small></div>${seg(o, i)}</div>`).join("")
    : `<p class="ac-quiet">No strategy was trading on ${esc(from.label || "the old account")}. Add one from the Desk once the account has started.</p>`;
  const sug = isNum(h.suggested_floor) ? `<button type="button" class="link ac-sug" data-acsuggest="${esc(String(h.suggested_floor))}">Use ${esc(fmtUsd(h.suggested_floor))}, the suggestion for this account</button>` : "";
  const shared = (((S.data && S.data.trading) || {}).limits || {}).max_total_loss_usd;
  return `<div class="ac-scrim" data-acclose></div><div class="ac-dlg" role="dialog" aria-modal="true" aria-labelledby="acDlgT">
    <div class="ac-dhd"><b id="acDlgT">Start on ${esc(to.label || "the new account")}</b>
      <button type="button" class="ac-x" data-acclose aria-label="Close">×</button></div>
    <div class="ac-dbody">${acSummary(name)}
      <label class="ac-sec" for="acFloor"><span class="ac-sh">1 · Loss floor for ${esc(to.label || "this account")}</span>
        <span class="ac-hint">The most this account may lose before everything on it stops. Required. The shared floor still applies when it is tighter.</span>
        <span class="ac-floor"><span class="ac-cur">$</span><input id="acFloor" type="number" inputmode="decimal" min="0" step="0.5" placeholder="Amount" value="${esc(String(floor))}" data-acfloor="${esc(name)}" data-acshared="${isNum(shared) ? esc(String(shared)) : ""}"></span>${sug}
        <span class="ac-hint ac-fnote" id="acFloorNote">${acFloorNote(floor, shared)}</span></label>
      <div class="ac-sec"><span class="ac-sh">2 · Strategies</span><span class="ac-hint">Each one stays off unless you choose Ask or Auto for it.</span>${rows}</div>
      <div class="ac-sec"><span class="ac-sh">3 · Your limits</span><span class="ac-hint">Shared by every account. Check they fit this size; change them on Connections.</span><div class="ac-lims">${acLimits()}</div></div>
      ${acAskRows(name)}
      ${kill ? `<p class="ac-warn">The kill switch is on. It stays on: nothing trades until you turn it off.</p>` : ""}
      ${AC.err ? `<p class="ac-err" role="alert">${esc(AC.err)}</p>` : ""}
    </div>
    <div class="ac-dft"><button type="button" class="btn sm" data-acclose>Not now</button>
      <button type="button" class="btn sm primary" data-acgo="${esc(name)}"${AC.busy ? " disabled" : ""}>${AC.busy ? "Starting…" : `Start ${esc(to.label || "the account")}`}</button></div></div>`;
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
  return `<div class="ac-sec"><span class="ac-sh">4 · A trade to check</span><span class="ac-hint">The app cannot tell whether this trade is the one it opened. <b>Until you answer, Stop all trading does not close it.</b> Not this app's: it is left alone and its record is closed with the result not known.</span>${rows}</div>`;
}
function acFloorNote(v, shared){
  const n = Number(v);
  if (String(v ?? "").trim() === "" || !isFinite(n) || n <= 0 || !isNum(shared) || n <= Math.abs(shared)) return "";
  return `The shared floor of ${esc(fmtUsd(Math.abs(shared)))} is tighter, so ${esc(fmtUsd(Math.abs(shared)))} applies until you raise it on Connections.`;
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
  AC.busy = true; AC.err = null; acPaintDialog();
  try {
    await post("/api/accounts/start", {connection: name, account: AC.key, floor_usd: floor, choices, positions});
    AC.dlg = null; AC.scope = "current";
  } catch (e){ AC.err = e.message; await loadState(); }   // refused: show the account as it is now
  AC.busy = false; acPaintDialog(); render();
}

document.addEventListener("input", e => {
  const t = e.target.closest && e.target.closest("[data-acfloor]");
  if (!t) return;
  AC.floor[t.dataset.acfloor] = t.value;
  const note = document.getElementById("acFloorNote");
  if (note) note.innerHTML = acFloorNote(t.value, t.dataset.acshared === "" ? null : Number(t.dataset.acshared));
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && AC.dlg){ AC.dlg = null; acPaintDialog(); } });
document.addEventListener("click", async e => {
  const t = e.target.closest("[data-acmenu],[data-acscope],[data-acopen],[data-acclose],[data-acpick],[data-acans],[data-acsuggest],[data-acgo],[data-ackeep],[data-acremeasure],[data-acreopen]");
  if (!t){ if (AC.menu && !e.target.closest(".ac-menu")){ AC.menu = false; render(); } return; }
  if (t.dataset.acmenu !== undefined){ AC.menu = !AC.menu; render(); return; }
  if (t.dataset.acscope !== undefined){ AC.scope = t.dataset.acscope; AC.menu = false; AC.dlg = null; acPaintDialog(); try { localStorage.setItem("desk.acct", AC.scope); } catch (x) {} acReload(); render(); return; }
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

/* the per-account scorecards follow the scope: desk.js loads them with acctParam(); a change of
   scope asks for them again */
let acReloader = null;
export function acctOnScope(fn){ acReloader = fn; }
function acReload(){ if (acReloader) try { acReloader(); } catch (e) { /* the Desk repaints anyway */ } }
