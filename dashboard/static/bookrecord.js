/** The order book recorder, a card on the Data page: one small snapshot a market at a fixed time while
 *  the dashboard runs, kept in local files. Off by default. It is a data tool, not a trading control.
 *
 *  Reads GET /api/book-record and writes with POST /api/book-record. Names are prefixed `br`/`BR` so
 *  the render harness, which inlines every module into one scope, sees no clash. */
import {$, esc, setHTML} from "./util.js";
import {getJSON, post} from "./app.js";
import {fmtDT, itip} from "./state.js";

export const BR = {data: null, err: null, loading: false, busy: false, msg: null, open: false, edit: null, at: 0};

export async function brLoad(){
  if (BR.loading) return;
  BR.loading = true;
  try { BR.data = (await getJSON("/api/book-record")).book_record; BR.at = Date.now(); BR.err = null; }
  catch (e){ BR.err = e.message; }
  BR.loading = false;
  brPaint();
}
export function brResetEdit(){
  const d = BR.data;
  BR.edit = {named: d.markets_from === "named", markets: (d.markets_now || []).join(" "), every: String(d.every_minutes), cap: String(d.size_cap_mb)};
}

/* The newest snapshot over all markets: ``last`` holds each market's last snapshot time. */
function brNewest(last){
  const all = Object.entries(last || {}).filter(([, ms]) => Number(ms) > 0).sort((a, b) => b[1] - a[1]);
  return all.length ? `${esc(all[0][0].split(":").pop())}, ${fmtDT(Number(all[0][1]))}` : "none yet";
}

export function brCard(){
  if (BR.err) return `<article class="srcard"><p class="sr-gives down" role="alert">The recorder could not be read: ${esc(BR.err)}</p>
    <div class="sr-actions"><button type="button" class="dbtn sr-test" data-brretry>Try again</button></div></article>`;
  if (!BR.data) return `<article class="srcard"><div class="dempty">Loading…</div></article>`;
  const d = BR.data, on = !!d.on, n = (d.markets_now || []).length, req = (d.requests_per_day || {}).total_at_most || 0;
  const used = Number(d.size_mb) || 0, e = BR.edit;
  const fact = (k, v) => `<div><dt>${k}</dt><dd>${v}</dd></div>`;
  const say = d.problem || d.size_warning || (d.last_error ? `The last read failed: ${d.last_error}` : "");
  const chip = (named, label) => `<button type="button" role="tab" aria-selected="${e.named === named}" data-brnamed="${named ? 1 : 0}">${label}</button>`;
  const editor = BR.open ? `<div class="bc-limits">
      <div class="bc-flab">Which markets</div>
      <div class="sr-filter" role="tablist">${chip(false, "Your strategies' markets")}${chip(true, "A named list")}</div>
      ${e.named ? `<label class="bc-ll"><span>Markets${itip("Separated by a space, as SOURCE:MARKET. At most 100.")}</span>
        <input type="text" class="br-names" data-brf="markets" value="${esc(e.markets)}" placeholder="phoenix:BTC phoenix:ETH"></label>` : ""}
      <div class="bc-lrow">
        <label class="bc-ll"><span>One snapshot every</span><span class="bc-num"><select data-brf="every">${["15", "30", "60"].map(m =>
          `<option value="${m}" ${e.every === m ? "selected" : ""}>${m} minutes</option>`).join("")}</select></span></label>
        <label class="bc-ll"><span>Use at most${itip("It stops saving at this size and warns from 80% of it.")}</span>
          <span class="bc-num"><input type="text" inputmode="decimal" data-brf="cap" value="${esc(e.cap)}"><i>MB</i></span></label></div>
      <div><button type="button" class="dbtn sr-test" data-brsave ${BR.busy ? "disabled" : ""}>${BR.busy ? "Saving…" : "Save"}</button></div>
    </div>` : "";
  return `<article class="srcard" id="ds-book-snapshots">
    <header class="sr-top"><div class="sr-id"><h3>Book snapshots</h3></div>
      <div class="sr-top-r"><button type="button" class="sr-switch" role="switch" aria-checked="${on}" aria-label="Book snapshots" data-brtoggle ${BR.busy ? "disabled" : ""}>
        <span class="sr-knob"></span><span class="sr-switch-tx">${on ? "On" : "Off"}</span></button></div></header>
    <p class="sr-gives">Saves the spread and depth of your markets now and then, so the order book check knows what is usual. It reads public data only and gives way to price reads.</p>
    ${say ? `<p class="sr-gives ${d.problem || d.size_warning ? "down" : ""}" role="status">${esc(say)}</p>` : ""}
    <dl class="br-facts">
      ${fact("Markets", on ? `${n} ${d.markets_from === "named" ? "named by you" : "from your strategies"}` : "none while off")}
      ${fact("Requests a day", on ? `at most ${req}` : "none while off")}
      ${fact("Space used", `${used < 0.1 ? used.toFixed(2) : used.toFixed(1)} of ${esc(String(d.size_cap_mb))} MB`)}
      ${fact("Last snapshot", brNewest(d.last))}
      ${on && d.paused_until ? fact("Paused", `until ${fmtDT(d.paused_until * 1000)}`) : ""}</dl>
    <div class="sr-actions"><button type="button" class="dbtn sr-test" data-bropen aria-expanded="${BR.open}">${BR.open ? "Close" : "Change what is saved"}</button>
      <span class="bc-msg ${BR.msg && BR.msg.bad ? "down" : ""}" role="status">${BR.msg ? esc(BR.msg.text) : ""}</span></div>
    ${editor}
  </article>`;
}

/* Paint into the holder the Data page keeps for it. A repaint keeps the field being typed in. */
export function brPaint(){
  const el = $("#bookrecord");
  if (!el) return;
  if (BR.data ? !BR.busy && Date.now() - BR.at > 30000 : !BR.err) brLoad();   // the numbers move while it runs
  const act = document.activeElement, f = act && act.dataset && act.tagName === "INPUT" ? act.dataset.brf : null, at = f ? act.selectionStart : null;
  if (!setHTML(el, brCard()) || !f) return;
  const again = el.querySelector(`[data-brf="${f}"]`);
  if (again){ again.focus(); again.setSelectionRange(at, at); }
}

async function brSend(body, done){
  BR.busy = true; BR.msg = null; brPaint();
  try { BR.data = (await post("/api/book-record", body)).book_record; BR.msg = {text: done}; BR.open = false; }
  catch (e){ BR.msg = {text: `Not saved: ${e.message}`, bad: true}; }
  BR.busy = false; brPaint();
}

/* ── events ── */
document.addEventListener("click", ev => {
  const t = ev.target.closest && ev.target.closest("#bookrecord button");
  if (!t) return;
  if (t.dataset.brretry !== undefined){ BR.err = null; brPaint(); return; }
  if (!BR.data) return;
  if (t.dataset.brtoggle !== undefined){ brSend({on: !BR.data.on}, BR.data.on ? "Switched off." : "Switched on."); return; }
  if (t.dataset.bropen !== undefined){ BR.open = !BR.open; BR.msg = null; if (BR.open) brResetEdit(); brPaint(); return; }
  if (t.dataset.brnamed !== undefined){ BR.edit.named = t.dataset.brnamed === "1"; brPaint(); return; }
  if (t.dataset.brsave !== undefined){
    const e = BR.edit;
    brSend({markets: e.named ? e.markets.split(/[\s,]+/).filter(Boolean) : null, every_minutes: Number(e.every), size_cap_mb: Number(e.cap)}, "Saved.");
  }
});
document.addEventListener("input", ev => {
  const f = ev.target.closest && ev.target.closest("#bookrecord [data-brf]");
  if (f && BR.edit){ BR.edit[f.dataset.brf] = f.value; brPaint(); }
});
