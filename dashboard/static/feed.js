/** The signal feed, and the per-tick updates that do not re-render. */
import {$, DASH, cls, esc, fmtPct, isNum, orderWords, PART_SEP} from "./util.js";
import {detailsButton} from "./details.js";
import {S, actCls, actWord, active, ago, byId, fmtClock, fmtDT, fmtFeedTime, fmtP, fmtUsd, human, idOf, now, p2, sigKey, sigLog, upnl} from "./state.js";
import {assetMark} from "./assetmark.js";
import {accountLabel, exName, markHTML, paintExpiry, stakesTag, venueOf} from "./trading.js";
import {stratHref} from "./desk.js";
import {gvHas, positionOpenPnl, positionStopDist} from "./desk-v3.js";
import {acctScoped} from "./accounts.js";
import {paintGoalChrome} from "./goalopt.js";
import {AI} from "./autoideas.js";

/* The status-pill icons, one per state. Colour comes from CSS; the shape says what it is:
   live = an activity pulse, wait = reconnect arrows, idle = a link/plug, stopped = a stop bar. */
const CONN_ICON = {
  live: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 9.5a11 11 0 0115 0M7.5 13a6.6 6.6 0 019 0M10.4 16.4a2.4 2.4 0 013.2 0"/></svg>`,   // the data link: not the same sign as the trading control beside it
  wait: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 00-14-4.9M4 13a8 8 0 0014 4.9"/><path d="M18 3v4h-4M6 21v-4h4"/></svg>`,
  idle: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 7H6a3 3 0 000 6h3M15 7h3a3 3 0 010 6h-3M8 10h8"/></svg>`,
  stopped: `<svg class="fill" viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>`,
};

/* ── active: watchlist ──────────────────── */

/* ── active: detail ─────────────────────── */
export function tradeSig(t){ return t ? `${t.side}|${t.entry}|${t.entry_ts}|${t.just_entered ? 1 : 0}` : ""; }

/* ── active: signal feed + account ──────── */
// The feed renders in two places now - the rail here and a card on the Desk - so it is one
// function. Two copies would drift, and the accordion state is shared either way.
export function feedHTML(limit, keep){
  // `keep` filters before the limit, not after: step 4 asks for the live lines only, and
  // slicing first would hand it twelve paper signals and then throw them all away.
  const log = (keep ? sigLog().filter(keep) : sigLog()).slice(0, limit);
  // two lines: what happened, then which strategy said so - the rail is too narrow to put
  // the strategy name on the same line without truncating it to nothing. Click opens the
  // rest (why, stop, target) rather than hiding it in a tooltip no phone can reach.
  return log.length ? log.map(s => {
    const key = sigKey(s), id = idOf(s.strategy, s.symbol), open = S.sigOpen === key;
    const levels = [isNum(s.stop) ? `stop ${fmtP(s.stop)}` : "", isNum(s.target) ? `target ${fmtP(s.target)}` : ""].filter(Boolean).join(PART_SEP);
    const ts = s.logged_at ? s.logged_at * 1000 : s.bar_ts;
    const detail = open ? `<div class="fmore">
        ${s.reason ? `<div class="why">${esc(s.reason)}</div>` : ""}
        ${levels ? `<div class="lv">${levels}</div>` : ""}
        <div class="lv">${fmtDT(ts)}</div>
        <a class="link" href="${stratHref(s.strategy, s.symbol)}">Open ${esc(s.strategy)} →</a>
      </div>` : "";
    return `<div class="frow ${open ? "is-open" : ""}" data-sig="${esc(key)}" data-m-tone="blue">
      <button class="fline" data-sigopen="${esc(key)}" aria-expanded="${open}">
        <span class="t">${fmtFeedTime(ts)}</span>
        <span class="a ${actCls(s.action)}">${actWord(s.action)}</span>
        <span class="sym ell">${assetMark(s.symbol)}${esc(s.symbol)}</span>
        <span class="p">${fmtP(s.price)}</span>
        <span class="who ell">${esc(s.strategy)}${s.timeframe ? PART_SEP + esc(s.timeframe) : ""}</span>
      </button>${detail}
    </div>`;
  }).join("") : "";
}


/* ── the remote link's own pill in the top bar (remote page only) ──
   What this session may do, a longer hover, plus Manage and Sign out. Hidden on the computer that
   runs the dashboard, where S.remote is absent. */
const REMOTE_TIP = {
  read: "You are on the remote link.\nYou can: see everything.\nTo stop or change anything: use the computer that runs the dashboard.",
  view: "You are on the remote link.\nYou can: see everything, and press Stop all trading, which closes every open position at once, or Stop new trades.\nEverything else: on the computer that runs the dashboard.",
  full: "You are on the remote link.\nYou can: everything except entering exchange keys.\nUpdates: every few seconds.",
  keys: "You are on the remote link.\nYou can: everything, keys included.\nKeys typed here pass through the tunnel company's servers.",
};
export function paintRemote(){
  const el = $("#remote");
  if (!el) return;
  const r = S.remote;
  if (!r){ if (!el.hidden) el.hidden = true; return; }
  if (el.hidden) el.hidden = false;
  const t = $("#remote-text");
  if (t.textContent !== r.says) t.textContent = r.says;
  const tip = REMOTE_TIP[r.allow_keys ? "keys" : r.access] || REMOTE_TIP.view;
  if (el.title !== tip) el.title = tip;
}

/* ── live paint (no re-render) ──────────── */
export function paintLive(only, prev){
  if (!only) paintRemote();   // the remote pill repaints with each full state paint
  const sel = only ? `[data-live="${CSS.escape(only)}"]` : "[data-live]";
  document.querySelectorAll(sel).forEach(el => {
    const it = byId(el.dataset.live); if (!it) return;
    const f = el.dataset.f;
    if (f === "price"){
      const t = fmtP(it.price);
      if (el.textContent !== t){
        el.textContent = t;
        if (only && isNum(prev) && isNum(it.price) && it.price !== prev){
          const c = it.price > prev ? "flash-up" : "flash-down";
          el.classList.remove("flash-up", "flash-down"); el.classList.add(c);
          clearTimeout(el._t); el._t = setTimeout(() => el.classList.remove(c), 400);
        }
      }
    } else if (f === "upnl"){
      const v = upnl(it); el.textContent = fmtPct(v); el.className = cls(v);
    } else if (f === "dist"){
      const l = Number(el.dataset.lv), t = isNum(it.price) && it.price ? `${Math.abs((l - it.price) / it.price * 100).toFixed(2)}% ${l >= it.price ? "above" : "below"}` : "";
      if (el.textContent !== t) el.textContent = t;
    } else if (f === "ohlc"){
      const c = it.candle;
      el.textContent = c ? `Range ${fmtP(c.low)} to ${fmtP(c.high)}` : "";
      el.title = c ? `This candle so far: opened ${fmtP(c.open)}, high ${fmtP(c.high)}, low ${fmtP(c.low)}` : "";
    }
  });
}
export function fmtLeft(ms){
  if (ms <= 0) return "closing…";
  const s = Math.floor(ms / 1000), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return d ? `${d}d ${p2(h)}:${p2(m)}:${p2(s % 60)}` : `${h}:${p2(m)}:${p2(s % 60)}`;
}
export function paintClock(){
  const t = now();
  document.querySelectorAll("[data-cd]").forEach(el => {
    const it = byId(el.dataset.cd), c = it && it.candle;
    const txt = c && isNum(c.close_ts) ? fmtLeft(c.close_ts - t) : DASH;
    if (el.textContent !== txt) el.textContent = txt;
  });
  document.querySelectorAll("[data-cdbar]").forEach(el => {
    const it = byId(el.dataset.cdbar), c = it && it.candle;
    const f = c && c.close_ts > c.open_ts ? Math.min(1, Math.max(0, (t - c.open_ts) / (c.close_ts - c.open_ts))) : 0;
    el.style.width = (f * 100).toFixed(2) + "%";
  });
  const ws = S.data && S.data.ws, conn = $("#conn");
  const streams = (ws && ws.streams) || [], polled = (ws && ws.polled) || [];
  // the kill switch is a persistent state of the whole desk: while it is on, the status pill must
  // not read a plain green "Live", so it says "Trading stopped" in its own (down) colour until the
  // user resumes. The market feed can still be live underneath; the banner carries the resume action.
  const killed = !!(S.data && S.data.trading && S.data.trading.kill_switch);
  let s = "live", txt = "Live";
  if (!S.sse){ s = "wait"; txt = S.data ? "Reconnecting…" : "Connecting…"; }
  else if (S.behind){ s = "wait"; txt = "This computer is busy"; }
  else if (((S.data && S.data.trading) || {}).position_check && S.data.trading.position_check.late){ s = "wait"; txt = "Position check late"; }
  else if (polled.length && ws.polled_ok === false){ s = "wait"; txt = "Market feed retrying…"; }
  else if (!active().length){ s = "idle"; txt = "Connected"; }
  // a polled source has no socket to connect, so a down socket (ws.connected false) is not a
  // fault when nothing needs a stream: it is Live. "polled" lives in the hover, not the pill.
  else if (!streams.length && polled.length){ s = "live"; txt = "Live"; }
  else if (ws && ws.connected === false && streams.length){ s = "wait"; txt = "Market feed reconnecting…"; }
  // The pill now carries the DATA connection only; the trading state (stopped) moved to the top-bar
  // trading control. So the pill keeps its connection state and is never forced to "stopped" here.
  const connS = s, connTxt = txt;
  if (killed){ s = "stopped"; txt = "Trading stopped"; }
  const polledLive = connS === "live" && !streams.length && polled.length;
  if (conn.dataset.s !== connS){ conn.dataset.s = connS; const ico = $("#conn-ico"); if (ico) ico.innerHTML = CONN_ICON[connS] || CONN_ICON.wait; }
  if ($("#conn-text").textContent !== connTxt) $("#conn-text").textContent = connTxt;
  // the words moved to the hover and the screen-reader text; keep the aria-label saying the state
  const al = `${connTxt}. Open the Now panel.`;
  if (conn.getAttribute("aria-label") !== al) conn.setAttribute("aria-label", al);
  const u = S.lastMsg ? `Updated ${fmtClock(S.lastMsg, true)}` : "";
  if ($("#upd").textContent !== u) $("#upd").textContent = u;
  paintExpiry();
  const watching = [...((ws && ws.streams) || []), ...((ws && ws.polled) || [])];
  const polledNote = polledLive ? "\nPolled source: prices by polling, no live socket needed." : "";
  conn.title = connTxt + "\n"
    + (watching.length
    ? `Live prices from ${((ws && ws.sources) || ["the market"]).join(", ")}: ${watching.join(", ")}`
    : "Live prices start when you activate a strategy.") + polledNote;
  paintSideState(s, txt, watching.length);
  paintStrip();
  paintRail();
  paintGoalChrome();
}


/* ── the live strip (item 6) ──────────────────────────────────────────────────────────────────
   A thin line in the top bar that says what is happening on the desk right now, built only from
   data we already hold (positions, their stop distance, the journal, running backtests, the signal
   feed and the next candle). Items are ordered by urgency (an approval to confirm first, a position
   near its stop next, down to the calm next-candle countdown). On a wide screen they scroll as one
   row with soft faded edges; the motion pauses on hover or keyboard focus, and the numbers refresh
   in place each second without restarting the scroll. With prefers-reduced-motion the strip is a
   static list of the top items. On a narrow screen it shows one item at a time and rotates through
   them. When nothing is live it reads one calm line. It never grows into the Stop-all button: it is
   a flexible, shrink-first cell and the button keeps its own width. */
const stripSym = s => { const x = String(s || ""); return x.replace(/(USDT|USDC|USD|PERP)$/i, "") || x; };
function stripPrice(strategy, symbol){ const a = active().find(x => x.strategy === strategy && x.symbol === symbol); return a ? a.price : null; }
function stripUsd(n){ return (n >= 0 ? "+" : "\u2212") + fmtUsd(Math.abs(n)); }   // U+2212 minus, never a hyphen
// the names of strategies Auto ideas wrote, from its card data, so the strip can tell them apart
function aiAutoNames(){
  const d = AI.data || {}, names = new Set();
  (d.recent || []).forEach(i => { if (i && i.name) names.add(i.name); });
  if (d.last && d.last.name) names.add(d.last.name);
  return names;
}
function stripItems(){
  const d = S.data || {}, tr = d.trading || {}, nowMs = now(), RECENT = 10 * 60 * 1000, out = [];
  // as the Now panel: a position near its stop or with none always shows (every account trading now);
  // a calm open position and a recent fill follow the Account menu and the venue menu
  const inVenue = r => !r || !r.connection || gvHas(r.connection);
  const view = acctScoped(tr) || tr;
  const inView = new Set((view.positions || []).filter(inVenue));
  // 1. approvals waiting: the one thing that needs a person, so it leads
  const appr = (tr.approvals || tr.pending_approvals || []).length;
  if (appr) out.push({key: "appr", u: 100, cls: "warn", goto: "activity", lab: "Waiting",
    short: `${appr} to confirm`,
    fields: [{f: "v", v: `${appr} approval${appr === 1 ? "" : "s"} to confirm`, cls: "warn"}]});
  // 2. open positions: live P&L, a flag when price is within 1.5% of the stop, and an urgent flag when
  // a position has no stop on record at all. The near-stop distance uses the Positions page's own price
  // source (positionStopDist), so the two never disagree.
  (tr.positions || []).forEach(p => {
    const sym = stripSym(p.symbol); if (!sym) return;
    const live = p.live || {};
    const pnl = positionOpenPnl(p);
    const dist = positionStopDist(p);
    const near = isNum(dist) && dist <= 1.5;
    const noStop = !isNum(p.stop) && !p.stop_order_id;
    const id = p.strategy ? idOf(p.strategy, p.symbol) : "";
    if (!noStop && !near && !inView.has(p)) return;
    const fields = [{f: "sym", v: sym + (p.side ? " " + p.side : ""), cls: p.side === "short" ? "down" : "up"}];
    if (noStop) fields.push({f: "nostop", v: "no stop", cls: "warn"});
    if (near) fields.push({f: "near", v: `${dist.toFixed(1)}% to stop`, cls: "warn"});
    if (pnl != null) fields.push({f: "pnl", v: stripUsd(pnl), cls: pnl >= 0 ? "up" : "down"});
    const short = noStop ? `${sym} no stop` : near ? `${sym} ${dist.toFixed(1)}% to stop` : pnl != null ? `${sym} ${stripUsd(pnl)}` : sym;
    out.push({msym: p.symbol, key: "pos:" + (id || sym), u: noStop ? 85 : near ? 80 : 40, cls: (noStop || near) ? "warn" : "",
      goto: "positions", id, lab: noStop ? "No stop" : near ? "Near stop" : "Open", short, fields});
  });
  // 3. a fill or close from the journal in the last few minutes
  (view.journal || []).filter(inVenue).filter(e => (e.event === "opened" || e.event === "closed") && isNum(e.at) && nowMs - e.at * 1000 <= RECENT)
    .sort((a, b) => (b.at || 0) - (a.at || 0)).slice(0, 2).forEach(e => {
      const sym = stripSym(e.symbol); if (!sym) return;
      const closed = e.event === "closed";
      const pnl = closed && isNum(e.pnl) ? " " + stripUsd(e.pnl) : "";
      out.push({msym: e.symbol, key: "fill:" + e.event + ":" + sym + ":" + (e.at || 0), u: 60, goto: "activity",
        id: e.strategy ? idOf(e.strategy, e.symbol) : "", lab: "Just " + (closed ? "closed" : "opened"),
        short: `${closed ? "closed" : "opened"} ${sym}${pnl}`,
        fields: [{f: "v", v: sym + pnl, cls: closed && isNum(e.pnl) ? (e.pnl >= 0 ? "up" : "down") : ""}]});
    });
  // 4. a backtest in flight, with its phase and progress
  ((d.running || (d.ws && d.ws.running)) || []).forEach(r => {
    const sym = stripSym(r.symbol || ""), ph = r.phase || "running";
    const pct = isNum(r.progress) ? ` ${Math.round(Math.max(0, Math.min(1, r.progress)) * 100)}%` : "";
    const who = [r.strategy, sym].filter(Boolean).join(" ") || "a backtest";
    out.push({msym: r.symbol, key: "bt:" + (r.strategy || sym || "bt"), u: 50, goto: "desk",
      id: r.strategy ? idOf(r.strategy, r.symbol) : "", lab: "Backtest",
      short: `${sym || r.strategy || "backtest"}${pct}`,
      fields: [{f: "v", v: `${who}, ${ph}${pct}`, cls: "warn"}]});
  });
  // 5. a recent signal from the feed
  (sigLog() || []).filter(sg => { const ts = sg.logged_at ? sg.logged_at * 1000 : sg.bar_ts; return isNum(ts) && nowMs - ts <= RECENT; })
    .slice(0, 2).forEach(sg => {
      const sym = stripSym(sg.symbol); if (!sym) return;
      out.push({msym: sg.symbol, key: "sig:" + sym + ":" + (sg.logged_at || sg.bar_ts || ""), u: 45, goto: "desk",
        id: sg.strategy ? idOf(sg.strategy, sg.symbol) : "", lab: "Signal",
        short: `${actWord(sg.action)} ${sym}`,
        fields: [{f: "v", v: `${actWord(sg.action)} ${sym}`, cls: actCls(sg.action)}]});
    });
  // 5b. each live or paper strategy and what it is doing now (as the live copy's marquee did), for a
  // market with no open position shown above: the running work beside the positions. One idea from
  // Auto ideas on many markets collapses to one item, so a trial does not pile up market by market;
  // strategies that are not from Auto ideas stay one item per market, exactly as before.
  const shownSym = new Set(out.filter(i => i.key.startsWith("pos:")).map(i => (i.fields[0] || {}).v.split(" ")[0]));
  const autoNames = aiAutoNames();
  const oneAct = a => {
    const sym = stripSym(a.symbol);
    const st = String(a.state || "watching");
    const cls = /long/i.test(st) ? "up" : /short/i.test(st) ? "down" : "";
    out.push({key: "act:" + (a.id || idOf(a.strategy, a.symbol)), u: 15, goto: "desk", id: a.id || idOf(a.strategy, a.symbol),
      lab: a.strategy ? String(a.strategy) : "Strategy", short: `${sym} ${st}`, fields: [{f: "v", v: `${sym} ${st}`, cls}]});
  };
  const grouped = new Map();
  active().forEach(a => {
    const sym = stripSym(a.symbol); if (!sym || shownSym.has(sym)) return;
    if (a.strategy && autoNames.has(a.strategy)){ const g = grouped.get(a.strategy) || []; g.push(a); grouped.set(a.strategy, g); return; }
    oneAct(a);
  });
  grouped.forEach((g, strat) => {
    if (g.length === 1){ oneAct(g[0]); return; }
    const n = g.length, inTrade = g.filter(a => /long|short/i.test(String(a.state || ""))).length;
    out.push({key: "act:" + strat, u: 15, goto: "desk", id: idOf(strat, g[0].symbol),
      lab: String(strat), short: `${n} markets`,
      fields: [{f: "v", v: `${n} markets${inTrade ? `, ${inTrade} in a trade` : " watching"}`, cls: ""}]});
  });
  // 5c. no position open: the markets watched, as the live copy's marquee showed in their place
  if (!out.some(i => i.key.startsWith("pos:"))){
    const ws0 = d.ws, watch0 = [...((ws0 && ws0.streams) || []), ...((ws0 && ws0.polled) || [])].map(stripSym).filter(Boolean);
    if (watch0.length) out.push({key: "watch", u: 12, goto: "desk", lab: "Watching",
      short: `${watch0[0]}${watch0.length > 1 ? " +" + (watch0.length - 1) : ""}`,
      fields: [{f: "v", v: watch0.slice(0, 6).join(", "), cls: ""}]});
  }
  // 6. the next candle to close, among everything watched: the calm, always-useful fallback
  const next = active().filter(a => a.candle && isNum(a.candle.close_ts)).sort((a, b) => a.candle.close_ts - b.candle.close_ts)[0];
  if (next) out.push({msym: next.symbol, key: "candle", u: 10, goto: "desk", id: next.id || idOf(next.strategy, next.symbol),
    lab: "Next candle", short: `${stripSym(next.symbol)} ${fmtLeft(next.candle.close_ts - nowMs)}`,
    fields: [{f: "v", v: `${stripSym(next.symbol)} ${fmtLeft(next.candle.close_ts - nowMs)}`, cls: ""}]});
  out.sort((a, b) => b.u - a.u || (a.key < b.key ? -1 : 1));
  if (out.length) return out;
  // nothing live: one calm line, naming what is watched, never an empty bar
  const ws = d.ws, watch = [...((ws && ws.streams) || []), ...((ws && ws.polled) || [])].map(stripSym).filter(Boolean);
  const v = watch.length ? `Watching ${watch.slice(0, 4).join(", ")}` : "Nothing running right now";
  const vShort = watch.length ? `Watching ${watch[0]}${watch.length > 1 ? " +" + (watch.length - 1) : ""}` : "Nothing running";
  return [{key: "calm", u: 0, cls: "calm", goto: "desk", lab: "Desk", short: vShort, fields: [{f: "v", v, cls: ""}]}];
}
function stripItemHTML(it, short){
  const attr = it.id ? ` data-id="${esc(it.id)}"` : it.goto ? ` data-goto="${esc(it.goto)}"` : "";
  // a mark before the text when the item is about one market (the item carries its raw symbol);
  // the text is left exactly as it was built
  const mk = it.msym ? assetMark(it.msym) : "";
  if (short){
    // the phone form: no label chip, one short line that fits next to the Stop-all button at 360px
    const txt = it.short || it.fields.map(f => f.v).join(" ");
    return `<button type="button" class="ts-item short${it.cls ? " u-" + it.cls : ""}" data-k="${esc(it.key)}"${attr} title="${esc(it.lab)}: open">${mk}<span class="ts-f${it.cls ? " " + it.cls : ""}" data-f="short">${esc(txt)}</span></button>`;
  }
  const inner = it.fields.map(f => `<span class="ts-f${f.cls ? " " + f.cls : ""}" data-f="${esc(f.f)}">${esc(f.v)}</span>`).join(" ");
  return `<button type="button" class="ts-item${it.cls ? " u-" + it.cls : ""}" data-k="${esc(it.key)}"${attr} title="${esc(it.lab)}: open">`
    + `<span class="ts-lab">${esc(it.lab)}</span>${mk}${inner}</button>`;
}
function stripUpdateNums(el, items){
  // refresh only the value spans, leaving the scrolling track in place so the motion never restarts
  items.forEach(it => it.fields.forEach(f => {
    el.querySelectorAll(`[data-k="${CSS.escape(it.key)}"] [data-f="${CSS.escape(f.f)}"]`).forEach(n => {
      if (n.textContent !== f.v) n.textContent = f.v;
      const want = "ts-f" + (f.cls ? " " + f.cls : "");
      if (n.className !== want) n.className = want;
    });
  }));
}
// an item is "urgent" when it needs the person to look now: an approval, a position near its stop, or
// a position with no stop on record. Urgent items are pinned at the left and never scroll or fade.
const URGENT = 70;
// The live strip moves at one calm, constant speed whatever its length: a longer row of watched
// strategies must not scroll faster. The CSS keyframe moves the track by one whole segment (-50% of
// the two-segment track), so the loop time is that segment's width divided by this speed. The CSS
// `animation` shorthand keeps a sensible fallback duration for before this measures, or with no JS.
export const TS_PX_PER_SEC = 40;   // pixels per second, the one knob for the strip's pace
// The loop duration (CSS time string) for a segment of the given pixel width, at the constant speed.
// A wider segment (more items) gives a longer duration, so the on-screen speed stays the same.
export function tsStripDuration(segWidth){
  const w = Number(segWidth);
  if (!(w > 0)) return "";
  return Math.max(1, w / TS_PX_PER_SEC).toFixed(2) + "s";
}
// The current-time (ms) that keeps the within-loop progress unchanged when the loop duration changes.
// Changing animation-duration leaves the animation's elapsed time alone but reinterprets it against
// the new duration, so after a long run even a tiny width change would jump the strip; moving the
// animation to progress*newDuration restores the exact phase. Null when the inputs are not usable.
export function tsPhasedTime(currentMs, oldDurMs, newDurMs){
  if (typeof currentMs !== "number" || !isFinite(currentMs) || !(oldDurMs > 0) || !(newDurMs > 0)) return null;
  return ((currentMs % oldDurMs) / oldDurMs) * newDurMs;
}
let _stripPrev = new Set(), _stripRot = 0, _stripRotAt = 0, _tsResizeObs = null;
// Measure one segment and set the loop duration from it, so the pace stays constant whatever the
// length. Only writes when the duration actually changes (guarded by a 2-decimal string). When it
// does change on a running loop, the strip's phase is preserved (see tsPhasedTime) so it never jumps,
// and the animation is left in whatever play state hover/focus put it in (we never play or pause it).
function tsApplySpeed(track){
  if (!track) return;
  const seg = track.querySelector(".ts-seg");
  if (!seg) return;
  const dur = tsStripDuration(seg.getBoundingClientRect().width);
  if (!dur || track.dataset.dur === dur) return;
  let anim = null, newCT = null;
  if (typeof track.getAnimations === "function"){
    anim = track.getAnimations().find(a => a.animationName === "tsscroll");
    if (anim && anim.effect){
      const ct = anim.currentTime, od = anim.effect.getComputedTiming().duration;
      newCT = tsPhasedTime(typeof ct === "number" ? ct : null, od, parseFloat(dur) * 1000);
    }
  }
  track.dataset.dur = dur;
  track.style.animationDuration = dur;
  if (anim && newCT != null){ try { anim.currentTime = newCT; } catch (e){ /* keep the new pace even if phase cannot be set */ } }
}
function paintStrip(){
  const el = $("#strip"); if (!el) return;
  const items = stripItems();
  const urgent = items.filter(i => i.u >= URGENT), rest = items.filter(i => i.u < URGENT);
  const reduce = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const narrow = typeof innerWidth === "number" && innerWidth <= 760;
  if (narrow && !reduce){
    // phone: exactly ONE whole item at a time, in short form, never cut with an ellipsis. Rotate every
    // 4s through the urgent items when there are any; otherwise through the rest; a single calm line
    // when nothing is live. One item, so it always fits the 360px bar beside the title and Stop button.
    const pool = urgent.length ? urgent : (rest.length ? rest : items.slice(0, 1));
    if (pool.length > 1){ if (!_stripRotAt || now() - _stripRotAt > 4000){ _stripRot++; _stripRotAt = now(); } }
    else { _stripRot = 0; }
    const one = pool.length ? pool[_stripRot % pool.length] : null;
    const show = one ? [one] : [];
    const sig = "narrow|" + show.map(i => i.key + ":" + (i.short || "")).join("|");
    if (el.dataset.sig !== sig){ el.className = "topstrip narrow"; el.innerHTML = `<div class="ts-row">${show.map(i => stripItemHTML(i, true)).join("")}</div>`; el.dataset.sig = sig; }
    return;
  }
  const restList = reduce ? rest.slice(0, 6) : rest;
  const list = urgent.concat(restList);
  const mode = reduce ? "rm" : "scroll";
  const sig = mode + "|" + list.map(i => i.key).join("|");
  if (el.dataset.sig === sig){ stripUpdateNums(el, list); return; }
  const pinnedHTML = urgent.map(i => stripItemHTML(i)).join("");
  const restHTML = restList.map(i => stripItemHTML(i)).join("");
  // Pinned urgent items sit left, outside the faded mask. The rest go in the mask, static for now; if
  // they overflow we upgrade to a seamless scroll below. Reduced motion never scrolls.
  el.className = "topstrip" + (mode === "rm" ? " rm" : "");
  el.innerHTML = `<div class="ts-pinned">${pinnedHTML}</div><div class="ts-mask"><div class="ts-track rm"><span class="ts-seg">${restHTML}</span></div></div>`;
  el.dataset.sig = sig;
  // the previous track is gone with the innerHTML above; drop any observer that watched it
  if (_tsResizeObs){ _tsResizeObs.disconnect(); _tsResizeObs = null; }
  if (!reduce && restHTML){
    const mask = el.querySelector(".ts-mask"), track = el.querySelector(".ts-track");
    // only when the rest do not fit: duplicate the segment for a seamless loop and start the animation.
    // The duplicate is aria-hidden and inert so its buttons are not reachable by tab or assistive tech.
    if (mask && track && track.scrollWidth > mask.clientWidth + 2){
      track.classList.remove("rm");
      track.innerHTML = `<span class="ts-seg">${restHTML}</span><span class="ts-seg" aria-hidden="true" inert>${restHTML}</span>`;
      // set the loop time from the measured segment width, then keep it right if the segment's width
      // changes enough to matter (font, zoom, a number growing a digit) without a visible jump.
      tsApplySpeed(track);
      const seg = track.querySelector(".ts-seg");
      if (seg && typeof ResizeObserver === "function"){
        _tsResizeObs = new ResizeObserver(() => tsApplySpeed(track));
        _tsResizeObs.observe(seg);
      }
    }
  }
  // a brief highlight on items that are new since the last rebuild
  const keys = new Set(list.map(i => i.key));
  if (_stripPrev.size) list.forEach(it => { if (!_stripPrev.has(it.key)) el.querySelectorAll(`[data-k="${CSS.escape(it.key)}"]`).forEach(n => { n.classList.add("ts-new"); setTimeout(() => n.classList.remove("ts-new"), 1500); }); });
  _stripPrev = keys;
}

/* ── the Live sidebar (the strip, opened in full) ───────────────────────────────────────────────
   The same data the strip is built from, grouped and in full detail: the strip is this, minified.
   Four groups, most urgent first, each only from data the page already holds:
     Needs you  - an approval waiting, a position near its stop or with no stop, an order that failed
     Open now   - each open position, its P&L, its distance to the stop, its age
     Just happened - recent fills, closes, a stop that moved, a stop refused, a reject or a skip
     Running    - backtests in flight, recent signals, and the next candle to close (a live countdown)
   The whole desk state is one of three: urgent (something in Needs you), busy (groups but nothing
   urgent), or quiet (nothing live). railModel() is a pure read of S.data so it can be tested. */
function approvalSub(a){
  const bits = [];
  if (isNum(a.qty)) bits.push(`${a.qty}`);
  if (isNum(a.price)) bits.push(`at ${fmtP(a.price)}`);
  if (isNum(a.stop)) bits.push(`stop ${fmtP(a.stop)}`);
  return bits.join(", ");
}
/* A few plain words for why an order was refused, failed, rejected or skipped. The full text is in
   the Activity page; here it wraps to at most two lines, never cut in the middle. */
function shortReason(e){
  return rawReason(e) ? orderWords(e, ((S.data || {}).trading || {}).journal) : "";
}
/* The reason as it was written down, for the row's Details button. */
function rawReason(e){
  const r = (Array.isArray(e.reasons) ? e.reasons[0] : null) || e.reason || e.error || "";
  return String(r).replace(/\s+/g, " ").trim();
}
/* Small inline icons, coloured by the group through CSS (stroke:currentColor). */
const RI = {
  needs: '<path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17h.01"/>',
  open: '<rect x="3" y="4" width="18" height="7" rx="1.6"/><rect x="3" y="13" width="18" height="7" rx="1.6"/>',
  happened: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  running: '<path d="M3 12h4l2-6 3 12 2.5-8 1.5 4H21"/>'};
const riSvg = k => `<svg class="lr-gi" viewBox="0 0 24 24" aria-hidden="true">${RI[k]}</svg>`;

export function railModel(){
  const d = S.data || {}, tr = d.trading || {}, nowMs = now(), RECENT = 30 * 60 * 1000;
  const groups = [];
  // Needs you reads every position and failure on the books, every account trading now, whatever the
  // Account menu or the venue menu shows: a missing stop must never hide behind a view. Open now and
  // Just happened follow the view the pages show (the Account menu, then the venue menu).
  const positions = tr.positions || [];
  const inVenue = r => !r || !r.connection || gvHas(r.connection);
  const view = acctScoped(tr) || tr;
  const viewPos = (view.positions || []).filter(inVenue), viewJournal = (view.journal || []).filter(inVenue);
  const needHit = new Set();   // positions that also appear in Needs you (dedup marker in Open now)
  // 1. Needs you: the things that want a person now, each with its one action.
  const needs = [];
  (tr.approvals || tr.pending_approvals || []).forEach((a, i) => {
    const sym = stripSym(a.symbol); const id = a.strategy ? idOf(a.strategy, a.symbol) : "";
    const extra = approvalSub(a);
    needs.push({kind: "needs", key: "appr:" + (a.requested_at || i), side: a.side, goto: "activity", id,
      title: `${sym || "A trade"}${a.side ? " " + a.side : ""}`,
      line: "Waiting for you to confirm" + (extra ? ", " + extra : ""), action: "Review"});
  });
  positions.forEach(p => {
    const sym = stripSym(p.symbol); if (!sym) return;
    const id = p.strategy ? idOf(p.strategy, p.symbol) : "";
    const dist = positionStopDist(p), near = isNum(dist) && dist <= 1.5;
    const noStop = !isNum(p.stop) && !p.stop_order_id;
    if (noStop){ needs.push({kind: "needs", key: "nostop:" + (id || sym), side: p.side, goto: "positions", id,
      title: `${sym}${p.side ? " " + p.side : ""}`, line: "No stop on record", action: "Set a stop"}); needHit.add(id || sym); }
    else if (near){ needs.push({kind: "needs", key: "near:" + (id || sym), side: p.side, goto: "positions", id,
      title: `${sym}${p.side ? " " + p.side : ""}`, line: `${dist.toFixed(1)}% from its stop`,
      right: isNum(positionOpenPnl(p)) ? {v: stripUsd(positionOpenPnl(p)), cls: positionOpenPnl(p) >= 0 ? "up" : "down"} : null,
      action: "View"}); needHit.add(id || sym); }
  });
  (tr.journal || []).filter(e => e.event === "failed" && isNum(e.at) && nowMs - e.at * 1000 <= RECENT)
    .sort((a, b) => (b.at || 0) - (a.at || 0)).slice(0, 3).forEach(e => {
      const sym = stripSym(e.symbol); const id = e.strategy ? idOf(e.strategy, e.symbol) : "";
      needs.push({kind: "needs", key: "failed:" + sym + ":" + (e.at || 0), goto: "activity", id,
        title: `${sym || "An order"} could not be placed`, line: shortReason(e) || "The venue refused the order",
        wrap: true, at: e.at, action: "Details", ev: e});
    });
  if (needs.length) groups.push({id: "needs", title: "Needs you", items: needs});
  // 2. Open now: each open position -- side chip, P&L, a thin distance-to-stop bar.
  const open = [];
  viewPos.forEach(p => {
    const sym = stripSym(p.symbol); if (!sym) return;
    const id = p.strategy ? idOf(p.strategy, p.symbol) : "";
    const live = p.live || {}, pnl = positionOpenPnl(p);
    const dist = positionStopDist(p), openedAt = isNum(p.opened_at) ? p.opened_at : p.entry_ts;
    open.push({kind: "open", key: "open:" + (id || sym), side: p.side || "long", goto: "positions", id,
      title: sym, chip: p.side === "short" ? "Short" : "Long", chipcls: p.side === "short" ? "down" : "up",
      line: [p.strategy, isNum(openedAt) ? "opened " + ago(openedAt * 1000) : ""].filter(Boolean).join(", "),
      right: pnl != null ? {v: stripUsd(pnl), cls: pnl >= 0 ? "up" : "down"} : null,
      dist: isNum(dist) ? dist : null, flag: needHit.has(id || sym)});
  });
  if (open.length) groups.push({id: "open", title: "Open now", items: open});
  // 3. Just happened: a compact timeline, newest first, split Today / Earlier.
  const EVW = {opened: "Opened", closed: "Closed", stop_moved: "Stop moved", open_unprotected: "Stop refused",
    rejected: "Rejected", skipped: "Skipped", switched_off: "Switched off"};
  const dayStart = new Date(); dayStart.setHours(0, 0, 0, 0); const todayMs = dayStart.getTime();
  const HAPP = 12 * 60 * 60 * 1000;   // the timeline reaches back further than the urgent windows
  const happened = [];
  viewJournal.filter(e => EVW[e.event] && isNum(e.at) && nowMs - e.at * 1000 <= HAPP)
    .sort((a, b) => (b.at || 0) - (a.at || 0)).slice(0, 8).forEach(e => {
      const sym = stripSym(e.symbol) || "A trade"; const id = e.strategy ? idOf(e.strategy, e.symbol) : "";
      let line = "", right = null, bad = false, why = null;
      if (e.event === "closed"){ if (isNum(e.pnl)) right = {v: stripUsd(e.pnl), cls: e.pnl >= 0 ? "up" : "down"};
        line = [e.side, isNum(e.exit) ? "at " + fmtP(e.exit) : "", e.strategy].filter(Boolean).join(", "); }
      else if (e.event === "opened"){ line = [e.side, isNum(e.entry) ? "at " + fmtP(e.entry) : "", e.strategy].filter(Boolean).join(", "); }
      else if (e.event === "stop_moved"){ line = (isNum(e.stop_from) && isNum(e.stop_to)) ? `from ${fmtP(e.stop_from)} to ${fmtP(e.stop_to)}`
          : (isNum(e.stop_to) ? `to ${fmtP(e.stop_to)}` : "trailing stop"); }
      else if (e.event === "open_unprotected"){ line = "Opened without a stop on record"; bad = true; }
      else if (e.event === "switched_off"){ line = "By your rule: " + (e.reason || "no new entries"); bad = true; }
      else { line = shortReason(e) || (e.event === "rejected" ? "The venue refused the signal" : "Skipped this signal"); bad = e.event === "rejected"; why = e; }
      happened.push({kind: "happened", key: "j:" + e.event + ":" + sym + ":" + (e.at || 0), goto: "activity", id,
        verb: EVW[e.event], title: sym, line, right, at: e.at, wrap: true, bad, ev: why,
        bucket: (e.at * 1000 >= todayMs) ? "Today" : "Earlier"});
    });
  if (happened.length) groups.push({id: "happened", title: "Just happened", items: happened});
  // 4. Running: backtests (progress bar), recent signals, and the next candle (countdown).
  const running = [];
  ((d.running || (d.ws && d.ws.running)) || []).forEach(r => {
    const sym = stripSym(r.symbol || ""), id = r.strategy ? idOf(r.strategy, r.symbol) : "";
    const pct = isNum(r.progress) ? `${Math.round(Math.max(0, Math.min(1, r.progress)) * 100)}%` : "";
    running.push({kind: "running", key: "bt:" + (r.strategy || sym || "bt"), goto: "desk", id,
      title: [r.strategy, sym].filter(Boolean).join(" ") || "A backtest",
      line: [r.phase, pct].filter(Boolean).join(", "), progress: isNum(r.progress) ? r.progress : null});
  });
  (sigLog() || []).filter(sg => { const ts = sg.logged_at ? sg.logged_at * 1000 : sg.bar_ts; return isNum(ts) && nowMs - ts <= RECENT; })
    .slice(0, 3).forEach(sg => {
      const sym = stripSym(sg.symbol); if (!sym) return;
      running.push({kind: "running", key: "sig:" + sym + ":" + (sg.logged_at || sg.bar_ts || ""), goto: "desk",
        id: sg.strategy ? idOf(sg.strategy, sg.symbol) : "", title: `${actWord(sg.action)} ${sym}`,
        titlecls: actCls(sg.action), line: sg.strategy || "Signal"});
    });
  const next = active().filter(a => a.candle && isNum(a.candle.close_ts)).sort((a, b) => a.candle.close_ts - b.candle.close_ts)[0];
  if (next) running.push({kind: "running", key: "candle", goto: "desk", id: next.id || idOf(next.strategy, next.symbol),
    title: stripSym(next.symbol), line: "Next candle", cd: next.id || idOf(next.strategy, next.symbol)});
  if (running.length) groups.push({id: "running", title: "Running", items: running});
  const state = needs.length ? "urgent" : groups.length ? "busy" : "quiet";
  // the one-line summary: total open P&L and how many need the user
  let openPnl = null; viewPos.forEach(p => { const v = positionOpenPnl(p); if (isNum(v)) openPnl = (openPnl || 0) + v; });
  const ws = d.ws, watch = [...((ws && ws.streams) || []), ...((ws && ws.polled) || [])].map(stripSym).filter(Boolean);
  return {state, needsCount: needs.length, openCount: open.length, openPnl, groups, watch};
}
/* One consistent row: a left mark (side colour or the group icon), the subject in bold with one
   short line under it, and the number + time right-aligned in a fixed column. */
function railRowHTML(it){
  const attr = it.id ? ` data-id="${esc(it.id)}"` : it.goto ? ` data-goto="${esc(it.goto)}"` : "";
  const markCls = it.side === "short" ? " down" : it.side ? " up" : it.bad ? " warn" : "";
  const dot = (it.kind === "open" && it.flag) ? '<i class="lr-flag" title="Also needs you"></i>' : "";
  const mark = `<span class="lr-mk${markCls}" aria-hidden="true"></span>`;
  const verb = it.verb ? `<span class="lr-verb">${esc(it.verb)}</span> ` : "";
  const chip = it.chip ? `<span class="lr-chip ${it.chipcls || ""}">${esc(it.chip)}</span>` : "";
  const title = `<span class="lr-ttl${it.titlecls ? " " + it.titlecls : ""}">${verb}${esc(it.title)}</span>`;
  const line = it.cd ? `<span class="lr-sub">${esc(it.line)} <span class="lr-cd" data-cd="${esc(it.cd)}"></span></span>`
    : it.line ? `<span class="lr-sub${it.wrap ? " wrap" : ""}">${esc(it.line)}</span>` : "";
  const bar = isNum(it.progress)
    ? `<span class="lr-prog"><i style="width:${Math.round(Math.max(0, Math.min(1, it.progress)) * 100)}%"></i></span>`
    : (it.kind === "open" && isNum(it.dist))
      ? `<span class="lr-dist${it.dist <= 1.5 ? " near" : ""}" title="${it.dist.toFixed(1)}% to stop"><i style="width:${Math.max(4, Math.min(100, 100 - it.dist * 7))}%"></i></span>`
      : "";
  const val = it.right ? `<span class="lr-val ${it.right.cls || ""}">${esc(it.right.v)}</span>` : "";
  // a refused or failed order: a real Details button beside the row (a button cannot hold a button),
  // with the reason as it was written down
  const det = it.ev ? detailsButton(it.ev.detail || rawReason(it.ev), "Why the venue refused", it.line) : "";
  const act = it.action && !det ? `<span class="lr-act">${esc(it.action)}</span>` : "";
  const time = isNum(it.at) ? `<span class="lr-when">${esc(fmtFeedTime(it.at * 1000))}</span>` : "";
  const row = `<button type="button" class="lr-row lr-r-${it.kind}" data-k="${esc(it.key)}"${attr}>
      ${mark}<span class="lr-rc"><span class="lr-l1">${chip}${title}${dot}</span>${line}${bar}</span>
      <span class="lr-rr">${val}${act}${time}</span>
    </button>`;
  return det ? `<div class="lr-rowd">${row}${det}</div>` : row;
}
// group collapse is remembered per computer; a collapsed group keeps its head and count
const RAIL_GRP_KEY = "ota-rail-grp";
function collapsedSet(){ try { return new Set(JSON.parse(localStorage.getItem(RAIL_GRP_KEY) || "[]")); } catch (e){ return new Set(); } }
function saveCollapsed(s){ try { localStorage.setItem(RAIL_GRP_KEY, JSON.stringify([...s])); } catch (e){ /* private mode */ } }
function groupHTML(g){
  const collapsed = collapsedSet().has(g.id);
  const rows = (g.id === "happened") ? happenedRows(g.items) : g.items.map(railRowHTML).join("");
  return `<details class="lr-grp lr-${g.id}"${collapsed ? "" : " open"} data-grp="${g.id}"${g.id === "happened" ? ' aria-live="polite"' : ""}>
      <summary class="lr-gh">${riSvg(g.id)}<span class="lr-gt">${esc(g.title)}</span><span class="lr-gn">${g.items.length}</span>
        <svg class="lr-gcv" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 10l4 4 4-4"/></svg></summary>
      <div class="lr-rows">${rows}</div>
    </details>`;
}
// Just happened is a timeline: a thin "Today" / "Earlier" divider only where both appear
function happenedRows(items){
  let out = "", last = null;
  items.forEach(it => { if (it.bucket !== last){ out += `<div class="lr-tdiv">${esc(it.bucket)}</div>`; last = it.bucket; } out += railRowHTML(it); });
  return out;
}
let _railPrev = new Set(), _railWired = false;
export function paintRail(){
  const body = $("#liveBody"); if (!body) return;
  const m = railModel();
  // the badge keeps the amber count (how many need the user) and the desk state while collapsed
  const tcount = $("#liveToggleCount");
  if (tcount){ const t = m.needsCount ? String(m.needsCount) : ""; if (tcount.textContent !== t) tcount.textContent = t; }
  const tog = $("#conn"); if (tog && tog.dataset.state !== m.state) tog.dataset.state = m.state;
  if (document.body && document.body.dataset.railstate !== m.state) document.body.dataset.railstate = m.state;
  if (!_railWired){   // persist group collapse (toggle does not bubble, so capture it)
    body.addEventListener("toggle", e => { const el = e.target.closest && e.target.closest("[data-grp]"); if (!el) return;
      const s = collapsedSet(); el.open ? s.delete(el.dataset.grp) : s.add(el.dataset.grp); saveCollapsed(s); }, true);
    _railWired = true;
  }
  // a stable signature of the structure (not the live countdown, which paints in place via data-cd)
  const sig = m.state + "|" + m.groups.map(g => g.id + ":" + g.items.map(i => i.key + (i.line || "") + (i.right ? i.right.v : "") + (isNum(i.dist) ? i.dist.toFixed(1) : "")).join(",")).join("|");
  if (body.dataset.sig === sig) return;
  let html;
  if (!m.groups.length){
    const w = m.watch.length ? `Watching ${esc(m.watch.slice(0, 6).join(", "))}.` : "Nothing is running right now.";
    html = `<div class="lr-quiet"><div class="lr-qmk"></div><p class="lr-qh">All quiet</p><p class="lr-qp">${w} New fills, closes and signals show up here.</p></div>`;
  } else {
    const pnl = isNum(m.openPnl) ? `<span class="lr-sm-pnl ${m.openPnl >= 0 ? "up" : "down"}">${esc(stripUsd(m.openPnl))}</span> open` : "";
    const need = m.needsCount ? `<span class="lr-sm-need">${m.needsCount} need${m.needsCount === 1 ? "s" : ""} you</span>` : (m.openCount ? "all clear" : "");
    const summary = (pnl || need) ? `<div class="lr-summary">${pnl}${pnl && need ? '<span class="lr-sm-sep"></span>' : ""}${need}</div>` : "";
    html = summary + m.groups.map(groupHTML).join("");
  }
  body.innerHTML = html;
  body.dataset.sig = sig;
  // a gentle one-time highlight on rows that are new since the last structural build
  const keys = new Set();
  m.groups.forEach(g => g.items.forEach(i => keys.add(i.key)));
  if (_railPrev.size) keys.forEach(k => { if (!_railPrev.has(k)) body.querySelectorAll(`[data-k="${CSS.escape(k)}"]`).forEach(n => { n.classList.add("lr-new"); setTimeout(() => n.classList.remove("lr-new"), 1600); }); });
  _railPrev = keys;
}

/* The rail's "Live data" card says the same thing as the topbar, in a sentence. */
/** A short phrase for the last thing Claude did, only ever a Claude journal action, never a
 *  stop-loss close at the exchange. */
function claudeShort(e){
  if (!e) return "";
  if (e.event === "trade_settings"){
    const sym = e.symbol || "";
    return e.mode === "auto" ? `set ${sym} to auto`.trim()
      : e.mode === "ask" ? `set ${sym} to ask-first`.trim()
      : `trading off for ${sym}, still on paper`.replace(" for ,", ",");   // mode off: not "stopped watching"
  }
  if (e.event === "weights_set") return "changed the strategy weights";
  if (e.event === "kill_switch") return e.on ? "used the kill switch" : "cleared the kill switch";
  if (e.event === "limits_set") return "changed the limits";
  if (e.event === "switch_off_rule") return `${e.cleared ? "cleared" : "set"} a switch-off rule`;
  if (e.event === "event_pause_set") return "changed the pause around big news";
  if (e.event === "size_rule_set") return "changed the trade size while losing";
  if (e.event === "news_check") return e.symbol ? `checked the news for ${e.symbol}` : "checked the news";
  return String(e.event || "").replace(/_/g, " ");
}
/* Item 12 / round 6: the sidebar's per-connection mini-cards and the "Live data" status card are
   gone; the Overview account card carries value, P&L, room and open trades, and the brand header
   below carries the live state. This only paints the brand header now. `watching` is unused. */
export function paintSideState(s, txt, watching){
  // the brand header: the version rides on the title line; the status line is just the state and
  // the last update. No dot: the state word carries its own colour (the nav-count dots are gone too)
  const ver = $("#brandVer");
  if (ver){ const v = S.data && S.data.version, vh = v ? "v" + esc(v) : ""; if (ver._h !== vh){ ver.innerHTML = vh; ver._h = vh; } }
  const bs = $("#brandStat");
  if (bs){
    const upd = S.lastMsg ? fmtClock(S.lastMsg, true) : "";
    // no status dot: the state word carries its own colour; a comma, not a middot, joins state and time
    const tone = s === "live" ? "up" : s === "stopped" ? "down" : s === "wait" ? "warn" : "";
    const html = `<span class="${tone ? "tone-" + tone : ""}">${esc(txt)}</span>${upd ? `<span class="brand-upd">${esc(upd)}</span>` : ""}`;
    if (bs._h !== html){ bs.innerHTML = html; bs._h = html; }
  }
}
export function applyFlash(){
  const t = Date.now();
  S.flash.forEach((until, key) => {
    if (t > until){ S.flash.delete(key); return; }
    document.querySelectorAll(`[data-sig="${CSS.escape(key)}"]:not(.sig-flash)`).forEach(el => el.classList.add("sig-flash"));
  });
  S.flashId.forEach((until, id) => {
    if (t > until){ S.flashId.delete(id); return; }
    document.querySelectorAll(`.row[data-id="${CSS.escape(id)}"]:not(.sig-flash)`).forEach(el => {
      el.classList.add("sig-flash"); setTimeout(() => el.classList.remove("sig-flash"), 1700);
    });
  });
}
