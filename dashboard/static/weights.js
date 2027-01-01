/** Strategy weights (Connections, Your limits; dashboard/weights.py): each live strategy's risk per
 *  trade follows its own live results, between a floor and a highest weight. Off is the default.
 *  A highest weight above 100% shows its warning and needs a tick; the tick is cleared when a number
 *  changes, so it always means what is shown. Each live strategy has a row: its trades, average, weight,
 *  what it takes to move, and a cap of the user's own.
 *
 *  Typing never repaints (the buttons are refreshed in place); a poll that does keeps the unsaved
 *  choice, which lives in WG.edit and WG.cap. */
import {cls, esc, isNum, setHTML} from "./util.js";
import {assetMark} from "./assetmark.js";
import {getJSON, post} from "./app.js";
import {S, fmtUsdS, hereOnly, itip} from "./state.js";

export const WG = {data: null, at: 0, loading: false, err: null, busy: false, msg: null, edit: null, confirm: false, cap: {}};
const WG_FRESH_MS = 60000;
const WG_WORDS = [[false, "Off", "Every strategy risks the usual amount per trade."],
                  [true, "On", "A weak strategy risks less, by its own live results. Strong ones stay at 100%."]];
const wgSet = () => WG.data && WG.data.weights;
const wgKey = r => `${r.strategy}|${r.symbol}|${r.connection}`;

export async function wgLoad(){
  if (WG.loading) return;
  WG.loading = true;
  try {
    const was = JSON.stringify(wgSet() || null);
    WG.data = await getJSON("/api/weights"); WG.err = null;
    // an unsaved choice is kept, unless the setting was changed elsewhere meanwhile
    if (!WG.edit || !wgDirty() || JSON.stringify(wgSet()) !== was) wgReset();
  } catch (e){ WG.err = e.message; }
  WG.at = Date.now(); WG.loading = false;
  wgPaint();
}
function wgReset(){
  const st = wgSet(); if (!st) return;
  WG.edit = {on: !!st.on, floor_pct: String(st.floor_pct), max_pct: String(st.max_pct)}; WG.confirm = false;
}
export function wgDirty(){
  const st = wgSet(), e = WG.edit;
  if (!st || !e) return false;
  return !!st.problem || e.on !== !!st.on || (e.on && (Number(e.floor_pct) !== st.floor_pct || Number(e.max_pct) !== st.max_pct));
}
/* a highest weight above 100% that is not in force yet needs the tick */
const wgAbove = () => { const st = wgSet(), e = WG.edit; return e.on && Number(e.max_pct) > 100 && !(st.on && st.max_pct >= Number(e.max_pct)); };
const wgReady = () => !WG.busy && wgDirty() && (!wgAbove() || WG.confirm);
const wgCapValue = r => WG.cap[wgKey(r)] ?? (isNum(r.cap_pct) ? String(r.cap_pct) : "");
const wgCapReady = r => { const v = wgCapValue(r); return !WG.busy && v !== "" && Number(v) !== r.cap_pct; };

function wgRowHTML(r, i){
  const usual = ((S.data && S.data.trading && S.data.trading.limits) || {}).max_risk_per_trade_usd, avg = r.average_r;
  const avgR = isNum(avg) ? `${avg < 0 ? "-" : "+"}${Math.abs(avg).toFixed(2)}R` : "";
  const result = !isNum(avg) ? "no result yet" : isNum(usual) ? `<span class="${cls(avg)}" title="${avgR}, at your ${esc(fmtUsdS(usual).replace("+", ""))} per trade">${esc(fmtUsdS(avg * usual))}</span> a trade on average` : `<span class="${cls(avg)}">${avgR}</span> a trade on average`;
  const heading = isNum(r.target_pct) && !r.held_by && Math.abs(r.target_pct - r.weight_pct) >= 5 ? `, heading to ${esc(r.target_pct)}%` : r.held_by ? ", at your cap" : "";
  return `<div class="wg-row">
    <div class="wg-who"><b>${esc(r.strategy)}</b> <span>${assetMark(r.symbol)}${esc(r.symbol)}, ${esc(r.connection)}</span></div>
    <div class="wg-nums"><span class="wg-w">${esc(r.weight_pct)}%${heading}</span><span>${esc(r.trades)} trade${r.trades === 1 ? "" : "s"}</span><span>${result}</span></div>
    <p class="${r.fallback ? "pf-err" : "pf-off"}" ${r.fallback ? 'role="alert"' : ""}>${esc(r.fallback ? r.says : r.needs || r.says || "")}</p>
    <div class="pf-line wg-cap">Never above <input class="pf-num" type="number" min="25" max="100" step="any" inputmode="decimal" placeholder="100" data-keep="wgcap.${i}" value="${esc(wgCapValue(r))}" aria-label="Cap for ${esc(r.strategy)} on ${esc(r.symbol)}, in percent"> %
      <button type="button" class="dbtn pf-save" data-wgcapset="${i}" ${wgCapReady(r) ? "" : "disabled"}>Set</button>
      ${isNum(r.cap_pct) ? `<button type="button" class="link" data-wgcapdrop="${i}" ${WG.busy ? "disabled" : ""}>Remove</button>` : ""}</div></div>`;
}

export function weightsHTML(){
  const st = wgSet(), head = `<div class="sec" style="padding-top:0"><h3>Strategy weights${itip("The risk per trade of a live strategy follows its own live results.\nIt starts at 100%, moves only after 20 trades and at most 10 points a day.\nNew entries only. Open trades, stops and targets are never touched.")}</h3><span class="aux">off by default</span></div>`;
  if (!st) return `${head}<div class="prows"><p class="pf-off" ${WG.err ? 'role="alert"' : 'role="status"'}>${WG.err ? `This could not be read: ${esc(WG.err)}` : "Loading…"}</p></div>`;
  const e = WG.edit, ch = st.choices || {}, rows = WG.data.rows || [], fl = ch.floor_pct || [25, 100], mx = ch.max_pct || [100, 150];
  const num = (k, lo, hi, lab) => `<input class="pf-num" type="number" min="${lo}" max="${hi}" step="any" inputmode="decimal" data-keep="wg.${k}" value="${esc(e[k])}" aria-label="${lab}, in percent">`;
  const opts = WG_WORDS.map(([on, word, note]) => `<button type="button" class="opt" data-wgon="${on ? 1 : 0}" aria-pressed="${e.on === on}"><b>${word}</b><small>${note}</small></button>`).join("");
  return `${head}
    <div class="prows">
      ${st.problem ? `<p class="pf-err" role="alert">${esc(st.problem)}.</p>` : ""}
      <div class="opts">${opts}</div>
      ${e.on ? `<div class="pf-line">Between ${num("floor_pct", fl[0], fl[1], "Lowest weight")} % and ${num("max_pct", mx[0], mx[1], "Highest weight")} % of the usual risk.</div>
        <div class="wg-warn" data-wgwarn ${wgAbove() ? "" : "hidden"}><p>Above 100% risks more than the usual amount on a strategy that may only have been lucky. Every hard limit still applies.</p>
          <label><input type="checkbox" data-wgconfirm ${WG.confirm ? "checked" : ""}> I want strong strategies to risk more than the usual amount.</label></div>` : ""}
      <p class="wg-line">A slow safety net, not an edge. In made-up tests it helped when one strategy was truly poor. Switching that one off helps far more.</p>
      <div class="pf-saverow wg-save"><button type="button" class="dbtn primary pf-save" data-wgsave ${wgReady() ? "" : "disabled"}>${WG.busy ? "Saving…" : "Save"}</button>
        <span class="pf-unsaved" data-wgunsaved ${wgDirty() && !WG.busy ? "" : "hidden"}>Not saved yet</span>
        ${WG.msg ? `<span class="${WG.msg.ok ? "pf-off" : "pf-err"}" role="${WG.msg.ok ? "status" : "alert"}">${esc(WG.msg.text)}</span>` : ""}</div>
      ${!st.on && !st.problem ? "" : rows.length ? `<div class="wg-rows">${rows.map(wgRowHTML).join("")}</div>`
        : `<p class="pf-off">No live strategy yet. Each one shows here with its weight once it trades live.</p>`}
    </div>`;
}
/** Fills its slot on the Connections page; called by paintConnections on every repaint. */
export function paintWeights(){
  const el = document.getElementById("tr-weights");
  if (!el) return;
  setHTML(el, hereOnly(weightsHTML()));
  if (!WG.loading && Date.now() - WG.at > WG_FRESH_MS) wgLoad();
}
/* a repaint of only this slot, with the field in use kept */
function wgPaint(){
  const el = document.getElementById("tr-weights"); if (!el) return;
  const a = document.activeElement, k = a && el.contains(a) && a.dataset ? a.dataset.keep : null;
  if (setHTML(el, hereOnly(weightsHTML())) && k){ const n = el.querySelector(`[data-keep="${k}"]`); if (n) n.focus(); }
}

export function wgBody(){
  const e = WG.edit, body = {on: e.on};
  if (e.on){
    body.floor_pct = Number(e.floor_pct); body.max_pct = Number(e.max_pct);
    if (wgAbove() && WG.confirm) body.confirm_above = true;   // only when ticked for what is shown now
  }
  return body;
}
async function wgSend(body, ok, key){
  WG.busy = true; WG.msg = null; wgPaint();
  try {
    const keep = key && wgDirty() ? WG.edit : null, j = await post("/api/weights", body);
    WG.data = {weights: j.weights, rows: j.rows, says: j.says};
    if (keep) WG.edit = keep; else wgReset();   // a cap never drops an unsaved choice above it
    if (key) delete WG.cap[key];
    WG.at = Date.now(); WG.msg = {ok: true, text: ok};
  } catch (err){ WG.msg = {ok: false, text: `Not saved: ${err.message}`}; }
  WG.busy = false; wgPaint();
}

document.addEventListener("click", ev => {
  const t = ev.target.closest ? ev.target.closest("#tr-weights [data-wgon], #tr-weights [data-wgsave], #tr-weights [data-wgcapset], #tr-weights [data-wgcapdrop]") : null;
  if (!t || !WG.edit) return;
  if (t.dataset.wgon !== undefined){ WG.edit.on = t.dataset.wgon === "1"; WG.confirm = false; WG.msg = null; return wgPaint(); }
  if (t.dataset.wgsave !== undefined) return void (wgReady() && wgSend(wgBody(), "Saved. It counts from the next new trade."));
  const r = WG.data.rows[Number(t.dataset.wgcapset ?? t.dataset.wgcapdrop)]; if (!r) return;
  const row = {strategy: r.strategy, symbol: r.symbol, connection: r.connection};
  if (t.dataset.wgcapdrop !== undefined) wgSend({remove_cap: row}, "Cap removed.", wgKey(r));
  else if (wgCapReady(r)) wgSend({cap: {...row, pct: Number(wgCapValue(r))}}, "Cap set.", wgKey(r));
});
document.addEventListener("input", ev => {
  const el = document.getElementById("tr-weights"), t = ev.target;
  if (!el || !el.contains(t) || !WG.edit) return;
  if (t.dataset.wgconfirm !== undefined) WG.confirm = t.checked;
  else if (t.dataset.keep){
    const [kind, k] = t.dataset.keep.split(".");
    if (kind === "wgcap"){
      const r = WG.data.rows[Number(k)]; WG.cap[wgKey(r)] = t.value;
      el.querySelector(`[data-wgcapset="${k}"]`).disabled = !wgCapReady(r); return;
    }
    WG.edit[k] = t.value; WG.confirm = false;
    const box = el.querySelector("[data-wgconfirm]"); if (box) box.checked = false;
    el.querySelector("[data-wgwarn]").hidden = !wgAbove();
  }
  el.querySelector("[data-wgsave]").disabled = !wgReady();
  el.querySelector("[data-wgunsaved]").hidden = !wgDirty();
});
