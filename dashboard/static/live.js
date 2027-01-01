/** The event stream in, and what each event changes. */
import {isNum} from "./util.js";
import {alertSignal, marketOnState} from "./alerts.js";
import {paintClock, paintLive, tradeSig} from "./feed.js";
import {S, active, byId, idOf, render, sigKey, sigLog} from "./state.js";
import {T, onApproval, onPositions, onTrade} from "./trading.js";
import {newsOnState} from "./newscheck.js";
import {motionPing} from "./motion.js";
import {aiOnEvent} from "./autoideas.js";
import {acOnState} from "./chat.js";

/* ── data in ────────────────────────────── */
export function applyState(d){
  if (!d || typeof d !== "object") return;
  // the last state of a busy computer, with its age: shown as old, and never over a newer one
  const behind = isNum(d.behind_s) ? d.behind_s : 0;
  if (behind && S.data && isNum(S.data.server_time) && S.data.server_time > d.server_time) return;
  S.behind = behind;
  // ticks may be newer than a state snapshot: keep the freshest price per id
  const old = new Map(active().map(a => [a.id, a]));
  for (const a of d.active || []){
    const o = old.get(a.id);
    if (o && isNum(o.price_ts) && (!isNum(a.price_ts) || o.price_ts > a.price_ts)){ a.price = o.price; a.price_ts = o.price_ts; if (o.candle && a.candle && o.candle.open_ts === a.candle.open_ts) a.candle = o.candle; }
  }
  if (d.remote) S.remote = d.remote;   // rights in force now: a change shows within one poll
  S.data = d; S.lastMsg = Date.now() - behind * 1000;
  if (isNum(d.server_time)) S.offset = (d.server_time + behind) * 1000 - Date.now();
  if (Math.abs(S.offset) < 1500) S.offset = 0;   // second-resolution server clock: ignore rounding noise
  checkUiBuild(d.ui_build);
  render();
  acOnState(d);     // the "Ask your agent" button follows the small chat field in the snapshot
  newsOnState(d);   // a check recorded from the command line: refresh the desk, count and alert once
  marketOnState(d); // a "tell me when" watch fired: ring the bell once through the shared alert path
}
/* When a deploy changes the UI build, the server's fingerprint changes. Remember the one we loaded
   with and, when a later poll differs, offer a calm refresh once per new build. Never auto-reload:
   the user may be mid-demo. */
let _uiBuild = null, _uiOfferedFor = null;
function checkUiBuild(fp){
  if (!fp) return;
  if (_uiBuild === null){ _uiBuild = fp; return; }          // the build this page loaded with
  if (fp === _uiBuild || fp === _uiOfferedFor) return;      // unchanged, or already offered for this build
  _uiOfferedFor = fp;                                       // once per new fingerprint
  const el = document.getElementById("reload-toast");
  if (el) el.hidden = false;
}
if (typeof document !== "undefined") document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-reload]");
  if (!b) return;
  if (b.dataset.reload === "refresh") location.reload();
  else { const el = document.getElementById("reload-toast"); if (el) el.hidden = true; }
});
/* No newer state could be made in time: the page keeps what it shows, and says how old that is. */
function busyNow(){
  if (!S.data || !isNum(S.data.server_time)) return;
  S.behind = Math.max(1, Math.round((Date.now() + S.offset) / 1000 - S.data.server_time)); render();
}
let _again = 0;   // one quiet retry at a time while the computer is busy
export async function loadState(){
  try {
    const r = await fetch("/api/state", {cache: "no-store"});
    if (r.ok) applyState(await r.json());
    else if (r.status === 503) busyNow();
    if ((r.status === 503 || S.behind) && !_again) _again = setTimeout(() => { _again = 0; loadState(); }, 3000 + Math.random() * 3000);
  } catch (e){ /* SSE status shows the outage */ }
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
  motionPing("signal", s.strategy, s.symbol);   // accent the card this real signal belongs to
  render();
}
/* The remote link polls: tunnels such as Cloudflare quick tunnels hold an event stream back.
   The status stays Live while polls answer, and reads Reconnecting only after three misses in a
   row, so it never flips on every poll. A 401 means the session ended: back to the code page. */
let _misses = 0;
function poll(){
  fetch("/api/state", {cache: "no-store", credentials: "same-origin"}).then(async r => {
    if (r.status === 401){ location.replace("/"); return; }
    if (r.status === 503 && (await r.clone().json().catch(() => ({}))).busy) return busyNow();   // it answers, only later: no miss
    if (!r.ok) throw new Error(String(r.status));
    applyState(await r.json());
    _misses = 0;
    if (!S.sse){ S.sse = true; paintClock(); }
  }).catch(() => {
    if (++_misses >= 3 && S.sse){ S.sse = false; paintClock(); }
  }).finally(() => setTimeout(poll, ((S.remote && S.remote.poll_seconds) || 4) * 1000));
}
export function connect(){
  if (S.remote) return poll();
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
  es.addEventListener("auto_ideas", J(aiOnEvent));
}
