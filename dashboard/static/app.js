/** Boot, routing and the paint that calls every view. */
import {$} from "./util.js";
import {paintAlerts} from "./alerts.js";
import "./onboard.js";
import {D, openStrategy, paintDesk} from "./desk.js";
import {DV} from "./desk-v3.js";
import {DET, closeDetail, openDetail} from "./detail.js";
import {paintClock, paintRail} from "./feed.js";
import {wireGoal} from "./goalopt.js";
import {L, libOpen, LIB_KINDS} from "./library.js";
import {STRAT, stratOpen} from "./strategy.js";
import {connect, loadState} from "./live.js";
import {S, active, idOf, paint, render} from "./state.js";
import {initMotion} from "./motion.js";
import {T, askStopWatching} from "./trading.js";
import {goToNewsHold} from "./newscheck.js";
import {WI} from "./whatif.js";
import {acCloseMenu} from "./accounts.js";
import {wireSidebar} from "./sidebar.js";
import {SET, SET_SECTIONS} from "./settings.js";
import {lpgHash, lpgHome, lpgRead} from "./paging.js";

/* ── navigation ─────────────────────────── */
export function setPane(p){ document.body.dataset.pane = p; }
export function writeHash(){
  // Every view writes its own. This used to fall through to #active for anything it did not
  // know about, so opening the Desk wrote #active and the next reload landed on Signals --
  // which meant the Desk could be reached but never returned to.
  const det = S.view === "desk" && DET.kind
    ? `/${DET.kind === "paper" ? "paper" : DET.kind === "live" ? "live" : "bt"}/${encodeURIComponent(DET.strategy)}`
      + ((DET.kind === "paper" || DET.kind === "live") ? `/${encodeURIComponent(DET.symbol)}` : DET.n ? `/${DET.n}` : "")
    : "";
  const h = S.view === "overview" ? "#overview"
          : S.view === "agents" ? "#agents" + lpgHash("cp")
          : S.view === "activity" ? (DV.apSel ? "#activity/row/" + encodeURIComponent(DV.apSel) : "#activity" + lpgHash("ap"))
          : S.view === "ideaspay" ? "#ideaspay"
          : S.view === "whatif" ? `#whatif${WI.rule ? "/" + encodeURIComponent(WI.rule) : ""}`
          : S.view === "desk" ? `#desk${det}`
          : S.view === "positions" ? `#positions${DV.posTab && DV.posTab !== "open" ? "/" + encodeURIComponent(DV.posTab) : ""}${DV.posTab === "past" ? lpgHash("pp") : DV.posTab === "history" ? lpgHash("ph") : ""}`
          : S.view === "strategy" ? `#strategy/${encodeURIComponent(STRAT.name)}${STRAT.symbol ? "/" + encodeURIComponent(STRAT.symbol) : ""}`
          : S.view === "library" ? `#library/${L.kind}${L.item && L.item.slug ? "/" + encodeURIComponent(L.item.slug) : ""}`
          : S.view === "profile" ? "#profile"
          : S.view === "settings" ? `#settings${SET.section && SET.section !== "alerts" ? "/" + SET.section : ""}`
          : S.view === "connections" ? "#connections"
          : S.view === "data" ? "#data"
          : S.view === "screen" ? "#screen"
          : S.view === "trading" ? `#trading${T.sub && T.sub !== "overview" ? "/" + T.sub : ""}`
          : "#overview";
  if (location.hash !== h) history.replaceState(null, "", h);
}
export function readHash(){
  const parts = location.hash.replace(/^#/, "").split("/").map(decodeURIComponent);
  if (!parts[0] || parts[0] === "overview"){ S.view = "overview"; }   // Overview is the default landing page
  else if (parts[0] === "desk"){
    S.view = "desk";
    // The classic step view was removed, so a bare old #desk/N step link just lands on the single
    // Desk. A backtest/paper/live detail page is still a place that survives reload and Back, in both
    // the new form (#desk/bt/<strategy>/<try>, #desk/paper/<strategy>/<symbol>) and the old one that
    // carried a leading step number (#desk/1/bt/...), which is skipped.
    let i = 1;
    if (parts[1] && /^\d+$/.test(parts[1])) i = 2;
    const kind = parts[i];
    if (kind === "bt" || kind === "paper" || kind === "live") openDetail(kind, parts[i + 1] || "", parts[i + 2]);
    else if (DET.kind) closeDetail();
  }
  else if (parts[0] === "strategy"){
    // #strategy/<name>/<symbol>: a strategy's own page. A place, so it survives reload and
    // Back leaves it. The optional symbol highlights one market.
    S.view = "strategy";
    if (parts[1]) stratOpen(parts[1], parts[2] || "");
  }
  else if (parts[0] === "positions"){ S.view = "positions"; if (parts[1]) DV.posTab = ["open", "orders", "past", "history"].includes(parts[1]) ? parts[1] : "open"; lpgRead(DV.posTab === "history" ? "ph" : "pp", ["past", "history"].includes(DV.posTab) ? parts[2] : ""); }
  // #activity, or #activity/row/<key>: the timeline, or one row's own details page, so a direct
  // link, a reload and the Back button all land on the same place
  else if (parts[0] === "activity"){ S.view = "activity"; DV.apSel = (parts[1] === "row" && parts[2]) ? parts[2] : null; if (!DV.apSel) lpgRead("ap", parts[1]); }
  // #whatif, or #whatif/<rule>: the What-if page, with an optional rule filter carried in the URL
  // so a direct link, a reload and the Back button all land on the same filtered view.
  else if (parts[0] === "ideaspay"){ S.view = "ideaspay"; }   // "Which ideas pay off", opened from Auto ideas on the Desk
  else if (parts[0] === "whatif"){ S.view = "whatif"; WI.rule = parts[1] ? parts[1] : null; }
  else if (parts[0] === "agents" || parts[0] === "claude"){ S.view = "agents"; if (lpgRead("cp", parts[1])) DV.cpSel = null; }   // #claude kept as an alias
  else if (parts[0] === "profile"){ S.view = "profile"; }
  else if (parts[0] === "settings"){ S.view = "settings"; SET.section = SET_SECTIONS.includes(parts[1]) ? parts[1] : "alerts"; }
  else if (parts[0] === "library"){ S.view = "library"; if (parts[1]){ L.kind = LIB_KINDS.some(([k]) => k === parts[1]) ? parts[1] : "indicators"; if (parts[2]) libOpen(parts[2]); } }
  else if (parts[0] === "connections"){ S.view = "connections"; }
  else if (parts[0] === "data"){ S.view = "data"; }
  else if (parts[0] === "screen"){ S.view = "screen"; }
  // #trading/connections was one page until Connections became its own
  else if (parts[0] === "trading"){
    if (parts[1] === "connections"){ S.view = "connections"; }
    else { S.view = "trading"; T.sub = parts[1] || "overview"; }
  }

}
/* Moving to another page closes any open dropdown, so a menu never stays open over the new page
   (item 7). A click on a rail link is already caught by the outside-click handlers; this covers a
   move by hash change: Back, Forward, or a programmatic jump. */
export function closePopovers(){ DV.gvMenu = false; acCloseMenu(); }
addEventListener("hashchange", () => { closePopovers(); readHash(); render(); });

// the phone "More" sheet (Activity, Library, Agents, Profile reachable at 360). A plain body-class
// toggle; any nav choice or an outside tap closes it.
function setMore(open){
  document.body.classList.toggle("more-open", open);
  const sh = $("#moreSheet"); if (sh) sh.hidden = !open;
  const btn = document.querySelector("[data-more]"); if (btn) btn.setAttribute("aria-expanded", String(open));
}
document.addEventListener("click", async e => {
  const out = e.target.closest && e.target.closest("[data-remote=logout]");
  if (out){ try { await post("/logout", {}); } catch (err){ /* signed out or not, the code page follows */ } location.replace("/"); }
});
document.addEventListener("click", e => {
  const moreBtn = e.target.closest("[data-more]");
  if (moreBtn){ setMore(!document.body.classList.contains("more-open")); return; }
  if (document.body.classList.contains("more-open") && !e.target.closest("#moreSheet")) setMore(false);
  const pt = e.target.closest("[data-postab]");
  // switching tab clears the Side/Kind filter (it is tab-specific); Venue, Strategy, Market and the
  // search carry over so a scoped view stays scoped as you move between tabs
  if (pt){ lpgHome("positions"); DV.posTab = pt.dataset.postab; DV.pos.side = ""; DV.pos.kind = ""; DV.pos.trade = ""; writeHash(); render(); return; }
  // Clear filters control on the Positions tabs: reset every filter, search and trade narrowing
  if (e.target.closest("[data-posclear]")){ DV.pos.ven = ""; DV.pos.strat = ""; DV.pos.mkt = ""; DV.pos.side = ""; DV.pos.kind = ""; DV.pos.q = ""; DV.pos.trade = ""; render(); return; }
  // "Trade" link in Order history: narrow to one trade's orders. Row click does the same, but a click
  // on a real link inside the row (a strategy link) must win.
  const tf = e.target.closest("[data-tradefilter]");
  if (tf && !e.target.closest("a[href]")){ DV.pos.trade = tf.dataset.tradefilter; render(); return; }
  // "Orders" link on an open or past position: open Order history narrowed to that trade's orders
  const oo = e.target.closest("[data-ordersof]");
  if (oo){ DV.posTab = "history"; DV.pos.ven = ""; DV.pos.strat = ""; DV.pos.mkt = ""; DV.pos.side = ""; DV.pos.kind = ""; DV.pos.q = ""; DV.pos.trade = oo.dataset.ordersof; writeHash(); render(); scrollTo(0, 0); return; }
  const t = e.target.closest("[data-view],[data-goto],[data-id],[data-act],[data-idea],[data-itag],[data-sigopen],[data-connectven],[data-claudeact],[data-apopen],[data-apback]");
  if (!t) return;
  const act = t.dataset.act;
  // open one Activity row's own details page; a strategy/market link inside the row navigates instead,
  // and its Details button opens the Details window (details.js)
  if (t.dataset.apopen !== undefined){
    if (e.target.closest("a[href],[data-detailsopen]")) return;
    DV.apScroll = window.scrollY || 0;
    // the Overview feed opens the same page, so move to the Activity view as well as selecting the row
    S.view = "activity";
    DV.apSel = t.dataset.apopen; setPane("list"); writeHash(); render(); scrollTo(0, 0);
    return;
  }
  // Back from an Activity details page: return to the timeline at the same scroll position
  if (t.dataset.apback !== undefined){
    DV.apSel = null; setPane("list"); writeHash(); render();
    scrollTo(0, typeof DV.apScroll === "number" ? DV.apScroll : 0);
    return;
  }
  // open a Claude action's own detail page (from the card or the Claude page) - BUT a strategy-name
  // link inside the row navigates straight to its strategy page, so let that link win
  if (t.dataset.claudeact !== undefined){
    if (e.target.closest("a[href]")) return;
    DV.cpSel = t.dataset.claudeact; S.view = "agents"; setPane("list"); writeHash(); render(); scrollTo(0, 0);
    return;
  }
  // "Connect" on a not-connected venue in the positions dropdown: open Connections at that card
  if (t.dataset.connectven !== undefined){
    DV.posMenu = false; DV.modal = null; DV.gvMenu = false;
    S.view = "connections"; setPane("list"); writeHash(); render(); scrollTo(0, 0);
    landOn("ven-" + t.dataset.connectven);
    return;
  }
  if (t.dataset.sigopen !== undefined){
    S.sigOpen = S.sigOpen === t.dataset.sigopen ? null : t.dataset.sigopen;
    paintDesk(true);
    return;
  }
  // data-goto reaches a page that is not a rail item (the Activity page), without a nav button
  if (t.dataset.goto){ const v = t.dataset.goto; lpgHome(v); S.view = v; setPane("list"); writeHash(); render(); scrollTo(0, 0); return; }
  if (t.dataset.view){ const v = t.dataset.view; lpgHome(v); S.view = v; setPane("list"); }
  else if (act === "back"){ setPane("list"); scrollTo(0, 0); }
  else if (act === "activate"){ activate(t.dataset.strategy, t.dataset.symbol); return; }
  else if (act === "stopwatch"){ askStopWatching(t.dataset.strategy, t.dataset.symbol); return; }
  else if (t.dataset.idea !== undefined && t.dataset.idea){ S.idea = t.dataset.idea; setPane("detail"); if (matchMedia("(max-width:760px)").matches) scrollTo(0, 0); }
  else if (t.dataset.itag !== undefined){ S.ideaTag = t.dataset.itag; S.idea = null; }
  else if (act === "open" || t.dataset.id){ S.sel = t.dataset.id; openStrategy(t.dataset.id); setPane("list"); }
  else return;
  paint(); writeHash();
  if (t.dataset.at) landOn(t.dataset.at);   // the part of the page the link names
});
// an Activity row is a div with role="button": open its details page on Enter or Space, like a button
document.addEventListener("keydown", e => {
  if (e.key !== "Enter" && e.key !== " ") return;
  const row = e.target.closest && e.target.closest('[role="button"][data-apopen]');
  if (!row || e.target.closest("a[href],[data-detailsopen]")) return;
  e.preventDefault();
  DV.apScroll = window.scrollY || 0;
  S.view = "activity";
  DV.apSel = row.dataset.apopen; setPane("list"); writeHash(); render(); scrollTo(0, 0);
});
// bring one card of the page just opened into view and light it up for a moment
function landOn(id){
  setTimeout(() => {
    const el = document.getElementById(id);
    if (el){ el.scrollIntoView({block: "center", behavior: "smooth"}); el.classList.add("ven-flash"); setTimeout(() => el.classList.remove("ven-flash"), 1600); }
  }, 60);
}
/* ── actions ────────────────────────────── */
// every POST goes through here: the server rejects requests without the page's token
export const TOKEN = (document.querySelector('meta[name="opentradingagents-token"]') || {}).content || "";
export async function getJSON(url){
  let r, j;
  // a busy computer says so at once (503, busy): ask again quietly for about a minute before it is an error
  for (let i = 0; ; i++){
    r = await fetch(url, {cache: "no-store"});
    j = await r.json().catch(() => ({}));
    if (r.status !== 503 || !j.busy || i >= 12) break;
    await new Promise(ok => setTimeout(ok, ((j.retry_after_s || 3) + Math.random() * 3) * 1000));
  }
  // a caller that wants to tell "not found" from "the server is down" reads err.status (the
  // HTTP code when the server answered, 0 when the fetch itself failed before a response)
  if (!r.ok || j.error){ const e = new Error(j.error || `server answered ${r.status}`); e.status = r.status; throw e; }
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
  } catch (e){
    S.busy = null;
    // held by the news check: show that strategy's News check card, not a raw "could not activate"
    if (e.data && e.data.news_hold){ goToNewsHold(e); return; }
    S.err = {id, msg: `Could not activate: ${e.message}`};
  }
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


/* ── the Live sidebar: open / collapse, remembered on this computer ──────────────
   Collapsed, the top-bar strip is the minified view and a small button opens this. Open, the
   strip's content moves here in full, so nothing shows twice. On a wide screen opening it pushes
   the body narrower (a grid column); between ~760 and 1200 it is an overlay drawer with a backdrop;
   on a phone it is a sheet that the strip itself opens. The state is kept in localStorage; Escape
   and the backdrop collapse it. ?rail=open|closed forces the first state, for review. */
const RAIL_KEY = "ota-rail";
function railSet(open, persist){
  document.body.dataset.rail = open ? "open" : "closed";
  const rail = $("#liveRail"), tog = $("#conn");
  if (rail){ rail.setAttribute("aria-hidden", String(!open)); if (open) rail.removeAttribute("inert"); else rail.setAttribute("inert", ""); }
  if (tog) tog.setAttribute("aria-expanded", String(open));
  if (persist){ try { localStorage.setItem(RAIL_KEY, open ? "open" : "closed"); } catch (e){ /* private mode */ } }
  if (open){ paintRail(); const c = $("#liveClose"); if (c && matchMedia("(max-width:1199px)").matches) setTimeout(() => c.focus(), 0); }
}
function railInit(){
  const q = new URLSearchParams(location.search).get("rail");
  let open = false;
  if (q === "open" || q === "closed") open = q === "open";
  else { try { open = localStorage.getItem(RAIL_KEY) === "open"; } catch (e){ open = false; } }
  railSet(open, false);
}
// a capturing handler so the strip tap (phone) and the chrome buttons act before the navigation one
document.addEventListener("click", e => {
  if (e.target.closest("#conn")){ e.stopPropagation(); e.preventDefault(); railSet(document.body.dataset.rail !== "open", true); return; }
  if (e.target.closest("#liveClose") || e.target.closest("#liveBackdrop")){ e.stopPropagation(); e.preventDefault(); railSet(false, true); return; }
  if (e.target.closest("#strip") && matchMedia("(max-width:760px)").matches){ e.stopPropagation(); e.preventDefault(); railSet(true, true); return; }
  // a row inside the open drawer navigates (the handler below does it); on an overlay/sheet, collapse too
  if (e.target.closest("#liveBody .lr-row") && matchMedia("(max-width:1199px)").matches) railSet(false, false);
}, true);
addEventListener("keydown", e => { if (e.key === "Escape" && document.body.dataset.rail === "open") railSet(false, true); });

/* ── boot ── */
initMotion();
railInit();
wireSidebar();
wireGoal();
readHash();
paintAlerts();
loadState();
connect();
setInterval(paintClock, 1000);
setInterval(loadState, 60000);
