/** Connections: exchanges, keys, limits, positions and the journal. */
import {$, DASH, PART_SEP, cls, esc, friendlyError, isNum, marketHoursLine, setHTML, stillRetrying} from "./util.js";
import {detailsButton, detailsNotice} from "./details.js";
import {acWaiting} from "./accounts.js";
import {assetMark} from "./assetmark.js";
/** A raw venue reason, shown as one plain sentence with the raw text behind a hover. Item 6: when the
 *  server sends a longer original in `detail`, a Details button opens the shared window with it. */
function whySpan(parts, detail, plain){
  const raw = parts.filter(Boolean).join("; ");
  const said = raw ? (plain ? faultWords(raw) : friendlyError(raw)) : "";
  const det = detailsButton(detail, "Why the venue refused", said);
  if (!raw) return det;
  // data-tip (not title) so the structured tooltip system shows it on hover, focus and tap, even
  // inside a toast; a plain title left the dotted phrase with a help cursor and no visible tooltip
  return `<span class="jar" data-tip="${esc(raw)}">${esc(said)}</span>${det}`;
}
/** The fault alone, without "will retry" or "waiting": for an entry whose own row says what comes next. */
export const faultWords = raw => friendlyError(raw).replace(/, (will retry|waiting)$/, "");
import {alertOnce} from "./alerts.js";
import {paintAway} from "./away.js";
import {paintSizeRule} from "./sizerule.js";
import {TOKEN, deactivate, getJSON, post} from "./app.js";
import {L} from "./library.js";
import {connect, loadState} from "./live.js";
import {motionPing} from "./motion.js";
import {paintWeights} from "./weights.js";
import {P} from "./profile.js";
import {MON, S, remoteCan, remoteWhy, active, ago, byId, fmtClock, fmtDT, fmtDay, fmtP, fmtUsd, fmtUsdS, human, idOf, itip, now, p2, paint, render, sideHTML} from "./state.js";

/* ── trading ────────────────────────────── */
export const T = {
  ex: null, exBusy: false, exAt: 0,
  form: {kind: "ccxt", name: "", nameAuto: true, exchange: "", q: "", testnet: true, leverage: "1", margin_mode: "isolated", adapter: "", dex: "", api_key: "", secret: "", password: "", wallet_address: "", private_key: "", floor: "", confirm: false, adv: false},
  formBusy: false, formMsg: null, installReq: false, installErr: "",
  connBusy: {}, connMsg: {}, setBusy: null, setErr: {}, apprBusy: {}, decided: new Set(), killBusy: false,
  seBusy: false, seDur: 0,   // "stop new trades": in flight, and the chosen duration in the dialog (0 = indefinite)
  stop: null,   // the in-flight (or just-finished) Stop-all / Resume operation; see setKill and stopBannerHTML
  tradeWin: false,   // the one "Trading" window: state + the stop / resume options as cards (paintTradeWin)
  dialog: null, notices: [], nid: 0, sub: "overview", formOpen: null, actFilter: "all", actShow: 50,
  setup: null,   // the "Finish setup" overlay for one connection; see openSetup
};
export const FOOT = $(".foot").textContent;
export const trading = () => (S.data && S.data.trading) || {};
export const conns = () => trading().connections || [];
export const connBy = n => conns().find(c => c.name === n);
export const positions = () => trading().positions || [];
export const stopEntries = () => trading().stop_entries || {on: false, until: null};
export const effectiveBets = () => trading().effective_bets || null;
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
  try { const r = await fetch("/api/exchanges", {cache: "no-store", headers: {"X-Opentradingagents-Token": TOKEN}}); if (r.ok) T.ex = await r.json(); else if (r.status === 503) setTimeout(() => loadExchanges(true), 4000); } catch (e){ /* shown as "not loaded" in the form */ }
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
export function driftHTML(q){
  // How far price has moved since the signal, so you can see what you are approving against.
  if (!q || !isNum(q.drift_pct)) return "";
  if (Math.abs(q.drift_pct) < 0.005) return `<div class="why">Price has not moved since the signal.</div>`;   // never "+0.00% against you"
  const up = !!q.favourable, sign = q.drift_pct >= 0 ? "+" : "";
  const ofStop = isNum(q.drift_frac_of_stop) ? `, ${Math.round(q.drift_frac_of_stop * 100)}% of the stop distance` : "";
  const note = up ? "Re-sized at the price now."
    : q.capped ? "Size held to what you approved; risk re-sized down."
    : "Re-sized at the price now to keep your risk within its limit.";
  return `<div class="why">Price has moved <b class="${up ? "up" : "down"}">${sign}${q.drift_pct.toFixed(2)}%</b> ${up ? "your way" : "against you"} since the signal${ofStop}. ${note}</div>`;
}
/* One short line in the approval box, only when it is useful: the liquidation check would refuse
   this entry at the price now, or cannot tell above 1x. Numbers first, the rest in the hover. */
export function liqApprovalHTML(L){
  if (!L || !L.show) return "";
  const pc = x => isNum(x) ? `${Number(x.toFixed(2))}%` : "?";
  const word = {before: "before the stop", near: "close to the stop", unknown: "not checked", error: "check cannot run"}[L.state] || "not checked";
  const bad = L.state === "before" || L.state === "near" || L.state === "error";
  const far = L.basis === "farthest";
  const parts = [`Liquidation <b${bad ? ' class="down"' : ""}>${word}</b>`];
  if (isNum(L.liquidation_distance_pct)) parts.push(`${far ? "at most " : ""}${pc(L.liquidation_distance_pct)} away`);
  if (isNum(L.stop_distance_pct)) parts.push(`stop ${pc(L.stop_distance_pct)} away`);
  if (bad && isNum(L.max_leverage) && L.max_leverage >= 1) parts.push(`max ${L.max_leverage}x`);
  if (bad) parts.push("would be refused");
  const tip = [isNum(L.liquidation) ? `Liquidation: ${far ? `${fmtP(L.liquidation)} or closer (no maintenance margin given)` : `about ${fmtP(L.liquidation)}`}` : "",
               isNum(L.leverage) ? `Leverage: ${L.leverage}x ${L.margin_mode || ""}` : "",
               isNum(L.buffer_pct) ? `Buffer: ${L.buffer_pct}% of the stop distance` : "",
               L.why ? `Why: ${L.why}` : "", bad ? "" : "Not refused, not called safe"].filter(Boolean).join("\n");
  return `<div class="why liqln" title="${esc(tip)}">${parts.join(" · ")}</div>`;
}
export function approvalHTML(a){
  const sg = a.signal || {}, o = a.order || {}, q = a.quote || null, c = connBy(a.connection), side = sideOf(sg.action || o.side), busy = !!T.apprBusy[a.id];
  // The card shows the trade you would actually get now (re-priced), not the signal-time numbers:
  // a polled 1m signal arrives late, so on approval opentradingagents re-sizes at the current price.
  const price = q ? q.price : (isNum(o.price) ? o.price : sg.ref_price);
  const qty = q ? q.qty : o.qty, risk = q && isNum(q.risk_usd) ? q.risk_usd : o.risk_usd;
  const stop = isNum(o.stop) ? o.stop : sg.stop, target = isNum(o.target) ? o.target : sg.target;
  const num = (k, v) => `<span>${k} <b>${v}</b></span>`;
  // While new trades are stopped, the request stays visible but cannot be approved (approving opens a
  // new position); it still expires on its own. Skip stays available.
  const held = stopEntries().on;
  return `<div class="appr" data-m-tone="amber" role="group" aria-label="Order waiting for your approval">
    <div class="q">Approve this order? ${netTag(c)} <span>${[c ? exName(c) : a.connection, c && c.name].filter(Boolean).map(esc).join(", ")}</span>${isLive(c) ? ` <span class="down">Real money</span>` : ""}</div>
    <div class="what"><span class="${side === "short" ? "down" : "up"}">${side === "short" ? "SHORT" : "LONG"}</span> ${esc(sg.symbol || o.symbol || "")} <span class="mut">${esc(sg.strategy || "")}${sg.timeframe ? ", " + esc(sg.timeframe) : ""}</span></div>
    <div class="nums">${num(q ? "Quantity now" : "Quantity", fmtQty(qty))}${num(q ? "Price now" : "Price about", fmtP(price))}${num("Stop", fmtP(stop))}${num("Target", fmtP(target))}${
      isNum(risk) ? `<span title="What this trade loses if the stop is hit, at the price now.">At risk <b>${fmtUsd(risk)}</b></span>` : ""}${isNum(o.leverage) ? num("Leverage", `${o.leverage}× ${esc(o.margin_mode || "")}`) : ""}</div>
    ${driftHTML(q)}
    ${q && q.invalid ? `<div class="why down">This can no longer be placed: ${esc(q.invalid)}</div>` : ""}
    ${held ? `<div class="why">New trades are stopped, so this cannot be approved. Allow new trades first.</div>` : ""}
    ${liqApprovalHTML((q && q.liquidation) || o.liquidation)}
    ${q && q.size_note ? `<div class="why" data-sizenote>${esc(q.size_note)}</div>` : ""}
    ${a.asked_kind === "late" ? `<div class="why" data-asked>Late signal: ${esc(a.asked_because || "")}</div>`
      : a.asked_because ? `<div class="why" data-asked>Asked because it was not placed on its own: ${whySpan([a.asked_because], a.asked_because, true)}</div>` : ""}
    ${sg.reason ? `<div class="why">Why: ${esc(sg.reason)}</div>` : ""}
    <div class="do"><span class="left" data-exp="${tsMs(a.expires_at) || ""}"></span>
      <button class="btn primary" data-tr="approve" data-k="${esc(a.id)}" ${busy || held ? "disabled" : ""}${held ? ' title="New trades are stopped. Allow new trades first."' : ""}>${busy ? "Sending…" : "Approve order"}</button>
      <button class="btn" data-tr="skip" data-k="${esc(a.id)}" ${busy ? "disabled" : ""} title="Do not place this order. The strategy keeps running.">Skip</button></div>
  </div>`;
}
export function paintBar(){
  if (!S.data) return;
  const tr = trading(), kill = !!tr.kill_switch, se = stopEntries();
  if (!T.ex && (T.formOpen || conns().some(c => c.kind !== "local"))) loadExchanges();   // for the exchanges' display names
  // The calm amber strip for "new trades are stopped" shows on the Desk and Positions pages only (it
  // is not an emergency, so it is not forced onto every page the way the red kill banner is).
  const onDeskOrPos = S.view === "desk" || S.view === "overview" || S.view === "positions";
  const unsaved = tr.not_saved ? `<div class="banner bad" role="alert"><div class="grow"><b>Nothing can be saved.</b> ${esc(tr.not_saved.says)}</div></div>` : "";
  setHTML($("#bar"), unsaved + engineLateHTML(tr) + stopBannerHTML() + (se.on && onDeskOrPos ? stopEntriesStripHTML() : "") + pendingApprovals().map(approvalHTML).join(""));
  // passing notices are toasts at the bottom right; the kill banner and approvals stay on top,
  // because they ask for something and must not slide away
  const tz = $("#toasts");
  if (tz) setHTML(tz, T.notices.map(n => `<div class="toast ${n.kind}" role="${n.kind === "bad" ? "alert" : "status"}">
      <div class="tmsg">${n.text}</div>
      <button class="tx" data-tr="notice-x" data-k="${n.id}" aria-label="Dismiss"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>`).join(""));
  // One trading control in the top bar: a coloured icon (no words) that opens the Trading window.
  // Green when trading, amber when new trades are stopped, a red stop when everything is stopped.
  // Shown for everyone with a connection (the window shows the state; it offers only the actions this
  // view may use), so the state is always visible, on this computer and over the remote link.
  const tKey = kill ? "stopped" : se.on ? "hold" : "on";
  const tradeBtn = conns().length
    ? `<button class="tradectl ${tKey}" id="tradeCtl" data-tr="tradewin-open" aria-haspopup="dialog" aria-label="${esc(tradeStateWord(tKey))}. Open the trading controls." title="${esc(tradeStateWord(tKey))}">${TRADE_ICON[tKey]}</button>`
    : "";
  setHTML($("#topkill"), tradeBtn);
  // the first-run overlay can cover the top bar, so mirror the same control into the overlay: the
  // controls that stop trading are always reachable, even mid-onboarding with a position open.
  const frk = $("#frKill");
  if (frk) setHTML(frk, tradeBtn);
  // the phone More menu mirrors the top-bar control: it opens the same Trading window.
  const sheet = $("#moreSheet"), moreSe = sheet && sheet.querySelector(".more-stopentries");
  if (moreSe){
    moreSe.dataset.tr = "tradewin-open";
    moreSe.lastChild.nodeValue = tradeStateWord(tKey);
    moreSe.classList.toggle("on", kill || se.on);
    moreSe.hidden = !conns().length;
  }
  paintTradeWin();
  const np = positions().length, nt = $("#n-trading");   // Trading has no rail seat at the moment
  if (nt) nt.textContent = np ? np : "";
  // n-connections and the other nav badges are owned by paintNav (sidebar), not set here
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
  // A second click (or a double tap) must never send the stop twice: one operation runs at a time.
  if (T.killBusy) return;
  T.killBusy = true;
  // Within 100 ms of the click, before the request even leaves: a spinner banner that says what is
  // happening. The switch is written first on the server (new entries blocked), then positions close
  // one by one; we show that progress live from the trade events the engine already publishes.
  T.stop = {on, phase: "working", total: on ? positions().length - stopHeld().length : 0, seen: [], result: null, dismissed: false};
  paintBar(); render();
  try {
    const j = await post("/api/kill", {on});
    if (S.data && S.data.trading) S.data.trading.kill_switch = j.kill_switch != null ? !!j.kill_switch : on;
    if (on){
      // The confirmed result, from the engine's own reply. Never claim "all closed" from the live
      // progress count: this is the authoritative tally the summary is built from.
      T.stop.result = {closed: j.closed || [], failed: j.failed || []};
      T.stop.phase = "done";
    } else {
      T.stop = null;
      notice("Trading resumed. Strategies set to Ask me or Auto can place orders again.");
    }
  } catch (e){
    // The request failed, timed out, or the connection dropped. Do not guess the outcome: say it is
    // not confirmed, read the real state from the server, and let the banner show that truth.
    if (T.stop) T.stop.phase = "checking";
    paintBar();
    notice(`<b>${on ? "Not confirmed." : "Could not resume."}</b> ${esc(e.message)}${on ? " Checking the real state now; close your positions on the exchange itself if you need to." : ""}`, "bad");
    T.killBusy = false; await loadState(); T.stop = null; paint(); return;
  }
  T.killBusy = false; await loadState(); paint();
}
/* The one top-of-page banner for stopping or resuming trading. Three sources, in order:
   a running operation (instant local spinner + live progress), the "could not confirm" state, and
   the finished summary (kept until dismissed). With no local operation it falls back to the server's
   own state (kill switch + how many positions are still open), so a stop from the CLI or another tab,
   or a page reload mid-stop, shows the real state and not a stale guess. Unique names (stopOpLine,
   stopSummaryHTML, stopBannerHTML, stopRowTag) so the render tests can inline them in one scope. */
export function stopOpLine(stop){
  // The live progress line while stopping, built from the closes seen so far on the event stream.
  if (!stop || !stop.on) return "";
  const n = stop.seen.length;
  if (!n) return " Closing positions…";
  const last = stop.seen[n - 1], tot = Math.max(stop.total || 0, n), ok = stop.seen.filter(x => x.ok).length;
  const sym = esc(String(last.symbol || "?").replace(/(USDT|USDC|USD|PERP)$/i, "") || "?");
  const tail = last.ok
    ? `${sym} closed${isNum(last.pnl) ? ` <span class="${cls(last.pnl)}">${fmtUsdS(last.pnl)}</span>` : ""}`
    : `${sym} still open`;
  return ` ${ok} of ${tot} closed. Latest: ${tail}.`;
}
/* A position held for your answer (account_ask): the app cannot tell whether that trade is its own,
   so Stop all trading never closes it. Said on its own, never as "still trying to close it". */
export const stopHeld = () => positions().filter(p => p.account_ask);
export function stopHeldHTML(list){
  if (!list.length) return "";
  const one = list.length === 1, cs = (trading().accounts || {}).connections || {};
  const ask = list.every(p => ((cs[p.connection] || {}).hold || {}).kind === "changed");   // the start window asks
  return ` <b>Not covered:</b> ${list.map(p => `${esc(p.symbol || "?")} on ${esc(p.connection || "?")}`).join(", ")}. The app cannot tell whether ${one ? "this trade is" : "these trades are"} its own, so it does not close ${one ? "it" : "them"}. Close ${one ? "it" : "them"} on the exchange${ask ? ", or answer when you start the new account" : ""}.`;
}
export function stopSummaryHTML(stop){
  // The confirmed outcome, from the server's own reply. Danger style when anything is still open.
  const res = (stop && stop.result) || {closed: [], failed: []};
  const closed = res.closed || [], failed = (res.failed || []).filter(e => !e.held), n = closed.length;
  const held = stopHeldHTML((res.failed || []).filter(e => e.held));
  const priced = closed.some(e => isNum(e.pnl)), pnl = closed.reduce((s, e) => s + (isNum(e.pnl) ? e.pnl : 0), 0);
  const money = priced ? `, <span class="${cls(pnl)}">${fmtUsdS(pnl)}</span>` : "";
  const nClosed = `${n} position${n === 1 ? "" : "s"} closed`;
  if (held && !failed.length) return {kind: "bad", html: `<b>Trading stopped.</b>${n ? ` ${nClosed}${money}.` : ""}${held}`};
  if (failed.length){
    const names = failed.map(e => `${esc(e.symbol || "?")} on ${esc(e.connection || "?")}`).join(", ");
    return {kind: "bad", html: `<b>Trading stopped, but ${failed.length} position${failed.length === 1 ? " is" : "s are"} still open:</b> ${names}.${n ? ` ${nClosed}${money}.` : ""} The app keeps trying to close ${failed.length === 1 ? "it" : "them"}; check on the exchange itself.${held}`};
  }
  return {kind: "ok", html: n ? `<b>Trading stopped.</b> ${nClosed}${money}.` : `<b>Trading stopped.</b> There were no open positions to close.`};
}
const STOP_X = `<button class="tx" data-tr="stop-x" aria-label="Dismiss"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>`;
export function stopBannerHTML(){
  const s = T.stop, tr = trading(), kill = !!tr.kill_switch, held = stopHeldHTML(stopHeld()), open = positions().length - stopHeld().length;
  // on every banner that says trading is stopped: this button is the only way to turn it back on.
  // On the remote link it needs full control; below that resumeBtnHTML says where to resume.
  const resume = resumeBtnHTML();
  if (s && s.phase === "working"){
    const head = s.on ? "Stopping trading…" : "Resuming trading…";
    const frac = s.on && s.total ? Math.round(100 * Math.min(s.seen.length, s.total) / s.total) : 0;
    const bar = s.on && s.total ? `<span class="bt-prog" aria-hidden="true"><i style="width:${frac}%"></i></span>` : "";
    return `<div class="banner stopping" role="status" aria-live="polite"><span class="bt-spin" aria-hidden="true"></span><div class="grow"><b>${head}</b>${s.on ? stopOpLine(s) : ""}</div>${bar}</div>`;
  }
  if (s && s.phase === "checking"){
    return `<div class="banner stopping" role="status" aria-live="polite"><span class="bt-spin" aria-hidden="true"></span><div class="grow"><b>Not confirmed. Checking…</b> Reading the real state from the server.</div></div>`;
  }
  if (s && s.phase === "done" && !s.dismissed){
    const sm = stopSummaryHTML(s);
    return `<div class="banner ${sm.kind === "bad" ? "kill" : "done"}" role="status" aria-live="polite"><div class="grow">${sm.html}</div>
      ${kill ? resume : ""}${STOP_X}</div>`;
  }
  if (kill){
    if (open) return `<div class="banner kill" role="alert"><div class="grow"><b>Stopping. ${open} position${open === 1 ? " is" : "s are"} still open.</b> The kill switch is on and the app keeps trying to close ${open === 1 ? "it" : "them"}. No new orders are placed.${held}</div>${resume}</div>`;
    return `<div class="banner kill" role="alert"><div class="grow"><b>All trading is stopped.</b> The kill switch is on: no orders are placed and new approval requests are skipped. Your strategies keep showing signals.${held}</div>
      ${resume}</div>`;
  }
  return "";
}
// Resume needs the full right over the remote link; there it says where to resume instead. The
// button opens the one Trading window (the same confirm step and server checks run from there).
function resumeBtnHTML(){
  return remoteCan("full") ? `<button class="btn" data-tr="tradewin-open" aria-haspopup="dialog" ${T.killBusy ? "disabled" : ""}>${T.killBusy ? "Resuming…" : "Resume trading"}</button>`
    : `<span class="dnote">Resume on the computer that runs the dashboard.</span>`;
}
export function stopRowTag(p){
  // While a Stop-all runs, mark each open-position row: a spinner "Closing…" until its close arrives
  // on the event stream, then the confirmed result. The row leaves on the next state refresh.
  const s = T.stop;
  if (!s || !s.on || p.account_ask || (s.phase !== "working" && s.phase !== "checking")) return "";
  const key = `${p.connection}|${p.symbol}`, seen = s.seen.find(x => `${x.connection}|${x.symbol}` === key);
  if (seen) return seen.ok ? `<span class="pos-tag">closed</span>` : `<span class="pos-tag bad">still open</span>`;
  return `<span class="pos-tag closing"><span class="bt-spin" aria-hidden="true"></span>Closing…</span>`;
}
export function confirmKill(){
  const held = stopHeld(), n = positions().length - held.length, a = pendingApprovals().length;
  const close = n
    ? `<li>Close <b>${n} open position${n === 1 ? "" : "s"}</b> that Open Trading Agents opened.</li>`
    : `<li>No positions are open, so none are closed.</li>`;
  const skip = a
    ? `<li>Skip <b>${a} pending approval${a === 1 ? "" : "s"}</b> waiting for you.</li>`
    : `<li>Skip any pending approval requests.</li>`;
  askConfirm({title: "Stop all trading?", danger: true, ok: "Stop all trading",
    body: `<p>Open Trading Agents will:</p><ul class="cf-list">${close}${skip}<li>Place no new orders until you press <b>Resume</b>.</li></ul>
      ${held.length ? `<p class="dnote">${stopHeldHTML(held).trim()}</p>` : ""}
      <p class="dnote">Positions you opened yourself on the exchange are not touched. On a venue that can only close a whole position, a part you added by hand to one of these is closed with it.</p>`,
    onOk: () => setKill(true)});
}

/* ── the one Trading window ─────────────────────────────────────────────────────────────────────
   One top-bar icon opens this. It shows the state now, what it concerns, and the stop / resume
   options as cards. Stopping stays fast: open it and press Stop all trading, two clicks, no typing.
   It opens even with the server unreachable (it reads the last known state) and says so. The stop
   progress and result show inside it, a failed close included. Remote read-only views see the state
   but only the actions they may use. Unique top-level names so the render tests inline them. */
export const TRADE_ICON = {
  on: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12h4l2-6 3 12 2.5-8 1.5 4H21"/></svg>`,
  hold: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="6" width="3.2" height="12" rx="1"/><rect x="13.8" y="6" width="3.2" height="12" rx="1"/></svg>`,
  stopped: `<svg class="fill" viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="1.5"/></svg>`,
};
export const tradeStateWord = k => k === "stopped" ? "All trading is stopped" : k === "hold" ? "New trades are stopped" : "Trading is on";
// the four durations the window offers; one source of truth for the radios, the button text and
// the click handler, so a safety action can never send a value the window is not showing.
const TW_DURS = [[0, "Until I switch it back on"], [3600, "For 1 hour"], [28800, "For 8 hours"], [86400, "For 24 hours"]];
// what the Stop-new-trades button will actually do, spelled out from the choice on screen now
function twStopLabel(secs){
  if (T.seBusy) return "Stopping…";
  const row = TW_DURS.find(([v]) => v === (secs || 0)) || TW_DURS[0];
  return (secs || 0) === 0 ? "Stop new trades until I switch it back on" : "Stop new trades " + row[1].toLowerCase();
}
// the duration actually shown as chosen at the moment of the click: read the checked radio in the
// open window, never a value kept from an earlier opening. Falls back to T.seDur if the DOM is gone.
function twChosenDur(){
  const el = $("#tradeModal");
  const r = el && el.querySelector && el.querySelector('input[name="twdur"]:checked');
  return r ? (Number(r.value) || 0) : (T.seDur || 0);
}
function autoStratNames(){
  const names = [...new Set(active().filter(a => ((a.trade || {}).mode) === "auto").map(a => a.strategy).filter(Boolean))];
  return names;
}
// opening the window is a fresh decision: forget any duration picked in an earlier opening
export function openTradeWin(){ T.seDur = 0; T.tradeWin = true; paint(); }
export function closeTradeWin(){ T.tradeWin = false; paintTradeWin();
  const b = $("#tradeCtl"); if (b && b.focus) b.focus(); }
/* A card: an icon, a name, one line about open positions, and either a button or the quiet state. */
function twCard(tone, icon, name, line, action){
  return `<div class="tw-card ${tone}"><div class="tw-cico ${tone}">${icon}</div>
    <div class="tw-cbody"><div class="tw-cname">${esc(name)}</div><p class="tw-cline">${line}</p>${action || ""}</div></div>`;
}
export function tradeWinHTML(){
  const tr = trading(), kill = !!tr.kill_switch, se = stopEntries();
  const tKey = kill ? "stopped" : se.on ? "hold" : "on";
  const nPos = positions().length, nConn = conns().length;
  const connNames = conns().map(c => esc(exName(c) || c.name)).join(", ");
  const posText = nPos ? `${nPos} open position${nPos === 1 ? "" : "s"}` : "no open positions";
  const concerns = `<p class="tw-concern">${nConn} connection${nConn === 1 ? "" : "s"}${connNames ? ": " + connNames : ""}, ${posText}.</p>`;
  const lost = !S.sse ? `<p class="tw-offline" role="status">Not connected to the dashboard server right now. This shows the last known state; an action may not reach the server.</p>` : "";
  // resuming does not make a waiting account trade: it still needs its floor and its strategies
  const need = typeof acWaiting === "function" ? acWaiting().needSetup : [];
  const setup = need.length ? `<div class="tw-setup" role="note"><span>${need.length === 1 ? "A new account still needs setting up. Nothing can trade on it yet." : `${need.length} new accounts still need setting up. Nothing can trade on them yet.`}</span><button type="button" class="btn sm" data-tr="win-setup" data-acopen="${esc(need.length === 1 ? need[0].name : "__list")}">Set up</button></div>` : "";
  // the live stop progress / result, inside the window (a failed close included)
  const prog = stopBannerHTML();
  const canStop = remoteCan("stop"), canFull = remoteCan("full");
  const pause = TRADE_ICON.hold, stopIco = TRADE_ICON.stopped, go = TRADE_ICON.on;
  // Stop new trades
  let cNew;
  if (kill) cNew = twCard("hold", pause, "Stop new trades", "All trading is stopped, so nothing new can open.", `<span class="tw-state">Covered by the stop</span>`);
  else if (se.on) cNew = twCard("hold", pause, "New trades are stopped", `Nothing new opens. Open positions keep their stops and exits.${esc(seEndsText(se.until))}`, `<span class="tw-state hold">On now</span>`);
  else cNew = twCard("hold", pause, "Stop new trades", "Nothing new opens. Open positions keep their stops and exits.",
    canStop ? `<div class="tw-dur" role="radiogroup" aria-label="How long">${TW_DURS.map(([v, l]) => `<label class="tw-opt"><input type="radio" name="twdur" data-sedur value="${v}"${v === (T.seDur || 0) ? " checked" : ""}><span>${l}</span></label>`).join("")}</div><button class="btn" data-tr="win-stopnew"${T.seBusy ? " disabled" : ""}>${esc(twStopLabel(T.seDur || 0))}</button>` : `<span class="tw-state">Stop them on the computer that runs the dashboard.</span>`);
  // Stop all trading
  let cAll;
  if (kill) cAll = twCard("stop", stopIco, "All trading is stopped", "No new orders are placed and new approval requests are skipped.", `<span class="tw-state stop">On now</span>`);
  else cAll = twCard("stop", stopIco, "Stop all trading", `Closes every position this app opened${nPos - stopHeld().length ? ` (${nPos - stopHeld().length} open now)` : ""}. Positions you opened by hand are not touched.${stopHeld().length ? stopHeldHTML(stopHeld()) : ""}`,
    canStop ? `<button class="btn stop" data-tr="win-stopall"${T.killBusy ? " disabled" : ""}>${T.killBusy ? "Stopping…" : "Stop all trading"}</button>` : `<span class="tw-state">Stop it on the computer that runs the dashboard.</span>`);
  // Resume / allow
  let cResume = "";
  if (kill){
    const names = autoStratNames();
    const who = names.length ? `Auto strategies can place orders again: ${names.map(esc).join(", ")}.` : "No strategy is switched on, so nothing opens until you switch one on.";
    cResume = twCard("go", go, "Resume trading", who,
      canFull ? `<button class="btn go" data-tr="win-resume"${T.killBusy ? " disabled" : ""}>${T.killBusy ? "Resuming…" : "Resume trading"}</button>` : `<span class="tw-state">Resume on the computer that runs the dashboard.</span>`);
  } else if (se.on){
    cResume = twCard("go", go, "Allow new trades", "Strategies set to Ask me or Auto can open new positions again. Open positions are not affected.",
      canFull ? `<button class="btn go" data-tr="win-allow"${T.seBusy ? " disabled" : ""}>${T.seBusy ? "Allowing…" : "Allow new trades"}</button>` : `<span class="tw-state">Allow them on the computer that runs the dashboard.</span>`);
  }
  return `<div class="tw-head"><span class="tw-sico ${tKey}">${TRADE_ICON[tKey]}</span><h2 id="tw-t">${esc(tradeStateWord(tKey))}</h2>
      <button class="tw-x" data-tr="tradewin-close" aria-label="Close">${esc("✕")}</button></div>
    ${concerns}${lost}${setup}${prog ? `<div class="tw-prog">${prog}</div>` : ""}
    <div class="tw-cards">${cNew}${cAll}${cResume}</div>`;
}
export function paintTradeWin(){
  const el = $("#tradeModal"); if (!el) return;
  const open = !!T.tradeWin;
  const had = !!T._twOpen;
  setHTML(el, open ? `<div class="modal" data-tr="tradewin-bg"><div class="tradewin" role="dialog" aria-modal="true" aria-labelledby="tw-t" tabindex="-1">${tradeWinHTML()}</div></div>` : "");
  T._twOpen = open;
  // focus the window itself on open, never a destructive button
  if (open && !had){ const w = el.querySelector(".tradewin"); if (w && w.focus) w.focus(); }
}

/* Stop new trades: open nothing new, keep every open position running. A calmer sibling of the kill
   switch, so its copy never talks about closing anything. */
// The end time on screen is the viewer's own local time, with the day named when it is not today
// ("Ends tomorrow 05:34"); the CLI and journal keep UTC with its date.
function seEndsText(until){
  if (!until) return "";
  const ms = tsMs(until), d = new Date(ms);
  const day = new Date(d); day.setHours(0, 0, 0, 0);
  const today = new Date(now()); today.setHours(0, 0, 0, 0);
  const diff = Math.round((day - today) / 86400000);
  const clk = fmtClock(ms);
  if (diff === 0) return ` Ends ${clk}.`;
  if (diff === 1) return ` Ends tomorrow ${clk}.`;
  return ` Ends ${MON[d.getMonth()]} ${d.getDate()} ${clk}.`;
}
/* The app says itself when it is behind: the check of the open positions, or the numbers on this page. */
export function engineLateHTML(tr){
  const pc = tr.position_check, on = positions().length;
  return (pc && pc.late && pc.says ? `<div class="banner ${on ? "bad" : "hold"}" role="status"><div class="grow"><b>Position check late.</b> ${esc(pc.says.replace(/^The position check is late: p/, "P"))}</div></div>` : "")
    + (S.behind ? `<div class="banner hold" role="status"><div class="grow"><b>This computer is busy.</b> These numbers are from ${esc(String(S.behind))} s ago. The page updates by itself.</div></div>` : "");
}
export function stopEntriesStripHTML(){
  const n = positions().length, se = stopEntries();
  const running = n ? `${n} position${n === 1 ? " keeps" : "s keep"} running` : "No open positions";
  return `<div class="banner hold" role="status"><div class="grow"><b>New trades are stopped.</b> ${running}.${seEndsText(se.until)}</div>
    ${remoteCan("full") ? `<button class="btn" data-tr="allow-entries" ${T.seBusy ? "disabled" : ""}>${T.seBusy ? "Allowing…" : "Allow new trades"}</button>`
      : `<span class="dnote">To allow them: ${esc(remoteWhy())}</span>`}</div>`;
}
export function confirmStopEntries(){
  const n = positions().length;
  T.seDur = 0;   // "until I switch it back on" is the default
  const keep = n === 1 ? `<b>1 open position</b> keeps its stop, target and exits`
    : n ? `<b>${n} open positions</b> keep their stops, targets and exits`
    : `no positions are open to keep running`;
  const opt = (v, l, on) => `<label class="seopt"><input type="radio" name="sedur" data-sedur value="${v}"${on ? " checked" : ""}><span>${l}</span></label>`;
  askConfirm({title: "Stop new trades?", ok: "Stop new trades",
    body: `<p>Open Trading Agents opens no new positions. Everything already open keeps running: ${keep}.</p>
      <div class="seopts" role="radiogroup" aria-label="How long">${opt(0, "Until I switch it back on", true)}${opt(3600, "For 1 hour")}${opt(28800, "For 8 hours")}${opt(86400, "For 24 hours")}</div>`,
    onOk: () => setStopEntries(true, T.seDur || null)});
}
export function confirmAllowEntries(){
  askConfirm({title: "Allow new trades?", ok: "Allow new trades",
    body: `<p>Strategies set to Ask me or Auto can open new positions again. Your open positions are not affected.</p>`,
    onOk: () => setStopEntries(false, null)});
}
export async function setStopEntries(on, forSecs){
  T.seBusy = true; paintBar();
  try {
    const j = await post("/api/stop-entries", {on, for: forSecs || null});
    if (S.data && S.data.trading) S.data.trading.stop_entries = {on: j.stop_entries != null ? !!j.stop_entries : on, until: j.until || null};
    if (on && j.kept) notice(`Already stopped${j.until ? ", ending " + (seEndsText(j.until).replace(/^ Ends/, "").replace(/\.$/, "")).trim() : ""}; the later end is kept. Use Allow new trades to allow them now.`);
    else notice(on ? "New trades are stopped. Your open positions keep running." : "New trades can open again.");
  } catch (e){ notice(`<b>${on ? "Could not stop new trades." : "Could not allow new trades."}</b> ${esc(e.message)}`, "bad"); }
  T.seBusy = false; T.seDur = 0;   // a completed stop clears the picked duration: the next opening starts fresh
  await loadState(); paint();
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
export async function setTrade(id, connection, mode){
  const it = byId(id); if (!it) return;
  const prev = it.trade, body = {strategy: it.strategy, symbol: it.symbol, connection, mode};
  it.trade = {...(prev || {}), connection, mode}; T.setBusy = id; delete T.setErr[id]; paint();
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
/** How long a trade took from the signal to the order, as one short line with the split behind a
 *  hover. Shown only on an entry or a signal exit that carried timing marks (server field `delay`);
 *  a paper trade has no order, so it has none, and old rows have none. Never a negative or a zero. */
function dsecs(x){ return x == null ? "unknown" : (x < 60 ? `${x.toFixed(1)}s` : `${(x / 60).toFixed(1)} min`); }
function delayLine(e){
  const d = e.delay;
  if (!d || d.total == null) return "";
  const parts = [`your computer ${dsecs(d.machine)}`];
  if (d.waiting != null) parts.push(`waiting for you ${dsecs(d.waiting)}`);
  parts.push(`the exchange ${dsecs(d.exchange)}`);
  if (d.retries) parts.push(`${d.retries} retr${d.retries === 1 ? "y" : "ies"}`);
  if (d.move_pct != null) parts.push(`price ${Math.abs(d.move_pct).toFixed(2)}% ${d.against == null ? "moved" : d.against ? "against you" : "for you"}`);
  return ` <span class="jdelay" data-tip="${esc(parts.join("\n"))}">${dsecs(d.total)} to fill</span>`;
}

export function journalHTML(e, timeOnly){
  const sym = esc(e.symbol || ""), side = e.side ? `<span class="${sideOf(e.side) === "short" ? "down" : "up"}">${sideOf(e.side) === "short" ? "SHORT" : "LONG"}</span> ` : "";
  // a reason the venue did not report is a guess from the exit price, and says so
  const reason = e.reason && e.reason_estimated ? `${e.reason} (estimated from the exit price)` : e.reason;
  const on = e.connection ? ` on ${esc(e.connection)}` : "", why = whySpan([...(Array.isArray(e.reasons) ? e.reasons : []), reason, e.error], e.detail,
    e.event !== "close_failed" && e.action !== "close" && !stillRetrying(e, trading().journal));
  const nth = isNum(e.attempt) && isNum(e.of) ? ` (try ${e.attempt} of ${e.of})` : "";
  let t;
  switch (e.event){
    case "opened": t = `Opened ${side}${sym}${isNum(e.qty) ? `, ${fmtQty(e.qty)}` : ""}${isNum(e.entry) ? ` at ${fmtP(e.entry)}` : ""}${on}`; break;
    case "closed": t = `Closed ${side}${sym}${isNum(e.exit) ? ` at ${fmtP(e.exit)}` : ""}${isNum(e.pnl) ? `, <span class="${cls(e.pnl)}">${fmtUsdS(e.pnl)}</span>` : ""}${on}`; break;
    case "rejected": t = `<span class="down">Order rejected</span> for ${side}${sym}${on}`; break;
    case "failed": t = e.held ? `<span class="down">Not closed</span>: ${side}${sym}${on} is held for your answer, Stop all trading skips it` : `<span class="down">${e.action === "close" ? "Close failed" : "Order failed"}</span> for ${side}${sym}${on}${isNum(e.attempt) ? `, try ${e.attempt}, trying again` : ""}`; break;
    case "close_failed": t = `<span class="down">Could not close</span> ${side}${sym}${on}: it is still open`; break;
    case "exit_caught_up": t = `Missed exit caught up: closing ${side}${sym}${on}`; break;
    case "floor_reached": t = `<span class="down">Loss floor reached</span>${on}: closing what your agent opened, nothing new until you act`; break;
    case "floor_released": t = `Loss floor cleared${on}: trading may resume`; break;
    case "floor_rebaselined": t = `Starting balance re-measured${on}: ${isNum(e.previous) ? fmtUsd(e.previous) : "unknown"} before, ${isNum(e.equity) ? fmtUsd(e.equity) : "?"} now. The loss count starts again from zero${e.floor_cleared ? "; the reached floor is cleared" : ""}`; break;
    case "missing_but_protected": t = `<span class="down">Not shown, but its stop is live</span>: ${side}${sym}${on}; kept open`; break;
    case "closed_after_missing": t = `<span class="down">Closed after missing</span>: ${side}${sym}${on} was not shown for a while; leftover orders cancelled`; break;
    case "open_unknown": t = `<span class="down">Fill unknown</span> for ${side}${sym}${on}: tracked as open, not sent again`; break;
    case "liquidation_before_stop": t = `<span class="down">Liquidation before the stop</span>: ${side}${sym}${on}${isNum(e.liquidation) ? `, liquidation ${fmtP(e.liquidation)}` : ""}${isNum(e.stop) ? `, stop ${fmtP(e.stop)}` : ""}; nothing closed`; break;
    case "open_confirmed": t = `Fill confirmed: ${side}${sym}${isNum(e.qty) ? `, ${fmtQty(e.qty)}` : ""}${isNum(e.entry) ? ` at ${fmtP(e.entry)}` : ""}${on}`; break;
    case "open_not_filled": t = `Did not fill: ${side}${sym}${on}, nothing booked`; break;
    case "closed_whole": t = `<span class="down">Closed whole</span> ${side}${sym}${on}: the venue showed${isNum(e.venue_qty) ? ` ${fmtQty(e.venue_qty)}` : " more"}, your agent opened${isNum(e.qty) ? ` ${fmtQty(e.qty)}` : " less"}. The part added by hand was closed too`; break;
    case "open_unprotected": t = `<span class="down">Open without a stop</span>: ${side}${sym}${on}. The stop was refused and the close failed; still trying to close it`; break;
    case "skipped": t = `Skipped ${side}${sym}${on}`; break;
    case "nofill": t = `No fill for ${side}${sym}${on}${isNum(e.attempt) && isNum(e.of) ? `, try ${e.attempt} of ${e.of}` : ""}`; break;
    case "approval_requested": t = `Asked for your approval: ${side}${sym || esc((e.order || {}).symbol || "")}${on}${e.asked_kind === "late" ? ", because it was missed while the app was off" : e.asked_because ? ", because it could not be placed on its own" : ""}`; break;
    case "entry_retry": t = e.step === "scheduled" ? `Nothing was placed. Trying ${side}${sym}${on} again at ${isNum(e.retry_at) ? fmtClock(tsMs(e.retry_at)) : "the next try"}${nth}`
      : e.step === "trying" ? `Trying ${side}${sym}${on} again${nth}`
      : e.step === "already_handled" ? `Not entered twice: ${side}${sym}${on}` : `<span class="down">Stopped trying</span> ${side}${sym}${on}`; break;
    case "entry_record_reset": t = `<span class="down">Record of entry tries was damaged</span>. Older signals are asked, not sent`; break;
    case "kill_switch": t = e.on === false ? "Kill switch turned off. Trading resumed." : "Kill switch turned on. All trading stopped."; break;
    case "stop_entries": t = e.on === false ? "New trades allowed again" : `New trades stopped${e.until ? ` until ${fmtClock(tsMs(e.until))}` : ""}. Open positions keep running`; break;
    case "event_pause_set": t = `No new trades around big news: ${esc(e.says || "changed")}`; break;
    case "size_rule_set": t = `Trade size while losing: ${esc(e.says || "changed")}`; break;
    case "foreign_positions": t = `<span class="down">Positions opened elsewhere</span> on ${esc(e.connection || "")}: ${(Array.isArray(e.positions) ? e.positions : []).map(f => `${esc(f.symbol || "")} ${esc(f.side || "")}`).join(", ")}`; break;
    case "switched_off": t = `<span class="down">Switched off by your rule</span>: ${esc(e.strategy || "")} on ${sym}${on}`; break;
    case "switch_off_rule": t = `Switch-off rule ${e.cleared ? "cleared" : "set"} for ${esc(e.strategy || "")} on ${sym}${on}`; break;
    case "weights_set": t = `Strategy weights: ${esc(e.says || "changed")}`; break;
    case "weight_moved": t = esc(e.says || "A strategy weight moved"); break;
    case "connection_added": t = `Connection ${esc(e.connection || e.name || "")} added`; break;
    case "connection_removed": t = `Connection ${esc(e.connection || e.name || "")} removed`; break;
    case "trade_settings": t = `${esc(e.strategy || "")} on ${sym} set to ${e.mode === "auto" ? "Auto" : e.mode === "ask" ? "Ask me" : "Off"}${e.connection && e.mode !== "off" ? on : ""}`; break;
    case "news_check": t = `News check for ${esc(e.strategy || "")}${sym ? ` on ${sym}` : ""}: ${e.result === "clear" ? "nothing in the way" : "news found"}${e.decision && e.decision !== "recheck" ? `, ${esc(e.decision)}` : ""}`; break;
    case "news_answer": t = `You answered the news check${sym ? ` for ${sym}` : ""}: ${esc(e.decision || "")}${e.said ? ", passed on by your agent" : ""}`; break;
    case "book_check_set": t = `Order book check set to ${esc(human((e.new || {}).mode || "off"))}`; break;
    case "book_record_set": t = `Book snapshots switched ${(e.new || {}).on ? "on" : "off"}`; break;
    // position warnings: each is a warning only, never a close or a P&L (a separate "closed" row carries that)
    case "missing_no_close_shown": t = `<span class="down">No close shown</span> for ${side}${sym}${on}: kept open, still covered by its exits and the limits`; break;
    case "closed_without_proof": t = `<span class="down">Booked closed at an estimate</span>: ${side}${sym}${on}, the venue showed neither it nor its close`; break;
    case "close_withdrawn": t = `<span class="down">Close taken back</span>: ${side}${sym}${on} shows again and is managed again`; break;
    case "closed_other_there": t = `<span class="down">Closed, a position not yours is there</span>: ${side}${sym}${on} is gone; the position there was left alone`; break;
    case "closed_whole_position": t = `<span class="down">Closed whole</span> ${side}${sym}${on}: this venue closes the whole position, a part added by hand too`; break;
    case "reduced_outside": t = `<span class="down">Reduced outside your agent</span>: ${side}${sym}${on}${isNum(e.qty) ? `, ${fmtQty(e.qty)} left` : ""}`; break;
    case "added_outside": t = `A part was added by hand on ${sym}${on}${isNum(e.venue_qty) ? `, venue shows ${fmtQty(e.venue_qty)}` : ""}; your agent counts only its own`; break;
    case "added_unprotected": t = `<span class="down">Added by hand, no stop</span>: ${side}${sym}${on}${isNum(e.venue_qty) ? `, venue shows ${fmtQty(e.venue_qty)}` : ""}. New entries on this account wait`; break;
    case "found_at_venue": t = `<span class="down">Found at the venue</span>: ${side}${sym}${on}, your agent had no record; now on the books`; break;
    case "found_at_venue_skipped": t = `Found at the venue, not taken on: ${sym}${on}; the kill switch does not cover it`; break;
    case "account_seen": t = `Account on ${esc(e.connection || "")}: ${esc(e.message || "read from the venue")}`; break;
    case "account_ended": t = `<span class="down">Account ended</span> on ${esc(e.connection || "")}: nothing new opens there until you choose`; break;
    case "account_changed": t = `<span class="down">New account</span> on ${esc(e.connection || "")}: nothing trades on it until you choose its loss floor`; break;
    case "account_started": t = `Account started on ${esc(e.connection || "")}${isNum(e.equity) ? `: the loss is counted from ${fmtUsd(e.equity)}` : ""}`; break;
    case "account_kept": t = `The loss on ${esc(e.connection || "")} is still counted from its old start`; break;
    case "account_balance_rose": t = `<span class="down">Balance rose with nothing booked</span> on ${esc(e.connection || "")}: choose how the loss is counted`; break;
    case "account_position_kept": t = `Kept on the new account: ${side}${sym}${on}, our size and entry`; break;
    case "account_position_check": t = `<span class="down">Is this trade yours?</span> ${side}${sym}${on}: kept and not touched until you say`; break;
    case "account_other_trade_left": t = `Another trade left alone: ${side}${sym}${on} is not ours`; break;
    case "missing_account_unsure": t = `<span class="down">Not shown, kept open</span>: ${side}${sym}${on}, its account is not confirmed`; break;
    case "cleanup_limited": t = `Only its own stop and target cancelled: ${side}${sym}${on}; other orders there left alone`; break;
    case "cleanup_skipped": t = `<span class="down">Nothing cancelled</span> on ${sym}${on}: the venue shows a position there again`; break;
    case "approvals_cancelled": t = `Approvals cancelled${sym ? ` for ${sym}` : ""}${on}${isNum(e.count) ? ` (${e.count})` : ""}`; break;
    case "limits_set": t = `Limits changed${on}`; break;
    case "stop_moved": t = `Stop moved ${side}${sym}${isNum(e.stop_to) ? ` to ${fmtP(e.stop_to)}` : ""}${on} (trailing stop)`; break;
    case "journal_unreadable": t = `<span class="down">Journal lines unreadable</span>${isNum(e.count) ? `: ${e.count}` : ""}. Counted on the safe side`; break;
    default: t = esc(human(e.event || "event")) + (sym ? `, ${sym}` : "");
  }
  const sub = [e.strategy && !["trade_settings", "news_check", "news_answer", "switched_off", "switch_off_rule", "weight_moved"].includes(e.event) ? esc(e.strategy) : "", why].filter(Boolean).join(PART_SEP);
  const delay = (e.event === "opened" || e.event === "closed") ? delayLine(e) : "";
  return `<div class="jrow"><span class="t">${isNum(e.at) ? (timeOnly ? fmtClock(tsMs(e.at)) : fmtDT(tsMs(e.at))) : ""}</span><span>${t}${delay}</span>${sub ? `<span class="x">${sub}</span>` : ""}</div>`;
}
/* The picker used to be a search over 57 exchanges, which asked the user to have an opinion
   before they had any reason to. Three, each explained in a line. */
export const VENUES = [
  {k: "fortell-eval", mark: "FT", name: "Fortell evaluation", brand: "fortell", brandName: "Fortell", env: "Evaluation", kind: "fortell", exchange: "fortell", testnet: true,
   stakes: "evaluation", say: "A paper balance with real Phoenix fills and real stakes, since losing the loss room ends the run. Nothing to install."},
  {k: "binance-demo", mark: "BN", name: "Binance demo", brand: "binance", brandName: "Binance", env: "demo", kind: "ccxt", exchange: "binanceusdm", testnet: true,
   brandSay: "Binance's own futures. A demo account on fake money, or live on your real funds.",
   say: "Binance's own practice account. Fake money, real prices."},
  {k: "binance-live", mark: "BN", name: "Binance live", brand: "binance", brandName: "Binance", env: "live", kind: "ccxt", exchange: "binanceusdm", testnet: false,
   say: "Real money. Orders spend your actual funds."},
  {k: "hyperliquid-testnet", mark: "HL", name: "Hyperliquid testnet", brand: "hyperliquid", brandName: "Hyperliquid", env: "testnet", kind: "ccxt", exchange: "hyperliquid", wallet: true, testnet: true,
   brandSay: "Hyperliquid perps. A practice network on fake money, or live on your real funds.",
   say: "Hyperliquid's practice network. Fake money, real order books."},
  {k: "hyperliquid-live", mark: "HL", name: "Hyperliquid live", brand: "hyperliquid", brandName: "Hyperliquid", env: "live", kind: "ccxt", exchange: "hyperliquid", wallet: true, testnet: false,
   say: "Real money. Orders spend your actual funds."},
  {k: "tradexyz-testnet", mark: "XYZ", name: "trade.xyz testnet", brand: "tradexyz", brandName: "trade.xyz", env: "testnet", kind: "ccxt", exchange: "hyperliquid", dex: "xyz", wallet: true, testnet: true,
   brandSay: "Stocks, indices and commodities on Hyperliquid, margin kept apart from its other perps.",
   say: "Stocks, indices and commodities on Hyperliquid's practice network. Fake money."},
  {k: "tradexyz-live", mark: "XYZ", name: "trade.xyz live", brand: "tradexyz", brandName: "trade.xyz", env: "live", kind: "ccxt", exchange: "hyperliquid", dex: "xyz", wallet: true, testnet: false,
   say: "Real money. Stocks, indices and commodities on Hyperliquid, with margin kept apart from its other perps."},
  {k: "phoenix", mark: "PX", name: "Phoenix", brand: "phoenix", brandName: "Phoenix", env: "account", kind: "phoenix", exchange: "phoenix", testnet: false,
   say: "Real money, your own account on Solana. Trades with a key that cannot withdraw."},
  {k: "pacifica", mark: "PF", name: "Pacifica", brand: "pacifica", brandName: "Pacifica", env: "account", experimental: true, kind: "pacifica", exchange: "pacifica", testnet: false,
   say: "Real money, your own account on Solana. Trades with an API Agent Key. A Pacifica agent key can also withdraw, so turn on withdrawal 2FA and keep only trading funds in the account."},
  {k: "imperial", mark: "IM", name: "Imperial", brand: "imperial", brandName: "Imperial", env: "account", experimental: true, kind: "imperial", exchange: "imperial", testnet: false,
   say: "Real money, your own Imperial perps account on Solana. Trades with a signer-delegate key that cannot withdraw."},
  {k: "bullet", mark: "BU", name: "Bullet", brand: "bullet", brandName: "Bullet", env: "account", experimental: true, kind: "bullet", exchange: "bullet", testnet: false,
   say: "Real money, your own Bullet account on Solana (gated mainnet, needs an access code). Trades with a delegate key that cannot withdraw."},
  {k: "jupiter-perps", mark: "JUP", name: "Jupiter Perps", brand: "jupiter-perps", brandName: "Jupiter Perps", env: "wallet", experimental: true, kind: "jupiter_perps", exchange: "jupiter-perps", testnet: false,
   say: "Real money, a dedicated wallet on Solana (SOL, ETH, BTC). Jupiter has no withdraw-proof key, so fund this wallet with only what you will trade. Stops are keeper-run and best-effort."},
];
/* A ccxt connection is one of several on an exchange, told apart by exchange, testnet and dex.
   A non-ccxt venue (Fortell, Phoenix) is the only one of its kind, and is saved without an
   exchange (e.g. {kind: "fortell", exchange: null, testnet: false}), so match it on kind. */
export const venueOf = c => VENUES.find(v => v.kind === "ccxt" ? (v.exchange === (c.exchange || c.adapter) && v.testnet === !!c.testnet && (v.dex || "") === (c.dex || "")) : v.kind === c.kind);
/* Each venue's own logo, keyed by venue k, served from /static/venues. The two-letter text
   mark stays the fallback when a logo is missing or fails to load. The new venues other agents
   are adding on their own branches (pacifica, gmtrade, jupiter-perps, velocity, bullet,
   imperial) are listed here too, so their logo shows the moment their VENUES entry merges in. */
export const VENUE_LOGOS = {
  "fortell-eval": "fortell.svg",
  "binance-demo": "binance.png", "binance-live": "binance.png",
  "hyperliquid-testnet": "hyperliquid.png", "hyperliquid-live": "hyperliquid.png",
  "tradexyz-testnet": "tradexyz.png", "tradexyz-live": "tradexyz.png",
  "phoenix": "phoenix.svg",
  "pacifica": "pacifica.svg",
  "gmtrade": "gmtrade.svg",
  "jupiter-perps": "jupiter.svg",
  "velocity": "drift.svg",
  "bullet": "bullet.png",
  "imperial": "imperial.png",
};
/* The mark box: the venue's logo laid over its two-letter fallback. If the logo is unknown or
   fails to load the <img> drops out and the text shows through. An <img>, never inline SVG, so
   a logo file can never run script. The venue's name sits right beside it, so the box is
   aria-hidden. */
export function markHTML(key, text){
  const logo = key && VENUE_LOGOS[key];
  // the text is the fallback shown when there is no logo (or it fails to load), so it must never be
  // empty, or the box reads as a blank square. Fall back to a neutral mark.
  const label = (text == null ? "" : String(text)).trim() || "?";
  return `<span class="cmark" aria-hidden="true">${logo
    ? `<img class="cmark-logo" src="/static/venues/${logo}" alt="" aria-hidden="true" loading="lazy" onerror="this.remove()">` : ""
  }<span class="cmark-txt">${esc(label)}</span></span>`;
}
/* An evaluation is paper money bought with real money: neither "Paper" nor "real money". */
// Venue-neutral: an account is an evaluation when its venue is marked stakes:"evaluation", or when
// the adapter stamps a generic evaluation flag on the saved connection. No venue is special-cased;
// absent any such field the account falls back to the plain Practice (testnet/demo) vs Real money split.
export const isEvaluation = (c, v) => (v && v.stakes === "evaluation") || (!!c && (c.stakes === "evaluation" || c.account_type === "evaluation" || c.evaluation === true));
const EVAL_TAG = `<span class="dtag warn" title="A paper balance, but real stakes: losing the loss room ends the run you paid for.">Evaluation</span>`;
/* The four newest venues are built and tested offline but not yet run against a live order.
   Driven by `experimental: true` on the VENUES entry, so the tag is one line to remove later. */
export const EXP_TAG = `<span class="dtag warn" title="Built and tested offline; not yet verified with a live order.">Experimental</span>`;
/* A neutral plug glyph for the "Other connections" group (local adapters and retired venues), in
   place of a ".." text mark (item 5). */
export const PLUG_ICON = `<svg class="cmark-plug" viewBox="0 0 14 14" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 2v3M9 2v3M3.6 5h6.8v2a3.4 3.4 0 0 1-6.8 0z"/><path d="M7 10.4V12.5"/></svg>`;
/* One shared read of what a connection has at stake, used by the Connections tree and by the
   Desk's step 4 so the two can never disagree. An evaluation is amber and never reads as "Real
   money"; real money is red; a testnet / demo is green "Paper". */
export function stakesTag(c){
  const v = venueOf(c);
  if (isEvaluation(c, v)) return {word: "Evaluation", cls: "t-eval"};
  if (isLive(c)) return {word: "Real money", cls: "t-real"};
  return {word: "Paper", cls: "t-paper"};
}
/* The account's own label, from only what the page already holds (saved at connect / Test
   time): "Eval $100 #A1B2", or the name and connect-time balance when the venue reported no
   size. No call is ever made to the venue. */
export function accountLabel(c){
  if (!c) return "";
  const isEval = isEvaluation(c, venueOf(c));
  const size = isNum(c.capital_usd) ? c.capital_usd : (isNum(c.baseline_equity) ? c.baseline_equity : null);
  const id = c.account_id ? ` #${String(c.account_id)}` : "";
  if (isNum(size)) return `${isEval ? "Eval" : "Acct"} ${fmtUsd(size, 0)}${id}`;
  return `${c.name || ""}${id}`;
}
/* Which venue's candles a connection trades on, for the "prices from <venue>" line. The brand
   name, since the engine routes each connection's orders to signals from its own venue. */
export const priceFeed = c => { const v = venueOf(c); return (v && v.brandName) || exName(c); };
/* One connection's floor-hit odds, as the background thread last computed them. Null until
   the first compute, or when the account's room cannot be read. */
export const floorOdds = name => ((trading().floor_odds || {}).connections || {})[name] || null;
/* A compact line near the room-left area: the chance of reaching the loss floor within N
   trades at the current risk size, with a structured hover that lays out the trade-off at
   smaller risk sizes. Report-only, and it never suggests a number. Nothing is shown until the
   odds are computed or when there are too few trades to say. */
export function floorOddsHTML(name){
  const r = floorOdds(name);
  if (!r || !r.ok || !Array.isArray(r.rows) || !r.rows.length) return "";
  const atNow = x => Math.abs((x.risk_fraction ?? 0) - 1) < 1e-9;
  const now = r.rows.find(atNow) || r.rows[0];
  const pct = isNum(now.prob) ? Math.round(now.prob * 100) : null;
  if (pct == null) return "";
  const rowLines = r.rows.map(x => {
    const p = isNum(x.prob) ? `${Math.round(x.prob * 100)}%` : DASH;
    const med = isNum(x.median_trades_to_floor) ? `, ${Math.round(x.median_trades_to_floor)} trades to it` : "";
    return `${fmtUsd(x.risk_per_trade_usd)} a trade${atNow(x) ? " (now)" : ""}: ${p}${med}`;
  });
  const tip = [
    `Chance of reaching the loss floor within ${r.n_trades} trades.`,
    `Room left ${fmtUsd(r.room_left_usd)} to ${r.room_basis === "the venue" ? "the venue's floor" : "your floor"}.`,
    `From ${r.trades_used} ${r.source} trades.`,
    ...rowLines,
    `Report only. Smaller risk lowers the odds. You decide.`,
  ].join("\n");
  const cls = pct >= 50 ? "down" : pct >= 20 ? "warn" : "";
  return `<span class="jar floorodds ${cls}" data-tip="${esc(tip)}">Floor in ${r.n_trades}: ~${pct}%</span>`;
}
/* One connection's chances, computed in the same background thread (dashboard/odds.py). */
export const rulesOdds = name => ((trading().floor_odds || {}).odds || {})[name] || null;
/* The chance to pass the account's rules, or to be in profit, beside the same number with no edge.
   Muted on purpose: it is a report, and it never calls one size the best. */
export function rulesOddsHTML(name){
  const r = rulesOdds(name);
  if (!r) return "";
  if (!r.ok) return `<span class="jar floorodds" data-tip="${esc(r.says)}">Chances: ${esc(r.short)}</span>`;
  const q = r.question, c = r.rules, p = x => { const n = Math.round(x * 100); return n < 1 ? "under 1%" : n > 99 ? "over 99%" : `${n}%`; },
    a = x => /^\d/.test(p(x)) ? "~" + p(x) : p(x), now = r.rows[0], y = now.yours;
  const ends = q !== "pass" ? "" : [["loss limit", y.total_loss], ["daily loss", c.daily_loss ? y.daily_loss : null],
    ["deadline", isNum(c.days) ? y.deadline : null], ["undecided", isNum(c.days) ? null : y.undecided]]
    .filter(x => isNum(x[1])).map(x => `${x[0]} ${p(x[1])}`).join(", ");
  const tip = [
    `Likely range: ${p(r.range.low)} to ${p(r.range.high)}${r.could_be_luck ? ", could be luck" : ""}`,
    q === "pass" ? `Goal: +${fmtUsd(c.target)} before -${fmtUsd(c.max_loss)}, ${r.days_ahead} days` : null,
    q === "pass" ? `Else: ${ends}` : null,
    q === "profit" && isNum(y.touch_loss) ? `Touches -${fmtUsd(c.max_loss)}: ${p(y.touch_loss)}` : null,
    ...r.rows.map((x, i) => `${fmtUsd(x.risk_per_trade_usd)} a trade${i ? "" : " (now)"}: ${p(x.yours[q])}, no edge ${p(x.no_edge[q])}`),
    `From: ${r.trades_used} ${r.source} trades${isNum(r.trades_per_day) ? `, ${r.trades_per_day} a day` : ""}${r.source === "backtest" ? ", which flatter" : ""}`,
  ].filter(Boolean).join("\n");
  const label = q === "pass" ? "Pass" : `Profit in ${r.trades_ahead}`;
  return `<span class="jar floorodds" data-tip="${esc(tip)}">${label}: ${a(y[q])}, no edge ${a(now.no_edge[q])}</span>`;
}
/* Plain words lead and the jargon follows quietly, so each block asks one thing and says
   what it costs. Leverage, margin and the label have safe defaults and live behind "more". */
/* What key a venue needs, whether it can withdraw, and where to make it. One source for the connect
   form and the venue info modal, so the facts never drift. Facts from the code, nothing invented. */
export function venueKeyHelp(v){
  const wallet = !!(v && v.wallet), k = v && v.kind;
  return k === "fortell"
    ? `Fortell gives you one key. <a class="link" href="https://fortell.finance/developers/authentication" target="_blank" rel="noopener">Create it here</a>.`
    : wallet
    ? `Use an <b>API wallet</b>: it can trade but cannot withdraw. <a class="link" href="https://app.hyperliquid${v.testnet ? "-testnet" : ""}.xyz/API" target="_blank" rel="noopener">Create one here</a>, then paste its private key. Never your wallet's own key.`
    : k === "phoenix" ? `Never your main wallet's key: it can withdraw, and is refused. Make a separate trading wallet, set it as your account's <a class="link" href="https://docs.phoenix.trade/sdk/accounts#set-position-authority" target="_blank" rel="noopener">position authority</a> (it can trade but not withdraw), and send it a little SOL for fees.`
    : k === "pacifica" ? `Create an <b>API Agent Key</b> at <a class="link" href="https://app.pacifica.fi/apikey" target="_blank" rel="noopener">pacifica.fi</a> and paste its private key; your main wallet's key is refused. Note: a Pacifica agent key can still withdraw, so turn on withdrawal 2FA and keep only trading funds in the account.`
    : k === "imperial" ? `Never your main wallet's key: it can withdraw, and is refused. Register a separate <a class="link" href="https://docs.imperial.trade" target="_blank" rel="noopener">signer delegate</a> on your Imperial account (it can trade but not withdraw) and paste its key.`
    : k === "bullet" ? `Never your main wallet's key: it can withdraw, and is refused. Register a separate <a class="link" href="https://tradingapi.bullet.xyz/docs/delegate-accounts.html" target="_blank" rel="noopener">delegate</a> on your ${esc(v.name)} account (it can trade but not withdraw) and paste its key.`
    : k === "jupiter_perps" ? `Jupiter has no withdraw-proof key: the key that trades can also move funds. So make a <b>dedicated wallet</b> (e.g. <code>solana-keygen new</code>), fund it with only the money you will trade here (USDC for shorts, the asset for longs) plus a little SOL for fees, and paste that wallet's key. Never your main wallet.`
    : `Make a <b>trade-only</b> key with withdrawals disabled. Type it here, never into the chat.`;
}
/* Per-side fee and slippage (bps), mirroring dashboard/data.py VENUE_COSTS. Only the brands the
   backend actually prices are listed; a brand not here has no known cost default, so the modal omits
   the Costs row rather than guess. */
export const VENUE_COSTS = {
  fortell: [3.5, 2.0], phoenix: [10, 5], binance: [10, 5],
  hyperliquid: [4.5, 3.0], tradexyz: [4.5, 3.0], "jupiter-perps": [6.0, 3.0],
};
export function formHTML(){
  const f = T.form, tr = trading(), locals = tr.local_adapters || (T.ex && T.ex.local_adapters) || [];
  const v = VENUES.find(x => x.kind === f.kind && x.exchange === f.exchange && x.testnet === !!f.testnet && (x.dex || "") === (f.dex || ""));
  const lev = Number(f.leverage) || 1, real = v && !v.testnet;
  const q = (title, help, body, say) => `<section class="cxq"><h4>${title}</h4>${help ? `<p class="help">${help}</p>` : ""}${body}${say || ""}</section>`;
  const say = (t, warn) => `<p class="cxsay ${warn ? "warn" : ""}">${t}</p>`;

  const wallet = !!(v && v.wallet);   // signs with a wallet key: an address plus an API wallet's private key
  const px = v && v.kind === "phoenix";
  const pf = v && v.kind === "pacifica";
  const imp = v && v.kind === "imperial";
  const bul = v && v.kind === "bullet";
  const jup = v && v.kind === "jupiter_perps";
  const solKeys = px || jup;          // a Solana wallet address + its key + an optional RPC
  const keyHelp = venueKeyHelp(v);
  const row = (id, ff, label, type, auto, ph) => `<div class="cxrow"><label for="${id}">${label}</label><input class="in" id="${id}" data-ff="${ff}" type="${type}"${ph ? ` placeholder="${ph}"` : ""} autocomplete="${auto}" spellcheck="false"></div>`;
  const check = (id, ff, label) => `<div class="cxrow"><label for="${id}" style="order:2"><input id="${id}" data-ff="${ff}" type="checkbox"${T.form[ff] ? " checked" : ""} style="width:auto;margin-right:.5em"> ${label}</label></div>`;
  const keys = q("Its keys", keyHelp,
    wallet
    ? row("ff-wal", "wallet_address", "Wallet address", "text", "off", "0x…")
      + row("ff-pk", "private_key", "API wallet private key", "password", "new-password")
    : solKeys ? row("ff-key", "api_key", jup ? "Dedicated wallet address" : "Wallet address", "text", "off")
      + row("ff-sec", "secret", "Trading key", "password", "new-password")
      + row("ff-rpc", "password", "Solana RPC (optional)", "password", "off")
      + (jup ? check("ff-confirm", "confirm", "This wallet holds only money I'm willing to trade here.") : "")
    : pf ? row("ff-key", "api_key", "Wallet address", "text", "off") + row("ff-sec", "secret", "Agent key", "password", "new-password")
    : (imp || bul) ? row("ff-key", "api_key", "Wallet address", "text", "off") + row("ff-sec", "secret", "Delegate trading key", "password", "new-password")
    : row("ff-key", "api_key", "API key", "password", "off") +
    (v && (v.kind === "fortell") ? "" : row("ff-sec", "secret", "Secret", "password", "new-password")),
    say(`Stored in ${esc(tr.keys_stored_in || "a private store")} on this computer. Your agent never sees them.`));

  const floor = q("Stop everything after losing", "Once this account is down by that much, your agent closes every position it opened here and places nothing new until you change it.",
    `<div class="money"><span class="cur">$</span><input id="ff-floor" data-ff="floor" type="number" min="1" step="1" placeholder="50"></div>`,
    f.floor ? "" : say("The one limit nobody should leave empty.", true));

  const LEV = [1, 2, 5, 10, 25];
  const more = `<details class="cxmore" ${f.adv ? "open" : ""} data-tr="adv"><summary>More: borrowing, margin and a name</summary><div class="inner">
    <div><div class="cxrow"><label>Borrowing</label><span class="seg">${LEV.map(n => `<button type="button" data-tr="lev" data-v="${n}" aria-pressed="${lev === n}">${n}×</button>`).join("")}</span></div>
      ${lev <= 1 ? say("No borrowing: a position can only lose what you put into it.")
        : say(`At ${lev}× a move of about ${(100 / lev).toFixed(lev > 20 ? 1 : 0)}% against you wipes out the whole position.`, lev > 3)}</div>
    <div><div class="cxrow"><label>Margin</label><span class="seg">${[["isolated", "Isolated"], ["cross", "Cross"]].map(([k, l]) => `<button type="button" data-tr="margin" data-v="${k}" aria-pressed="${f.margin_mode === k}">${l}</button>`).join("")}</span></div>
      ${f.margin_mode === "cross" ? say("Cross: one bad trade can drain your whole futures balance.", true) : say("Isolated: each trade can only lose the money set aside for it.")}</div>
    <div class="cxrow"><label for="ff-name">Call it</label><input class="in" id="ff-name" data-ff="name" placeholder="${esc(v ? v.k : "my-broker")}" autocomplete="off" spellcheck="false" maxlength="40" style="max-width:220px"></div>
    ${locals.length ? `<div class="cxrow"><label>Your own</label><span class="seg">${locals.map(a => `<button type="button" data-tr="adapter" data-v="${esc(a)}" aria-pressed="${f.kind === "local" && f.adapter === a}">${esc(a)}</button>`).join("")}</span></div>` : ""}
  </div></details>`;

  void real;
  return keys + floor + more;
}
/* The whole flow lives in one overlay: the page behind it is the answer, not a step. */
export function connectModalHTML(){
  const f = T.form, cc = ccxtState();
  const v = VENUES.find(x => x.kind === f.kind && x.exchange === f.exchange && x.testnet === !!f.testnet && (x.dex || "") === (f.dex || ""));
  const needsCcxt = f.kind === "ccxt" && !cc.installed;
  const noKeys = !remoteCan("keys");   // the remote link refuses keys unless the owner allowed them
  const body = noKeys
    ? `<section class="cxq"><h4>Not over the remote link</h4>
       <p class="help">Exchange keys cannot be entered through the remote link. Type them into the dashboard on the computer that runs it, so they never cross the internet. Ask your agent for the safe ways to do that.</p></section>`
    : needsCcxt
    ? `<section class="cxq"><h4>One-time setup</h4>
       <p class="help">${esc(v ? v.name : "This broker")} needs exchange support: a download of about 60 MB, around a minute. Fortell needs none of it.</p>
       ${cc.installing ? `<p class="cxsay">Installing… you can keep using the rest of the dashboard.</p>`
         : `${cc.error ? say_err(cc.error) : ""}<button class="dbtn primary" data-tr="install">${cc.error ? "Try the install again" : "Install exchange support"}</button>`}</section>`
    : formHTML();
  const title = v ? `Connect ${esc(v.name)}` : f.kind === "local" ? `Connect ${esc(f.adapter || "your adapter")}` : "Connect a broker";
  const sub = v && !v.testnet
    ? `<p class="cxsay warn" style="margin:0">Real money. Every order this places spends your actual funds.</p>`
    : `<p class="dnote">${esc(v ? v.say : "Nothing can trade until a broker is connected.")}</p>`;
  return `<div class="cxwrap" data-tr="cx-bg"><div class="cx" role="dialog" aria-modal="true" aria-labelledby="cx-t">
    <form data-tr-form="conn" autocomplete="off">
      <div class="cxhead"><h3 id="cx-t">${title}</h3>${v && v.experimental ? " " + EXP_TAG : ""}
        <button type="button" class="iconbtn" data-tr="form-close" aria-label="Close">✕</button>
        ${sub}</div>
      ${body}
      ${T.formMsg && !T.formMsg.ok ? toldHTML(T.formMsg.told, "Not connected") : ""}
      <div class="cxfoot"><span class="msg">${noKeys ? "Nothing is sent from here." : T.formMsg && !T.formMsg.ok ? `<span class="bad">${esc(toldSteps(T.formMsg.told) ? "Not connected. What to do is above." : T.formMsg.text)}</span>`
        : `Checks the keys by reading your balance. Nothing is bought or sold.`}</span>
        <span class="right"><button type="button" class="dbtn" data-tr="form-close">Cancel</button>
          <button class="dbtn primary" type="submit" ${T.formBusy || needsCcxt || noKeys ? "disabled" : ""}>${T.formBusy ? "Testing your keys…" : "Connect &amp; test"}</button></span></div>
    </form></div></div>`;
}
/* A certificate this computer could not verify (certs.py): the cause and the next step in parts, and
   the technical text folded behind them for support. */
export function toldSteps(d){ return d && Array.isArray(d.steps) && d.steps.length ? d.steps : null; }
export function toldHTML(d, title){
  const s = toldSteps(d); if (!s) return "";
  return `<section class="cxtold" role="alert"><h4>${esc(title)}</h4>
    <dl>${s.map(x => `<dt>${esc(x.label)}</dt><dd>${esc(x.text)}</dd>`).join("")}</dl>
    ${d.technical ? `<details class="sr-details"><summary>Technical text for support</summary><p class="cxtech">${esc(d.technical)}</p></details>` : ""}</section>`;
}
const say_err = t => `<p class="cxsay warn">The install did not finish: ${esc(t)}</p>`;
export const journal = () => (trading().journal || []).slice().sort((x, y) => (tsMs(y.at) || 0) - (tsMs(x.at) || 0));   // newest first, whatever order it arrives in
export const TSUBS = [["overview", "Overview"], ["activity", "Activity"], ["limits", "Limits"]];
export const JCAT = {opened: "trades", closed: "trades", approval_requested: "trades", rejected: "problems", failed: "problems", close_failed: "problems", open_unprotected: "problems", skipped: "problems", nofill: "problems", exit_caught_up: "trades",
  entry_retry: "problems", entry_record_reset: "problems",
  floor_reached: "problems", floor_released: "settings", floor_rebaselined: "settings",
  missing_but_protected: "problems", closed_after_missing: "problems", liquidation_before_stop: "problems",
  open_unknown: "problems", open_confirmed: "trades", open_not_filled: "trades",
  trade_settings: "settings", kill_switch: "settings", switched_off: "settings", switch_off_rule: "settings", book_check_set: "settings", book_record_set: "settings", event_pause_set: "settings", weights_set: "settings", weight_moved: "settings", connection_added: "settings", connection_removed: "settings",
  news_check: "settings", news_answer: "settings", limits_set: "settings",
  approvals_cancelled: "settings", foreign_positions: "problems", journal_unreadable: "problems",
  closed_whole: "trades", closed_whole_position: "trades", stop_moved: "trades",
  missing_no_close_shown: "problems", closed_without_proof: "problems", close_withdrawn: "problems",
  closed_other_there: "problems", reduced_outside: "problems", added_outside: "problems", added_unprotected: "problems",
  found_at_venue: "problems", found_at_venue_skipped: "problems", cleanup_limited: "problems", cleanup_skipped: "problems",
  account_seen: "settings", account_started: "settings", account_kept: "settings", account_ended: "problems",
  account_changed: "problems", account_balance_rose: "problems", account_position_kept: "trades",
  account_position_check: "problems", account_other_trade_left: "trades", missing_account_unsure: "problems"};
export const jIn = (e, f) => f === "all" || JCAT[e.event] === f;
export function dayLabel(ms){
  const d = new Date(ms), t = new Date(), y = new Date(Date.now() - 864e5);
  return d.toDateString() === t.toDateString() ? "Today" : d.toDateString() === y.toDateString() ? "Yesterday" : fmtDay(ms, d.getFullYear() !== t.getFullYear());
}
export function positionsTableHTML(ps){
  return `<div class="tw twlab"><table><thead><tr><th>Market</th><th>Side</th><th class="num">Quantity</th><th class="num">Entry</th><th class="num">Unrealized P/L</th><th class="num">Liquidation${itip(`If the price reaches this level the exchange closes the position and its margin is lost.`)}</th><th class="num">Stop</th><th class="num">Target</th><th>Exchange</th><th>Opened</th></tr></thead><tbody>${
    ps.map(p => { const c = connBy(p.connection), k = esc(posKey(p)); return `<tr><td data-label="Market">${assetMark(p.symbol)}<button class="link" data-id="${esc(idOf(p.strategy, p.symbol))}" style="font-weight:600;color:inherit">${esc(p.symbol)}</button> <span class="faint">${esc(p.strategy)}</span>${stopRowTag(p)}${marketHoursLine(p.market_hours)}</td><td data-label="Side">${sideHTML(p.side)}</td><td class="num" data-label="Quantity">${fmtQty(p.qty)}</td><td class="num" data-label="Entry">${fmtP(p.entry)}</td>
      <td class="num" data-label="Unrealized P/L"><span data-pl="${k}" data-f="pnl"></span></td><td class="num" data-label="Liquidation"><span data-pl="${k}" data-f="liq"></span></td><td class="num" data-label="Stop">${fmtP(p.stop)}</td><td class="num" data-label="Target">${fmtP(p.target)}</td><td data-label="Exchange">${esc(p.connection || "")} ${netTag(c)}</td><td class="mut" data-label="Opened">${isNum(p.opened_at) ? fmtDT(tsMs(p.opened_at)) : DASH}</td></tr>`; }).join("")
  }</tbody></table></div>`;
}
/* How many truly independent bets the open positions are, report only. A compact line with
   a structured hover; the sign-adjusted correlation maths runs on the server. */
export function betsLineHTML(){
  const b = effectiveBets();
  if (!b || !isNum(b.n_eff) || b.n_with_data < 2) return "";
  const pairs = (b.top_pairs || []).map(p => `${p.a} + ${p.b}: ${isNum(p.rho) ? p.rho.toFixed(2) : "?"}`).join("\n");
  const tip = [
    b.method ? `Method: ${b.method}.` : "",
    `Average pairwise correlation: ${isNum(b.rho_avg) ? b.rho_avg.toFixed(2) : "n/a"}`,
    isNum(b.points) ? `Window: last ${b.points} daily returns, sign adjusted for long and short` : "",
    pairs ? `Most correlated:\n${pairs}` : "",
    b.missing && b.missing.length ? `No data: ${b.missing.map(m => m.symbol || "?").join(", ")}` : "",
    "Report only. No limit is applied.",
  ].filter(Boolean).join("\n");
  return `<p class="note betsline" style="padding-top:0;margin-top:2px">
    <b>~${b.n_eff} independent ${b.n_eff === 1 ? "bet" : "bets"}</b> from ${b.n_with_data} positions${itip(tip)}
    <span class="mut"> ${esc(b.sentence || "")}</span></p>`;
}
export function overviewHTML(){
  const tr = trading(), cs = conns(), ps = positions(), kill = !!tr.kill_switch, ap = pendingApprovals(), log = journal();
  const live = cs.filter(isLive).length, on = active().filter(a => a.trade && a.trade.connection && a.trade.mode && a.trade.mode !== "off"), auto = on.filter(a => a.trade.mode === "auto").length;
  const today = new Date().toDateString(), closed = log.filter(e => e.event === "closed" && isNum(e.pnl) && isNum(e.at) && new Date(tsMs(e.at)).toDateString() === today), pnl = closed.reduce((s, e) => s + e.pnl, 0);
  const cell = (k, v, s) => `<div><div class="k">${k}</div><div class="v">${v}</div><div class="s">${s || "&nbsp;"}</div></div>`;
  const status = kill ? cell("Trading", `<span class="down">Stopped</span>`, "by the kill switch")
    : T.stop && T.stop.on && T.stop.phase !== "done" ? cell("Trading", "Stopping", "closing open positions")
    : !cs.length ? cell("Trading", `<span class="mut">Not set up</span>`, "no exchange connected")
    : on.length ? cell("Trading", "Running", `${auto} automatic, ${on.length - auto} ask first`)
    : cell("Trading", `<span class="mut">Idle</span>`, "no strategy is set to trade");
  return `<div class="grid ov5">
      ${status}
      ${cell("Connections", cs.length, cs.length ? `${cs.length - live} testnet, ${live ? `<span style="color:var(--warn)">${live} LIVE</span>` : "0 live"}` : `<a class="link" href="#connections">Connect a broker</a>`)}
      ${cell("Open positions", ps.length, ps.length ? esc([...new Set(ps.map(p => p.symbol))].join(", ")) : "none")}
      ${cell("Today's profit / loss" + itip("Profit and loss of the trades Open Trading Agents closed today, added up. Open positions are not included."), closed.length ? `<span class="${cls(pnl)}">${fmtUsdS(pnl)}</span>` : `<span class="mut">${fmtUsd(0)}</span>`, `${closed.length} closed`)}
      ${cell("Pending approvals" + itip("Orders that a strategy set to Ask me wants to place. Each one expires if you do not answer in time."), ap.length, "")}
    </div>
    ${!cs.length ? `<p class="note">Nothing is traded until you <a class="link" href="#connections">connect a broker</a>.</p>` : ""}
    ${ap.length ? `<div class="sec"><h3>Pending approvals</h3></div><div class="jlist">${ap.map(a => {
      const sg = a.signal || {}, o = a.order || {}, c = connBy(a.connection), side = sideOf(sg.action || o.side);
      return `<div class="jrow"><span class="t" data-exp="${tsMs(a.expires_at) || ""}"></span><span><span class="${side === "short" ? "down" : "up"}">${side === "short" ? "SHORT" : "LONG"}</span> ${esc(sg.symbol || o.symbol || "")}, ${fmtQty(o.qty)} at about ${fmtP(isNum(o.price) ? o.price : sg.ref_price)} on ${esc(a.connection || "")} ${netTag(c)} <button class="link" data-tr="goto-appr" data-k="${esc(a.id)}" style="margin-left:8px">Review</button></span>
        <span class="x">${esc(sg.strategy || "")}</span></div>`; }).join("")}</div>` : ""}
    <div class="sec"><h3>Open positions${itip("Positions Open Trading Agents opened for you. Profit, loss and the liquidation price come from the exchange and refresh about every 15 seconds.")}</h3></div>
    ${ps.length ? betsLineHTML() : ""}
    ${ps.length ? positionsTableHTML(ps) : `<p class="note" style="padding-top:0">No open positions.</p>`}
    <div class="sec"><h3>Recent activity</h3><span class="aux">${log.length ? `<a class="link" href="#trading/activity">View all activity →</a>` : ""}</span></div>
    ${log.length ? `<div class="jlist">${log.slice(0, 5).map(e => journalHTML(e)).join("")}</div>` : `<p class="note" style="padding-top:0">Nothing yet.</p>`}
    ${cs.length || kill ? `<div class="sec"><h3>Emergency stop${itip("Stops everything at once: closes the positions Open Trading Agents opened, skips pending approval requests, and places no new orders until you resume.")}</h3></div><div class="trow">
      ${kill ? (remoteCan("full") ? `<button class="btn primary" data-tr="resume" ${T.killBusy ? "disabled" : ""}>Resume trading</button>` : `<span class="dnote">Resume on the computer that runs the dashboard.</span>`) : remoteCan("stop") ? `<button class="btn stop" data-tr="kill" ${T.killBusy ? "disabled" : ""}>Stop all trading</button>` : `<span class="dnote">This link is read only. Stop trading on the computer that runs the dashboard.</span>`}</div>` : ""}`;
}
export function activityHTML(){
  const all = journal(), f = T.actFilter, list = all.filter(e => jIn(e, f)), shown = list.slice(0, T.actShow);
  const chips = [["all", "All"], ["trades", "Trades"], ["problems", "Problems"], ["settings", "Settings"]];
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
  /* optional caps: null means off, and the open amount sits beside the cap so the room left reads at a glance */
  const E = tr.exposure || {}, off = `<span class="mut">Off</span>`, sides = E.open_sides || {};
  const openRisk = isNum(L.max_open_risk_usd) ? `${fmtUsd(L.max_open_risk_usd, L.max_open_risk_usd % 1 ? 2 : 0)}${isNum(E.open_risk_usd) ? ` <span class="mut">now ${fmtUsd(E.open_risk_usd)} open</span>` : ""}` : off;
  const oneSide = isNum(L.max_same_side_positions) ? `${L.max_same_side_positions} per side <span class="mut">now ${sides.long || 0} long, ${sides.short || 0} short</span>` : off;
  const rows = [
    ["Max risk per trade", usd(L.max_risk_per_trade_usd), "The most a single trade may lose if its stop is hit. A strategy's own risk setting can be lower, never higher."],
    ["Max position size", usd(L.max_notional_usd), "The largest position value allowed, leverage included."],
    ["Max open positions", num(L.max_open_positions), "While this many positions are open, new entries are rejected."],
    ["Max open risk", openRisk, "Lost if every open stop is hit, the new entry included. An entry that would go above it is rejected. Off until you choose a number."],
    ["Max on one side", oneSide, "Most positions open long, or short, at once. Markets that move together act like one bet. Off until you choose a number."],
    ["Max daily loss", usd(L.max_daily_loss_usd), "Once today's losses reach this amount, no new orders are placed for the rest of the day."],
    ["Max orders per hour", num(L.max_orders_per_hour), "A brake in case a strategy starts firing far more often than it should."],
    ["Allowed symbols", syms, "Only these markets may be traded. An empty list means any market."],
    ["Max slippage", isNum(X.max_slippage_pct) ? `${X.max_slippage_pct}%` : na, "An entry only fills within this distance of the current price; whatever does not fill is cancelled."],
    ["Adverse limit", isNum(X.max_adverse_drift) ? `${Math.round(X.max_adverse_drift * 100)}% of the stop distance` : na, "A late signal is re-sized at the current price and placed, never at a larger size than you approved. But if price has already moved this far toward the stop since the signal, the setup is too far gone and the entry is refused."],
    ["Chase limit", isNum(X.max_favourable_drift) ? `${Math.round(X.max_favourable_drift * 100)}% of the stop distance` : na, "The other side of the same idea: if price has already run this far your way since the signal, entering now would be chasing, so it is refused."],
    ["Liquidation buffer", isNum(X.liquidation_buffer_pct) ? `${X.liquidation_buffer_pct}% of the stop distance` : na, "An entry is refused when the exchange would liquidate it before its stop, or less than this far past the stop."],
    ["Missed-fill retries", isNum(X.nofill_retries) ? String(X.nofill_retries) : na, "If nothing fills within the max slippage, how many more times to try with a fresh price before giving up."],
    ["Failed-entry retries", isNum(X.entry_retry_cutoff) ? (X.entry_retry_cutoff > 0 ? `up to 3, in the first ${+(X.entry_retry_cutoff * 100).toFixed(1)}% of the candle` : "off, you are asked") : na, "An entry the venue could not take for a passing reason, and surely did not place, is tried again after 1, 3 and 8 minutes. After that you are asked."],
  ];
  return `<div class="sec"><h3>Hard limits${itip("Checked before every order, for every strategy. They cannot be changed from this page.")}</h3></div>
    <div class="tw twlab"><table><thead><tr><th>Limit</th><th style="width:70%">Value</th></tr></thead><tbody>${rows.map(([k, v, d]) => `<tr><td style="font-weight:600" data-label="Limit">${k}${itip(d)}</td><td data-label="Value">${v}</td></tr>`).join("")}</tbody></table></div>
    <p class="note">Change them by asking your agent, or edit <code>~/.opentradingagents/config.yaml</code>.</p>`;
}
/* one row per connection: what it is, whether it spends real money, and the two things
   you can do to it */
/* Whether any strategy is already set to trade on this connection: decides whether its card
   invites you to finish setup or to review the limits you chose. */
export const tradesHere = name => active().some(a => (a.trade || {}).connection === name && (a.trade || {}).mode && (a.trade || {}).mode !== "off");
/* The on-page estimate of an account's worth: the balance recorded at connect time, plus the
   profit and loss booked in the journal, plus the open position's unrealized profit and loss.
   It is only an estimate: it misses fees, funding and anything closed outside the app, which
   is why the live read below is preferred and this is shown labelled "estimate". */
export function estimateValue(c, tr){
  const base = Number(c.baseline_equity);
  if (!isNum(base) || base <= 0) return null;   // connected while empty: not a start to count from
  const booked = (tr.journal || []).filter(e => e.event === "closed" && e.connection === c.name && isNum(e.pnl))
    .reduce((s, e) => s + e.pnl, 0);
  const mine = (tr.positions || []).filter(p => p.connection === c.name);
  // an open P&L that is not known makes the estimate unknown, never a sum with a 0 in it
  if (mine.some(p => !(p.live && isNum(p.live.unrealized_pnl)))) return null;
  const open = mine.reduce((s, p) => s + p.live.unrealized_pnl, 0);
  return base + booked + open;
}
/* What to show for one connection's account: the value (the venue's own balance when we have
   it, else the estimate), the room left to the user's own loss floor computed from that value,
   and the venue's OWN remaining loss room when the venue has such a line. The live read comes
   from /api/state (live_accounts), cached and refreshed on a slow cadence. */
/* This account's loss floor in force: the engine's own answer (``floor``: the tighter of the
   account's own floor, set when it was connected, and the shared limits.max_total_loss_usd),
   else the same rule here for a payload that does not carry it yet. */
export function floorFor(c, tr){
  if (c && c.floor !== undefined) return c.floor;
  const glob = (((tr || trading() || {}).limits) || {}).max_total_loss_usd;
  const own = Number((c || {}).max_total_loss_usd);
  if (!(c && c.max_total_loss_usd != null && isFinite(own) && own > 0)) return glob;
  return (glob == null) ? own : (isFinite(Number(glob)) && Number(glob) > 0 ? Math.min(own, Number(glob)) : glob);
}

/* The account a connection trades now, when it has ended: {label, value, at} from the last value
   really read, else null. An ended account is never estimated and has no room left. */
export function endedAccount(c, tr){
  const ac = (tr || {}).accounts || {}, link = (ac.connections || {})[c.name] || {};
  const a = (ac.accounts || []).find(x => x.key === link.current);
  if (!a || a.state !== "ended") return null;
  return {label: a.label || "The account", value: isNum(a.final_equity) ? a.final_equity : null,
          at: isNum(a.final_equity_at) ? a.final_equity_at : null, reason: a.reason || ""};
}
export function accountStanding(c, tr){
  const over = endedAccount(c, tr);
  if (over) return {ended: over, live: false, value: over.value, asOf: over.at, error: null, detail: null, venueRoom: null, roomToFloor: null};
  const la = (tr.live_accounts || {})[c.name] || null;
  // the floor in force: the account's own (accounts.py) when it is tighter than the shared one; none
  // while a new account waits for your start, because the start on record is the old account's
  const ac = tr.accounts || {}, on = (ac.connections || {})[c.name] || {}, waits = !!(on.hold && on.hold.kind === "changed");
  const own = ((ac.accounts || []).find(a => a.key === on.current) || {}).floor_usd, shared = (tr.limits || {}).max_total_loss_usd;
  const floor = waits ? null : isNum(own) && (!isNum(shared) || own < Math.abs(shared)) ? own : shared;
  const base = Number(c.baseline_equity);
  const stopAt = isNum(base) && base > 0 && isNum(floor) ? base - floor : null;   // value at which trading stops
  const venueRoom = la && isNum(la.loss_room) ? la.loss_room : null;
  if (la && isNum(la.balance)){
    return {live: true, value: la.balance, asOf: la.as_of, error: null, venueRoom,
            roomToFloor: stopAt != null ? la.balance - stopAt : null};
  }
  const est = estimateValue(c, tr);
  // item 6: a sibling `detail` holds the original venue text; `error` is the short plain sentence
  return {live: false, value: est, asOf: la ? la.as_of : null, error: la ? la.error : null,
          detail: la ? la.detail : null, venueRoom,
          roomToFloor: est != null && stopAt != null ? est - stopAt : null};
}
/* One labelled figure: a small uppercase label over its value. `val` is already HTML-safe (a number
   formatted, or escaped text); `title` is an optional hover. Shared by the standing line and the
   connected-account row so the two never drift (item 4). */
export function standFig(label, val, title){
  return `<span class="stand-fig"${title ? ` title="${esc(title)}"` : ""}><span class="stand-fl">${esc(label)}</span><span class="stand-fv">${val}</span></span>`;
}
/* The standing figures for one account: how much it can still lose (Room left), its value, and the
   venue's own loss room. Room left is left out when the account is stopped (there is nothing left to
   lose), so a stopped account never reads a room. The "$x left before this account stops" sentence
   rides along as the Room left figure's hover. */
export function standFigsHTML(st, stopped){
  const figs = [];
  if (isNum(st.value)) figs.push(standFig(st.ended ? "Final value" : st.live ? "Value" : "Value (estimate)", fmtUsd(st.value)));
  if (!stopped && isNum(st.roomToFloor)) figs.push(standFig("Room left", fmtUsd(st.roomToFloor), `${fmtUsd(st.roomToFloor)} left before this account stops`));
  if (isNum(st.venueRoom)) figs.push(standFig("venue loss room", fmtUsd(st.venueRoom)));
  return figs;
}
/* The calm caption under the figures: whether the value is the venue's own (as of a time) or an
   estimate, and whether the live read failed. */
export function standCap(st){
  if (st.ended) return `${st.ended.label} ended${isNum(st.asOf) ? `, last read ${fmtDT(tsMs(st.asOf))}` : ""}`;
  if (st.live && isNum(st.asOf)) return `as of ${ago(tsMs(st.asOf))}`;
  if (st.error) return `could not read the live account, showing an estimate`;
  return `estimate, live account not read yet`;
}
/* The live-standing line under a connection: value, room to your floor, the venue's own loss
   room, and either an "as of" time (live) or a plain "estimate" note when the venue was not
   read. Venue-agnostic: a venue with no loss room simply omits that part. */
export function standingLineHTML(c, tr){
  const st = accountStanding(c, tr), stop = floorStopped(c, tr);
  // stopped by the floor: no amount is left to lose here, so the lead says it stopped, never a room
  const stopLead = stop === "floor" ? `<b class="stand-lead down">Stopped at its loss floor</b>`
    : stop === "unmeasured" ? `<b class="stand-lead down">Stopped: loss not measured</b>` : "";
  if (!isNum(st.value) && !isNum(st.venueRoom))
    return stopLead ? `<small class="mut stand">${stopLead}</small>` : "";
  // value and the venue's own loss room as labelled figures in a row, and a calm caption saying whether
  // the value is live or an estimate. A failed live read keeps its short sentence; the original venue
  // text (when the server sends `detail`) is behind a Details button.
  const figs = standFigsHTML(st, !!stop);
  const cap = standCap(st);
  return `<span class="stand" title="Prefers the venue's own balance and loss room; falls back to an estimate that misses fees and funding.">`
    + `${stopLead ? `<span class="stand-leadrow">${stopLead}</span>` : ""}`
    + `${figs.length ? `<span class="stand-figs">${figs.join("")}</span>` : ""}`
    + `<span class="stand-cap${st.error ? " down" : ""}">${esc(cap)}${st.error ? detailsButton(st.detail, "Live account read", cap) : ""}</span></span>`;
}
/* The soft notice(s) under an account, when there is something to say: a position check that could
   not run (one short line, the raw venue text behind Details), a stale or never-run check, and any
   positions opened elsewhere on the account. The plain "Positions checked <time>" is shown as a
   figure in the row instead (item 4), so it is not repeated here. */
export function checkNoticeHTML(ck){
  if (!ck) return "";
  const when = isNum(ck.checked_at) ? fmtDT(tsMs(ck.checked_at)) : null;
  let line = "";
  if (ck.ok === false) line = detailsNotice(`Could not check positions${when ? ` (last checked ${when})` : ""}: ${ck.error || "no answer"}`,
    ck.detail, {tone: "down", role: "status", title: "Could not check positions"});
  else if (ck.stale) line = `<small class="down">Positions last checked ${when}. Nothing is checked while the dashboard is stopped.</small>`;
  else if ((ck.ok !== true || !when) && ck.note) line = `<small class="mut">${esc(ck.note)}</small>`;
  const fs = Array.isArray(ck.foreign) ? ck.foreign : [];
  const foreign = fs.length ? `<small class="down" role="status">Positions opened elsewhere on this account: ${fs.map(f => `${esc(f.symbol || "")} ${sideOf(f.side) === "short" ? "short" : "long"}`).join(", ")}. This app leaves them alone and will not trade those markets.</small>` : "";
  return line + foreign;
}
/* One connected account, nested under its brand. The brand header carries the logo and name,
   so the child row stays short: a twig off the guide line, the account's own label, its
   stakes tag, and every action it had before (Finish setup / Review limits, Test, Remove).
   The label is built ONLY from what the page already holds -- the name you typed (which is
   how the three evaluations tell themselves apart, your "#xyz") and the balance recorded at
   connect time. The evaluation's bought size and account id never reach the page, so when
   that balance is missing the name alone stands in; no call is ever made to the venue. */
export function connRowHTML(c, tr){
  const busy = T.connBusy[c.name], m = T.connMsg[c.name], v = venueOf(c);
  const lev = Number(c.leverage), isEval = isEvaluation(c, v);
  // the account's size and id are saved at connect / Test time, never a call to the venue
  const size = isNum(c.capital_usd) ? c.capital_usd : Number(c.baseline_equity);
  const id = c.account_id ? ` <span class="bk-hint">#${esc(String(c.account_id))}</span>` : "";
  // the trading mode is what this account's live strategies are set to, read from the active list
  const ms = [...new Set((active() || []).filter(a => (a.trade || {}).connection === c.name
    && (a.trade || {}).mode && a.trade.mode !== "off").map(a => a.trade.mode))];
  const mode = ms.length ? ms.map(x => x === "auto" ? "Auto" : x === "ask" ? "Ask" : "Off").join(", ") : "Off";
  const st = accountStanding(c, tr), stop = floorStopped(c, tr);
  // item 4: a clean, calm row. First line: name, the trading state, and the money kind. Then ONE row
  // of labelled figures (Value, Room left, Mode, Leverage, Size, Positions checked). Then the odds as
  // quiet chips, one soft caption/notice line with Details, and the actions. Nothing is dropped.
  const stakesChip = isEval ? EVAL_TAG
    : isLive(c) ? `<span class="dtag bad" title="Orders on this connection use your actual funds.">LIVE, real money</span>`
    : `<span class="dtag good" title="Practice money.">Paper</span>`;
  const stateChip = st.ended ? `<span class="dtag mut" title="${esc(st.ended.label)} ended${st.ended.reason ? ": " + esc(st.ended.reason) : ""}. Nothing new opens until you start on a new account.">Ended</span>`
    : stop === "floor" ? `<span class="dtag bad" title="Reached its loss floor; your agent places nothing new here.">Stopped at floor</span>`
    : stop === "unmeasured" ? `<span class="dtag bad" title="This account's loss cannot be measured until you re-measure it.">Stopped: not measured</span>`
    : tradesHere(c.name) ? `<span class="dtag good" title="At least one strategy trades on this connection.">Trading</span>`
    : `<span class="dtag mut" title="No strategy trades on this connection yet.">Not set up</span>`;
  // Positions checked is a figure only when a check has run; with none, the figure is left out so the
  // row says nothing about checks at all
  const ck = (tr.checks || {})[c.name];
  const checkedWhen = ck && isNum(ck.checked_at) ? fmtDT(tsMs(ck.checked_at)) : null;
  const checkVal = ck ? (ck.ok === false ? "could not read" : checkedWhen ? esc(checkedWhen) : ck.stale ? "paused" : "not yet") : "";
  const figs = [
    ...standFigsHTML(st, !!stop),
    standFig("Mode", esc(mode)),
    standFig("Leverage", isNum(lev) && lev > 1 ? `${lev}×` : "1×"),
    standFig("Size", isNum(size) && size > 0 ? esc(fmtUsd(size)) : "not recorded"),
    ...(ck && !st.ended && (ck.ok === false || checkedWhen || ck.stale || !ck.note) ? [standFig("Positions checked", checkVal)] : []),
  ].join("");
  // the caption: a failed live read becomes one soft Details line; otherwise a quiet "as of" / estimate note
  const capLine = st.error
    ? detailsNotice("Could not read the live account; showing an estimate.", st.detail, {tone: "down", role: "status", title: "Live account read"})
    : st.ended ? detailsNotice(`${standCap(st)}. Waiting for a new account.`, ck && ck.detail, {role: "status", title: `${st.ended.label} ended`})
    : ((isNum(st.value) || isNum(st.venueRoom)) ? `<span class="stand-cap">${esc(standCap(st))}</span>` : "");
  const odds = `${floorOddsHTML(c.name)}${rulesOddsHTML(c.name)}`;
  const acts = `${floorBtnHTML(c, busy, tr)}<button class="dbtn" data-tr="conn-setup" data-name="${esc(c.name)}">${tradesHere(c.name) ? "Review limits" : "Finish setup"}</button><button class="dbtn" data-tr="conn-test" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "test" ? "Testing…" : "Test"}</button><button class="dbtn danger" data-tr="conn-remove" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "remove" ? "Removing…" : "Remove"}</button>`;
  return `<div class="brow child acct">
    <div class="acct-top"><span class="nm"><b>${esc(c.name)}</b>${id}</span><span class="acct-chips">${stateChip}${stakesChip}</span></div>
    <div class="acct-figs">${figs}</div>
    <div class="oddsrow acct-odds">${odds}</div>
    ${floorNoteHTML(c, tr)}
    ${capLine}
    ${st.ended ? "" : checkNoticeHTML(ck)}
    <div class="acct-acts">${acts}</div>
    ${m && toldSteps(m.told) ? toldHTML(m.told, "The test did not get through") : m ? `<span class="msg ${m.ok ? "up" : "down"}" role="status">${esc(m.text)}</span>` : ""}</div>`;
}
/* The loss floor was reached on this connection: your agent closed what it opened there and
   places nothing new until you raise the floor (Review limits) or re-measure the account. */
export function floorOf(c, tr){ return ((tr || trading() || {}).floor_latched || {})[c.name] || null; }
/* Whether your agent places nothing new on this connection because of the floor: "floor" when it
   was reached, "unmeasured" when its loss cannot be measured until you re-measure it, else "". */
export function floorStopped(c, tr){
  if (floorOf(c, tr)) return "floor";
  return c.remeasure && isNum(((tr || trading() || {}).limits || {}).max_total_loss_usd) ? "unmeasured" : "";
}
export function floorNoteHTML(c, tr){
  const f = floorOf(c, tr);
  if (!f && floorStopped(c, tr) === "unmeasured")
    return `<span class="msg down floornote" role="status">Your agent cannot measure this account's loss against your floor, so it places nothing new here. Re-measure the account to count the floor from its value now.</span>`;
  if (!f) return "";
  return `<span class="msg down floornote" role="status">Loss floor reached${isNum(f.loss) ? `: down ${fmtUsd(f.loss)}` : ""}${isNum(f.floor) ? ` of ${f.own ? "this account's own" : "your"} ${fmtUsd(f.floor)} floor` : ""}. Your agent closed what it opened here and places nothing new until you ${f.own ? "" : "raise the floor or "}re-measure the account.</span>`;
}
export function floorBtnHTML(c, busy, tr){
  if (!remoteCan("full")) return floorOf(c, tr) || c.remeasure ? `<span class="dnote">To re-measure: ${esc(remoteWhy())}</span>` : "";
  return floorOf(c, tr) || c.remeasure ? `<button class="dbtn" data-tr="conn-rebaseline" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "rebaseline" ? "Measuring…" : "Re-measure"}</button>` : "";
}
/* Whether this app's positions on a connection were checked at the venue, said plainly: when
   it was last read, or that it could not be and why, or that the dashboard has not run. Under
   it, anything open on the account that this app did not open. */
export function checkHTML(ck){
  if (!ck) return "";
  const when = isNum(ck.checked_at) ? fmtDT(tsMs(ck.checked_at)) : null;
  let line;
  // item 6: a position check that could not run is ONE short line in a soft notice; the raw venue text
  // (when the server sends `detail`) is behind the Details button, never dumped into the row.
  if (ck.ok === false) line = detailsNotice(`Could not check positions${when ? ` (last checked ${when})` : ""}: ${ck.error || "no answer"}`,
    ck.detail, {tone: "down", role: "status", title: "Could not check positions"});
  else if (ck.stale) line = `<small class="down">Positions last checked ${when}. Nothing is checked while the dashboard is stopped.</small>`;
  else if (when) line = `<small>Positions checked ${when}</small>`;
  else line = ck.note ? `<small>${esc(ck.note)}</small>` : "";
  const fs = Array.isArray(ck.foreign) ? ck.foreign : [];
  const foreign = fs.length ? `<small class="down" role="status">Positions opened elsewhere on this account: ${fs.map(f => `${esc(f.symbol || "")} ${sideOf(f.side) === "short" ? "short" : "long"}`).join(", ")}. This app leaves them alone and will not trade those markets.</small>` : "";
  return line + foreign;
}
/* The one claim worth making on this page: what the thing reading your account may do with
   it. Every line matches a real rule, not a promise. */
export function canDoHTML(){
  const yes = ["Read your balances, positions and order status", "Place paper trades and run backtests",
    "Stop everything, and switch any strategy's trading off"];
  const no = ["Connect a broker, or see any key you typed here", "Turn on live trading for a strategy, on any venue",
    "Raise a risk limit without you changing it yourself"];
  return `<div class="can">${yes.map(t => `<div><span class="y">✓</span><span>${t}</span></div>`).join("")
    }${no.map(t => `<div><span class="n">✗</span><span>${t}</span></div>`).join("")}</div>`;
}
/* Brands group the venues: Binance's demo and live are two environments of one brand, and
   Fortell is one brand you may hold several evaluations on. Derived from VENUES in order, so
   a venue added on another branch joins its brand (or starts a new one) the moment its entry
   lands -- no second list to keep in step. */
export function brandsOf(venues = VENUES){
  const order = [], by = {};
  for (const v of venues){
    const key = v.brand || v.k;
    if (!by[key]){ by[key] = {key, name: v.brandName || v.name, logo: v.k, mark: v.mark, say: v.brandSay || v.say, venues: []}; order.push(key); }
    by[key].venues.push(v);
  }
  return order.map(k => by[k]);
}
/* One environment of a brand. The accounts you hold on it -- each a child row -- followed by
   a quiet "Connect another", so a second account on the same venue (three Fortell evaluations,
   say) is always one click away; or, when you hold none, the single line that offers Connect.
   A connected environment no longer loses its Connect: that is the bug this fixes. */
export function brokerRowHTML(v, cs, tr){
  const mine = cs.filter(c => venueOf(c) === v);
  const word = isEvaluation(null, v) ? "evaluation" : "account";
  const another = `<div class="badd"><button class="dbtn ghost" data-tr="connect-venue" data-v="${v.k}">+ Connect another ${esc(word)}</button></div>`;
  if (mine.length) return mine.map(c => connRowHTML(c, tr)).join("") + another;
  // a real-money venue's Connect looks different from a paper one and says so, so "live · Real money ·
  // Connect" never reads the same as "demo · Paper · Connect"; the click then asks before the form opens
  const realMoney = !v.testnet && !isEvaluation(null, v);
  const tag = isEvaluation(null, v) ? EVAL_TAG
    : v.testnet ? `<span class="dtag good">Paper</span>`
    : `<span class="dtag bad" title="Orders here spend your actual funds.">Real money</span>`;
  return `<div class="brow child${realMoney ? " real" : ""}">
    <span class="nm"><b>${esc(v.env || v.name)}</b></span>
    ${tag}
    <span class="acts"><button class="dbtn${realMoney ? " danger" : ""}" data-tr="connect-venue" data-v="${v.k}" ${realMoney ? 'title="Spends real money - asks before the form opens"' : ""}>Connect</button></span></div>`;
}
/* A brand and everything under it: the logo and one calm line up top (for Pacifica that line
   is the withdraw/2FA warning, kept in view right above its Connect), its environments and
   your accounts nested below along a faint guide line. */
export function brandGroupHTML(brand, cs, tr){
  const n = cs.filter(c => brand.venues.includes(venueOf(c))).length, id = `bg-${brand.key}`;
  // item 3: an experimental venue carries the small Experimental tag on its own card, so the warning
  // reads per card, not only once on the section heading
  const isExp = brand.venues.every(v => v.experimental);
  return `<div class="bgroup${isExp ? " bgroup-exp" : ""}" role="group" aria-labelledby="${id}" id="ven-${esc(brand.key)}">
    <div class="bghead">
      ${markHTML(brand.logo, brand.mark)}
      <span class="nm"><span class="brand-name-row"><b id="${id}">${esc(brand.name)}</b><button class="vinfo" data-tr="veninfo" data-v="${esc(brand.key)}" aria-label="About ${esc(brand.name)}">i</button></span></span>
      ${n ? `<span class="dnote">${n} connected</span>` : isExp ? EXP_TAG : ""}
    </div>
    <div class="bgkids">${brand.venues.map(v => brokerRowHTML(v, cs, tr)).join("")}</div>
  </div>`;
}
/* A read-only overview of every supported venue: whether it is connected, the redacted account
   hint, the trading mode, loss floor, leverage and a preview of the hard limits. It only reads
   what /api already returns and never a key, a secret or a full address; where a value is not
   available it shows "not wired yet". No control here changes anything. */
/* One rich card for a connected account: its overview (trading mode, loss floor, leverage, max
   risk, max positions, account size, live status) and the existing actions (Review limits /
   Finish setup, Test, Remove), wired to the same handlers. The label suffix (#id) is shown when
   present; no "not wired yet" placeholders where real data exists. */
export function connCard(c, tr){
  const L = tr.limits || {}, floor = floorFor(c, tr);
  const v = venueOf(c), lev = Number(c.leverage);
  const size = isNum(c.capital_usd) ? c.capital_usd : Number(c.baseline_equity);
  const ms = [...new Set((active() || []).filter(a => (a.trade || {}).connection === c.name
    && (a.trade || {}).mode && a.trade.mode !== "off").map(a => a.trade.mode))];
  const mode = ms.length ? ms.map(m => m === "auto" ? "Auto" : m === "ask" ? "Ask" : "Off").join(", ") : "Off";
  // an evaluation is paper bought with real money: its own kind, checked BEFORE isLive (an eval
  // is saved testnet-off, so isLive would otherwise mislabel it as real money)
  const isEval = isEvaluation(c, v);
  const scls = isEval ? "eval" : isLive(c) ? "real" : "paper";
  const stakes = isEval ? "Evaluation" : isLive(c) ? "LIVE, real money" : "Paper";
  const hint = c.account_id ? ` <span class="vc-hint">#${esc(String(c.account_id))}</span>` : "";
  const busy = T.connBusy[c.name], m = T.connMsg[c.name];
  const kv = (k, val) => `<div class="vc-kv"><span class="vc-k">${k}</span><span class="vc-v">${val}</span></div>`;
  return `<div class="vcon on ${scls}">
    <div class="vc-top">${markHTML(v && v.k, (v && v.mark) || c.name.slice(0, 2).toUpperCase())}
      <span class="vc-nm"><b>${esc(c.name)}</b>${hint}</span>
      <span class="dtag ${isEval ? "eval" : isLive(c) ? "bad" : "good"}">${stakes}</span></div>
    <div class="vc-kvs">
      ${kv("Trading mode", esc(mode))}
      ${kv("Loss floor", isNum(floor) ? esc(fmtUsd(floor)) : "no floor set")}
      ${kv("Leverage", isNum(lev) && lev > 1 ? `${lev}×` : "1× (no borrowing)")}
      ${kv("Max risk / trade", isNum(L.max_risk_per_trade_usd) ? esc(fmtUsd(L.max_risk_per_trade_usd)) : "not set")}
      ${kv("Max open positions", isNum(L.max_open_positions) ? String(L.max_open_positions) : "not set")}
      ${kv("Account size", isNum(size) && size > 0 ? esc(fmtUsd(size)) : "not recorded")}
    </div>
    <div class="vc-acts">
      <button class="dbtn" data-tr="conn-setup" data-name="${esc(c.name)}">${tradesHere(c.name) ? "Review limits" : "Finish setup"}</button>
      <button class="dbtn" data-tr="conn-test" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "test" ? "Testing…" : "Test"}</button>
      <button class="dbtn danger" data-tr="conn-remove" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "remove" ? "Removing…" : "Remove"}</button>
    </div>
    ${c.experimental || (v && v.experimental) ? EXP_TAG : ""}
    ${m && toldSteps(m.told) ? toldHTML(m.told, "The test did not get through") : m ? `<span class="msg ${m.ok ? "up" : "down"}" role="status">${esc(m.text)}</span>` : ""}</div>`;
}
/* A compact card for a venue with no connection: logo, name, what it needs, and Connect (which
   opens the existing connect flow for that venue). */
export function offCard(b){
  const v0 = b.venues[0];
  const needs = v0 && v0.wallet ? "a wallet" : v0 && v0.kind === "phoenix" ? "a Solana wallet"
    : v0 && v0.kind === "fortell" ? "a Fortell key" : "an API key";
  return `<div class="vcon off" id="ven-${esc(b.key)}">
    <div class="vc-top">${markHTML(b.logo, b.mark)}<span class="vc-nm"><b>${esc(b.name)}</b><small>needs ${esc(needs)}</small></span>${b.venues.every(x => x.experimental) ? EXP_TAG : ""}</div>
    <div class="vc-acts"><button class="dbtn" data-tr="connect-venue" data-v="${esc(v0.k)}">Connect</button></div></div>`;
}
/* The "i" info modal body for a brand: only facts the venue data already holds, nothing invented.
   What it is (the brand line), and per environment the money type, what key it needs and whether that
   key can move money out, plus the venue's own description (which carries markets, stops and safety in
   its own words). A fact the data does not hold is left out, never guessed. */
export function venueInfoBody(brand){
  const vs = brand.venues, v0 = vs[0], k = v0.kind, wallet = !!v0.wallet;
  const money = v => v.stakes === "evaluation" ? "Evaluation" : v.testnet ? "Paper" : "Real money";
  const hasEval = vs.some(v => v.stakes === "evaluation");
  const hasReal = vs.some(v => !v.testnet && v.stakes !== "evaluation");
  const headMoney = hasEval ? "Evaluation" : hasReal ? "Real money" : "Paper";
  const headCls = hasEval ? "warn" : hasReal ? "bad" : "good";
  const isExp = vs.every(v => v.experimental);
  const summary = String(brand.say || v0.say || "").split(". ")[0].replace(/\.$/, "") + ".";
  const envs = vs.map(v => { const m = money(v), e = v.env || v.name;
    return (e && e.toLowerCase() !== m.toLowerCase()) ? `${esc(e)} (${m})` : m; }).join(", ");
  const needs = k === "fortell" ? "A Fortell API key" : k === "phoenix" ? "A Solana trading wallet key"
    : k === "pacifica" ? "An API agent key" : k === "imperial" ? "A signer-delegate key"
    : k === "bullet" ? "A delegate key, plus a mainnet access code" : k === "jupiter_perps" ? "A dedicated Solana wallet"
    : wallet ? "An API wallet key" : "An API key";
  const withdraw = k === "pacifica" ? "Yes, so turn on withdrawal 2FA"
    : k === "jupiter_perps" ? "The wallet can; fund it with only what you will trade"
    : (k === "phoenix" || k === "imperial" || k === "bullet" || wallet) ? "No, the key cannot withdraw" : "";
  const stops = k === "jupiter_perps" ? "Keeper-run, best-effort" : "On the venue";
  const data = k === "fortell" ? "Phoenix (live fills)" : "";
  const costs = VENUE_COSTS[brand.key];
  const kv = (label, val) => val ? `<div class="vi-kv"><span class="vi-k">${esc(label)}</span><span class="vi-v">${val}</span></div>` : "";
  const sec = (title, rows) => rows.filter(Boolean).length ? `<section class="vi-sec"><h3>${title}</h3><div class="vi-kvs">${rows.join("")}</div></section>` : "";
  const steps = [venueKeyHelp(v0),
    "Choose your loss floor: the account stops after losing that much.",
    `Paste the key on the Connect form, never into the chat. It is stored on this computer; your agent only ever sees “connected”.`];
  const safety = k === "pacifica" ? "A Pacifica agent key can withdraw. Turn on withdrawal 2FA and keep only trading funds in the account."
    : k === "jupiter_perps" ? "The trading key can move funds. Use a dedicated wallet holding only what you will trade."
    : "Use a trade-only key with withdrawals disabled. On a live venue, orders spend your actual funds.";
  return `<div class="vi">
    <div class="vi-hd">${markHTML(brand.logo, brand.mark)}<div class="vi-hdt"><b>${esc(brand.name)}</b><span class="dtag ${headCls}">${esc(headMoney)}</span>${isExp ? EXP_TAG : ""}</div></div>
    <p class="vi-lead">${esc(summary)}</p>
    ${sec("Account", [kv("Environments", esc(envs))])}
    ${sec("Access", [kv("Needs", esc(needs)), kv("Key can withdraw", esc(withdraw))])}
    ${sec("Trading", [kv("Stops", esc(stops))])}
    ${costs ? sec("Costs", [kv("Fee", costs[0] + " bps / side"), kv("Slippage", costs[1] + " bps / side")]) : ""}
    ${sec("Data", [kv("Price source", esc(data))])}
    <section class="vi-sec"><h3>How to connect</h3><ol class="vi-steps">${steps.map(s => `<li>${s}</li>`).join("")}</ol></section>
    <p class="vi-safety">${esc(safety)}</p>
  </div>`;
}
/* The brand-group structure: one group per brand, its environments and your accounts nested under
   it, several accounts per venue. Each connected account row carries its overview (trading mode,
   loss floor, leverage, max risk, max open positions, size) and the Review/Test/Remove actions.
   No separate read-only overview section and no merged card grid. */
/* The hard limits are one global set that applies to every connected account, so they are shown
   once for the whole page instead of being repeated on each account row (where they read as
   per-account limits that do not exist). The floor is the one limit nobody should leave unset, so
   its absence is called out. Changing a limit still happens where it always did (the connect /
   Review-limits form and Trading > Limits); this block only states them. */
export function pageLimitsHTML(tr){
  const L = tr.limits || {};
  const kv = (k, val, cls) => `<div class="pl-kv"><span class="pl-k">${k}</span><span class="pl-v ${cls || ""}">${val}</span></div>`;
  const floor = L.max_total_loss_usd;
  // an account with a floor of its own stops at the tighter of it and the shared one: each shown
  const own = (tr.connections || []).filter(c => c && c.max_total_loss_usd != null);
  const rows = kv(own.length ? "Shared loss floor" : "Loss floor", isNum(floor) ? esc(fmtUsd(floor)) : "no loss floor set",
                  isNum(floor) || own.length ? "" : "down")
    + own.map(c => { const f = floorFor(c, tr);
        return kv(`${esc(c.name)} loss floor`, isNum(f) ? esc(fmtUsd(f)) : "no loss floor set", isNum(f) ? "" : "down"); }).join("")
    + kv("Max risk / trade", isNum(L.max_risk_per_trade_usd) ? esc(fmtUsd(L.max_risk_per_trade_usd)) : "not set")
    + kv("Max open positions", isNum(L.max_open_positions) ? String(L.max_open_positions) : "not set")
    + (isNum(L.max_daily_loss_usd) ? kv("Daily loss", esc(fmtUsd(L.max_daily_loss_usd))) : "");
  return `<div class="pl-kvs">${rows}</div>`;
}
/* The two OPTIONAL entry pauses (see dashboard/pauses.py). They are the one set of limits a
   user could not edit on this page before. Both ship off; switching them on and picking the
   numbers is the user's choice. They refuse only NEW entries; open trades are never touched.
   Loosening or switching one off asks first (askConfirm); tightening saves straight away.
   Saved through /api/connections/limits, the same path the CLI's limits --set uses. */
export function seedPauses(L){
  L = L || {};
  const sig = [L.pause_after_stops, L.pause_stops_window_hours, L.pause_stops_hours, L.pause_after_loss_candles].join("|");
  if (T.pauses && T.pauses._sig === sig) return T.pauses;   // keep the user's unsaved edits between polls
  T.pauses = {_sig: sig, err: {}, busy: {},
    stops: {on: L.pause_after_stops != null, n: L.pause_after_stops != null ? L.pause_after_stops : 3,
            win: isNum(L.pause_stops_window_hours) ? L.pause_stops_window_hours : 24,
            pause: isNum(L.pause_stops_hours) ? L.pause_stops_hours : 24},
    loss: {on: L.pause_after_loss_candles != null, n: L.pause_after_loss_candles != null ? L.pause_after_loss_candles : 1}};
  return T.pauses;
}
function stopsLoosens(L, s){
  if (!s.on) return L.pause_after_stops != null;    // switching off
  if (L.pause_after_stops == null) return false;    // off -> on is never a loosening, whatever the hours
  if (Number(s.n) > L.pause_after_stops) return true;   // more stops before the pause
  if (isNum(L.pause_stops_window_hours) && Number(s.win) < L.pause_stops_window_hours) return true;   // shorter window
  if (isNum(L.pause_stops_hours) && Number(s.pause) < L.pause_stops_hours) return true;                // shorter pause
  return false;
}
function lossLoosens(L, s){
  if (!s.on) return L.pause_after_loss_candles != null;
  if (L.pause_after_loss_candles == null) return false;   // off -> on is never a loosening
  return Number(s.n) < L.pause_after_loss_candles;        // fewer candles
}
// whether a row's edited values differ from what is saved, so Save can disable when nothing changed
// and a "Not saved yet" note can appear when they do
export function pauseDirty(L, P, row){
  if (row === "stops"){
    const s = P.stops;
    if (s.on !== (L.pause_after_stops != null)) return true;
    if (!s.on) return false;
    return Number(s.n) !== Number(L.pause_after_stops) || Number(s.win) !== Number(L.pause_stops_window_hours)
        || Number(s.pause) !== Number(L.pause_stops_hours);
  }
  const s = P.loss;
  if (s.on !== (L.pause_after_loss_candles != null)) return true;
  if (!s.on) return false;
  return Number(s.n) !== Number(L.pause_after_loss_candles);
}
// update the Save button and the "Not saved yet" note for one row without a re-render, so typing
// in a field never loses focus (the 60s poll re-render is handled by seedPauses keeping the edits)
export function refreshPauseRow(row){
  const P = T.pauses; if (!P) return;
  const dirty = pauseDirty(trading().limits || {}, P, row);
  const btn = document.querySelector(`#tr-conn [data-tr="pause-save"][data-row="${row}"]`);
  const tag = document.querySelector(`#tr-conn [data-unsaved="${row}"]`);
  if (btn && !P.busy[row]) btn.disabled = !dirty;
  if (tag) tag.hidden = !dirty;
  const old = btn && btn.closest(".prow").querySelector(".pf-err");
  if (old && !P.err[row]) old.remove();   // the value it was about has just been edited
}
export function pausesHTML(tr){
  const L = tr.limits || {}, P = seedPauses(L), pz = tr.pauses || {};
  const NUMF = (pf, val, lab) => `<input class="pf-num" type="number" min="1" step="1" inputmode="numeric" data-pf="${pf}" value="${esc(String(val))}" aria-label="${esc(lab)}">`;
  const sw = (row, on) => `<button type="button" class="pswitch" role="switch" aria-label="${row === "stops" ? "Pause after stops" : "Pause after a loss"}" aria-checked="${on}" data-tr="pause-toggle" data-row="${row}"><span class="psw-dot"></span></button>`;
  const err = row => P.err[row] ? `<p class="pf-err" role="alert">${esc(P.err[row])}</p>` : "";
  const save = (row, dirty) => `<span class="pf-saverow"><span class="pf-unsaved" data-unsaved="${row}" ${dirty && !P.busy[row] ? "" : "hidden"}>Not saved yet</span>`
    + `<button class="dbtn primary pf-save" data-tr="pause-save" data-row="${row}" ${(!dirty || P.busy[row]) ? "disabled" : ""}>${P.busy[row] ? "Saving…" : "Save"}</button></span>`;
  // running right now: one calm line per pause, built from the structured fields in the page's own
  // local time (the server also sends a UTC reason for the CLI and journal). Everything made by a
  // venue or strategy is escaped.
  const until = u => isNum(u) ? esc(fmtDT(u * 1000)) : "";
  const line = (main, sub) => `<div class="prun-row"><span class="prun-main">${main}</span>${sub ? `<span class="prun-sub">${sub}</span>` : ""}</div>`;
  const run = [];
  for (const [name, p] of Object.entries(pz.stops || {})){
    if (p && p.error) run.push(line(`${esc(name)}: ${esc(p.error)}`, ""));
    else if (p && isNum(p.until)) run.push(line(`${esc(name)}: new trades paused until ${until(p.until)}`,
                                                `${esc(String(p.count))} stops within ${esc(String(p.window_hours))} hours`));
  }
  for (const p of (pz.losses || [])) if (p && isNum(p.until))
    run.push(line(`${esc(p.strategy || "")}, ${esc(p.symbol || "")} ${esc(p.side || "")}: paused until ${until(p.until)}`, "after a loss"));
  const running = run.length ? `<div class="prun" role="status">${run.join("")}</div>` : "";
  const stopsTip = "Pauses new entries on a connection after a run of stop-outs. Open trades are never touched; exits, stops and targets still work.";
  const lossTip = "Pauses new entries for one strategy, market and side for a few candles after a losing close. Open trades are never touched.";
  const rowHTML = (row, on, tip, inner, title) => `<div class="prow${on ? "" : " off"}">
    <div class="prow-head">${sw(row, on)}<span class="prow-t">${title}${itip(tip)}</span>${save(row, pauseDirty(L, P, row))}</div>
    <div class="prow-body" ${on ? "" : "aria-hidden=\"true\""}>${inner}</div>${err(row)}</div>`;
  const stopsInner = `<div class="pf-line">Pause after ${NUMF("stops.n", P.stops.n, "stops before the pause")} stop${P.stops.n == 1 ? "" : "s"} within ${NUMF("stops.win", P.stops.win, "window in hours")} hours, for ${NUMF("stops.pause", P.stops.pause, "pause length in hours")} hours.</div>`;
  const lossInner = `<div class="pf-line">Pause that side for ${NUMF("loss.n", P.loss.n, "candles paused after a loss")} candle${P.loss.n == 1 ? "" : "s"} after a losing close.</div>`;
  return `<div class="sec" style="padding-top:18px"><h3>Pauses${itip("Two optional brakes on NEW entries. Off until you switch them on. Open trades are never affected.")}</h3><span class="aux">off by default</span></div>
    ${running}
    <div class="prows">
      ${rowHTML("stops", P.stops.on, stopsTip, (P.stops.on ? stopsInner : `<span class="pf-off">Off. New entries are never paused by stop-outs.</span>`), "After stops")}
      ${rowHTML("loss", P.loss.on, lossTip, (P.loss.on ? lossInner : `<span class="pf-off">Off. New entries are never paused after a loss.</span>`), "After a loss")}
    </div>`;
}
export async function savePauseRow(row){
  const P = seedPauses((trading().limits || {})), L = trading().limits || {};
  let limits;
  if (row === "stops"){
    const s = P.stops;
    if (!s.on) limits = {pause_after_stops: null};
    else {
      const n = Number(s.n), win = Number(s.win), pau = Number(s.pause);
      if (!(Number.isInteger(n) && n >= 1)){ P.err.stops = "Stops must be a whole number, 1 or more."; return paint(); }
      if (!(win > 0)){ P.err.stops = "The window must be more than 0 hours."; return paint(); }
      if (!(pau > 0)){ P.err.stops = "The pause must be more than 0 hours."; return paint(); }
      limits = {pause_after_stops: n, pause_stops_window_hours: win, pause_stops_hours: pau};
    }
  } else {
    const s = P.loss;
    if (!s.on) limits = {pause_after_loss_candles: null};
    else {
      const n = Number(s.n);
      if (!(Number.isInteger(n) && n >= 1)){ P.err.loss = "Candles must be a whole number, 1 or more."; return paint(); }
      limits = {pause_after_loss_candles: n};
    }
  }
  P.err[row] = null;
  const go = async () => {
    P.busy[row] = true; paint();
    try {
      const j = await post("/api/connections/limits", {limits});
      if (S.data && S.data.trading){ S.data.trading.limits = j.limits; S.data.trading.limits_chosen_by_you = j.chosen_by_you; }
      T.pauses = null;   // reseed from the saved values
      await loadState();   // what is paused right now follows the new settings
    } catch (e){ P.err[row] = friendlyError(e.message || String(e)); }
    finally { P.busy[row] = false; paint(); }
  };
  const loosens = row === "stops" ? stopsLoosens(L, P.stops) : lossLoosens(L, P.loss);
  const off = !(row === "stops" ? P.stops.on : P.loss.on);
  if (loosens){
    askConfirm({title: off ? "Switch this pause off?" : "Loosen this pause?", danger: true,
      ok: off ? "Switch it off" : "Loosen it", cancel: "Keep it",
      body: `<p>This lets more new entries through than before. Open trades are never affected either way.</p>`,
      onOk: go});
  } else go();
}
export function connectionsHTML(cs, tr){
  const card = (title, body, aside, id) => `<div class="dcard"${id ? ` id="${id}"` : ""}><div class="dhead"><h2>${title}</h2>${aside || ""}</div>${body}</div>`;
  const known = new Set(VENUES);
  const rest = cs.filter(c => !known.has(venueOf(c)));   // a local adapter, or a venue we no longer offer
  // experimental venues go in one section with a single Experimental heading, instead of repeating
  // the badge on every brand and every account row
  const isExp = b => b.venues.every(v => v.experimental);
  const brands = brandsOf();
  // connected accounts come first, each brand that holds one shown as a card. Every other venue folds
  // into one collapsed "Add a connection" picker, so the 13-venue catalogue no longer fills the page.
  const isConn = b => cs.some(c => b.venues.includes(venueOf(c)));
  const nonExp = brands.filter(b => !isExp(b));
  // item 5: "Other connections" gets a neutral plug icon instead of a ".." text mark
  const connectedGroups = nonExp.filter(isConn).map(b => brandGroupHTML(b, cs, tr)).join("")
    + (rest.length ? `<div class="bgroup" role="group" aria-label="Other connections"><div class="bghead"><span class="cmark" aria-hidden="true">${PLUG_ICON}</span><span class="nm"><b>Other connections</b><small>Local adapters and venues no longer offered.</small></span></div><div class="bgkids">${rest.map(c => connRowHTML(c, tr)).join("")}</div></div>` : "");
  const addGroups = nonExp.filter(b => !isConn(b)).map(b => brandGroupHTML(b, cs, tr)).join("");
  const expGroups = brands.filter(isExp).map(b => brandGroupHTML(b, cs, tr)).join("");
  const n = cs.length;
  // item 1: every section shares the one card() heading (same padding, title on the content's left
  // edge, note on the title's line). item 5: the "Add a connection" and "Experimental venues" sections
  // are always open (no accordion), each an even grid of venue cards; the per-venue longer notes stay
  // behind the "i" info button. item 3: the Experimental section leads with one soft amber notice.
  const addPicker = card("Add a connection",
      `<div class="conngrid">${addGroups || `<p class="dnote conngrid-empty">Every supported venue is already connected.</p>`}</div>`,
      `<span class="dnote">${n ? "connect another venue" : "connect your first venue"}</span>`)
    + (expGroups ? card("Experimental venues",
      `<div class="cx-warn detnote warn" role="note"><span class="detnote-t">Not yet tried with a live order. Use only money you can lose.</span></div><div class="conngrid">${expGroups}</div>`) : "");
  return `<div class="cwrap">
    <div class="guard" role="note"><div><b>Your keys stay on this computer.</b> Type them only on this page, never into the chat. They are stored in ${esc(tr.keys_stored_in || "a private store")}, and your agent only ever sees "connected" or "not connected".</div></div>
    ${T.formMsg && T.formMsg.ok ? `<div class="guard" role="status" style="border-color:var(--up)"><div><b>${esc(T.formMsg.text)}</b> Next: set a strategy's trading mode under Trading.</div></div>` : ""}
    ${n ? card("Connected accounts", connectedGroups, `<span class="dnote">${n} connected</span>`) : `<div class="guard" role="note"><div><b>Nothing connected yet, so nothing can trade.</b> Add a venue below to trade on real or demo money, or keep testing on paper.</div></div>`}
    ${n ? card("Your limits", pageLimitsHTML(tr) + pausesHTML(tr) + `<div id="tr-own-size"></div>`, `<span class="dnote">apply to every account</span>`, "your-limits") : ""}
    <div id="tr-away"></div>
    ${addPicker}
    ${card("What your agent can and cannot do", `<div class="dbody">${canDoHTML()}</div>`)}
  </div>`;
}
/* The user's own size settings under "Your limits": one slot each, in the order they apply to a new
   trade (Trader.SIZE_STEPS). Each module fills its slot and keeps its unsaved choice between polls. */
const limitSlots = () => [["tr-weights", paintWeights], ["tr-sizerule", paintSizeRule]];
function paintLimitSlots(){
  const el = $("#tr-own-size"); if (!el) return;
  setHTML(el, limitSlots().map(([id]) => `<div id="${id}"></div>`).join(""));
  for (const [, fill] of limitSlots()) fill();
}
export function paintConnections(){
  const tr = trading(), cs = conns(), cc = ccxtState();
  if (cc.installed && !(T.ex && (T.ex.exchanges || []).length) && !T.exAfter){ T.exAfter = true; loadExchanges(true); }
  else if (!T.ex) loadExchanges();
  let page = connectionsHTML(cs, tr);
  // on a remote link that refuses keys, the page must not invite them: say where they go instead
  if (!remoteCan("keys")) page = page.replace(/<b>Your keys stay on this computer\.<\/b>[^<]*/,
    "<b>Keys are not entered over the remote link.</b> Connect an exchange on the computer that runs the dashboard, so its keys never cross the internet. Never type a key into the chat.");
  // keep a pause number field usable across the 60s state polls: note which one has focus (and
  // the caret), then restore it after the re-render so typing is not interrupted
  const a0 = document.activeElement, pf = a0 && a0.dataset ? a0.dataset.pf || a0.dataset.keep : null;
  let caret = null; try { caret = pf ? a0.selectionStart : null; } catch (e){ /* not applicable */ }
  setHTML($("#tr-conn"), page);
  paintLimitSlots();
  if (pf && document.activeElement !== a0){ const n2 = document.querySelector(`#tr-conn [data-pf="${CSS.escape(pf)}"], #tr-conn [data-keep="${CSS.escape(pf)}"]`); if (n2){ n2.focus(); try { if (caret != null) n2.setSelectionRange(caret, caret); } catch (e){ /* ignore */ } } }
  paintConnectModal();
  paintAway();   // the away alerts card fills its slot; it keeps its own state between polls
}
export function paintConnectModal(){
  const el = $("#cxmodal"); if (!el) return;
  const open = !!T.formOpen;
  document.body.classList.toggle("cx-open", open);
  const fresh = setHTML(el, open ? connectModalHTML() : "");
  if (!open) return;
  const a = document.activeElement, ff = a && el.contains(a) ? a.dataset.ff : null;
  let caret = null; try { caret = ff && a.type !== "number" ? a.selectionStart : null; } catch (e){ /* not a text field */ }
  el.querySelectorAll("[data-ff]").forEach(i => { const v = String(T.form[i.dataset.ff] ?? ""); if (i.value !== v && i !== document.activeElement) i.value = v; });
  if (fresh && ff){ const n = el.querySelector(`[data-ff="${ff}"]`); if (n){ n.focus(); try { if (caret != null) n.setSelectionRange(caret, caret); } catch (e){ /* ignore */ } } }
  else if (fresh){ const first = el.querySelector(".vopt, [data-ff]"); if (first) first.focus(); }
}
export function paintTrading(){
  const cs = conns(), sub = TSUBS.some(t => t[0] === T.sub) ? T.sub : "overview";
  const nAppr = pendingApprovals().length;
  const count = {overview: nAppr ? `<span class="tabwait" title="${nAppr} order${nAppr === 1 ? "" : "s"} waiting for your approval">${nAppr}</span>` : ""};
  setHTML($("#tr-head"), `<h2>Trading</h2><nav class="tabs subtabs" aria-label="Trading sections">${TSUBS.map(([k, l]) =>
    `<a href="#trading${k === "overview" ? "" : "/" + k}" aria-current="${k === sub ? "page" : "false"}">${l}${k === "overview" ? count.overview : ""}</a>`).join("")}</nav>`);
  setHTML($("#tr-main"), sub === "overview" ? overviewHTML() : sub === "activity" ? activityHTML() : sub === "limits" ? limitsHTML() : "");
  if (!cs.length && !T.ex) loadExchanges();   // the Overview links to Connections and names the venues
}
/* What the connect window has chosen: ONE venue, or ONE adapter of the user's own, never parts of
   both. Every click that chooses goes through choose(), which sets all the parts together. Keys
   typed for one choice are forgotten when another is made, so they can only go where they were typed for. */
const NO_KEYS = {api_key: "", secret: "", password: "", wallet_address: "", private_key: ""};
const choiceOf = f => f.kind === "local" ? `local|${f.adapter}` : `${f.kind}|${f.exchange}|${f.dex || ""}|${!!f.testnet}`;
export function choose(to){
  const f = T.form, was = choiceOf(f);
  Object.assign(f, {kind: "ccxt", exchange: "", dex: "", testnet: false, adapter: "", q: "", confirm: false}, to);
  if (choiceOf(f) !== was) Object.assign(f, NO_KEYS);
  T.formMsg = null; autoName();
}
const chooseVenue = v => choose({kind: v.kind, exchange: v.exchange, dex: v.dex || "", testnet: v.testnet});
/* What is sent for that choice. An own adapter never carries a venue's exchange, market or passphrase. */
function connectBody(f, x, wallet){
  const own = f.kind === "local";
  const body = {name: f.name.trim(), max_total_loss_usd: Number(f.floor), kind: f.kind, testnet: f.kind === "ccxt" ? !!f.testnet : false,
    leverage: Number(f.leverage), margin_mode: f.margin_mode, api_key: f.api_key.trim(), secret: f.secret.trim()};
  if (own) return {...body, adapter: f.adapter};
  body.exchange = f.exchange;   // a native venue is found again by it
  if (f.dex) body.dex = f.dex;
  if (wallet) Object.assign(body, {api_key: "", secret: "", wallet_address: f.wallet_address.trim(), private_key: f.private_key.trim()});
  if (x && x.needs_password) body.password = f.password;
  else if ((f.kind === "phoenix" || f.kind === "jupiter_perps") && f.password.trim()) body.password = f.password.trim();   // an RPC of your own
  return body;
}
export function autoName(){
  const f = T.form, xa = exList().find(e => e.id === f.exchange);
  if (!f.nameAuto) return;
  const suffix = f.testnet && !(xa && xa.fixed_testnet) ? "-testnet" : "";   // a venue with one account kind needs no suffix
  const v = VENUES.find(x => x.kind === f.kind && x.exchange === f.exchange && x.testnet === !!f.testnet && (x.dex || "") === (f.dex || ""));
  const base = f.kind === "local" ? f.adapter : v ? v.k : f.exchange ? `${f.exchange}${suffix}` : "";
  // A brand can hold several accounts (e.g. three Fortell evaluations), but the store keys on
  // the name, so a repeat of the default would overwrite the first. When "Connect another" is
  // used, suggest the next free name instead of silently colliding.
  const taken = new Set(conns().map(c => c.name));
  let name = base;
  for (let i = 2; base && taken.has(name); i++) name = `${base}-${i}`;
  f.name = name;
}
export async function submitConnection(){
  const f = T.form, own = f.kind === "local", x = own ? null : exList().find(e => e.id === f.exchange), name = f.name.trim(), lev = Number(f.leverage);
  const vw = VENUES.find(v => v.kind === f.kind && v.exchange === f.exchange && v.testnet === !!f.testnet && (v.dex || "") === (f.dex || "")), wallet = !!(vw && vw.wallet);
  const picked = own ? !!f.adapter : !!vw;
  const bad = !picked ? "Choose a broker first." : !name ? "Give the connection a name." : !(lev >= 1) ? "Leverage must be 1 or more."
    : !(Number(f.floor) > 0) ? "Set the most you are willing to lose on this account."
    : wallet && !/^0x[0-9a-fA-F]{40}$/.test(f.wallet_address.trim()) ? "Enter your wallet address: 0x followed by 40 characters."
    : wallet && !f.private_key.trim() ? "Enter the private key of an API wallet."
    : f.kind === "ccxt" && !wallet && !f.api_key.trim() ? "Enter your API key."
    : f.kind === "ccxt" && !wallet && !(x && x.no_secret) && !f.secret.trim() ? "Enter both the API key and the API secret."
    : f.kind === "ccxt" && x && x.needs_password && !f.password ? `${x.name} also needs the passphrase you set for this key.`
    : f.kind === "phoenix" && !(f.api_key.trim() && f.secret.trim()) ? "Enter your wallet address and the trading key."
    : f.kind === "pacifica" && !(f.api_key.trim() && f.secret.trim()) ? "Enter your wallet address and the API Agent Key."
    : f.kind === "imperial" && !(f.api_key.trim() && f.secret.trim()) ? "Enter your wallet address and the delegate trading key."
    : f.kind === "bullet" && !(f.api_key.trim() && f.secret.trim()) ? "Enter your wallet address and the delegate trading key."
    : f.kind === "jupiter_perps" && !(f.api_key.trim() && f.secret.trim()) ? "Enter the dedicated wallet address and its trading key."
    : f.kind === "jupiter_perps" && !f.confirm ? "Confirm that this wallet holds only money you are willing to trade here." : "";
  if (bad){ T.formMsg = {ok: false, text: bad}; paint(); return; }
  const body = connectBody(f, x, wallet), sent = choiceOf(f);   // another one can be chosen while this is tested
  T.formBusy = true; T.formMsg = null; paint();
  try {
    const j = await post("/api/connections/add", body);
    T.formMsg = {ok: true, text: `Connected to ${j.exchange || name}${j.testnet ? " testnet" : ""}.${isNum(j.balance) ? ` Balance: ${j.balance.toLocaleString("en-US", {maximumFractionDigits: 2})} ${j.currency || ""}.` : ""}`};
    if (choiceOf(f) === sent){   // else what is typed now is for another connection: it stays
      Object.assign(f, {kind: "ccxt", name: "", nameAuto: true, exchange: "", q: "", testnet: true, leverage: "1", margin_mode: "isolated", adapter: "", dex: "", ...NO_KEYS, floor: "", confirm: false});
      T.formOpen = false;
    }
    openSetup(name);   // straight into choosing the account's limits, what to trade, and how
  } catch (e){ T.formMsg = {ok: false, text: `${choiceOf(f) === sent ? "Not connected." : `${name} is not connected.`} ${e.message}`, told: e.data}; }
  T.formBusy = false; await loadState(); paint();
}
export async function connAction(name, what){
  T.connBusy[name] = what; delete T.connMsg[name]; paint();
  try {
    const j = await post(`/api/connections/${what}`, {name});
    if (what === "test") T.connMsg[name] = {ok: true, text: `Working.${isNum(j.balance) ? ` Balance ${j.balance.toLocaleString("en-US", {maximumFractionDigits: 2})} ${j.currency || ""}` : ""}`};
  } catch (e){ T.connMsg[name] = {ok: false, text: e.message, told: e.data}; }
  delete T.connBusy[name]; await loadState(); paint();
}
export async function installCcxt(){
  T.installReq = true; T.installErr = ""; paint();
  try { await post("/api/ccxt/install", {}); } catch (e){ T.installReq = false; T.installErr = e.message; }
  paint();
}

/* ── Finish setup ───────────────────────────────────────────────────
   The step after a connection succeeds: pick the account and its limits, pick what to
   trade, and choose Ask or Auto. One overlay, the same shape as the connect one, reachable
   again later from the connection's card. Limits go in through /api/connections/limits
   (the limits --set path); the strategy and mode go in through the paths the rest of the
   page already uses, so nothing here can drift from what Trading shows. */
const INT_LIMITS = new Set(["max_open_positions", "max_orders_per_hour"]);
/* What is really at stake, kept distinct from testnet-or-not: an evaluation is paper money
   bought with real money, so it is neither "real" nor "practice". */
const STAKES = {
  real: {tag: `<span class="dtag bad">Real money</span>`, warn: true,
    line: "Real money. Orders on this connection spend your actual funds."},
  evaluation: {tag: `<span class="dtag warn">Evaluation</span>`, warn: true,
    line: "Evaluation, a paper balance, but real stakes: losing the loss room ends the run you paid for."},
  practice: {tag: `<span class="dtag good">Practice</span>`, warn: false,
    line: "Practice money, a safe place to see it work, with nothing at risk."},
};
const stakesOf = d => STAKES[(d && d.stakes) || (d && d.real_money ? "real" : "practice")] || STAKES.practice;
const LIMIT_NAMES = {
  max_total_loss_usd: "Total loss limit", max_risk_per_trade_usd: "Risk per trade",
  max_daily_loss_usd: "Daily loss", max_open_positions: "Positions open at once",
  max_notional_usd: "Biggest position", max_orders_per_hour: "Orders per hour",
};
/* The account read can run long (a metered venue, a slow network). After this many ms the
   loading window shows one extra quiet line. The timer is a module singleton: arming it clears
   any earlier one, and closing or reopening the window clears it, so it cannot repaint a closed
   or replaced window. */
const SETUP_SLOW_MS = 8000;
let setupSlowTimer = null;
function clearSetupSlow(){ if (setupSlowTimer){ clearTimeout(setupSlowTimer); setupSlowTimer = null; } }
function armSetupSlow(name){
  clearSetupSlow();
  setupSlowTimer = setTimeout(() => {
    setupSlowTimer = null;
    if (T.setup && T.setup.name === name && T.setup.loading){ T.setup.slow = true; paintSetup(); }
  }, SETUP_SLOW_MS);
}
export function openSetup(name){
  T.setup = {name, loading: true, slow: false, err: null, data: null, acct: 0, edits: {}, limitErr: null,
    busy: false, limitsDone: false, pick: null, pickBusy: null, pickErr: null, mode: null,
    modeBusy: false, modeErr: null};
  armSetupSlow(name);
  paintSetup();
  loadSetup(name);
}
export async function loadSetup(name){
  try {
    const j = await getJSON(`/api/connections/setup?name=${encodeURIComponent(name)}`);
    if (!T.setup || T.setup.name !== name) return;
    clearSetupSlow();
    T.setup.data = j; T.setup.loading = false; T.setup.slow = false;
    // if a strategy is already set to trade here, show it as the current pick
    const on = (j.strategies.active || []).find(a => a.connection === name && a.mode && a.mode !== "off");
    if (on){ T.setup.pick = {strategy: on.strategy, symbol: on.symbol}; T.setup.mode = on.mode; T.setup.limitsDone = !j.limits_chosen_by_you ? false : true; }
  } catch (e){ if (T.setup && T.setup.name === name){ clearSetupSlow(); T.setup.loading = false; T.setup.slow = false; T.setup.err = e.message; } }
  paintSetup();
}
export function retrySetup(){
  const su = T.setup; if (!su) return;
  su.loading = true; su.slow = false; su.err = null;
  armSetupSlow(su.name);
  paintSetup();
  loadSetup(su.name);
}
export function closeSetup(){ clearSetupSlow(); T.setup = null; paintSetup(); }
const curAcct = () => { const su = T.setup, d = su && su.data; return d && (d.accounts || [])[su.acct || 0]; };
export async function applySetupLimits(){
  const su = T.setup, acct = curAcct(), rec = acct && acct.recommended;
  if (!rec || !rec.limits) return;
  const limits = {};
  // every limit here is a ceiling (the floor is an amount too), so a larger number is looser. A
  // value the user edited ABOVE the recommended one loosens it, and loosening from the dashboard
  // must be confirmed with "was X, now Y" and what it allows (item C).
  const loosened = [];
  for (const [k, v] of Object.entries(rec.limits)){
    const raw = su.edits[k] != null ? su.edits[k] : v, n = Number(raw);
    if (!isFinite(n) || (INT_LIMITS.has(k) ? n < 1 : n <= 0)){ su.limitErr = `${LIMIT_NAMES[k] || k} must be a number greater than zero.`; return void paintSetup(); }
    limits[k] = INT_LIMITS.has(k) ? Math.round(n) : n;
    const was = Number(v);
    if (isFinite(was) && limits[k] > was) loosened.push([k, was, limits[k]]);
  }
  const commit = async () => {
    su.busy = true; su.limitErr = null; paintSetup();
    try {
      // the loss floor saved here is this account's own (wt-ui 4eb57bc), never another account's
      const j = await post("/api/connections/limits", {limits, connection: su.name});
      su.data.limits = j.limits; su.data.limits_chosen_by_you = j.chosen_by_you; su.limitsDone = true;
      await loadState();
    } catch (e){ su.limitErr = e.message; }
    su.busy = false; paintSetup();
  };
  if (!loosened.length) return commit();
  const fmtOne = (k, v) => INT_LIMITS.has(k) ? String(v) : fmtUsd(v);
  askConfirm({title: "Loosen " + (loosened.length === 1 ? "this limit?" : "these limits?"), danger: true, ok: "Loosen " + (loosened.length === 1 ? "it" : "them"),
    body: `<p>You have raised ${loosened.length === 1 ? "a limit" : "some limits"} above the recommended level, which allows more risk:</p>
      <ul class="cf-list">${loosened.map(([k, was, now]) =>
        `<li><b>${esc(LIMIT_NAMES[k] || k)}</b>: was ${esc(fmtOne(k, was))}, now ${esc(fmtOne(k, now))}</li>`).join("")}</ul>
      <p class="dnote">Tightening a limit does not ask; only loosening one does.</p>`,
    onOk: commit});
}
export async function setupPick(strategy, symbol){
  const su = T.setup; su.pickBusy = `${strategy}|${symbol}`; su.pickErr = null; paintSetup();
  try { await post("/api/activate", {strategy, symbol}); su.pick = {strategy, symbol: String(symbol || "").toUpperCase()}; await loadState(); }
  catch (e){ su.pickErr = e.message; }
  su.pickBusy = null; paintSetup();
}
export function setupMode(mode){
  const su = T.setup; if (!su || !su.pick) return;
  const {strategy, symbol} = su.pick, name = su.name, c = connBy(name), d = su.data || {}, L = d.limits || {};
  const st = (d.stakes) || (d.real_money ? "real" : "practice");
  if (mode !== "auto") return void applySetupMode(strategy, symbol, name, mode);
  const where = `<b>${esc(exName(c) || name)}</b>`;
  const stakeLine = st === "real" ? `<p><b>This connection uses real money.</b> You can lose it.</p>`
    : st === "evaluation" ? `<p><b>This is an evaluation: a paper balance, but real stakes.</b> Losing its loss room ends the run you paid for.</p>`
    : `<p>This is practice money, so nothing real is at stake.</p>`;
  askConfirm({title: "Place orders automatically?", ok: "Turn on Auto", danger: st !== "practice",
    body: `<p>Orders will be placed on ${where} without asking, every time ${esc(strategy)} signals on ${esc(symbol)}.</p>
      ${stakeLine}
      ${isNum(L.max_total_loss_usd) ? `<p>It still stops at your limits: your agent closes what it opened here once this account is down ${fmtUsd(L.max_total_loss_usd)}.</p>` : ""}
      <p>You can switch back to Ask me or Off at any time, or press Stop all trading.</p>`,
    onOk: () => applySetupMode(strategy, symbol, name, "auto")});
}
async function applySetupMode(strategy, symbol, connection, mode){
  const su = T.setup; su.modeBusy = true; su.modeErr = null; paintSetup();
  try { await post("/api/trade-settings", {strategy, symbol, connection, mode}); su.mode = mode; await loadState(); }
  catch (e){ su.modeErr = e.message; }
  su.modeBusy = false; paintSetup();
}
function acctCardHTML(a, d){
  const size = isNum(a.capital_usd) ? a.capital_usd : a.equity_usd;
  const room = a.loss_room_usd, days = a.days_left, isEval = (d && d.stakes) === "evaluation";
  const head = isNum(room)
    ? `You're on the ${isNum(size) ? fmtUsd(size) : esc(a.label || "account")} ${isEval ? "evaluation" : "account"}, with <b>${fmtUsd(room)}</b> of loss room left${isNum(days) ? `, ${Math.round(days)} day${Math.round(days) === 1 ? "" : "s"} left` : ""}.`.replace(/\s+/g, " ")
    : `This account holds about <b>${isNum(a.equity_usd) ? fmtUsd(a.equity_usd) : "n/a"}</b>.`;
  const stake = isNum(room) ? `<p class="cxsay${isEval ? " warn" : ""}" style="margin:0 0 11px">${isEval ? "Lose that loss room and the run you paid for ends, real stakes, even though the balance is paper." : "The venue closes this account once that loss room is gone."}</p>` : "";
  const goal = isNum(a.profit_target_usd)
    ? `<p class="help" style="margin:0 0 11px">Passes at <b>${fmtUsd(a.profit_target_usd)}</b> profit${isNum(a.to_target_usd) ? `, ${fmtUsd(a.to_target_usd)} still to make` : ""}${a.drawdown_mode === "trailing" ? ". The loss line follows your best balance up" : ""}.${Array.isArray(a.pass_rules) && a.pass_rules.length ? ` Rules: ${a.pass_rules.map(esc).join(PART_SEP)}.` : ""}</p>`
    : "";
  return `<p class="help" style="margin-bottom:${stake || goal ? "6px" : "11px"}">${head}</p>${stake}${goal}${leverageNoteHTML(d)}`;
}
/* Leverage lives on the connection, not in the hard limits, but it decides how much of the
   chosen per-trade risk a tight stop can actually use (size is capped at free margin ×
   leverage × 0.95). Worth a word on Fortell, where the default of 1× often leaves the risk
   unreached. Changed where it was set: the connection's "More" options. */
function leverageNoteHTML(d){
  if (!d || d.source !== "fortell") return "";
  const lev = Number(d.leverage) || 1;
  const caps = "Fortell allows up to 5× on crypto, 2× on stocks.";
  return `<p class="cxsay" style="margin:0 0 11px">Borrowing is <b>${lev}×</b> on this connection. At 1× a tight stop can hold back most of your per-trade risk, so if trades come out smaller than the risk you set, raise it a little when you connect. ${caps}</p>`;
}
function recTableHTML(su, acct){
  const rec = acct.recommended;
  if (!rec || rec.basis === "none" || !Object.keys(rec.limits).length)
    return `<p class="cxsay">This venue did not report enough to suggest limits. You can still set them by asking your agent.</p>`;
  const rows = Object.entries(rec.limits).map(([k, v]) => {
    const val = su.edits[k] != null ? su.edits[k] : v, cents = !INT_LIMITS.has(k) && (Number(v) % 1 !== 0);
    return `<tr><td style="font-weight:600;white-space:normal">${esc(LIMIT_NAMES[k] || k)}</td>
      <td class="num"><span class="money" style="gap:3px;justify-content:flex-start">${INT_LIMITS.has(k) ? "" : `<span class="cur" style="font-size:14px">$</span>`}<input data-sf="${esc(k)}" type="number" min="${INT_LIMITS.has(k) ? 1 : 0}" step="${INT_LIMITS.has(k) ? 1 : cents ? "0.01" : "any"}" value="${esc(String(val))}" style="width:72px;font-size:14px"></span></td>
      <td class="faint" style="font-size:11.5px;white-space:normal;line-height:1.35">${esc((rec.how || {})[k] || "")}</td></tr>`;
  }).join("");
  const done = su.limitsDone && !su.busy;
  return `<div class="tw"><table><thead><tr><th>Limit</th><th class="num">Recommended</th><th>How it's worked out</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${su.limitErr ? `<p class="cxsay warn">${esc(su.limitErr)}</p>` : ""}
    <div class="trow" style="margin-top:11px;display:flex;align-items:center;gap:10px">
      <button class="dbtn primary" data-tr="setup-limits" ${su.busy ? "disabled" : ""}>${su.busy ? "Saving…" : done ? "Save again" : "Use these"}</button>
      ${done ? `<span class="up" role="status">✓ Limits saved.</span>` : `<span class="faint" style="font-size:12px">Edit any number, then save. They apply to every strategy on every venue.</span>`}</div>`;
}
function tradeStepHTML(su){
  const d = su.data, passed = (d.strategies.passed || []), active = (d.strategies.active || []);
  const picked = su.pick;
  const row = (strat, sym, note, busyKey) => {
    const on = picked && picked.strategy === strat && picked.symbol === String(sym || "").toUpperCase();
    return `<div class="brow" style="grid-template-columns:minmax(0,1fr) auto">
      <span class="nm"><b>${esc(strat)}</b><small>${esc(sym || "")}${note ? `, ${note}` : ""}</small></span>
      <span class="acts">${on ? `<span class="dtag good">Trading this</span>`
        : `<button class="dbtn" data-tr="setup-pick" data-strategy="${esc(strat)}" data-symbol="${esc(sym || "")}" ${su.pickBusy ? "disabled" : ""}>${su.pickBusy === `${strat}|${sym}` ? "Setting…" : "Trade this"}</button>`}</span></div>`;
  };
  let body;
  if (passed.length){
    body = `<p class="help">These passed your checks on ${esc(d.source || "this venue")}'s prices. Pick one to trade on this connection.</p>
      <div class="dcard" style="margin-top:6px">${passed.map(p => row(p.strategy, p.symbol, p.metrics && isNum(p.metrics.trades) ? `${p.metrics.trades} trades` : "", )).join("")}</div>`;
  } else if (active.length){
    body = `<p class="cxsay">No strategy has passed the checks on ${esc(d.source || "this venue")}'s prices yet. You can still trade one you already have running:</p>
      <div class="dcard" style="margin-top:6px">${active.map(a => row(a.strategy, a.symbol, a.mode && a.mode !== "off" ? `already ${a.mode}` : "", )).join("")}</div>`;
  } else {
    body = `<p class="cxsay">Nothing is ready to trade here yet. Back a strategy, backtest it on ${esc(d.source || "this venue")}'s prices, and run it on paper first, then it shows up here.</p>`;
  }
  return body + (su.pickErr ? `<p class="cxsay warn">${esc(su.pickErr)}</p>` : "");
}
function modeStepHTML(su){
  const picked = su.pick, L = (su.data || {}).limits || {}, cur = su.mode;
  if (!picked) return `<p class="cxsay">Pick what to trade first, then choose how orders go in.</p>`;
  const opt = (k, title, note) => `<button class="dbtn optcard ${cur === k ? "primary" : ""}" data-tr="setup-mode" data-v="${k}" ${su.modeBusy ? "disabled" : ""}><b>${title}</b><small class="${cur === k ? "" : "faint"}">${note}</small></button>`;
  return `<p class="help">Every time <b>${esc(picked.strategy)}</b> signals on ${esc(picked.symbol)}:</p>
    <div class="modeopts">
      ${opt("ask", "Ask me", "Nothing is placed until you approve it.")}
      ${opt("auto", "Auto", `Orders go in without asking${isNum(L.max_total_loss_usd) ? `, stopping at ${fmtUsd(L.max_total_loss_usd)} lost` : ""}.`)}
    </div>
    ${cur ? `<p class="cxsay up" role="status">✓ ${esc(picked.strategy)} is set to ${cur === "auto" ? "Auto" : "Ask me"} on this connection.</p>` : `<p class="cxsay">Default is Ask me. Auto asks you to confirm once.</p>`}
    ${su.modeErr ? `<p class="cxsay warn">${esc(su.modeErr)}</p>` : ""}`;
}
export function setupModalHTML(){
  const su = T.setup; if (!su) return "";
  const d = su.data;
  const title = `Finish setting up ${esc(su.name)}`;
  // The stakes line makes a claim about the money (real, evaluation or practice). Show it only
  // once the account answer is here: while it loads, and after an error with no data, say nothing
  // about the money rather than fall back to "practice".
  let sub = "";
  let body;
  if (su.loading){
    body = `<section class="cxq" role="status"><p class="help" style="display:flex;align-items:center;gap:8px;margin:0"><span class="bt-spin" aria-hidden="true"></span><span>Reading your account…</span></p>`
      + (su.slow ? `<p class="dnote" style="margin:9px 0 0">This is taking longer than usual. You can close this window, your account stays connected.</p>` : "")
      + `</section>`;
  } else if (su.err){
    body = `<section class="cxq"><p class="cxsay warn" style="margin:0">${esc(su.err)}</p>`
      + `<p style="margin:11px 0 0"><button type="button" class="dbtn sm" data-tr="setup-retry">Try again</button></p></section>`;
  } else {
    const st = stakesOf(d);
    sub = st.warn ? `<p class="cxsay warn" style="margin:0">${st.line}</p>` : `<p class="dnote">${st.line}</p>`;
    const accts = (d.accounts || []);
    let step1;
    if (!accts.length){
      const msg = d.account_error
        ? (d.source === "fortell"
          ? "We couldn't read an account on this connection. Start an evaluation at the venue first, then reopen this."
          : "This venue didn't report an account, so there are no numbers to suggest limits from. You can still set your limits by asking your agent.")
        : "No account is active on this connection yet. Start one at the venue first.";
      step1 = toldHTML({steps: d.account_steps, technical: d.account_technical}, "The account could not be read") || `<p class="cxsay">${esc(msg)}</p>`;
    } else {
      const acct = accts[su.acct || 0] || accts[0];
      const chooser = accts.length > 1
        ? `<p class="help">This connection has more than one account. Which one will you trade with?</p>
           <div class="dcard" style="margin-bottom:11px">${accts.map((a, i) => `<div class="brow" style="grid-template-columns:auto minmax(0,1fr)"><span class="seg"><button data-tr="setup-acct" data-i="${i}" aria-pressed="${(su.acct || 0) === i}">${(su.acct || 0) === i ? "Using" : "Use"}</button></span><span class="nm"><b>${esc(a.label || `account ${i + 1}`)}</b><small>${isNum(a.loss_room_usd) ? `${fmtUsd(a.loss_room_usd)} loss room left` : isNum(a.equity_usd) ? fmtUsd(a.equity_usd) : ""}${isNum(a.days_left) ? `, ${Math.round(a.days_left)} days left` : ""}</small></span></div>`).join("")}</div>`
        : "";
      step1 = chooser + acctCardHTML(acct, d) + recTableHTML(su, acct);
    }
    body = `<section class="cxq"><h4>1. Which account, and your limits</h4>${step1}</section>
      <section class="cxq"><h4>2. What should it trade?</h4>${tradeStepHTML(su)}</section>
      <section class="cxq"><h4>3. Ask me, or auto?</h4>${modeStepHTML(su)}</section>`;
  }
  return `<div class="cxwrap" data-tr="setup-bg"><div class="cx" role="dialog" aria-modal="true" aria-labelledby="su-t">
    <div class="cxhead"><h3 id="su-t">${title}</h3>
      <button type="button" class="iconbtn" data-tr="setup-close" aria-label="Close">✕</button>${sub}</div>
    ${body}
    <div class="cxfoot"><span class="msg faint">Set up once; you can reopen this from the connection later.</span>
      <span class="right"><button type="button" class="dbtn primary" data-tr="setup-close">Done</button></span></div>
  </div></div>`;
}
export function paintSetup(){
  const el = $("#setupmodal"); if (!el) return;
  const open = !!(T.setup && T.setup.name);
  document.body.classList.toggle("cx-open", open || !!T.formOpen);
  const fresh = setHTML(el, open ? setupModalHTML() : "");
  if (!open || !fresh) return;
  // keep the caret in a limit field being edited across repaints
  const a = document.activeElement;
  el.querySelectorAll("[data-sf]").forEach(i => { const v = T.setup.edits[i.dataset.sf]; if (v != null && i.value !== v && i !== a) i.value = v; });
}
document.addEventListener("click", e => {
  const t = e.target.closest && e.target.closest("[data-tr]");
  if (!t) return;
  const a = t.dataset.tr, f = T.form;
  if (a === "dlg-cancel"){ if (e.target !== t) return; const d = T.dialog; T.dialog = null; paintDialog(); if (d && d.onCancel) d.onCancel(); return; }
  if (a === "dlg-ok"){ const d = T.dialog; T.dialog = null; paintDialog(); if (d && d.onOk) d.onOk(); return; }
  if (a === "veninfo"){
    const brand = brandsOf().find(x => x.key === t.dataset.v);
    if (brand) askConfirm({title: brand.name, body: venueInfoBody(brand), ok: "Connect", cancel: "Close",
      onOk: () => { chooseVenue(brand.venues[0]); f.adv = false; T.formOpen = true; paint(); }});
    return;
  }
  if (a === "approve" || a === "skip") return void decide(t.dataset.k, a === "approve");
  // the one Trading window: open / close, its backdrop, and its in-window actions
  if (a === "tradewin-open"){ document.body.classList.remove("more-open"); const sh = $("#moreSheet"); if (sh) sh.hidden = true; return openTradeWin(); }
  if (a === "tradewin-close") return closeTradeWin();
  if (a === "tradewin-bg"){ if (e.target === t) closeTradeWin(); return; }
  if (a === "win-stopall") return void setKill(true);        // the window is the confirm step: fast stop, no extra dialog
  if (a === "win-resume") return void setKill(false);
  if (a === "win-stopnew"){ const d = twChosenDur(); T.seDur = d; return void setStopEntries(true, d || null); }
  if (a === "win-allow"){ T.tradeWin = false; paintTradeWin(); return confirmAllowEntries(); }   // loosening asks first, as on the strip
  if (a === "win-setup"){ T.tradeWin = false; return void paint(); }   // accounts.js opens the setup window
  if (a === "kill") return confirmKill();
  if (a === "resume") return void setKill(false);
  if (a === "stopentries"){
    // reachable from the top bar and, on a phone, from the More menu: close the sheet either way
    document.body.classList.remove("more-open"); const sh = $("#moreSheet"); if (sh) sh.hidden = true;
    return confirmStopEntries();
  }
  if (a === "allow-entries"){
    document.body.classList.remove("more-open"); const sh = $("#moreSheet"); if (sh) sh.hidden = true;
    return confirmAllowEntries();
  }
  if (a === "stop-x"){ T.stop = null; paintBar(); return; }
  if (a === "notice-x") return dismissNotice(Number(t.dataset.k));
  if (a === "mode"){ const it = byId(t.dataset.k); if (it) chooseTrade(it.id, (it.trade || {}).connection || null, t.dataset.v); return; }
  if (a === "install") return void installCcxt();
  if (a === "conn-setup") return void openSetup(t.dataset.name);
  if (a === "setup-close") return closeSetup();
  if (a === "setup-retry") return void retrySetup();
  if (a === "setup-bg"){ if (e.target === t) closeSetup(); return; }
  if (a === "setup-limits") return void applySetupLimits();
  if (a === "setup-pick") return void setupPick(t.dataset.strategy, t.dataset.symbol);
  if (a === "setup-mode") return setupMode(t.dataset.v);
  if (a === "setup-acct"){ if (T.setup){ T.setup.acct = Number(t.dataset.i) || 0; T.setup.edits = {}; T.setup.limitsDone = false; } return void paintSetup(); }
  if (a === "pause-toggle"){ const r = t.dataset.row, P = seedPauses(trading().limits || {}); P[r].on = !P[r].on; P.err[r] = null; paint();
    const sw = document.querySelector(`#tr-conn .pswitch[data-row="${CSS.escape(r)}"]`); if (sw) sw.focus(); return; }   // the re-render must not lose the keyboard's place
  if (a === "pause-save") return void savePauseRow(t.dataset.row);
  if (a === "conn-test") return void connAction(t.dataset.name, "test");
  if (a === "conn-rebaseline"){
    const name = t.dataset.name;
    return askConfirm({title: `Re-measure ${name}?`, ok: "Re-measure and resume", danger: true,
      body: `<p>Your loss floor is then counted from this account's value right now, and your agent may trade on <b>${esc(name)}</b> again. Do this after a deposit or withdrawal, or when you have decided to carry on after reaching the floor.</p>`,
      onOk: () => connAction(name, "rebaseline")});
  }
  if (a === "conn-remove"){
    const c = connBy(t.dataset.name), name = t.dataset.name;
    return askConfirm({title: `Remove ${name}?`, ok: "Remove connection", danger: true,
      body: `<p>Open Trading Agents forgets the API keys for <b>${esc(name)}</b>${c ? ` (${esc(exName(c))})` : ""}. Strategies trading on it go back to signals only. To be fully safe, also delete the key on the exchange's website.</p>`,
      onOk: () => connAction(name, "remove")});
  }
  if (a === "ex-reload") return void loadExchanges(true);
  if (a === "connect-venue"){
    const v = VENUES.find(x => x.k === t.dataset.v);
    const openForm = () => {
      if (v){ chooseVenue(v); f.adv = false; }
      T.formMsg = null; T.formOpen = true; paint();
    };
    // a real-money venue (not a paper testnet, not an evaluation) asks before even opening the connect
    // form, so the real-money path is never one careless click from the key field
    if (v && !v.testnet && !isEvaluation(null, v)){
      return askConfirm({title: "Connect a real-money account?", ok: "Continue", danger: true,
        body: `<p><b>${esc(v.env || v.name)} spends your actual funds.</b> You will type your own key on the next screen - your agent never sees it, and nothing trades until you switch it on yourself.</p>`,
        onOk: openForm});
    }
    openForm(); return;
  }
  if (a === "cx-bg"){ if (e.target !== t) return; T.formOpen = false; T.formMsg = null; paint(); return; }
  if (a === "adv"){ return; }   // <details> keeps its own state; the next paint reads it
  if (a === "lev"){ f.leverage = t.dataset.v; }
  else if (a === "venue"){ const v = VENUES.find(x => x.k === t.dataset.v); if (v) chooseVenue(v); }
  else if (a === "kind"){ choose({kind: t.dataset.v}); }
  else if (a === "adapter"){ choose({kind: "local", adapter: t.dataset.v}); }
  else if (a === "ex"){ const x = exList().find(v => v.id === t.dataset.k); choose({kind: (x && x.kind) || "ccxt", exchange: t.dataset.k, testnet: !!(x && x.testnet)}); }
  else if (a === "ex-clear"){ choose({}); }
  else if (a === "testnet"){ choose({kind: f.kind, exchange: f.exchange, dex: f.dex, adapter: f.adapter, testnet: !f.testnet}); }
  else if (a === "margin"){ f.margin_mode = t.dataset.v; }
  else if (a === "form-close"){ T.formOpen = false; T.formMsg = null; }
  else if (a === "act-filter"){ T.actFilter = t.dataset.v; T.actShow = 50; }
  else if (a === "act-more"){ T.actShow += 50; }
  else if (a === "goto-appr"){ $("#bar").scrollIntoView({block: "start"}); const b = document.querySelector(`#bar [data-tr="approve"][data-k="${CSS.escape(t.dataset.k)}"]`); if (b) b.focus(); return; }
  else return;
  paint();
});
document.addEventListener("toggle", e => {
  if (e.target && e.target.classList && e.target.classList.contains("cxmore")) T.form.adv = e.target.open;
}, true);
document.addEventListener("input", e => {
  const pf = e.target.dataset && e.target.dataset.pf;
  if (pf){ const [row, field] = pf.split("."); const P = seedPauses(trading().limits || {}); P[row][field] = e.target.value; P.err[row] = null; refreshPauseRow(row); return; }
  const sf = e.target.dataset && e.target.dataset.sf;
  if (sf && T.setup){ T.setup.edits[sf] = e.target.value; if (T.setup.limitsDone){ T.setup.limitsDone = false; paintSetup(); } return; }
  const k = e.target.dataset && e.target.dataset.ff; if (!k) return;
  T.form[k] = e.target.type === "checkbox" ? e.target.checked : e.target.value;
  if (k === "name") T.form.nameAuto = false;
  if (k === "confirm") paint();
  if (k === "q" || k === "leverage") paint();
});
document.addEventListener("change", e => {
  if (e.target.dataset && e.target.dataset.sedur !== undefined){ T.seDur = Number(e.target.value) || 0; return; }
  const id = e.target.dataset && e.target.dataset.trset; if (!id) return;
  const it = byId(id), mode = ((it && it.trade) || {}).mode || "off";
  chooseTrade(id, e.target.value || null, mode);
});
document.addEventListener("submit", e => {
  if (!e.target.closest("form[data-tr-form]")) return;
  e.preventDefault(); if (!T.formBusy) submitConnection();
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && T.tradeWin){ closeTradeWin(); return; }
  if (e.key === "Escape" && T.dialog){ const d = T.dialog; T.dialog = null; paintDialog(); if (d.onCancel) d.onCancel(); return; }
  if (e.key === "Escape" && T.setup && T.setup.name){ closeSetup(); return; }
  if (e.key === "Escape" && T.formOpen){ T.formOpen = false; T.formMsg = null; paint(); return; }
});
export function onApproval(a){
  if (!S.data || !a || a.id == null) return;
  const tr = S.data.trading = S.data.trading || {};
  if (!(tr.approvals || []).some(x => x.id === a.id)) tr.approvals = [a, ...(tr.approvals || [])];
  const sg = a.signal || {}, o = a.order || {}, c = connBy(a.connection), side = sideOf(sg.action || o.side) === "short" ? "SHORT" : "LONG";
  const sym = sg.symbol || o.symbol || "", id = sg.strategy ? idOf(sg.strategy, sym) : null;
  const line = [sg.strategy, isNum(o.qty) ? `qty ${fmtQty(o.qty)}` : "", isNum(o.price) ? `about ${fmtP(o.price)}` : "", isNum(o.stop) ? `stop ${fmtP(o.stop)}` : "", isNum(o.risk_usd) ? `at risk ${fmtUsd(o.risk_usd)}` : ""].filter(Boolean).join(", ");
  alertOnce(`approval|${a.id}`, `Approve? ${side} ${sym}`, line + (c ? `\n${exName(c)} (${netWord(c)})` : ""), `approval:${a.id}`, id);
  if (sg.strategy) motionPing("approval", sg.strategy, sym);
  S.lastMsg = Date.now(); render();
}
export function onTrade(ev){
  if (!S.data || !ev) return;
  const tr = S.data.trading = S.data.trading || {};
  tr.journal = [ev, ...(tr.journal || [])].slice(0, 200);
  // While a Stop-all is running, fold each close into the one progress banner instead of a separate
  // toast per position, and keep the running count. A refused close ("failed" with action close, or
  // "close_failed") marks that position still open. The authoritative tally still comes from the POST.
  const s = T.stop;
  if (s && s.phase === "working" && s.on && ev.symbol
      && (ev.event === "closed" || ev.event === "close_failed" || (ev.event === "failed" && ev.action === "close"))){
    const key = `${ev.connection}|${ev.symbol}`;
    if (!ev.held && !s.seen.some(x => `${x.connection}|${x.symbol}` === key)){   // a held one is not being closed
      s.seen.push({symbol: ev.symbol, connection: ev.connection, pnl: ev.pnl, ok: ev.event === "closed"});
      if (s.total < s.seen.length) s.total = s.seen.length;
    }
    paintBar(); render(); S.lastMsg = Date.now(); return;
  }
  const sym = esc(ev.symbol || ""), side = ev.side ? (sideOf(ev.side) === "short" ? "SHORT " : "LONG ") : "", why = whySpan([...(Array.isArray(ev.reasons) ? ev.reasons : []), ev.reason, ev.error], ev.detail,
    ev.event !== "close_failed" && ev.action !== "close" && !stillRetrying(ev, trading().journal));
  if (ev.event === "opened") notice(`<b>Order placed.</b> Opened ${side}${sym}${isNum(ev.qty) ? `, ${fmtQty(ev.qty)}` : ""}${isNum(ev.entry) ? ` at ${fmtP(ev.entry)}` : ""}${ev.connection ? ` on ${esc(ev.connection)}` : ""}.`);
  else if (ev.event === "closed") notice(`<b>Position closed.</b> ${side}${sym}${isNum(ev.exit) ? ` at ${fmtP(ev.exit)}` : ""}${isNum(ev.pnl) ? `, <span class="${cls(ev.pnl)}">${fmtUsdS(ev.pnl)}</span>` : ""}.`);
  else if (ev.event === "failed" && ev.held) notice(`<b>Not closed:</b> ${side}${sym}. ${esc(ev.error || "")}`, "bad");
  else if (ev.event === "failed") notice(`<b>Order failed</b> for ${side}${sym}. ${why}`, "bad");
  else if (ev.event === "open_unprotected") notice(`<b>${side}${sym} is open without a stop.</b> ${esc(ev.message || why)}`, "bad");
  else if (ev.event === "close_failed") notice(`<b>Could not close ${side}${sym}.</b> ${esc(ev.message || why)}`, "bad");
  else if (ev.event === "floor_reached") notice(`<b>Loss floor reached.</b> ${esc(ev.message || "")}`, "bad");
  else if (ev.event === "missing_but_protected") notice(`<b>Not shown, but its stop is live.</b> ${esc(ev.message || "")}`, "bad");
  else if (ev.event === "closed_after_missing") notice(`<b>Closed after missing.</b> ${esc(ev.message || "")}`, "bad");
  else if (ev.event === "liquidation_before_stop") notice(`<b>Liquidation before the stop</b> for ${side}${sym}. ${esc(ev.message || "")}`, "bad");
  else if (ev.event === "open_unknown") notice(`<b>Fill unknown</b> for ${side}${sym}. ${esc(ev.message || "")}`, "bad");
  else if (ev.event === "rejected") notice(`<b>Order rejected</b> for ${side}${sym}. ${why}`, "bad");
  else if (ev.event === "stop_moved") notice(`<b>Stop moved.</b> ${side}${sym}${isNum(ev.stop_to) ? ` to ${fmtP(ev.stop_to)}` : ""} (trailing stop).`);
  else if (ev.event === "switched_off") notice(`<b>Switched off by your rule.</b> ${esc(ev.strategy || "")} on ${sym}${ev.connection ? ` (${esc(ev.connection)})` : ""} opens no new trades. ${why}`, "bad");
  if (ev.strategy && /^(opened|closed|stop_moved)$/.test(ev.event || "")) motionPing("trade", ev.strategy, ev.symbol);
  S.lastMsg = Date.now(); render(); loadState();
}
export function onPositions(m){
  if (!S.data || !m || !Array.isArray(m.positions)) return;
  const tr = S.data.trading = S.data.trading || {}, sig = ps => (ps || []).map(p => `${posKey(p)}|${p.side}|${p.qty}|${p.entry}|${p.stop}|${p.target}`).join(",");
  const same = sig(tr.positions) === sig(m.positions);
  tr.positions = m.positions; S.lastMsg = Date.now();
  if (same) paintPosLive(); else render();
}
