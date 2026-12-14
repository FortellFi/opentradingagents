/** Boot, routing and the paint that calls every view. */
import {$} from "./util.js";
import {paintAlerts} from "./alerts.js";
import "./onboard.js";
import {D, openStrategy, paintDesk} from "./desk.js";
import {DET, closeDetail, openDetail} from "./detail.js";
import {paintClock} from "./feed.js";
import {L, libOpen, LIB_KINDS} from "./library.js";
import {STRAT, stratOpen} from "./strategy.js";
import {connect, loadState} from "./live.js";
import {S, active, idOf, paint, render} from "./state.js";
import {T, askStopWatching} from "./trading.js";

/* ── navigation ─────────────────────────── */
export function setPane(p){ document.body.dataset.pane = p; }
export function writeHash(){
  // Every view writes its own. This used to fall through to #active for anything it did not
  // know about, so opening the Desk wrote #active and the next reload landed on Signals --
  // which meant the Desk could be reached but never returned to.
  const det = S.view === "desk" && DET.kind
    ? `/${DET.kind === "paper" ? "paper" : "bt"}/${encodeURIComponent(DET.strategy)}`
      + (DET.kind === "paper" ? `/${encodeURIComponent(DET.symbol)}` : DET.n ? `/${DET.n}` : "")
    : "";
  const h = S.view === "desk" ? `#desk${D.step || det ? "/" + D.step : ""}${det}`
          : S.view === "strategy" ? `#strategy/${encodeURIComponent(STRAT.name)}${STRAT.symbol ? "/" + encodeURIComponent(STRAT.symbol) : ""}`
          : S.view === "library" ? `#library/${L.kind}${L.item && L.item.slug ? "/" + encodeURIComponent(L.item.slug) : ""}`
          : S.view === "profile" ? "#profile"
          : S.view === "connections" ? "#connections"
          : S.view === "trading" ? `#trading${T.sub && T.sub !== "overview" ? "/" + T.sub : ""}`
          : "#desk";
  if (location.hash !== h) history.replaceState(null, "", h);
}
export function readHash(){
  const parts = location.hash.replace(/^#/, "").split("/").map(decodeURIComponent);
  if (parts[0] === "desk"){
    S.view = "desk";
    if (parts[1]) D.step = Math.max(0, Math.min(3, +parts[1] || 0));
    // #desk/1/bt/<strategy>/<try> and #desk/2/paper/<strategy>/<symbol>: a detail page is a
    // place, so it survives a reload and the back button leaves it.
    if (parts[2] === "bt" || parts[2] === "paper") openDetail(parts[2] === "paper" ? "paper" : "bt", parts[3] || "", parts[4]);
    else if (DET.kind) closeDetail();
  }
  else if (parts[0] === "strategy"){
    // #strategy/<name>/<symbol>: a strategy's own page. A place, so it survives reload and
    // Back leaves it. The optional symbol highlights one market.
    S.view = "strategy";
    if (parts[1]) stratOpen(parts[1], parts[2] || "");
  }
  else if (parts[0] === "profile"){ S.view = "profile"; }
  else if (parts[0] === "library"){ S.view = "library"; if (parts[1]){ L.kind = LIB_KINDS.some(([k]) => k === parts[1]) ? parts[1] : "indicators"; if (parts[2]) libOpen(parts[2]); } }
  else if (parts[0] === "connections"){ S.view = "connections"; }
  // #trading/connections was one page until Connections became its own
  else if (parts[0] === "trading"){
    if (parts[1] === "connections"){ S.view = "connections"; }
    else { S.view = "trading"; T.sub = parts[1] || "overview"; }
  }

}
addEventListener("hashchange", () => { readHash(); render(); });

document.addEventListener("click", e => {
  const t = e.target.closest("[data-view],[data-id],[data-act],[data-idea],[data-itag],[data-sigopen]");
  if (!t) return;
  const act = t.dataset.act;
  if (t.dataset.sigopen !== undefined){
    S.sigOpen = S.sigOpen === t.dataset.sigopen ? null : t.dataset.sigopen;
    paintDesk(true);
    return;
  }
  if (t.dataset.view){ S.view = t.dataset.view; setPane("list"); }
  else if (act === "back"){ setPane("list"); scrollTo(0, 0); }
  else if (act === "activate"){ activate(t.dataset.strategy, t.dataset.symbol); return; }
  else if (act === "stopwatch"){ askStopWatching(t.dataset.strategy, t.dataset.symbol); return; }
  else if (t.dataset.idea !== undefined && t.dataset.idea){ S.idea = t.dataset.idea; setPane("detail"); if (matchMedia("(max-width:760px)").matches) scrollTo(0, 0); }
  else if (t.dataset.itag !== undefined){ S.ideaTag = t.dataset.itag; S.idea = null; }
  else if (act === "open" || t.dataset.id){ S.sel = t.dataset.id; openStrategy(t.dataset.id); setPane("list"); }
  else return;
  paint(); writeHash();
});
/* ── actions ────────────────────────────── */
// every POST goes through here: the server rejects requests without the page's token
export const TOKEN = (document.querySelector('meta[name="opentradingagents-token"]') || {}).content || "";
export async function getJSON(url){
  const r = await fetch(url, {cache: "no-store"});
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) throw new Error(j.error || `server answered ${r.status}`);
  return j;
}
export async function post(path, body){
  const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json", "X-Opentradingagents-Token": TOKEN}, body: JSON.stringify(body || {})});
  const j = await r.json().catch(() => ({}));
  if (r.status === 403 && !j.error) throw new Error("this page is out of date. Reload it and try again");
  if (!r.ok || j.error || j.ok === false){
    const err = new Error(String(j.error || `server answered ${r.status}`).replace(/\.$/, ""));
    err.data = j;   // a caller that can act on the refusal (not ready yet) reads it here
    throw err;
  }
  return j;
}
export async function activate(strategy, symbol){
  symbol = String(symbol || "").toUpperCase(); const id = idOf(strategy, symbol);
  S.busy = id; S.err = null; paint();
  try {
    await post("/api/activate", {strategy, symbol});
    S.sel = id; S.pending = {id, until: Date.now() + 15000}; openStrategy(id); setPane("list");
    await loadState();
  } catch (e){ S.err = {id, msg: `Could not activate: ${e.message}`}; }
  S.busy = null; paint(); writeHash();
}
export async function deactivate(strategy, symbol){
  const id = idOf(strategy, symbol);
  S.busy = id; paint();
  try {
    await post("/api/deactivate", {strategy, symbol});
    if (S.data) S.data.active = active().filter(a => a.id !== id);
    if (S.pending && S.pending.id === id) S.pending = null;
    if (S.view === "active") setPane("list");
    await loadState();
  } catch (e){ /* state refresh below shows the truth */ }
  S.busy = null; paint(); writeHash();
}


/* ── boot ── */
readHash();
paintAlerts();
loadState();
connect();
setInterval(paintClock, 1000);
setInterval(loadState, 60000);
