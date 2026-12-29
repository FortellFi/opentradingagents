/** Market alerts ("tell me when"): the card on Settings -> Alerts and its add dialog
 *  (dashboard/market_alerts.py). A watch never trades: it tells you when a price reaches a level,
 *  or moves by a percent within a time. Everything the server sends is escaped here. */
import {$, esc, friendlyError, PART_SEP, setHTML} from "./util.js";
import {post, TOKEN} from "./app.js";
import {S, fmtFeedTime, hereOnly, itip} from "./state.js";

const KINDS = [["above", "goes to or above"], ["below", "goes to or below"],
               ["up", "goes up by"], ["down", "goes down by"]];
const WINDOWS = [["1h", "1 hour"], ["6h", "6 hours"], ["12h", "12 hours"], ["1d", "1 day"], ["3d", "3 days"], ["7d", "7 days"]];
export const MA = {open: false, form: null, busy: {}, err: "", saving: false, confirm: false, msg: "",
                   price: {key: "", money: "", says: "", loading: false}};

function status(){ return (S.data && S.data.trading && S.data.trading.market_alerts) || null; }
function channels(){ return ((S.data && S.data.trading && S.data.trading.alerts) || {}).channels || []; }
function keep(res){ if (res && Array.isArray(res.alerts) && S.data && S.data.trading) S.data.trading.market_alerts = res; }
const t = ts => ts ? esc(fmtFeedTime(ts * 1000)) : "never";
const kv = (k, v, cls) => `<div class="pl-kv"><span class="pl-k">${k}</span><span class="pl-v ${cls || ""}">${v}</span></div>`;
const g = x => { const f = Number(x); if (!isFinite(f)) return ""; const s = f.toFixed(4).replace(/\.?0+$/, ""); return s || "0"; };
const cap = s => String(s || "").replace(/^./, c => c.toUpperCase());

function windowWords(sec){
  sec = Number(sec) || 0;
  if (sec % 86400 === 0){ const n = sec / 86400; return `${n} day${n === 1 ? "" : "s"}`; }
  if (sec % 3600 === 0){ const n = sec / 3600; return `${n} hour${n === 1 ? "" : "s"}`; }
  return `${Math.round(sec / 60)} minutes`;
}

// A price in words: a dollar market shows "$772.00" / "$64,000"; a non-dollar market the plain
// number. The server sends the same form for levels and the last price; this is the fallback.
const _NON_USD = ["EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "CNY", "KRW", "INR", "BRL"];
export function maMoney(symbol, x){
  const f = Number(x); if (!isFinite(f)) return "";
  const u = String(symbol || "").toUpperCase();
  if (_NON_USD.some(q => u.endsWith(q) && !u.endsWith("USD"))) return g(f);
  const a = Math.abs(f);
  if (a >= 1000) return "$" + f.toLocaleString("en-US", {maximumFractionDigits: 0});
  if (a >= 1) return "$" + f.toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  return "$" + g(f);
}
const lvlMoney = a => a.level_money || maMoney(a.market, a.level);

// Shared with the alerts bell, so a fired watch reads the same in the notice as on the card.
export function maFiredTitle(a){
  if (a.kind === "above" || a.kind === "below") return `${a.market} reached ${lvlMoney(a)}`;
  return `${a.market} moved ${a.kind} ${g(a.percent)}%`;
}
export function maFiredBody(a){
  const p = isFinite(Number(a.last_fired_price)) ? maMoney(a.market, a.last_fired_price) : (a.last_price_money || "");
  if (a.kind === "above") return `${a.market} touched ${p}, at or above ${lvlMoney(a)}.`;
  if (a.kind === "below") return `${a.market} touched ${p}, at or below ${lvlMoney(a)}.`;
  return `${a.market} moved ${a.kind} ${g(a.percent)}% within ${windowWords(a.window_sec)}, now ${p}.`;
}

function stateTag(a){
  if (a.status === "armed") return a.error ? ["bad", "Problem"] : ["", "Watching"];
  if (a.status === "done") return ["good", "Told"];
  if (a.status === "expired") return ["", "Ended"];
  return ["bad", "Problem"];
}

// The second line of a row: the price now and, for a level, how far there is to go in money and
// percent. For a move the "now" is enough; the detail lives in the hover. The pieces are numbers
// turned to text here (safe), so the PART_SEP separator is kept as markup, not escaped.
const pc = x => { const f = Number(x); return isFinite(f) ? String(Math.round(f * 100) / 100) : ""; };
function subLine(a){
  if (a.last_price == null || !isFinite(Number(a.last_price))) return a.status === "armed" ? "price not read yet" : "";
  const now = `Now ${a.last_price_money || maMoney(a.market, a.last_price)}`;
  if (a.status !== "armed") return now;
  if (a.kind === "above" || a.kind === "below"){
    const p = Number(a.last_price), lvl = Number(a.level), gap = Math.abs(p - lvl);
    const pct = lvl ? Math.abs(p - lvl) / lvl * 100 : 0;
    return `${now}${PART_SEP}${maMoney(a.market, gap)} (${pc(pct)}%) to go`;
  }
  return now;
}

function rowHover(a){
  const bits = [a.source ? `Source: ${a.source}` : "",
                a.repeat ? `Each time, quiet ${windowWords(a.quiet_sec)}` : "Tells once, then done",
                a.until ? `Ends ${fmtFeedTime(a.until * 1000)}` : "",
                a.fired_count ? `Told ${fmtFeedTime((a.fired_at || 0) * 1000)}${a.fired_count > 1 ? `, ${a.fired_count} times` : ""}` : ""];
  return bits.filter(Boolean).join("\n");
}

function rowHTML(a){
  const st = stateTag(a), busy = MA.busy[a.id];
  // The last-look time is shown only when something was off (asleep, stale or a closed market);
  // on a normal round it is noise.
  const late = a.note && a.last_check_at ? `${PART_SEP}last look ${t(a.last_check_at)}` : "";
  const sendErr = a.send_error ? `${PART_SEP}away message did not send` : "";
  return `<div class="ma-row${a.status === "armed" ? "" : " off"}" title="${esc(rowHover(a))}">
    <div class="ma-row-main">
      <span class="ma-sentence"><b>${esc(a.sentence || a.market)}</b></span>
      <span class="dtag ${st[0]}">${st[1]}</span>
      <button class="iconbtn ma-x" data-ma="remove" data-id="${esc(a.id)}" aria-label="Remove this watch" title="Remove" ${busy ? "disabled" : ""}>${busy === "remove" ? "…" : "×"}</button>
    </div>
    <div class="ma-row-sub">${subLine(a)}${late}${sendErr}</div>
    ${a.note ? `<p class="ma-note dnote">${esc(cap(a.note))}.</p>` : ""}
    ${a.error ? `<p class="pf-err" role="alert">${esc(a.error)}</p>` : ""}</div>`;
}

function footHTML(list){
  const cs = channels();
  const chRows = cs.length
    ? cs.map(c => `<div class="ma-chn"><button type="button" class="pswitch" role="switch" aria-label="Also tell ${esc(c.name)}" aria-checked="${!!c.market}" data-ma="chan" data-name="${esc(c.name)}" ${MA.busy["chn:" + c.name] ? "disabled" : ""}><span class="psw-dot"></span></button>
        <span class="ma-chn-n">${esc(c.name)}</span><span class="pf-off">${c.market ? "on" : "off"}${c.on ? "" : `${PART_SEP}channel off`}</span></div>`).join("")
    : `<p class="dnote ma-chn-none">You get a notice on the dashboard when it happens. To also get it on your phone, add an away channel above, then turn its "tell me when" on here.</p>`;
  const clear = list.some(x => x.status !== "armed")
    ? `<button class="dbtn" data-ma="clear">Clear the done ones</button>` : "";
  return `<div class="ma-foot">
      ${cs.length ? `<p class="dnote">You always get a notice on the dashboard. Also tell these away channels:</p>` : ""}
      <div class="ma-chns">${chRows}</div>
      ${clear ? `<div class="vc-acts ma-clear">${clear}</div>` : ""}</div>`;
}

export function marketCardHTML(a){
  a = a || {alerts: [], armed: 0, max: 50};
  const list = a.alerts || [], armed = a.armed || 0;
  const tip = "A watch only watches a price and tells you.\nIt never places an order and needs no strategy.\nPrices come from a public source, never your exchange key.\nIt watches only while the dashboard runs on this computer.";
  const note = list.length ? `${armed} watching${list.length > armed ? `${PART_SEP}${list.length - armed} done` : ""}` : "none yet";
  const full = armed >= (a.max || 50);
  const body = list.length
    ? `<div class="ma-rows">${list.map(rowHTML).join("")}</div>${footHTML(list)}`
    : `<div class="ma-foot ma-empty"><p class="dnote">No watch yet. Tell your agent something like "tell me when SPY hits $800" or "tell me if BTC drops 5% in a day".</p>
        <p class="dnote">A watch only tells you. It never trades.</p></div>${footHTML(list)}`;
  return `<div class="dcard" id="market-card">${hereOnly(`<div class="dhead"><h2>Market alerts${itip(tip)}</h2><span class="dnote">${note}</span>
      <button class="dbtn" data-ma="add" ${full ? "disabled title=\"the most watches are set\"" : ""}>Add</button></div>
    ${body}${MA.err ? `<p class="pf-err ma-err" role="alert">${esc(MA.err)}</p>` : ""}`)}</div>`;
}

// ── the add dialog: one sentence, with the market's price shown live, and the rest tucked away ──

function priceNote(){
  const p = MA.price;
  if (S.remote) return `<p class="ma-price dnote">The live price preview is off over a remote link.</p>`;
  if (!(MA.form && MA.form.market.trim())) return `<p class="ma-price dnote">Type a market to see its price now.</p>`;
  if (p.loading) return `<p class="ma-price dnote">Reading the price now…</p>`;
  if (p.says) return `<p class="ma-price dnote warn">${esc(p.says)}</p>`;
  if (p.money) return `<p class="ma-price dnote"><b>${esc(MA.form.market.trim())}</b> is ${esc(p.money)} now.</p>`;
  return `<p class="ma-price dnote">&nbsp;</p>`;
}

function sentenceHTML(){
  const f = MA.form, isMove = f.kind === "up" || f.kind === "down";
  const kindSel = `<select class="in ma-kindsel" id="ma-kind" data-maf="kind" aria-label="What to watch for">${
    KINDS.map(([k, label]) => `<option value="${k}"${f.kind === k ? " selected" : ""}>${esc(label)}</option>`).join("")}</select>`;
  const value = isMove
    ? `<input class="in ma-num" id="ma-pct" data-maf="percent" type="number" min="0" step="0.1" inputmode="decimal" placeholder="5" aria-label="percent"><span class="ma-word">% within</span>
       <select class="in ma-winsel" id="ma-win" data-maf="window" aria-label="Time window">${WINDOWS.map(([k, l]) => `<option value="${k}"${f.window === k ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>`
    : `<span class="ma-word">$</span><input class="in ma-num" id="ma-level" data-maf="level" type="number" min="0" step="any" inputmode="decimal" placeholder="800" aria-label="price">`;
  return `<p class="ma-sent"><span class="ma-word">Tell me when</span>
      <input class="in ma-mkt" id="ma-mkt" data-maf="market" maxlength="32" placeholder="SPY" autocomplete="off" spellcheck="false" aria-label="Market">
      ${kindSel} ${value}</p>`;
}

function modalHTML(){
  const f = MA.form;
  const adv = `<div class="cxrow"><label for="ma-rep"><input id="ma-rep" data-maf="repeat" type="checkbox"${f.repeat ? " checked" : ""}> Tell me each time, not once</label></div>
    ${f.repeat ? `<div class="cxrow"><label for="ma-quiet">Quiet for</label><input class="in" id="ma-quiet" data-maf="quiet" placeholder="1h" style="max-width:120px"><span class="pf-off">between messages, e.g. 2h</span></div>` : ""}
    <div class="cxrow"><label for="ma-until">End date</label><input class="in" id="ma-until" data-maf="until" type="date" style="max-width:180px"><span class="pf-off">optional</span></div>
    <div class="cxrow"><label for="ma-src">Price source</label><input class="in" id="ma-src" data-maf="source" placeholder="phoenix" autocomplete="off" spellcheck="false" style="max-width:160px"><span class="pf-off">public, optional</span></div>`;
  return `<div class="cxwrap" data-ma="bg"><div class="cx ma-cx" role="dialog" aria-modal="true" aria-labelledby="ma-ttl">
    <div class="cxhead"><h3 id="ma-ttl">Tell me when</h3><span class="dnote">A watch only tells you. It never trades.</span>
      <button class="iconbtn" data-ma="close" aria-label="Close">×</button></div>
    <div class="ma-body">${sentenceHTML()}
    ${priceNote()}
    <details class="ma-more"${f._more ? " open" : ""}><summary data-ma="more">More options</summary><div class="ma-adv">${adv}</div></details>
    ${MA.confirm ? `<p class="cxsay warn" role="status">${esc(MA.msg)}</p>` : ""}</div>
    <div class="cxfoot"><span class="msg">${MA.err ? `<span class="bad">${esc(MA.err)}</span>` : "Nothing is watched until you save."}</span>
      <span class="right"><button class="dbtn" data-ma="close">Cancel</button>
        <button class="dbtn primary" data-ma="save" ${MA.saving ? "disabled" : ""}>${MA.saving ? "Checking…" : MA.confirm ? "Add anyway" : "Save"}</button></span></div>
  </div></div>`;
}

export function paintMarket(){
  const el = document.getElementById("set-market");
  if (el) setHTML(el, marketCardHTML(status()));
  const m = $("#mamodal"); if (!m) return;
  const fresh = setHTML(m, MA.open ? modalHTML() : "");
  if (MA.open){
    document.body.classList.add("cx-open");
    m.querySelectorAll("[data-maf]").forEach(i => {   // typed values live in MA.form, not the HTML
      const k = i.dataset.maf; if (i.type === "checkbox" || i.tagName === "SELECT") return;
      const v = String(MA.form[k] ?? ""); if (i.value !== v) i.value = v;
    });
    if (fresh){ const first = m.querySelector("[data-maf=market]"); if (first) first.focus(); }
  } else if (!($("#awmodal") || {}).innerHTML && !($("#cxmodal") || {}).innerHTML) document.body.classList.remove("cx-open");
}

function openForm(){
  MA.open = true; MA.err = ""; MA.saving = false; MA.confirm = false; MA.msg = "";
  MA.price = {key: "", money: "", says: "", loading: false};
  MA.form = {market: "", kind: "above", level: "", percent: "", window: "1d", repeat: false, quiet: "1h", until: "", source: "", _more: false};
  paintMarket();
}
function closeForm(){ MA.open = false; MA.form = null; MA.err = ""; MA.confirm = false; MA.msg = ""; paintMarket(); }

// ── live current price while typing, debounced, one read at a time; stale answers are dropped ──
let priceTimer = null;
function schedulePrice(){
  if (priceTimer) clearTimeout(priceTimer);
  const f = MA.form; if (!f) return;
  if (S.remote) return;   // a remote viewer must not drive price reads on this computer
  const mkt = f.market.trim();
  if (!mkt){ MA.price = {key: "", money: "", says: "", loading: false}; return; }
  const key = `${mkt}|${f.source.trim()}`;
  priceTimer = setTimeout(() => fetchPrice(key, mkt, f.source.trim()), 400);
  MA.price = {key, money: "", says: "", loading: true};
}
async function fetchPrice(key, market, source){
  try {
    const u = `/api/market-alerts/price?market=${encodeURIComponent(market)}${source ? `&source=${encodeURIComponent(source)}` : ""}`;
    const r = await fetch(u, {cache: "no-store", headers: {"X-Opentradingagents-Token": TOKEN}});
    const j = await r.json().catch(() => ({}));
    if (!MA.open || MA.price.key !== key) return;   // the user moved on: ignore this answer
    MA.price = j.ok ? {key, money: j.money || "", says: "", loading: false}
                    : {key, money: "", says: j.says || "That market could not be read.", loading: false};
  } catch (e){
    if (MA.open && MA.price.key === key) MA.price = {key, money: "", says: "The price could not be read.", loading: false};
  }
  paintMarket();
}

function bodyOut(){
  const f = MA.form, isMove = f.kind === "up" || f.kind === "down";
  const b = {market: f.market.trim(), kind: f.kind, repeat: !!f.repeat};
  if (isMove){ b.percent = f.percent; b.window = f.window; } else { b.level = f.level; }
  if (f.repeat && f.quiet.trim()) b.quiet = f.quiet.trim();
  if (f.until) b.until = f.until;
  if (f.source.trim()) b.source = f.source.trim();
  return b;
}
async function save(){
  const f = MA.form; if (!f) return;
  MA.saving = true; MA.err = ""; paintMarket();
  try {
    const b = bodyOut(); if (MA.confirm) b.confirm = true;
    const res = await post("/api/market-alerts/add", b);
    if (res.needs_confirm){ MA.confirm = true; MA.msg = res.says || "This is already true now."; MA.saving = false; paintMarket(); return; }
    keep(res); closeForm();
  } catch (e){ MA.err = friendlyError(e.message); MA.saving = false; paintMarket(); }
}
async function act(id, busy, path, bd){
  MA.busy[id] = busy; MA.err = ""; paintMarket();
  try { const res = await post(path, bd); keep(res); }
  catch (e){ MA.err = friendlyError(e.message); }
  finally { MA.busy[id] = null; paintMarket(); }
}

document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-ma]"); if (!b) return;
  const a = b.dataset.ma;
  if (a === "bg" && e.target !== b) return;
  if (a === "add") openForm();
  else if (a === "close" || a === "bg") closeForm();
  else if (a === "more"){ if (MA.form) MA.form._more = !MA.form._more; }   // let <details> toggle itself
  else if (a === "save") save();
  else if (a === "remove") act(b.dataset.id, "remove", "/api/market-alerts/remove", {id: b.dataset.id});
  else if (a === "clear") act("_clear", "clear", "/api/market-alerts/clear", {});
  else if (a === "chan"){ const n = b.dataset.name; act("chn:" + n, "chan", "/api/market-alerts/channel", {name: n, on: b.getAttribute("aria-checked") !== "true"}); }
});
document.addEventListener("change", e => {
  const i = e.target;
  if (!(i.dataset && i.dataset.maf && MA.form) || i.tagName !== "SELECT") return;
  MA.form[i.dataset.maf] = i.value; MA.confirm = false; paintMarket();
});
document.addEventListener("input", e => {
  const i = e.target;
  if (!(i.dataset && i.dataset.maf && MA.form)) return;
  const k = i.dataset.maf;
  if (i.type === "checkbox"){ MA.form[k] = i.checked; if (k === "repeat") paintMarket(); }
  else MA.form[k] = i.value;
  MA.confirm = false;
  if (k === "market" || k === "source") schedulePrice();
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && MA.open) closeForm(); });
