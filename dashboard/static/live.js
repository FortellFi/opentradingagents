/** The event stream in, and what each event changes. */
import {isNum} from "./util.js";
import {alertSignal} from "./alerts.js";
import {paintClock, paintLive, tradeSig} from "./feed.js";
import {S, active, byId, idOf, render, sigKey, sigLog} from "./state.js";
import {T, onApproval, onPositions, onTrade} from "./trading.js";

/* ── data in ────────────────────────────── */
export function applyState(d){
  if (!d || typeof d !== "object") return;
  // ticks may be newer than a state snapshot: keep the freshest price per id
  const old = new Map(active().map(a => [a.id, a]));
  for (const a of d.active || []){
    const o = old.get(a.id);
    if (o && isNum(o.price_ts) && (!isNum(a.price_ts) || o.price_ts > a.price_ts)){ a.price = o.price; a.price_ts = o.price_ts; if (o.candle && a.candle && o.candle.open_ts === a.candle.open_ts) a.candle = o.candle; }
  }
  S.data = d; S.lastMsg = Date.now();
  if (isNum(d.server_time)) S.offset = d.server_time * 1000 - Date.now();
  if (Math.abs(S.offset) < 1500) S.offset = 0;   // second-resolution server clock: ignore rounding noise
  render();
}
export async function loadState(){
  try { const r = await fetch("/api/state", {cache: "no-store"}); if (r.ok) applyState(await r.json()); } catch (e){ /* SSE status shows the outage */ }
}
export function onTick(t){
  const it = byId(t.id); if (!it) return;
  const prev = it.price;
  it.price = t.price; it.price_ts = t.price_ts; if (t.candle) it.candle = t.candle;
  S.lastMsg = Date.now();
  // ticks carry the simulated position too: a fill at the candle open arrives here first
  let structural = false;
  if ("open_trade" in t){ structural = tradeSig(it.open_trade) !== tradeSig(t.open_trade); it.open_trade = t.open_trade || null; }
  for (const k of ["pending", "last_exit"]) if (k in t){ structural = structural || JSON.stringify(it[k] || null) !== JSON.stringify(t[k] || null); it[k] = t[k] || null; }
  paintLive(t.id, prev);
  if (structural) render();
}
export function onSignal(s){
  if (!S.data || !s) return;
  const key = sigKey(s);
  if (!sigLog().some(x => sigKey(x) === key)) S.data.signal_log = [s, ...sigLog()];
  S.flash.set(key, Date.now() + 1600); S.flashId.set(idOf(s.strategy, s.symbol), Date.now() + 1600); S.lastMsg = Date.now();
  alertSignal(s);
  // entries on a filtered, trading strategy are reviewed for a few seconds before anything else happens
  const it = byId(idOf(s.strategy, s.symbol)), tr = (it && it.trade) || {};
  if ((s.action === "long" || s.action === "short") && tr.ai_filter && tr.connection && tr.mode && tr.mode !== "off"){
    T.reviewing[it.id] = Date.now() + 30000; setTimeout(render, 30200);
  }
  render();
}
export function connect(){
  const es = new EventSource("/api/events");
  const J = f => e => { try { f(JSON.parse(e.data)); } catch (err){ /* ignore malformed frame */ } };
  es.onopen = () => { S.sse = true; paintClock(); };
  es.onerror = () => { S.sse = false; paintClock(); if (es.readyState === 2) setTimeout(connect, 3000); };
  es.addEventListener("state", J(applyState));
  es.addEventListener("tick", J(onTick));
  es.addEventListener("signal", J(onSignal));
  es.addEventListener("approval", J(onApproval));
  es.addEventListener("trade", J(onTrade));
  es.addEventListener("positions", J(onPositions));
  es.addEventListener("ws", J(w => { if (S.data){ S.data.ws = {...(S.data.ws || {}), ...w}; paintClock(); } }));
}
