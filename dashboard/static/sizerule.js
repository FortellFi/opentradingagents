/** Trade size while losing (Connections, Your limits; dashboard/size_rule.py): what happens to the
 *  risk per trade as an account loses. Same (off, the default), Smaller or Bigger, each with an
 *  example from the user's own limits. Bigger shows its warning and needs a tick before it can be
 *  saved; the tick is cleared when the choice or a number changes, so it always means what is shown.
 *
 *  Typing never repaints (the Save button and the examples are refreshed in place); a poll that does
 *  keeps the unsaved choice, which lives in SZ.edit. */
import {esc, isNum, setHTML} from "./util.js";
import {getJSON, post} from "./app.js";
import {S, fmtUsd, hereOnly, itip} from "./state.js";

export const SZ = {data: null, at: 0, loading: false, err: null, busy: false, msg: null, edit: null, confirm: false};
const SZ_FRESH_MS = 60000;
const SZ_WORDS = {same: ["Same", "The usual size, whatever the account has lost. This is off."],
                  smaller: ["Smaller", "Risk less per trade once the account is down."],
                  bigger: ["Bigger", "Risk more per trade once the account is down."]};

const szRule = () => SZ.data && SZ.data.size_while_losing;
const szCopy = steps => (steps || []).map(s => ({from_pct: String(s.from_pct), size_pct: String(s.size_pct)}));
const szDefaults = mode => szCopy((((szRule() || {}).choices || {}).defaults || {})[mode]);

export async function szLoad(){
  if (SZ.loading) return;
  SZ.loading = true;
  try {
    const was = JSON.stringify(szRule() || null);
    SZ.data = await getJSON("/api/size-rule"); SZ.err = null;
    // an unsaved choice is kept, unless the rule was changed elsewhere meanwhile
    if (!SZ.edit || !szDirty() || JSON.stringify(szRule()) !== was) szReset();
  } catch (e){ SZ.err = e.message; }
  SZ.at = Date.now(); SZ.loading = false;
  szPaint();
}
function szReset(){
  const r = szRule(); if (!r) return;
  SZ.edit = {mode: r.mode, steps: szCopy(r.steps)}; SZ.confirm = false;
}
export function szDirty(){
  const r = szRule(), e = SZ.edit;
  if (!r || !e) return false;
  if (r.problem || e.mode !== r.mode) return true;   // a damaged file is mended by saving
  const key = steps => (steps || []).map(s => `${Number(s.from_pct)}:${Number(s.size_pct)}`).join(",");
  return key(e.steps) !== key(r.steps);
}
const szReady = () => !SZ.busy && szDirty() && (SZ.edit.mode !== "bigger" || SZ.confirm);

/* One example from the user's own limits; in percent when a limit is not set or a number is not typed yet. */
export function szExample(mode, steps){
  if (mode === "same") return "Every trade risks the usual amount.";
  const L = (S.data && S.data.trading && S.data.trading.limits) || {}, s = (steps || [])[0] || {};
  const from = Number(s.from_pct), size = Number(s.size_pct), risk = L.max_risk_per_trade_usd, total = Math.abs(L.max_total_loss_usd);
  if (!(from > 0 && size > 0)) return "";
  if (isNum(risk) && risk > 0 && total > 0) return size > 100
    ? `A ${fmtUsd(risk / 2)} risk becomes ${fmtUsd(Math.min(risk, risk / 2 * size / 100))} once ${fmtUsd(total * from / 100)} is lost. Never above your ${fmtUsd(risk)} maximum.`
    : `A ${fmtUsd(risk)} risk becomes ${fmtUsd(risk * size / 100)} once ${fmtUsd(total * from / 100)} is lost.`;
  return `Once ${from}% of the loss limit is used, a trade risks ${size}% of the usual amount.`;
}

function szNowHTML(r){
  if (!r.on) return "";
  const now = (SZ.data && SZ.data.now) || {}, names = Object.keys(now);
  if (!names.length) return `<p class="pf-off sz-line">Each account is read every 2 minutes. Where the rule stands shows here then.</p>`;
  return `<div class="sz-now" aria-label="Where each account stands"><div class="pf-off">Now, with the saved choice</div>${names.map(n => `<div title="${esc(now[n].says || "")}"><b>${esc(n)}</b>
      <span>${isNum(now[n].used_pct) ? `${now[n].used_pct}% of the limit used` : "loss not read"}</span>
      <span>a new trade risks ${esc(now[n].size_pct)}% of the usual amount${now[n].held_by_weight ? ", never over its strategy weight" : ""}</span></div>`).join("")}</div>`;
}

export function sizeRuleHTML(){
  const r = szRule(), head = `<div class="sec" style="padding-top:0"><h3>Trade size while losing${itip("What happens to the risk per trade as an account uses up its total loss limit.\nNew entries only. Open trades, stops and targets are never touched.")}</h3><span class="aux">off by default</span></div>`;
  if (!r) return `${head}<div class="prows"><p class="pf-off" ${SZ.err ? 'role="alert"' : 'role="status"'}>${SZ.err ? `This could not be read: ${esc(SZ.err)}` : "Loading…"}</p></div>`;
  const e = SZ.edit, ch = r.choices || {}, big = e.mode === "bigger";
  const range = (big ? ch.size_pct_bigger : ch.size_pct_smaller) || [10, 200], from = ch.from_pct || [5, 95];
  const num = (i, k, lo, hi, lab) => `<input class="pf-num" type="number" min="${lo}" max="${hi}" step="any" inputmode="decimal" data-keep="sz.${i}.${k}" value="${esc(e.steps[i][k])}" aria-label="${lab}, step ${i + 1}">`;
  const opts = (ch.modes || ["same", "smaller", "bigger"]).map(m => `<button type="button" class="opt" data-szmode="${m}" aria-pressed="${e.mode === m}">
      <b>${SZ_WORDS[m][0]}</b><small>${SZ_WORDS[m][1]}</small></button>`).join("");
  const steps = e.mode === "same" ? "" : e.steps.map((s, i) => `<div class="pf-line">From ${num(i, "from_pct", from[0], from[1], "Share of the loss limit used, in percent")} % of the loss limit used, risk ${num(i, "size_pct", range[0], range[1], "Size, in percent of the usual risk")} % of the usual amount.${i ? ` <button type="button" class="link" data-szdrop="${i}">Remove</button>` : ""}</div>`).join("")
    + (e.steps.length < (ch.max_steps || 3) ? `<button type="button" class="link sz-add" data-szadd>Add a step</button>` : "");
  return `${head}
    <div class="prows">
      ${r.problem ? `<p class="pf-err" role="alert">${esc(r.problem)}.</p>` : ""}
      <div class="opts">${opts}</div>
      ${steps ? `<div>${steps}</div>` : ""}
      <p class="sz-line" data-szex>${esc(szExample(e.mode, e.steps))}</p>
      ${big ? `<div class="sz-warn"><p>${esc(r.warning || "Bigger risks more per trade while the account is losing, so a bad run reaches your loss limit faster. Every hard limit still applies.")}</p>
        <label><input type="checkbox" data-szconfirm ${SZ.confirm ? "checked" : ""}> I want trades to risk more while the account is losing.</label></div>` : ""}
      ${szNowHTML(r)}
      <div class="pf-saverow sz-save"><button type="button" class="dbtn primary pf-save" data-szsave ${szReady() ? "" : "disabled"}>${SZ.busy ? "Saving…" : "Save"}</button>
        <span class="pf-unsaved" data-szunsaved ${szDirty() && !SZ.busy ? "" : "hidden"}>Not saved yet</span>
        ${SZ.msg ? `<span class="${SZ.msg.ok ? "pf-off" : "pf-err"}" role="${SZ.msg.ok ? "status" : "alert"}">${esc(SZ.msg.text)}</span>` : ""}</div>
    </div>`;
}
/** Fills its slot on the Connections page; called by paintConnections on every repaint. */
export function paintSizeRule(){
  const el = document.getElementById("tr-sizerule");
  if (!el) return;
  setHTML(el, hereOnly(sizeRuleHTML()));
  if (!SZ.loading && Date.now() - SZ.at > SZ_FRESH_MS) szLoad();
}
/* a repaint of only this slot, with the field in use kept */
function szPaint(){
  const el = document.getElementById("tr-sizerule"); if (!el) return;
  const a = document.activeElement, k = a && el.contains(a) && a.dataset ? a.dataset.keep : null;
  if (setHTML(el, hereOnly(sizeRuleHTML())) && k){ const n = el.querySelector(`[data-keep="${k}"]`); if (n) n.focus(); }
}

export function szBody(){
  const e = SZ.edit, body = {mode: e.mode};
  if (e.mode !== "same") body.steps = e.steps.map(s => ({from_pct: Number(s.from_pct), size_pct: Number(s.size_pct)}));
  if (e.mode === "bigger" && SZ.confirm) body.confirm_bigger = true;   // only when ticked for what is shown now
  return body;
}
async function szSave(){
  if (!szReady()) return;
  SZ.busy = true; SZ.msg = null; szPaint();
  try {
    const j = await post("/api/size-rule", szBody());
    SZ.data = {...SZ.data, size_while_losing: j.size_while_losing};
    szReset(); SZ.msg = {ok: true, text: "Saved. It counts from the next new trade."}; SZ.busy = false;
    szLoad();   // where each account stands under the new rule
  } catch (err){ SZ.busy = false; SZ.msg = {ok: false, text: `Not saved: ${err.message}`}; }
  szPaint();
}

document.addEventListener("click", ev => {
  const t = ev.target.closest ? ev.target.closest("#tr-sizerule [data-szmode], #tr-sizerule [data-szadd], #tr-sizerule [data-szdrop], #tr-sizerule [data-szsave]") : null;
  if (!t || !SZ.edit) return;
  if (t.dataset.szsave !== undefined) return void szSave();
  const e = SZ.edit, r = szRule();
  if (t.dataset.szmode && t.dataset.szmode !== e.mode){
    e.mode = t.dataset.szmode;
    e.steps = e.mode === r.mode ? szCopy(r.steps) : szDefaults(e.mode);
  } else if (t.dataset.szadd !== undefined){
    const last = e.steps[e.steps.length - 1];
    e.steps.push({from_pct: String(Math.min(95, Number(last.from_pct) + 20)), size_pct: last.size_pct});
  } else if (t.dataset.szdrop) e.steps.splice(Number(t.dataset.szdrop), 1);
  SZ.confirm = false; SZ.msg = null; szPaint();
});
document.addEventListener("input", ev => {
  const el = document.getElementById("tr-sizerule"), t = ev.target;
  if (!el || !el.contains(t) || !SZ.edit) return;
  if (t.dataset.szconfirm !== undefined) SZ.confirm = t.checked;
  else if (t.dataset.keep){
    const [, i, k] = t.dataset.keep.split(".");
    SZ.edit.steps[i][k] = t.value;
    SZ.confirm = false;
    const box = el.querySelector("[data-szconfirm]"); if (box) box.checked = false;
    el.querySelector("[data-szex]").textContent = szExample(SZ.edit.mode, SZ.edit.steps);
  }
  el.querySelector("[data-szsave]").disabled = !szReady();
  el.querySelector("[data-szunsaved]").hidden = !szDirty();
});
