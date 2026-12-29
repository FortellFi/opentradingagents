/** No new trades around big news, a card on Your profile: hold new trades for some hours around the
 *  scheduled US releases on the event calendar (Data). Off by default. It also counts in backtests and
 *  on paper, so it is here and not beside the limits of a connected account.
 *
 *  Reads GET /api/event-pause and writes with POST /api/event-pause. Making it looser is the user's own
 *  step: the server takes it only from this page.
 *
 *  Names are prefixed `ep`/`EP` so the render harness, which inlines every module into one scope,
 *  sees no clash. */
import {$, esc, setHTML} from "./util.js";
import {getJSON, post} from "./app.js";
import {hereOnly, itip} from "./state.js";
import {ecDay} from "./eventcal.js";

export const EP = {data: null, err: null, loading: false, busy: false, msg: null, edit: null, at: 0};
const EP_KIND = {"us-cpi": "US consumer prices (CPI)", "us-jobs": "US jobs report", "us-fomc": "Fed rate decision (FOMC)"};
const EP_CLASS = {crypto: "Crypto", us_equity: "US stocks", etf: "ETFs", index: "Indices", commodity: "Commodities", fx: "FX"};
const epRule = () => EP.data && EP.data.event_pause;
const epWord = (map, k) => map[k] || String(k).replace(/[-_]+/g, " ");

export async function epLoad(){
  if (EP.loading) return;
  EP.loading = true;
  try {
    const was = JSON.stringify(epRule() || null);
    EP.data = await getJSON("/api/event-pause"); EP.err = null;
    // an unsaved choice is kept, unless the setting was changed elsewhere meanwhile
    if (!EP.edit || !epDirty() || JSON.stringify(epRule()) !== was) epReset();
  } catch (e){ EP.err = e.message; }
  EP.at = Date.now(); EP.loading = false;
  epPaint();
}
export function epReset(){
  const r = epRule();
  EP.edit = {on: r.on, kinds: [...r.kinds], before_hours: String(r.before_hours), after_hours: String(r.after_hours),
             classes: r.classes ? [...r.classes] : null};
}
const epKey = r => JSON.stringify([!!r.on, [...r.kinds].sort(), Number(r.before_hours), Number(r.after_hours), r.classes ? [...r.classes].sort() : null]);
export const epDirty = () => !!epRule().problem || epKey(EP.edit) !== epKey(epRule());
/* What is wrong with the numbers as typed, or "" when they can be saved. */
export function epWrong(){
  const e = EP.edit, max = (epRule().choices || {}).max_hours || 72;
  if (!e.on) return "";
  if (!e.kinds.length) return "Pick at least one release.";
  const hours = [e.before_hours, e.after_hours].map(x => String(x).trim() === "" ? NaN : Number(x));
  if (hours.some(x => !(x >= 0 && x <= max))) return `Each number of hours is from 0 to ${max}.`;
  return hours[0] + hours[1] > 0 ? "" : "0 hours before and 0 after would hold nothing.";
}

function epFields(){
  const e = EP.edit, ch = epRule().choices || {};
  const chip = (attr, v, label, on) => `<button type="button" class="ep-chip" ${attr}="${esc(v)}" aria-pressed="${on}">${esc(label)}</button>`;
  const num = (k, label) => `<input class="pf-num" type="text" inputmode="decimal" data-epf="${k}" value="${esc(e[k])}" aria-label="${label}">`;
  return `<div class="ep-fields">
    <div class="ep-lab">Around which releases</div>
    <div class="ep-chips">${(ch.kinds || []).map(k => chip("data-epkind", k, epWord(EP_KIND, k), e.kinds.includes(k))).join("")}</div>
    <div class="ep-lab">For how long</div>
    <div class="pf-line">From ${num("before_hours", "Hours before a release")} hours before to ${num("after_hours", "Hours after a release")} hours after.</div>
    <div class="ep-lab">On which markets</div>
    <div class="ep-chips">${chip("data-epclass", "", "Every market", !e.classes)}${(ch.classes || []).map(c =>
      chip("data-epclass", c, epWord(EP_CLASS, c), !!e.classes && e.classes.includes(c))).join("")}</div></div>
    <p class="dnote">Dates are known to ${esc(ecDay(epRule().known_to) || "no day")}. After that, or when they cannot be read, new trades are held until the dates are refreshed or this is changed here.</p>
    <p class="dnote">Not proven to help. Compare a strategy with and without it first:
      <code class="ep-cmd">opentradingagents backtest YOUR_STRATEGY --event-compare</code></p>`;
}

export function epCard(){
  const wrap = body => `<div class="dcard"><div class="profgrp">No new trades around big news</div>${body}</div>`;
  if (EP.err) return wrap(`<div class="profq"><p class="help down" role="alert">The setting could not be read: ${esc(EP.err)}</p>
    <button type="button" class="dbtn" data-epretry>Try again</button></div>`);
  if (!EP.data) return wrap(`<div class="dempty">Loading…</div>`);
  const r = epRule(), e = EP.edit, now = EP.data.now || {}, wrong = epWrong(), sug = r.suggested || {};
  const notes = [now.held_now ? now.says : "", ...(now.calendar_ends || []).map(w => w.says)].filter(Boolean);
  const opt = (v, label, note) => `<button type="button" class="opt" data-epon="${v}" aria-pressed="${e.on === (v === "1")}"><b>${label}</b><small>${note}</small></button>`;
  return wrap(`<div class="profq"><div class="qh"><h3>Should new trades wait when big US news is due?${itip(r.applies_to || "")}</h3></div>
    <p class="help">Prices can jump the moment US inflation, the jobs report or the Fed decision comes out. This opens no new trade for some hours around them, in backtests, on paper and live. Open trades, stops, targets and exits are never touched.</p>
    ${r.problem ? `<p class="help down" role="alert">${esc(r.problem)}.</p>` : ""}
    ${notes.map(n => `<p class="ec-note" role="status">${esc(n)}</p>`).join("")}
    ${hereOnly(`<div class="opts">${opt("0", "Off", "New trades open as usual, also around big news.")}
      ${opt("1", "On", `Suggested: from ${esc(sug.before_hours)} hours before to ${esc(sug.after_hours)} hour${sug.after_hours === 1 ? "" : "s"} after.`)}</div>
    ${e.on ? epFields() : ""}
    <div class="ep-act"><button type="button" class="dbtn" data-epsave ${EP.busy || wrong || !epDirty() ? "disabled" : ""}>${EP.busy ? "Saving…" : "Save"}</button>
      <span class="dnote ${wrong || (EP.msg && EP.msg.bad) ? "down" : ""}" role="status">${esc(wrong || (EP.msg ? EP.msg.text : ""))}</span>
      <a class="link ep-cal" data-view="data" role="button" tabindex="0">See the event calendar</a></div>`)}</div>`);
}

/* Paint into the holder Your profile keeps for it. A repaint keeps the field being typed in. */
export function epPaint(){
  const el = $("#eventpause");
  if (!el) return;
  if (!EP.busy && !EP.loading && Date.now() - EP.at > 30000) epLoad();
  const act = document.activeElement, f = act && el.contains(act) && act.dataset ? act.dataset.epf : null, at = f ? act.selectionStart : null;
  if (!setHTML(el, epCard()) || !f) return;
  const again = el.querySelector(`[data-epf="${f}"]`);
  if (again){ again.focus(); again.setSelectionRange(at, at); }
}

/* What is sent. Switched off, the rest stays as it is saved: only "on" is sent. */
export function epBody(){
  const e = EP.edit;
  return e.on ? {on: true, kinds: e.kinds, before_hours: Number(e.before_hours), after_hours: Number(e.after_hours), classes: e.classes || "all"}
    : {on: false};
}
async function epSave(){
  EP.busy = true; EP.msg = null; epPaint();
  try {
    EP.data = {...EP.data, ...await post("/api/event-pause", epBody())};
    epReset(); EP.msg = {text: "Saved. It counts from the next new trade."};
  } catch (e){ EP.msg = {text: `Not saved: ${e.message}`, bad: true}; }
  EP.busy = false; epPaint();
}
const epFlip = (list, v) => list.includes(v) ? list.filter(x => x !== v) : [...list, v];

/* ── events ── */
document.addEventListener("click", ev => {
  const t = ev.target.closest && ev.target.closest("#eventpause button");
  if (!t) return;
  if (t.dataset.epretry !== undefined) return void epLoad();
  if (!EP.edit) return;
  if (t.dataset.epsave !== undefined) return void epSave();
  if (t.dataset.epon) EP.edit.on = t.dataset.epon === "1";
  else if (t.dataset.epkind) EP.edit.kinds = epFlip(EP.edit.kinds, t.dataset.epkind);
  else if (t.dataset.epclass !== undefined){
    const c = t.dataset.epclass ? epFlip(EP.edit.classes || [], t.dataset.epclass) : [];
    EP.edit.classes = c.length ? c : null;   // none picked means every market
  } else return;
  EP.msg = null; epPaint();
});
document.addEventListener("input", ev => {
  const f = ev.target.closest && ev.target.closest("#eventpause [data-epf]");
  if (!f || !EP.edit) return;
  EP.edit[f.dataset.epf] = f.value; EP.msg = null; epPaint();
});
