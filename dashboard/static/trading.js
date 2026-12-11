/** Connections: exchanges, keys, limits, positions and the journal. */
import {$, DASH, cls, esc, isNum, setHTML, sign} from "./util.js";
import {alertOnce} from "./alerts.js";
import {deactivate, post} from "./app.js";
import {L} from "./library.js";
import {connect, loadState} from "./live.js";
import {P} from "./profile.js";
import {S, actCls, actWord, active, byId, fmtClock, fmtDT, fmtDay, fmtP, fmtUsd, fmtUsdS, human, idOf, itip, now, p2, paint, render, sideHTML} from "./state.js";

/* ── trading ────────────────────────────── */
export const T = {
  ex: null, exBusy: false, exAt: 0,
  form: {kind: "ccxt", name: "", nameAuto: true, exchange: "", q: "", testnet: true, leverage: "1", margin_mode: "isolated", adapter: "", api_key: "", secret: "", password: "", floor: ""},
  formBusy: false, formMsg: null, installReq: false, installErr: "",
  reviewing: {}, connBusy: {}, connMsg: {}, setBusy: null, setErr: {}, apprBusy: {}, decided: new Set(), killBusy: false,
  dialog: null, notices: [], nid: 0, sub: "overview", formOpen: null, actFilter: "all", actShow: 50, aiShow: 10,
};
export const FOOT = $(".foot").textContent;
export const trading = () => (S.data && S.data.trading) || {};
export const conns = () => trading().connections || [];
export const connBy = n => conns().find(c => c.name === n);
export const positions = () => trading().positions || [];
export const tsMs = v => isNum(v) ? (v < 1e12 ? v * 1000 : v) : NaN;
export const posKey = p => `${p.connection}|${p.strategy}|${p.symbol}`;
export const isLive = c => !!c && c.testnet === false;
export const netTag = c => !c ? "" : isLive(c) ? `<span class="tag live" title="Real money. Orders on this connection use your actual funds.">LIVE</span>` : `<span class="tag" title="Testnet: practice with fake money.">TESTNET</span>`;
export const netWord = c => isLive(c) ? "real money" : "TESTNET";
export function exName(c){
  if (!c) return "";
  if (c.kind === "local") return `${c.adapter || c.exchange || "local"} (local adapter)`;
  const x = ((T.ex && T.ex.exchanges) || []).find(e => e.id === c.exchange);
  return x ? x.name : (c.exchange || "");
}
export const sideOf = v => /short|sell/i.test(String(v || "")) ? "short" : "long";
export const fmtQty = q => isNum(q) ? String(+q.toPrecision(6)) : DASH;
export function ccxtState(){
  const c = trading().ccxt || (T.ex ? {installed: T.ex.ccxt_installed, installing: T.ex.installing, error: T.ex.error} : {});
  if (c.installed || c.error) T.installReq = false;
  return {installed: !!c.installed, installing: !c.installed && (!!c.installing || T.installReq), error: c.error || T.installErr || ""};
}
export function exList(){
  const first = ["fortell", "binanceusdm", "bybit", "okx"], rank = e => { const i = first.indexOf(e.id); return i < 0 ? 99 : i; };
  return ((T.ex && T.ex.exchanges) || []).slice().sort((a, b) => rank(a) - rank(b) || String(a.name).localeCompare(String(b.name)));
}
export async function loadExchanges(force){
  if (T.exBusy || (!force && Date.now() - T.exAt < 5000)) return;
  T.exBusy = true; T.exAt = Date.now();
  try { const r = await fetch("/api/exchanges", {cache: "no-store"}); if (r.ok) T.ex = await r.json(); } catch (e){ /* shown as "not loaded" in the form */ }
  T.exBusy = false; render();
}
export function notice(text, kind){
  const n = {id: ++T.nid, text, kind: kind || ""};
  T.notices = [n, ...T.notices].slice(0, 3);
  setTimeout(() => dismissNotice(n.id), 12000); paintBar();
}
export function dismissNotice(id){ T.notices = T.notices.filter(n => n.id !== id); paintBar(); }
export function askConfirm(d){ T.dialog = d; paintDialog(); }
export function paintDialog(){
  const el = $("#modal"), d = T.dialog;
  if (setHTML(el, d ? `<div class="modal" data-tr="dlg-cancel"><div class="dialog" role="alertdialog" aria-modal="true" aria-labelledby="dlg-t">
      <h3 id="dlg-t">${esc(d.title)}</h3>${d.body}
      <div class="acts"><button class="btn" data-tr="dlg-cancel">${esc(d.cancel || "Cancel")}</button><button class="btn ${d.danger ? "stop" : "primary"}" data-tr="dlg-ok">${esc(d.ok)}</button></div>
    </div></div>` : "") && d){ const b = el.querySelector("[data-tr=dlg-cancel].btn"); if (b) b.focus(); }
}

/* approvals, kill switch and notices: visible on every tab */
export function pendingApprovals(){
  const t = now(), seen = new Set();
  return (trading().approvals || []).filter(a => a && (a.status || "pending") === "pending" && !T.decided.has(a.id) && !(tsMs(a.expires_at) <= t) && !seen.has(a.id) && seen.add(a.id));
}
export function approvalHTML(a){
  const sg = a.signal || {}, o = a.order || {}, c = connBy(a.connection), side = sideOf(sg.action || o.side), busy = !!T.apprBusy[a.id];
  const price = isNum(o.price) ? o.price : sg.ref_price, stop = isNum(o.stop) ? o.stop : sg.stop, target = isNum(o.target) ? o.target : sg.target;
  const num = (k, v) => `<span>${k} <b>${v}</b></span>`;
  return `<div class="appr" role="group" aria-label="Order waiting for your approval">
    <div class="q">Approve this order?${netTag(c)}<span>${esc(c ? exName(c) : a.connection || "")}${c ? ` · ${esc(c.name)}` : ""}</span>${isLive(c) ? `<span class="down">Real money</span>` : ""}</div>
    <div class="what"><span class="${side === "short" ? "down" : "up"}">${side === "short" ? "SHORT" : "LONG"}</span> ${esc(sg.symbol || o.symbol || "")} <span class="mut">${esc(sg.strategy || "")}${sg.timeframe ? " · " + esc(sg.timeframe) : ""}</span></div>
    <div class="nums">${num("Quantity", fmtQty(o.qty))}${num("Price about", fmtP(price))}${num("Stop", fmtP(stop))}${num("Target", fmtP(target))}${
      isNum(o.risk_usd) ? `<span title="What this trade loses if the stop is hit.">At risk <b>${fmtUsd(o.risk_usd)}</b></span>` : ""}${isNum(o.leverage) ? num("Leverage", `${o.leverage}× ${esc(o.margin_mode || "")}`) : ""}</div>
    ${sg.reason ? `<div class="why">Why: ${esc(sg.reason)}</div>` : ""}
    ${o.ai ? `<div class="aiv">${aiVerdictHTML(o.ai)}</div>` : ""}
    <div class="do"><span class="left" data-exp="${tsMs(a.expires_at) || ""}"></span>
      <button class="btn primary" data-tr="approve" data-k="${esc(a.id)}" ${busy ? "disabled" : ""}>${busy ? "Sending…" : "Approve order"}</button>
      <button class="btn" data-tr="skip" data-k="${esc(a.id)}" ${busy ? "disabled" : ""} title="Do not place this order. The strategy keeps running.">Skip</button></div>
  </div>`;
}
export function paintBar(){
  if (!S.data) return;
  const tr = trading(), kill = !!tr.kill_switch;
  if (!T.ex && (T.formOpen || conns().some(c => c.kind !== "local"))) loadExchanges();   // for the exchanges' display names
  setHTML($("#bar"),
    (kill ? `<div class="banner kill" role="alert"><div class="grow"><b>All trading is stopped.</b> The kill switch is on: no orders are placed and new approval requests are skipped. Your strategies keep showing signals.</div>
      <button class="btn" data-tr="resume" ${T.killBusy ? "disabled" : ""}>${T.killBusy ? "Resuming…" : "Resume trading"}</button></div>` : "") +
    T.notices.map(n => `<div class="banner ${n.kind}" role="status"><div class="grow">${n.text}</div><button class="link" data-tr="notice-x" data-k="${n.id}">Dismiss</button></div>`).join("") +
    pendingApprovals().map(approvalHTML).join(""));
  setHTML($("#topkill"), conns().length && !kill ? `<button class="albtn" data-tr="kill" title="Emergency stop: closes the positions opentradingagents opened and stops placing orders.">Stop all trading</button>` : "");
  const np = positions().length; $("#n-trading").textContent = np ? np : "";
  const foot = FOOT + (conns().some(isLive) ? " Trading on a LIVE connection uses real money, and you can lose it." : "");
  if ($(".foot").textContent !== foot) $(".foot").textContent = foot;
  paintExpiry(); paintPosLive();
}
export function paintExpiry(){
  const t = now(); let gone = false;
  document.querySelectorAll("[data-exp]").forEach(el => {
    const ms = Number(el.dataset.exp) - t;
    if (!el.dataset.exp){ return; }
    if (ms <= 0){ gone = true; return; }
    const s = Math.ceil(ms / 1000), txt = `Expires in ${Math.floor(s / 60)}:${p2(s % 60)}`;
    if (el.textContent !== txt) el.textContent = txt;
  });
  if (gone) render();
}
export function paintPosLive(){
  const ps = positions();
  document.querySelectorAll("[data-pl]").forEach(el => {
    const p = ps.find(x => posKey(x) === el.dataset.pl), l = p && p.live;
    let t = DASH, c = "";
    if (el.dataset.f === "pnl"){ if (l && isNum(l.unrealized_pnl)){ t = fmtUsdS(l.unrealized_pnl); c = cls(l.unrealized_pnl); } }
    else if (l && isNum(l.liquidation)) t = fmtP(l.liquidation);
    if (el.textContent !== t) el.textContent = t;
    if (el.className !== c) el.className = c;
  });
}
export async function decide(id, approve){
  T.apprBusy[id] = true; paintBar();
  try { await post("/api/approvals/decide", {id, approve}); if (!approve) notice("Skipped. No order was placed."); }
  catch (e){ notice(`<b>${approve ? "The order was not placed." : "Could not skip."}</b> ${esc(e.message)}`, "bad"); }
  T.decided.add(id); delete T.apprBusy[id];
  await loadState(); paintBar();
}
export async function setKill(on){
  T.killBusy = true; paintBar();
  try {
    const j = await post("/api/kill", {on});
    if (S.data && S.data.trading) S.data.trading.kill_switch = j.kill_switch != null ? !!j.kill_switch : on;
    const n = (j.closed || []).length;
    if (on) notice(`Trading stopped.${n ? ` ${n} position${n === 1 ? " was" : "s were"} closed.` : " There were no open positions to close."}`);
    else notice("Trading resumed. Strategies set to Ask me or Auto can place orders again.");
  } catch (e){ notice(`<b>${on ? "Could not stop trading." : "Could not resume."}</b> ${esc(e.message)}${on ? " Close your positions on the exchange itself if you need to." : ""}`, "bad"); }
  T.killBusy = false; await loadState(); paint();
}
export function confirmKill(){
  const n = positions().length;
  askConfirm({title: "Stop all trading?", danger: true, ok: "Stop all trading",
    body: `<p>opentradingagents will <b>close every position it opened</b>${n ? ` (${n} open now)` : ""}, skip pending approval requests, and place no new orders until you press Resume.</p><p>Positions you opened yourself on the exchange are not touched.</p>`,
    onOk: () => setKill(true)});
}

export function askStopWatching(strategy, symbol){
  // a real position keeps running after the card goes: the strategy can no longer decide to
  // exit it, so only the stop it placed at the exchange is left looking after it
  const live = positions().find(p => p.strategy === strategy && p.symbol === symbol);
  if (!live) return deactivate(strategy, symbol);
  const c = connBy(live.connection);
  askConfirm({title: "Stop watching while a trade is open?", danger: isLive(c), ok: "Stop watching anyway",
    body: `<p><b>${esc(strategy)} is in a ${esc(live.side)} on ${esc(symbol)}</b> on ${esc(c ? exName(c) : live.connection)}${isLive(c) ? " with real money" : ""}.</p>
      <p>Stopping here only stops the watching. The position stays open, and because the strategy
      will no longer be deciding anything, <b>nothing will close it except the stop-loss it already
      placed at the exchange</b>.</p>
      <p>If you only want it to stop trading, set its trading to <b>Off</b> instead: it keeps
      watching, opens nothing new, and still closes this position when the strategy decides to
      exit. To close the position right now, press <b>Stop all trading</b>.</p>`,
    onOk: () => deactivate(strategy, symbol)});
}

/* per-strategy trading control (Active detail) */
/* AI filter */
export const aiFilter = () => trading().ai_filter || {};
export const fmtR = v => isNum(v) ? `${sign(v)}${Math.abs(v).toFixed(1)}R` : DASH;
export const DEC = {approve: "Approve", half: "Half size", veto: "Veto"};
export function fmtConf(c){ return isNum(c) ? (c <= 1 ? `${Math.round(c * 100)}% confident` : `confidence ${c}`) : c ? `confidence ${esc(c)}` : ""; }
export function aiVerdictHTML(ai){
  if (!ai.decision) return `<b>AI filter:</b> no answer${ai.error ? ` (${esc(ai.error)})` : ""}. This order was not reviewed.`;
  const extra = [fmtConf(ai.confidence), ai.news_checked === true ? "news checked" : ai.news_checked === false ? "news not checked" : "", ai.model ? esc(ai.model) : ""].filter(Boolean).join(" · ");
  return `<b>AI filter: <span class="${ai.decision === "veto" ? "veto" : ""}">${DEC[ai.decision] || esc(ai.decision)}</span></b>${ai.decision === "half" ? " (the quantity above is already halved)" : ""}${ai.reason ? ` — ${esc(ai.reason)}` : ""}${extra ? ` <span class="faint">${extra}</span>` : ""}`;
}
export function outcomeHTML(r){
  const o = String(r.outcome || r.decision || ""), l = o.toLowerCase();
  const c = l.includes("veto") ? "veto" : l.includes("skip") || l.includes("without") ? "skip" : "";
  return `<span class="dec ${c}">${esc(l === "halved" ? "Half size" : human(o))}</span>`;
}
export function aiNoteHTML(s){
  if (s.action !== "long" && s.action !== "short") return "";
  const r = (aiFilter().recent || []).find(x => x.strategy === s.strategy && x.symbol === s.symbol && x.bar_ts === s.bar_ts);
  return r ? ` · AI: ${outcomeHTML(r)}` : "";
}
export function aiStatsHTML(st){
  if (!st || !st.reviews) return `<p class="note" style="padding-top:0">No reviews yet.</p>`;
  const n = v => isNum(v) ? v : 0, vr = st.vetoed_r, ar = n(st.approved_r) + n(st.half_r);
  const cell = (k, tip, v, sub) => `<div><div class="k">${k}${itip(tip)}</div><div class="v">${v}</div><div class="s">${sub || "&nbsp;"}</div></div>`;
  const R = "R is the amount a trade puts at risk: +1R made as much as it risked, −1R hit its stop.";
  const verdict = !n(st.veto) || !n(st.known) || !isNum(vr) || !vr ? ""
    : vr < 0 ? `Vetoed signals would have made <b class="down">${fmtR(vr)}</b> in the simulation, so <b class="up">the filter saved ${Math.abs(vr).toFixed(1)}R</b>.`
    : `The filter vetoed signals that went on to win <b class="up">${fmtR(vr)}</b> in the simulation, so <b class="down">it has cost ${vr.toFixed(1)}R so far</b>.`;
  return `<div class="grid meta4 aigrid">
    ${cell("Reviews", `Entry signals Claude has reviewed.${n(st.failed) ? ` ${st.failed} got no answer.` : ""} The outcome is known for ${n(st.known)}; ${n(st.pending)} still open (their simulated trade has not closed yet).`, n(st.reviews), `${n(st.approve)} approved · ${n(st.half)} half · ${n(st.veto)} vetoed`)}
    ${cell("Vetoed signals", `What the vetoed signals went on to make in the simulation. Negative is good: those were losses avoided. ${!n(st.veto) ? "Nothing has been vetoed yet, so there is no verdict on the filter. " : ""}${R}`, `<span class="${vr < 0 ? "up" : vr > 0 ? "down" : ""}">${n(st.veto) ? fmtR(vr) : DASH}</span>`, vr < 0 ? "losses avoided" : vr > 0 ? "winners missed" : "")}
    ${cell("Approved signals", `What the approved and half-size signals made in the simulation. ${R}`, n(st.approve) + n(st.half) ? `<span class="${cls(ar)}">${fmtR(ar)}</span>` : DASH, n(st.half) && isNum(st.half_r) ? `half size ${fmtR(st.half_r)}` : "")}
    ${cell("Cost so far", "Claude usage spent on these reviews.", isNum(st.cost_usd) ? fmtUsd(st.cost_usd) : DASH, "")}
  </div>${verdict ? `<p class="aisum">${verdict}</p>` : ""}`;
}
export function aiRecentHTML(list, withMarket){
  if (!list.length) return "";
  return `<div class="tw"><table><thead><tr><th>Reviewed</th>${withMarket ? "<th>Market</th>" : ""}<th>Signal</th><th>AI decision</th><th>Reason</th><th class="num">Cost</th></tr></thead><tbody>${
    list.map(r => `<tr><td>${isNum(r.at) ? fmtDT(tsMs(r.at)) : DASH}</td>${withMarket ? `<td><span style="font-weight:600">${esc(r.symbol || "")}</span> <span class="faint">${esc(r.strategy || "")}</span></td>` : ""}<td><b class="${actCls(r.action)}" style="font-weight:600;font-size:12px">${actWord(r.action) || esc(r.action || "")}</b></td>
      <td>${outcomeHTML(r)}</td><td class="mut why">${esc(r.reason || r.error || "")}${r.error && r.reason && !String(r.reason).includes(r.error) ? ` <span class="faint">(${esc(r.error)})</span>` : ""}${isNum(r.confidence) ? ` <span class="faint">${fmtConf(r.confidence)}</span>` : ""}</td><td class="num mut">${isNum(r.cost_usd) ? "$" + r.cost_usd.toFixed(3) : DASH}</td></tr>`).join("")
  }</tbody></table></div>`;
}
export async function setTrade(id, connection, mode, ai){
  const it = byId(id); if (!it) return;
  const prev = it.trade, body = {strategy: it.strategy, symbol: it.symbol, connection, mode};
  if (ai != null) body.ai_filter = ai;
  it.trade = {...(prev || {}), connection, mode, ...(ai != null ? {ai_filter: ai} : {})}; T.setBusy = id; delete T.setErr[id]; paint();
  try { await post("/api/trade-settings", body); }
  catch (e){ const cur = byId(id); if (cur) cur.trade = prev; T.setErr[id] = `Not saved: ${e.message}`; }
  T.setBusy = null; await loadState(); paint();
}
export function chooseTrade(id, connection, mode){
  const it = byId(id); if (!it) return;
  if (!connection) return setTrade(id, null, "off");
  if (mode !== "auto") return setTrade(id, connection, mode);
  const c = connBy(connection);
  askConfirm({title: "Place orders automatically?", ok: "Turn on Auto", danger: isLive(c),
    body: `<p>Orders will be placed on <b>${esc(exName(c))} (${netWord(c)})</b> without asking, every time ${esc(it.strategy)} signals on ${esc(it.symbol)}.</p>
      ${isLive(c) ? `<p><b>This connection uses real money.</b> You can lose it.</p>` : `<p>This is a testnet connection, so no real money is involved.</p>`}
      <p>You can switch back to Ask me or Off at any time, or press Stop all trading.</p>`,
    onOk: () => setTrade(id, connection, "auto"), onCancel: () => paintDetailFresh()});
}
export function paintDetailFresh(){ const el = $("#detail"); el._h = null; paint(); }   // resets a <select> the user changed but did not confirm

/* trading tab */
export function journalHTML(e, timeOnly){
  const sym = esc(e.symbol || ""), side = e.side ? `<span class="${sideOf(e.side) === "short" ? "down" : "up"}">${sideOf(e.side) === "short" ? "SHORT" : "LONG"}</span> ` : "";
  const on = e.connection ? ` on ${esc(e.connection)}` : "", why = [...(Array.isArray(e.reasons) ? e.reasons : []), e.reason, e.error].filter(Boolean).map(esc).join("; ");
  let t;
  switch (e.event){
    case "opened": t = `Opened ${side}${sym}${isNum(e.qty) ? ` · ${fmtQty(e.qty)}` : ""}${isNum(e.entry) ? ` at ${fmtP(e.entry)}` : ""}${on}`; break;
    case "closed": t = `Closed ${side}${sym}${isNum(e.exit) ? ` at ${fmtP(e.exit)}` : ""}${isNum(e.pnl) ? ` · <span class="${cls(e.pnl)}">${fmtUsdS(e.pnl)}</span>` : ""}${on}`; break;
    case "rejected": t = `<span class="down">Order rejected</span> for ${side}${sym}${on}`; break;
    case "failed": t = `<span class="down">Order failed</span> for ${side}${sym}${on}`; break;
    case "skipped": t = `Skipped ${side}${sym}${on}`; break;
    case "vetoed": t = `<span class="down">AI vetoed</span> ${side}${sym}${on}`; break;
    case "approval_requested": t = `Asked for your approval: ${side}${sym}${on}`; break;
    case "kill_switch": t = e.on === false ? "Kill switch turned off. Trading resumed." : "Kill switch turned on. All trading stopped."; break;
    case "connection_added": t = `Connection ${esc(e.connection || e.name || "")} added`; break;
    case "connection_removed": t = `Connection ${esc(e.connection || e.name || "")} removed`; break;
    case "trade_settings": t = `${esc(e.strategy || "")} on ${sym} set to ${e.mode === "auto" ? "Auto" : e.mode === "ask" ? "Ask me" : "Off"}${e.connection && e.mode !== "off" ? on : ""}${e.ai_filter === true ? ", AI filter on" : e.ai_filter === false ? ", AI filter off" : ""}`; break;
    default: t = esc(human(e.event || "event")) + (sym ? ` · ${sym}` : "");
  }
  const ai = e.ai && e.event === "opened" && e.ai.decision ? `AI filter: ${e.ai.decision === "half" ? "half size" : e.ai.decision === "approve" ? "approved" : esc(e.ai.decision)}${e.ai.reason ? ` — ${esc(e.ai.reason)}` : ""}` : "";
  const sub = [e.strategy && e.event !== "trade_settings" ? esc(e.strategy) : "", why, ai].filter(Boolean).join(" · ");
  return `<div class="jrow"><span class="t">${isNum(e.at) ? (timeOnly ? fmtClock(tsMs(e.at)) : fmtDT(tsMs(e.at))) : ""}</span><span>${t}</span>${sub ? `<span class="x">${sub}</span>` : ""}</div>`;
}
export function formHTML(){
  const f = T.form, cc = ccxtState(), tr = trading(), locals = tr.local_adapters || (T.ex && T.ex.local_adapters) || [];
  const fld = (label, inner, hint, forId, tipText) => `<div class="lab">${label ? `<label ${forId ? `for="${forId}"` : ""}>${label}</label>` : ""}${itip(tipText)}</div><div class="f">${inner}${hint || ""}</div>`;
  const hint = (t, warn) => `<div class="hint ${warn ? "warn" : ""}">${t}</div>`;
  const kind = `<span class="seg">${[["ccxt", "Exchange"], ["local", "Local adapter"]].map(([k, l]) => `<button type="button" data-tr="kind" data-v="${k}" aria-pressed="${f.kind === k}">${l}</button>`).join("")}</span>`;
  let rows = fld("Connect to", kind, f.kind === "local" ? hint("Copy <code>dashboard/adapters/TEMPLATE.py</code> to <code>~/.opentradingagents/adapters/</code> to add your own.") : "", "", "Exchange: one of the supported futures exchanges.\nLocal adapter: for a broker opentradingagents does not support yet, through a small file you write.");
  let ready = true;
  if (f.kind === "ccxt"){
    const picked = exList().find(e => e.id === f.exchange);
    if (!cc.installed && !(picked && picked.kind)){
      const nat = exList().filter(e => e.kind);
      return `<div class="form">${rows}${nat.length ? fld("No install needed", nat.map(e => `<button type="button" class="btn" data-tr="ex" data-k="${esc(e.id)}">${esc(e.name)}</button>`).join(" "), hint("Talks to its own API directly, so it works without the download below.")) : ""}</div><div class="setup"><p><b>One-time setup.</b> Exchange support is a download of about 60 MB, around a minute.</p>
        ${cc.installing ? `<span class="mut">Installing exchange support… You can keep using the rest of the dashboard.</span><div class="bar"><b></b></div>`
          : `${cc.error ? `<p class="down" style="color:var(--down)">The install did not finish: ${esc(cc.error)}</p>` : ""}<button class="btn primary" data-tr="install">${cc.error ? "Try the install again" : "Install exchange support"}</button>`}</div>`;
    }
    const xs = exList(), x = xs.find(e => e.id === f.exchange);
    if (!xs.length){ rows += fld("Exchange", `<span class="mut">${T.exBusy ? "Loading the list of exchanges…" : "The list of exchanges did not load."}</span>${T.exBusy ? "" : ` <button type="button" class="link" data-tr="ex-reload">Try again</button>`}`); ready = false; }
    else if (!x){
      const q = f.q.trim().toLowerCase(), hits = xs.filter(e => !q || String(e.name).toLowerCase().includes(q) || String(e.id).toLowerCase().includes(q));
      rows += fld("Exchange", `<input class="in" id="ff-q" data-ff="q" placeholder="Search ${xs.length} exchanges" autocomplete="off" spellcheck="false">
        <div class="exlist" role="listbox" aria-label="Exchanges">${hits.map(e => `<button type="button" role="option" data-tr="ex" data-k="${esc(e.id)}"><span>${esc(e.name)}</span>${e.testnet ? `<span class="tag">${esc((e.practice_name || "testnet").toLowerCase())} available</span>` : ""}</button>`).join("") || `<div class="none">No exchange matches “${esc(f.q)}”.</div>`}</div>`,
        "", "ff-q", "Futures accounts only. Not sure which? Bybit and Binance both have a free testnet, and Fortell's evaluation is paper money.");
      ready = false;
    } else {
      rows += fld("Exchange", `<div class="inline"><b style="font-weight:600">${esc(x.name)}</b>${x.testnet ? `<span class="tag">${esc((x.practice_name || "testnet").toLowerCase())} available</span>` : `<span class="tag live">no testnet</span>`}<button type="button" class="link" data-tr="ex-clear">Change</button></div>`);
      rows += fld("Testnet", `<div class="inline"><button type="button" class="sw" role="switch" data-tr="testnet" aria-checked="${f.testnet}" aria-label="Use the testnet" ${x.testnet && !x.fixed_testnet ? "" : "disabled"}></button><span>${f.testnet ? "On: practice with fake money" : "Off: real money"}</span></div>`,
        x.fixed_testnet ? hint(esc(x.note || "")) : !x.testnet ? hint(`${esc(x.name)} has no testnet: this connection trades real money.`, true)
          : f.testnet ? (x.practice_keys_url ? hint(`<a class="link" href="${esc(x.practice_keys_url)}" target="_blank" rel="noopener">Create ${esc(x.practice_name || "testnet")} keys here</a>`) : "")
          : hint("Real money: orders use your actual funds.", true), "",
        `${x.practice_name || "The testnet"} is a practice copy of ${x.name} with fake money. It needs its own API keys; they are different from your normal keys. Switch it off only once you have watched the strategy trade there.`);
    }
  } else {
    rows += fld("Adapter", locals.length ? `<span class="seg">${locals.map(a => `<button type="button" data-tr="adapter" data-v="${esc(a)}" aria-pressed="${f.adapter === a}">${esc(a)}</button>`).join("")}</span>` : `<span class="mut">No local adapters found yet.</span>`);
    ready = !!f.adapter;
  }
  if (ready){
    const lev = Number(f.leverage), x = exList().find(e => e.id === f.exchange);
    rows += fld("Name", `<input class="in" id="ff-name" data-ff="name" placeholder="e.g. bybit-testnet" autocomplete="off" spellcheck="false" maxlength="40">`, "", "ff-name", "Your own label for this connection.");
    rows += fld("Leverage", `<input class="in" id="ff-lev" data-ff="leverage" type="number" min="1" max="125" step="1" style="max-width:88px">`,
      lev > 3 ? hint(`At ${lev}× a move of about ${(100 / lev).toFixed(lev > 20 ? 1 : 0)}% against you wipes out the whole position. Beginners should stay at 1×.`, true) : "", "ff-lev", "1× means no borrowing. Higher leverage multiplies losses as well as gains.");
    rows += fld("Margin mode", `<span class="seg">${[["isolated", "Isolated"], ["cross", "Cross"]].map(([k, l]) => `<button type="button" data-tr="margin" data-v="${k}" aria-pressed="${f.margin_mode === k}">${l}</button>`).join("")}</span>`,
      f.margin_mode === "cross" ? hint("Cross: one bad trade can drain your whole futures balance.", true) : "", "",
      "Isolated: a position can only lose the money set aside for it. Recommended.\nCross: positions share your whole futures balance, so one bad trade can drain all of it.");
    rows += fld("Stop everything after losing", `<span class="inline">$<input class="in" id="ff-floor" data-ff="floor" type="number" min="1" step="1" style="max-width:110px" placeholder="e.g. 50"></span>`,
      hint("Once this account is down by that much, every position is closed and no new orders are placed until you change it.", !f.floor),
      "ff-floor", "Your floor, in dollars, counted from this account's balance right now. The one limit nobody should leave at a default.");
    rows += fld("API key", `<input class="in" id="ff-key" data-ff="api_key" type="password" autocomplete="off" spellcheck="false">`, "", "ff-key");
    if (!(x && x.no_secret)) rows += fld("API secret", `<input class="in" id="ff-sec" data-ff="secret" type="password" autocomplete="new-password" spellcheck="false">`, "", "ff-sec", f.kind === "local" ? "Leave both empty if your adapter does not need keys." : "");
    if (x && x.needs_password) rows += fld("Passphrase", `<input class="in" id="ff-pw" data-ff="password" type="password" autocomplete="new-password" spellcheck="false">`, "", "ff-pw", `${x.name} asks you to set this when you create the API key.`);
    rows += fld("", `<button class="btn primary" type="submit" ${T.formBusy ? "disabled" : ""}>${T.formBusy ? "Testing your keys…" : "Connect &amp; test"}</button>${itip("opentradingagents checks the keys by reading your balance, then saves them. Nothing is bought or sold.")}`);
  }
  return `<form data-tr-form="conn" autocomplete="off"><div class="form">${rows}</div></form>${T.formMsg && !T.formMsg.ok ? `<div class="fmsg" role="status"><span class="bad">${esc(T.formMsg.text)}</span></div>` : ""}`;
}
export const journal = () => (trading().journal || []).slice().sort((x, y) => (tsMs(y.at) || 0) - (tsMs(x.at) || 0));   // newest first, whatever order it arrives in
export const TSUBS = [["overview", "Overview"], ["connections", "Connections"], ["ai", "AI filter"], ["activity", "Activity"], ["limits", "Limits"]];
export const JCAT = {opened: "trades", closed: "trades", approval_requested: "trades", rejected: "problems", failed: "problems", skipped: "problems", vetoed: "ai",
  trade_settings: "settings", kill_switch: "settings", connection_added: "settings", connection_removed: "settings"};
export const jIn = (e, f) => f === "all" || JCAT[e.event] === f || (f === "ai" && e.ai && (e.ai.decision === "half" || e.event === "skipped"));
export function dayLabel(ms){
  const d = new Date(ms), t = new Date(), y = new Date(Date.now() - 864e5);
  return d.toDateString() === t.toDateString() ? "Today" : d.toDateString() === y.toDateString() ? "Yesterday" : fmtDay(ms, d.getFullYear() !== t.getFullYear());
}
export function positionsTableHTML(ps){
  return `<div class="tw"><table><thead><tr><th>Market</th><th>Side</th><th class="num">Quantity</th><th class="num">Entry</th><th class="num">Unrealized P/L</th><th class="num">Liquidation${itip(`If the price reaches this level the exchange closes the position and its margin is lost.`)}</th><th class="num">Stop</th><th class="num">Target</th><th>Exchange</th><th>Opened</th></tr></thead><tbody>${
    ps.map(p => { const c = connBy(p.connection), k = esc(posKey(p)); return `<tr><td><button class="link" data-id="${esc(idOf(p.strategy, p.symbol))}" style="font-weight:600;color:inherit">${esc(p.symbol)}</button> <span class="faint">${esc(p.strategy)}</span></td><td>${sideHTML(p.side)}</td><td class="num">${fmtQty(p.qty)}</td><td class="num">${fmtP(p.entry)}</td>
      <td class="num"><span data-pl="${k}" data-f="pnl"></span></td><td class="num"><span data-pl="${k}" data-f="liq"></span></td><td class="num">${fmtP(p.stop)}</td><td class="num">${fmtP(p.target)}</td><td>${esc(p.connection || "")} ${netTag(c)}</td><td class="mut">${isNum(p.opened_at) ? fmtDT(tsMs(p.opened_at)) : DASH}</td></tr>`; }).join("")
  }</tbody></table></div>`;
}
export function overviewHTML(){
  const tr = trading(), cs = conns(), ps = positions(), kill = !!tr.kill_switch, ap = pendingApprovals(), log = journal();
  const live = cs.filter(isLive).length, on = active().filter(a => a.trade && a.trade.connection && a.trade.mode && a.trade.mode !== "off"), auto = on.filter(a => a.trade.mode === "auto").length;
  const today = new Date().toDateString(), closed = log.filter(e => e.event === "closed" && isNum(e.pnl) && isNum(e.at) && new Date(tsMs(e.at)).toDateString() === today), pnl = closed.reduce((s, e) => s + e.pnl, 0);
  const cell = (k, v, s) => `<div><div class="k">${k}</div><div class="v">${v}</div><div class="s">${s || "&nbsp;"}</div></div>`;
  const status = kill ? cell("Trading", `<span class="down">Stopped</span>`, "by the kill switch")
    : !cs.length ? cell("Trading", `<span class="mut">Not set up</span>`, "no exchange connected")
    : on.length ? cell("Trading", "Running", `${auto} automatic · ${on.length - auto} ask first`)
    : cell("Trading", `<span class="mut">Idle</span>`, "no strategy is set to trade");
  return `<div class="grid ov5">
      ${status}
      ${cell("Connections", cs.length, cs.length ? `${cs.length - live} testnet · ${live ? `<span style="color:var(--warn)">${live} LIVE</span>` : "0 live"}` : `<a class="link" href="#trading/connections">Connect an exchange</a>`)}
      ${cell("Open positions", ps.length, ps.length ? esc([...new Set(ps.map(p => p.symbol))].join(", ")) : "none")}
      ${cell("Today's profit / loss" + itip("Profit and loss of the trades opentradingagents closed today, added up. Open positions are not included."), closed.length ? `<span class="${cls(pnl)}">${fmtUsdS(pnl)}</span>` : `<span class="mut">${fmtUsd(0)}</span>`, `${closed.length} closed`)}
      ${cell("Pending approvals" + itip("Orders that a strategy set to Ask me wants to place. Each one expires if you do not answer in time."), ap.length, "")}
    </div>
    ${!cs.length ? `<p class="note">Nothing is traded until you <a class="link" href="#trading/connections">connect an exchange</a>.</p>` : ""}
    ${ap.length ? `<div class="sec"><h3>Pending approvals</h3></div><div class="jlist">${ap.map(a => {
      const sg = a.signal || {}, o = a.order || {}, c = connBy(a.connection), side = sideOf(sg.action || o.side);
      return `<div class="jrow"><span class="t" data-exp="${tsMs(a.expires_at) || ""}"></span><span><span class="${side === "short" ? "down" : "up"}">${side === "short" ? "SHORT" : "LONG"}</span> ${esc(sg.symbol || o.symbol || "")} · ${fmtQty(o.qty)} at about ${fmtP(isNum(o.price) ? o.price : sg.ref_price)} on ${esc(a.connection || "")} ${netTag(c)} <button class="link" data-tr="goto-appr" data-k="${esc(a.id)}" style="margin-left:8px">Review</button></span>
        <span class="x">${esc(sg.strategy || "")}${o.ai && o.ai.decision ? ` · AI filter: ${(DEC[o.ai.decision] || esc(o.ai.decision)).toLowerCase()}` : ""}</span></div>`; }).join("")}</div>` : ""}
    <div class="sec"><h3>Open positions${itip("Positions opentradingagents opened for you. Profit, loss and the liquidation price come from the exchange and refresh about every 15 seconds.")}</h3></div>
    ${ps.length ? positionsTableHTML(ps) : `<p class="note" style="padding-top:0">No open positions.</p>`}
    <div class="sec"><h3>Recent activity</h3><span class="aux">${log.length ? `<a class="link" href="#trading/activity">View all activity →</a>` : ""}</span></div>
    ${log.length ? `<div class="jlist">${log.slice(0, 5).map(e => journalHTML(e)).join("")}</div>` : `<p class="note" style="padding-top:0">Nothing yet.</p>`}
    ${cs.length || kill ? `<div class="sec"><h3>Emergency stop${itip("Stops everything at once: closes the positions opentradingagents opened, skips pending approval requests, and places no new orders until you resume.")}</h3></div><div class="trow">
      ${kill ? `<button class="btn primary" data-tr="resume" ${T.killBusy ? "disabled" : ""}>Resume trading</button>` : `<button class="btn stop" data-tr="kill" ${T.killBusy ? "disabled" : ""}>Stop all trading</button>`}</div>` : ""}`;
}
export function aiTabHTML(){
  const af = aiFilter(), st = af.stats, cfg = af.settings || {}, anyOn = active().some(a => a.trade && a.trade.ai_filter), rec = af.recent || [];
  const setup = [cfg.model ? `Model ${esc(cfg.model)}${cfg.fallback_model ? `, then ${esc(cfg.fallback_model)}` : ""}` : "", isNum(cfg.timeout_seconds) ? `gives up after ${cfg.timeout_seconds} s` : "",
    cfg.on_failure ? (cfg.on_failure === "trade" ? "no answer: trade anyway" : "no answer: skip the trade") : "", cfg.web_search != null ? (cfg.web_search ? "news search on" : "news search off") : "", isNum(cfg.max_budget_usd) ? `at most ${fmtUsd(cfg.max_budget_usd)} per review` : ""].filter(Boolean).join(" · ");
  const intro = "When it is on for a strategy, Claude checks each entry signal for breaking news, unusually large moves and big upcoming events before it is traded, and can approve it, halve it or veto it. The results here score those decisions against the strategy's own rule-based simulation. Turn the filter on per strategy in the Active tab, under Trading.";
  return `<div class="sec"><h3>AI filter results${itip(intro)}</h3><span class="aux">${af.available === false ? `<span class="down">Claude Code not found on this computer</span>` : anyOn ? "all strategies together" : "off for every strategy"}</span></div>
    ${!st || !st.reviews ? `<p class="note" style="padding-top:0">${af.available === false ? "The AI filter needs Claude Code installed and signed in." : "No reviews yet."}</p>`
      : aiStatsHTML(st) + `<div class="sec"><h3>Recent reviews</h3><span class="aux">${rec.length ? "newest first" : ""}</span></div>` + (rec.length ? aiRecentHTML(rec.slice(0, T.aiShow), true) : `<p class="note" style="padding-top:0">None yet.</p>`)
        + (rec.length > T.aiShow ? `<div class="morerow"><button class="btn" data-tr="ai-more">Show more</button><span class="faint">${T.aiShow} of ${rec.length}</span></div>` : "")}
    ${setup ? `<div class="sec"><h3>How it is set up</h3></div><p class="note" style="padding-top:0">${setup}.</p>` : ""}`;
}
export function activityHTML(){
  const all = journal(), f = T.actFilter, list = all.filter(e => jIn(e, f)), shown = list.slice(0, T.actShow);
  const chips = [["all", "All"], ["trades", "Trades"], ["problems", "Problems"], ["ai", "AI"], ["settings", "Settings"]];
  let day = "", rows = "";
  for (const e of shown){
    const d = isNum(e.at) ? dayLabel(tsMs(e.at)) : "";
    if (d !== day){ rows += `<div class="dayh">${esc(d || "Undated")}</div>`; day = d; }
    rows += journalHTML(e, true);
  }
  return `<div class="chips"><span class="seg" role="group" aria-label="Filter activity">${chips.map(([k, l]) => { const n = all.filter(e => jIn(e, k)).length; return `<button data-tr="act-filter" data-v="${k}" aria-pressed="${k === f}">${l}<span class="n">${n}</span></button>`; }).join("")}</span></div>
    ${shown.length ? `<div class="jlist">${rows}</div>` : `<p class="note">${all.length ? "Nothing of this kind yet." : "Nothing yet."}</p>`}
    ${list.length > shown.length ? `<div class="morerow"><button class="btn" data-tr="act-more">Show more</button><span class="faint">${shown.length} of ${list.length}</span></div>` : ""}`;
}
export function limitsHTML(){
  const tr = trading(), L = tr.limits || {}, X = tr.execution || {}, na = `<span class="mut">set in ~/.opentradingagents/config.yaml</span>`;
  const usd = v => isNum(v) ? fmtUsd(v, v % 1 ? 2 : 0) : na, num = v => isNum(v) ? String(v) : na;
  const syms = Array.isArray(L.allowed_symbols) ? (L.allowed_symbols.length ? esc(L.allowed_symbols.join(", ")) : "Any market") : na;
  const rows = [
    ["Max risk per trade", usd(L.max_risk_per_trade_usd), "The most a single trade may lose if its stop is hit. A strategy's own risk setting can be lower, never higher."],
    ["Max position size", usd(L.max_notional_usd), "The largest position value allowed, leverage included."],
    ["Max open positions", num(L.max_open_positions), "While this many positions are open, new entries are rejected."],
    ["Max daily loss", usd(L.max_daily_loss_usd), "Once today's losses reach this amount, no new orders are placed for the rest of the day."],
    ["Max orders per hour", num(L.max_orders_per_hour), "A brake in case a strategy starts firing far more often than it should."],
    ["Allowed symbols", syms, "Only these markets may be traded. An empty list means any market."],
    ["Max slippage", isNum(X.max_slippage_pct) ? `${X.max_slippage_pct}%` : na, "An entry only fills within this distance of the current price; whatever does not fill is cancelled."],
    ["Stale-signal limit", isNum(X.max_signal_drift) ? `${Math.round(X.max_signal_drift * 100)}% of the stop distance` : na, "An entry is skipped if, by the time it is placed, price has already moved this far from the signal price."],
  ];
  return `<div class="sec"><h3>Hard limits${itip("Checked before every order, for every strategy. They cannot be changed from this page.")}</h3></div>
    <div class="tw"><table><thead><tr><th>Limit</th><th style="width:70%">Value</th></tr></thead><tbody>${rows.map(([k, v, d]) => `<tr><td style="font-weight:600">${k}${itip(d)}</td><td>${v}</td></tr>`).join("")}</tbody></table></div>
    <p class="note">Change them by asking Claude, or edit <code>~/.opentradingagents/config.yaml</code>.</p>`;
}
export function paintTrading(){
  const tr = trading(), cs = conns(), cc = ccxtState(), sub = TSUBS.some(t => t[0] === T.sub) ? T.sub : "overview";
  if (cc.installed && !(T.ex && (T.ex.exchanges || []).length) && !T.exAfter){ T.exAfter = true; loadExchanges(true); }   // list is empty until the install is done
  else if (!T.ex) loadExchanges();
  const count = {connections: cs.length || "", overview: pendingApprovals().length ? `<i class="dot" title="An order is waiting for your approval"></i>` : ""};
  setHTML($("#tr-head"), `<h2>Trading</h2><nav class="tabs subtabs" aria-label="Trading sections">${TSUBS.map(([k, l]) =>
    `<a href="#trading${k === "overview" ? "" : "/" + k}" aria-current="${k === sub ? "page" : "false"}">${l}${k === "overview" ? count.overview : count[k] ? `<span class="n">${count[k]}</span>` : ""}</a>`).join("")}</nav>`);
  const isConn = sub === "connections", open = T.formOpen == null ? !cs.length : T.formOpen;
  setHTML($("#tr-main"), sub === "overview" ? overviewHTML() : sub === "ai" ? aiTabHTML() : sub === "activity" ? activityHTML() : sub === "limits" ? limitsHTML() : "");
  $("#tr-conn").hidden = !isConn; $("#tr-formhead").hidden = $("#tr-connwrap").hidden = !(isConn && open);
  if (!isConn) return;
  setHTML($("#tr-conn"), `<div class="sec"><h3>Connections</h3><span class="aux">${cs.length && tr.keys_stored_in ? `keys kept in ${esc(tr.keys_stored_in)}` : ""}${open ? "" : ` <button class="btn primary" data-tr="form-open" style="margin-left:12px">+ Connect exchange</button>`}</span></div>
    ${T.formMsg && T.formMsg.ok ? `<p class="fmsg" role="status"><span class="ok">${esc(T.formMsg.text)}</span> <span class="mut">Next: set a strategy's Trading mode in the Active tab.</span></p>` : ""}` +
    (cs.length ? `<div class="tw"><table><thead><tr><th>Name</th><th>Exchange</th><th></th><th class="num">Leverage</th><th>Margin</th><th>Added</th><th></th></tr></thead><tbody>${
      cs.map(c => { const busy = T.connBusy[c.name], m = T.connMsg[c.name]; return `<tr><td style="font-weight:600">${esc(c.name)}</td><td>${esc(exName(c))}</td><td>${netTag(c)}${isLive(c) ? ` <span class="faint">real money</span>` : ""}</td><td class="num">${isNum(c.leverage) ? c.leverage + "×" : DASH}</td><td>${esc(human(c.margin_mode || ""))}</td><td class="mut">${isNum(c.added_at) ? fmtDay(tsMs(c.added_at)) : DASH}</td>
        <td class="acts wrap">${m ? `<span class="${m.ok ? "up" : "down"}">${esc(m.text)}</span> ` : ""}<button class="btn" data-tr="conn-test" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "test" ? "Testing…" : "Test"}</button><button class="btn danger" data-tr="conn-remove" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "remove" ? "Removing…" : "Remove"}</button></td></tr>`; }).join("")
    }</tbody></table></div>` : `<p class="note" style="padding-top:0">No exchange connected yet.</p>`));
  if (!open) return;
  setHTML($("#tr-formhead"), `<div class="sec formhead"><h3>${cs.length ? "Connect another exchange" : "Connect an exchange"}</h3>${cs.length ? `<button class="link" data-tr="form-close">Close</button>` : ""}</div>
    ${cs.length ? "" : ""}`);
  setHTML($("#tr-safe"), `<div class="safe" role="note"><h4>Before you enter API keys</h4><ul>
      <li><b>Type keys only on this page</b>, never into the Claude chat.</li>
      <li>Stored in <b>${esc(tr.keys_stored_in || "a private store")}</b> on this computer.</li>
      <li>Use a <b>trade-only key, withdrawals disabled</b>, restricted to your IP if possible.</li>
      <li><b>Start on testnet</b>: fake money, so mistakes cost nothing.</li></ul></div>`);
  const fe = $("#tr-form"), a = document.activeElement, ff = a && fe.contains(a) ? a.dataset.ff : null;
  let caret = null; try { caret = ff && a.type !== "number" ? a.selectionStart : null; } catch (e){ /* not a text field */ }
  const fresh = setHTML(fe, formHTML());
  fe.querySelectorAll("[data-ff]").forEach(i => { if (fresh || i !== document.activeElement){ const v = String(T.form[i.dataset.ff] ?? ""); if (i.value !== v) i.value = v; } });
  if (fresh && ff){ const n = fe.querySelector(`[data-ff="${ff}"]`); if (n){ n.focus(); try { if (caret != null) n.setSelectionRange(caret, caret); } catch (e){ /* ignore */ } } }
}
export function autoName(){
  const f = T.form, xa = exList().find(e => e.id === f.exchange);
  if (!f.nameAuto) return;
  const suffix = f.testnet && !(xa && xa.fixed_testnet) ? "-testnet" : "";   // a venue with one account kind needs no suffix
  f.name = f.kind === "local" ? f.adapter : f.exchange ? `${f.exchange}${suffix}` : "";
}
export async function submitConnection(){
  const f = T.form, x = exList().find(e => e.id === f.exchange), name = f.name.trim(), lev = Number(f.leverage);
  const bad = !name ? "Give the connection a name." : !(lev >= 1) ? "Leverage must be 1 or more."
    : !(Number(f.floor) > 0) ? "Set the most you are willing to lose on this account."
    : f.kind === "ccxt" && !f.api_key.trim() ? "Enter your API key."
    : f.kind === "ccxt" && !(x && x.no_secret) && !f.secret.trim() ? "Enter both the API key and the API secret."
    : f.kind === "ccxt" && x && x.needs_password && !f.password ? `${x.name} also needs the passphrase you set for this key.` : "";
  if (bad){ T.formMsg = {ok: false, text: bad}; paint(); return; }
  const body = {name, max_total_loss_usd: Number(f.floor),
    kind: (x && x.kind) || f.kind, testnet: f.kind === "ccxt" ? !!f.testnet : false, leverage: lev, margin_mode: f.margin_mode, api_key: f.api_key.trim(), secret: f.secret.trim()};
  if (f.kind === "ccxt") body.exchange = f.exchange; else body.adapter = f.adapter;
  if (x && x.needs_password) body.password = f.password;
  T.formBusy = true; T.formMsg = null; paint();
  try {
    const j = await post("/api/connections/add", body);
    T.formMsg = {ok: true, text: `Connected to ${j.exchange || name}${j.testnet ? " testnet" : ""}.${isNum(j.balance) ? ` Balance: ${j.balance.toLocaleString("en-US", {maximumFractionDigits: 2})} ${j.currency || ""}.` : ""}`};
    Object.assign(f, {name: "", nameAuto: true, exchange: "", q: "", testnet: true, leverage: "1", margin_mode: "isolated", adapter: "", api_key: "", secret: "", password: "", floor: ""});
    T.formOpen = false;
  } catch (e){ T.formMsg = {ok: false, text: `Not connected. ${e.message}`}; }
  T.formBusy = false; await loadState(); paint();
}
export async function connAction(name, what){
  T.connBusy[name] = what; delete T.connMsg[name]; paint();
  try {
    const j = await post(`/api/connections/${what}`, {name});
    if (what === "test") T.connMsg[name] = {ok: true, text: `Working.${isNum(j.balance) ? ` Balance ${j.balance.toLocaleString("en-US", {maximumFractionDigits: 2})} ${j.currency || ""}` : ""}`};
  } catch (e){ T.connMsg[name] = {ok: false, text: e.message}; }
  delete T.connBusy[name]; await loadState(); paint();
}
export async function installCcxt(){
  T.installReq = true; T.installErr = ""; paint();
  try { await post("/api/ccxt/install", {}); } catch (e){ T.installReq = false; T.installErr = e.message; }
  paint();
}
document.addEventListener("click", e => {
  const t = e.target.closest && e.target.closest("[data-tr]");
  if (!t) return;
  const a = t.dataset.tr, f = T.form;
  if (a === "dlg-cancel"){ if (e.target !== t) return; const d = T.dialog; T.dialog = null; paintDialog(); if (d && d.onCancel) d.onCancel(); return; }
  if (a === "dlg-ok"){ const d = T.dialog; T.dialog = null; paintDialog(); if (d && d.onOk) d.onOk(); return; }
  if (a === "approve" || a === "skip") return void decide(t.dataset.k, a === "approve");
  if (a === "kill") return confirmKill();
  if (a === "resume") return void setKill(false);
  if (a === "notice-x") return dismissNotice(Number(t.dataset.k));
  if (a === "mode"){ const it = byId(t.dataset.k); if (it) chooseTrade(it.id, (it.trade || {}).connection || null, t.dataset.v); return; }
  if (a === "ai"){ const it = byId(t.dataset.k), tr = (it && it.trade) || {}; if (it) setTrade(it.id, tr.connection || null, tr.mode || "off", !tr.ai_filter); return; }
  if (a === "install") return void installCcxt();
  if (a === "conn-test") return void connAction(t.dataset.name, "test");
  if (a === "conn-remove"){
    const c = connBy(t.dataset.name), name = t.dataset.name;
    return askConfirm({title: `Remove ${name}?`, ok: "Remove connection", danger: true,
      body: `<p>opentradingagents forgets the API keys for <b>${esc(name)}</b>${c ? ` (${esc(exName(c))})` : ""}. Strategies trading on it go back to signals only. To be fully safe, also delete the key on the exchange's website.</p>`,
      onOk: () => connAction(name, "remove")});
  }
  if (a === "ex-reload") return void loadExchanges(true);
  if (a === "kind"){ f.kind = t.dataset.v; T.formMsg = null; autoName(); }
  else if (a === "adapter"){ f.adapter = t.dataset.v; autoName(); }
  else if (a === "ex"){ const x = exList().find(v => v.id === t.dataset.k); f.exchange = t.dataset.k; f.q = ""; f.testnet = !!(x && x.testnet); T.formMsg = null; autoName(); }
  else if (a === "ex-clear"){ f.exchange = ""; autoName(); }
  else if (a === "testnet"){ f.testnet = !f.testnet; autoName(); }
  else if (a === "margin"){ f.margin_mode = t.dataset.v; }
  else if (a === "form-open"){ T.formOpen = true; T.formMsg = null; }
  else if (a === "form-close"){ T.formOpen = false; T.formMsg = null; }
  else if (a === "act-filter"){ T.actFilter = t.dataset.v; T.actShow = 50; }
  else if (a === "act-more"){ T.actShow += 50; }
  else if (a === "ai-more"){ T.aiShow += 20; }
  else if (a === "goto-appr"){ $("#bar").scrollIntoView({block: "start"}); const b = document.querySelector(`#bar [data-tr="approve"][data-k="${CSS.escape(t.dataset.k)}"]`); if (b) b.focus(); return; }
  else return;
  paint();
});
document.addEventListener("input", e => {
  const k = e.target.dataset && e.target.dataset.ff; if (!k) return;
  T.form[k] = e.target.value;
  if (k === "name") T.form.nameAuto = false;
  if (k === "q" || k === "leverage") paint();
});
document.addEventListener("change", e => {
  const id = e.target.dataset && e.target.dataset.trset; if (!id) return;
  const it = byId(id), mode = ((it && it.trade) || {}).mode || "off";
  chooseTrade(id, e.target.value || null, mode);
});
document.addEventListener("submit", e => {
  if (!e.target.closest("form[data-tr-form]")) return;
  e.preventDefault(); if (!T.formBusy) submitConnection();
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && T.dialog){ const d = T.dialog; T.dialog = null; paintDialog(); if (d.onCancel) d.onCancel(); }
});
export function onApproval(a){
  if (!S.data || !a || a.id == null) return;
  const tr = S.data.trading = S.data.trading || {};
  if (!(tr.approvals || []).some(x => x.id === a.id)) tr.approvals = [a, ...(tr.approvals || [])];
  const sg = a.signal || {}, o = a.order || {}, c = connBy(a.connection), side = sideOf(sg.action || o.side) === "short" ? "SHORT" : "LONG";
  const sym = sg.symbol || o.symbol || "", id = sg.strategy ? idOf(sg.strategy, sym) : null;
  if (id) delete T.reviewing[id];
  const line = [sg.strategy, isNum(o.qty) ? `qty ${fmtQty(o.qty)}` : "", isNum(o.price) ? `about ${fmtP(o.price)}` : "", isNum(o.stop) ? `stop ${fmtP(o.stop)}` : "", isNum(o.risk_usd) ? `at risk ${fmtUsd(o.risk_usd)}` : "", o.ai && o.ai.decision ? `AI: ${(DEC[o.ai.decision] || o.ai.decision).toLowerCase()}` : ""].filter(Boolean).join(" · ");
  alertOnce(`approval|${a.id}`, `Approve? ${side} · ${sym}`, line + (c ? `\n${exName(c)} (${netWord(c)})` : ""), `approval:${a.id}`, id);
  S.lastMsg = Date.now(); render();
}
export function onTrade(ev){
  if (!S.data || !ev) return;
  const tr = S.data.trading = S.data.trading || {};
  tr.journal = [ev, ...(tr.journal || [])].slice(0, 200);
  const sym = esc(ev.symbol || ""), side = ev.side ? (sideOf(ev.side) === "short" ? "SHORT " : "LONG ") : "", why = [...(Array.isArray(ev.reasons) ? ev.reasons : []), ev.reason, ev.error].filter(Boolean).map(esc).join("; ");
  if (ev.event === "opened") notice(`<b>Order placed.</b> Opened ${side}${sym}${isNum(ev.qty) ? ` · ${fmtQty(ev.qty)}` : ""}${isNum(ev.entry) ? ` at ${fmtP(ev.entry)}` : ""}${ev.connection ? ` on ${esc(ev.connection)}` : ""}.`);
  else if (ev.event === "closed") notice(`<b>Position closed.</b> ${side}${sym}${isNum(ev.exit) ? ` at ${fmtP(ev.exit)}` : ""}${isNum(ev.pnl) ? ` · <span class="${cls(ev.pnl)}">${fmtUsdS(ev.pnl)}</span>` : ""}.`);
  else if (ev.event === "failed") notice(`<b>Order failed</b> for ${side}${sym}. ${why}`, "bad");
  else if (ev.event === "rejected") notice(`<b>Order rejected</b> for ${side}${sym}. ${why}`, "bad");
  else if (ev.event === "vetoed") notice(`<b>AI vetoed</b> ${side}${sym}. ${why} No order was placed.`);
  else if (ev.event === "skipped" && ev.ai) notice(`<b>Skipped</b> ${side}${sym}. ${why}`);
  if (ev.strategy && ev.symbol) delete T.reviewing[idOf(ev.strategy, ev.symbol)];
  S.lastMsg = Date.now(); render(); loadState();
}
export function onPositions(m){
  if (!S.data || !m || !Array.isArray(m.positions)) return;
  const tr = S.data.trading = S.data.trading || {}, sig = ps => (ps || []).map(p => `${posKey(p)}|${p.side}|${p.qty}|${p.entry}|${p.stop}|${p.target}`).join(",");
  const same = sig(tr.positions) === sig(m.positions);
  tr.positions = m.positions; S.lastMsg = Date.now();
  if (same) paintPosLive(); else render();
}
