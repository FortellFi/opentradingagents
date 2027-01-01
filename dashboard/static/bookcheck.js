/** The order book check, a card on Your profile: one setting that reads the order book just before a
 *  new entry is sent. Off (the default), Watch (never holds an entry back, writes down what it would
 *  do) and Block (refuses an entry the book cannot fill well). One plain dollar example from the
 *  user's own order size and risk, the limits behind "Change the limits", and the latest looks.
 *
 *  Reads GET /api/book-check and writes with POST /api/book-check. Making it looser is the user's own
 *  step: this page asks first, and the server takes it only from here.
 *
 *  Top-level names are prefixed `bc`/`BC` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {$, esc, setHTML} from "./util.js";
import {assetMark} from "./assetmark.js";
import {getJSON, post} from "./app.js";
import {S, fmtUsd, hereOnly, itip, remoteCan} from "./state.js";
import {askConfirm} from "./trading.js";

export const BC = {data: null, loading: false, err: null, busy: false, msg: null, edit: null, showLimits: false, at: 0};
const BC_MODES = [["off", "Off", "No order book is read. Orders go out as they do today."],
  ["watch", "Watch", "Never holds an entry back. Writes down what it would have done."],
  ["block", "Block", "Refuses an entry whose fill would cost too much."]];
const bcWord = m => (BC_MODES.find(x => x[0] === m) || ["", m])[1];
// fills with both an expected and a real cost needed before the card says whether they agree
const BC_ENOUGH = 6;
// the number fields as the user types them, and how each becomes the server's value
const BC_NUMS = ["max_cost_bps", "max_cost_share_of_risk", "max_cost_usd", "spread_multiple", "max_spread_bps",
  "min_depth_multiple", "timeout_s"];

export async function bcLoad(){
  if (BC.loading) return;
  BC.loading = true;
  try { BC.data = await getJSON("/api/book-check"); BC.at = Date.now(); BC.err = null; bcResetEdit(); }
  catch (e){ BC.err = e.message; }
  BC.loading = false;
  bcPaint();
}

export function bcResetEdit(){
  const st = BC.data && BC.data.book_check;
  if (!st) return;
  const e = {mode: st.mode, unreadable: st.unreadable, depth_band_bps: String(st.depth_band_bps)};
  for (const k of BC_NUMS) e[k] = st[k] == null ? "" : String(k === "max_cost_share_of_risk" ? +(st[k] * 100).toFixed(6) : st[k]);
  BC.edit = e;
}

/* The edited values as the server wants them. A blank fixed cap means none. */
export function bcValues(e){
  const out = {mode: e.mode, unreadable: e.unreadable, depth_band_bps: Number(e.depth_band_bps)};
  for (const k of BC_NUMS){
    const t = String(e[k]).trim(), n = t === "" ? NaN : Number(t);
    out[k] = k === "max_cost_usd" && t === "" ? null : k === "max_cost_share_of_risk" ? +(n / 100).toFixed(8) : n;
  }
  return out;
}
/* Only what was changed here is sent, so a change made elsewhere meanwhile stays. */
export const bcChange = (st, e) => Object.fromEntries(Object.entries(bcValues(e)).filter(([k, v]) => v !== st[k]));
const bcDirty = (st, e) => Object.keys(bcChange(st, e)).length > 0;

/* Whether the edit asks for less than the setting now: the page then asks first. The server decides
 * again by its own rule (book_check.loosening_reason). */
export function bcLooser(st, e){
  const v = bcValues(e), at = m => BC_MODES.findIndex(x => x[0] === m);
  if (at(v.mode) < at(st.mode)) return true;
  if (st.unreadable === "refuse" && v.unreadable === "allow") return true;
  if (st.max_cost_usd != null && (v.max_cost_usd == null || v.max_cost_usd > st.max_cost_usd)) return true;
  return ["max_cost_bps", "max_cost_share_of_risk", "spread_multiple", "max_spread_bps", "depth_band_bps"].some(k => v[k] > st[k])
    || v.min_depth_multiple < st.min_depth_multiple;
}

/* The dollar limit for one example order: the smaller of the share of the order, the share of its
 * risk and the fixed cap. The order is the user's usual one, else their largest allowed. */
function bcExample(mode, e){
  if (mode === "off") return "No order book is read before an entry.";
  const L = (S.data && S.data.trading && S.data.trading.limits) || {}, v = bcValues(e);
  const usual = Number(BC.data.usual_order_usd), order = usual > 0 ? usual : L.max_notional_usd, risk = L.max_risk_per_trade_usd;
  const verb = mode === "block" ? "refuses" : "records that it would refuse";
  const caps = [order > 0 ? order * v.max_cost_bps / 1e4 : NaN, risk > 0 ? risk * v.max_cost_share_of_risk : NaN, v.max_cost_usd]
    .filter(x => typeof x === "number" && isFinite(x));
  if (order > 0 && caps.length)
    return `On a ${fmtUsd(order)} order${risk > 0 ? ` risking ${fmtUsd(risk)}` : ""}, ${bcWord(mode)} ${verb} a fill that would cost over about ${fmtUsd(Math.min(...caps))}.`;
  return `${bcWord(mode)} ${verb} a fill costing over ${e.max_cost_bps} bps of the order or ${e.max_cost_share_of_risk}% of its risk, whichever is smaller.`;
}

/* Which connected venue has an order book, by the user's own connection names (the server reads the
 * flag from the adapter; no venue is named in this code). */
function bcVenues(){
  const v = BC.data.venues || [], names = has => v.filter(x => x.has_book === has).map(x => esc(x.name));
  if (!v.length) return "Connect a venue to use this. It works where the venue has a public order book.";
  const yes = names(true), no = names(false), parts = [];
  if (yes.length) parts.push(`<b>${yes.join(", ")}</b> ${yes.length > 1 ? "have" : "has"} an order book`);
  if (no.length) parts.push(`<b>${no.join(", ")}</b> ${no.length > 1 ? "have" : "has"} none, so the check changes nothing there`);
  return parts.join("; ") + ".";
}

function bcNum(label, key, unit, hint){
  return `<label class="bc-ll"><span>${esc(label)}${itip(hint)}</span>
    <span class="bc-num"><input type="text" inputmode="decimal" data-bcf="${key}" value="${esc(BC.edit[key])}" ${key === "max_cost_usd" ? 'placeholder="none"' : ""}><i>${esc(unit)}</i></span></label>`;
}
function bcLimits(){
  const e = BC.edit, bands = (BC.data.book_check.choices || {}).bands_bps || [10, 25, 50, 100, 200];
  const refuse = e.unreadable === "refuse";
  return `<div class="bc-limits">
    <div class="bc-flab">Cost of filling${itip("The smallest of these counts. The fixed dollar cap is off unless you set one.")}</div>
    <div class="bc-lrow">${bcNum("At most", "max_cost_bps", "bps of the order", "20 bps is four times the slippage a backtest charges on most venues.")}
      ${bcNum("Or", "max_cost_share_of_risk", "% of its risk", "A tenth of the risk makes the trade 10% worse at any size.")}
      ${bcNum("Never over", "max_cost_usd", "dollars", "An optional fixed cap on the cost of filling.")}</div>
    <div class="bc-flab">Spread and depth</div>
    <div class="bc-lrow">${bcNum("Spread at most", "spread_multiple", "x its usual width", "Counts once the market has 24 recorded snapshots (Data, Book snapshots).")}
      ${bcNum("And never over", "max_spread_bps", "bps", "Always holds, whatever is usual for the market.")}
      ${bcNum("Depth at least", "min_depth_multiple", "x the order", "How many times the order must rest close to the middle price.")}
      <label class="bc-ll"><span>Counted within${itip("How far from the middle price resting dollars count.")}</span>
        <span class="bc-num"><select data-bcband>${bands.map(b => `<option value="${b}" ${String(b) === e.depth_band_bps ? "selected" : ""}>${b / 100}% of the middle</option>`).join("")}</select></span></label></div>
    <div class="bc-flab">Reading the book</div>
    <div class="bc-lrow">${bcNum("Give up after", "timeout_s", "seconds", "How long one read of the book may take.")}</div>
    ${e.mode === "block" ? `<div class="bc-flab">If the book cannot be read</div>
    <div class="opts">
      <button type="button" class="opt" data-bcunread="refuse" aria-pressed="${refuse}"><b>Refuse the entry</b><small>While the venue's data is down, nothing new opens there. Exits still go through.</small></button>
      <button type="button" class="opt" data-bcunread="allow" aria-pressed="${!refuse}"><b>Let it through</b><small>The entry goes out unchecked, and its record says so.</small></button></div>` : ""}
  </div>`;
}

const bcCents = x => fmtUsd(x, Math.abs(x) < 0.1 ? 3 : 2);   // small orders cost parts of a cent
/* The latest looks, newest first: what it expected to pay, what the fill really cost, the outcome. */
export function bcRows(){
  const row = (r, refused) => { const d = r.book_check || {};
    return {at: Number(r.at) || 0, market: d.market || r.symbol, exp: d.expected_cost_usd, real: refused ? null : d.real_cost_usd,
      state: refused ? "refused" : d.unreadable ? "unread" : d.would === "refuse" ? "would" : "ok"}; };
  return (BC.data.refused_recently || []).map(r => row(r, true)).concat((BC.data.checked_recently || []).map(r => row(r, false)))
    .sort((a, b) => b.at - a.at);
}
function bcTable(){
  const all = bcRows(), rows = all.slice(0, 8);
  const word = {refused: ["refused", "down"], would: ["would refuse", "warn"], ok: ["fine", "up"], unread: ["not checked", "mut"]};
  const cost = (x, none) => typeof x === "number" ? bcCents(x) : `<span class="mut">${none}</span>`;
  const head = `<div class="bc-flab">What it found${itip("From this computer's journal. A cost under zero is a fill better than the middle price.")}</div>`;
  if (!rows.length) return `<div class="bc-found">${head}<p class="dnote">No entry checked yet.</p></div>`;
  const both = all.filter(r => typeof r.exp === "number" && typeof r.real === "number");
  let agree = "";
  if (both.length >= BC_ENOUGH){
    const mid = k => { const s = both.map(r => r[k]).sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
    agree = `<p class="dnote">Over ${both.length} fills, the middle real cost was ${bcCents(mid("real"))} against ${bcCents(mid("exp"))} expected.</p>`;
  }
  return `<div class="bc-found">${head}
    <table class="bc-tab"><thead><tr><th>Market</th><th class="num">Expected</th><th class="num">Real fill</th><th>Outcome</th></tr></thead><tbody>${rows.map(r => `<tr>
      <td><b>${assetMark(r.market || "")}${esc(r.market || "")}</b></td><td class="num">${cost(r.exp, "not read")}</td><td class="num">${cost(r.real, r.state === "refused" ? "not sent" : "not known")}</td>
      <td><span class="${word[r.state][1]}">${word[r.state][0]}</span></td></tr>`).join("")}</tbody></table>${agree}</div>`;
}

export function bcCard(){
  const wrap = body => `<div class="dcard"><div class="profgrp">Order book check</div>${body}</div>`;
  if (BC.err) return wrap(`<div class="profq"><p class="help down" role="alert">The setting could not be read: ${esc(BC.err)}</p>
    <button type="button" class="dbtn" data-bcretry>Try again</button></div>`);
  if (!BC.data) return wrap(`<div class="dempty">Loading…</div>`);
  const st = BC.data.book_check, e = BC.edit, on = e.mode !== "off", dirty = bcDirty(st, e);
  return wrap(`<div class="profq"><div class="qh"><h3>Should a new entry be checked against the order book first?${itip(st.applies_to || "New entries only. Never an exit, a stop, a target or a close.")}</h3></div>
    <p class="help">On a thin market an order can pay far more than the price you see. Just before an entry goes out, this reads the book and works out what filling it would really cost.</p>
    ${st.problem ? `<p class="help down" role="alert">${esc(st.problem)}.</p>` : ""}
    ${hereOnly(`<div class="opts">${BC_MODES.map(([v, label, note]) => `
      <button type="button" class="opt" data-bcmode="${v}" aria-pressed="${e.mode === v}"><b>${label}</b><small>${note}</small></button>`).join("")}</div>
    ${on ? `<p class="bc-ex" data-bcex>${esc(bcExample(e.mode, e))}</p>
    <button type="button" class="link" data-bclimits data-look aria-expanded="${BC.showLimits}">${BC.showLimits ? "Hide the limits" : remoteCan("here") ? "Change the limits" : "See the limits"}</button>
    ${BC.showLimits ? bcLimits() : ""}` : ""}
    <p class="dnote">${bcVenues()}${on ? " Backtests cannot apply this check: past order books are not known." : ""}</p>
    <div class="bc-act"><button type="button" class="dbtn" data-bcsave ${BC.busy || !dirty ? "disabled" : ""}>${BC.busy ? "Saving…" : "Save"}</button>
      <span class="bc-msg ${BC.msg && BC.msg.bad ? "down" : ""}" role="status">${BC.msg ? esc(BC.msg.text) : ""}</span></div>`)}
    ${bcTable()}</div>`);
}

/* Paint into the holder Your profile keeps for it. A repaint keeps the field being typed in. */
export function bcPaint(){
  const el = $("#bookcheck");
  if (!el) return;
  // read again now and then, for a look or a change made elsewhere; never over an unsaved edit
  if (BC.data ? !BC.busy && Date.now() - BC.at > 30000 && !bcDirty(BC.data.book_check, BC.edit) : !BC.err) bcLoad();
  const act = document.activeElement, f = act && act.dataset && act.dataset.bcf, at = f ? act.selectionStart : null;
  if (!setHTML(el, bcCard()) || !f) return;
  const again = el.querySelector(`[data-bcf="${f}"]`);
  if (again){ again.focus(); again.setSelectionRange(at, at); }
}

async function bcSave(){
  BC.busy = true; BC.msg = null; bcPaint();
  try {
    await post("/api/book-check", bcChange(BC.data.book_check, BC.edit));
    BC.msg = {text: "Saved. It counts from the next entry."};
    BC.busy = false;
    await bcLoad();
  } catch (e){ BC.busy = false; BC.msg = {text: `Not saved: ${e.message}`, bad: true}; bcPaint(); }
}
function bcAskSave(){
  if (!bcLooser(BC.data.book_check, BC.edit)) return bcSave();
  askConfirm({title: "Check entries less strictly?", ok: "Save it", onOk: bcSave,
    body: `<p>From the next entry on, an order can go out that the setting now would have refused or written down.</p>`});
}

/* ── events ── */
document.addEventListener("click", ev => {
  const t = ev.target.closest && ev.target.closest("#bookcheck button");
  if (!t) return;
  if (t.dataset.bcretry !== undefined){ BC.err = null; bcPaint(); return; }
  if (!BC.edit) return;
  if (t.dataset.bcsave !== undefined){ bcAskSave(); return; }
  if (t.dataset.bcmode) BC.edit.mode = t.dataset.bcmode;
  else if (t.dataset.bcunread) BC.edit.unreadable = t.dataset.bcunread;
  else if (t.dataset.bclimits !== undefined) BC.showLimits = !BC.showLimits;
  else return;
  BC.msg = null; bcPaint();
});
document.addEventListener("input", ev => {
  const f = ev.target.closest && ev.target.closest("#bookcheck [data-bcf], #bookcheck [data-bcband]");
  if (!f || !BC.edit) return;
  if (f.dataset.bcf) BC.edit[f.dataset.bcf] = f.value; else BC.edit.depth_band_bps = f.value;
  BC.msg = null; bcPaint();
});
