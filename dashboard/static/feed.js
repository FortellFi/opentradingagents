/** The signal feed, and the per-tick updates that do not re-render. */
import {$, DASH, cls, esc, fmtPct, isNum} from "./util.js";
import {assetMark} from "./assetmark.js";
import {S, actCls, actWord, active, byId, fmtClock, fmtDT, fmtFeedTime, fmtP, fmtUsd, idOf, now, p2, sigKey, sigLog, upnl} from "./state.js";
import {accountLabel, exName, markHTML, paintExpiry, stakesTag, venueOf} from "./trading.js";
import {stratHref} from "./desk.js";
import {positionStopDist} from "./desk-v3.js";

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
    const levels = [isNum(s.stop) ? `stop ${fmtP(s.stop)}` : "", isNum(s.target) ? `target ${fmtP(s.target)}` : ""].filter(Boolean).join(" · ");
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
        <span class="who ell">${esc(s.strategy)}${s.timeframe ? " · " + esc(s.timeframe) : ""}</span>
      </button>${detail}
    </div>`;
  }).join("") : "";
}


/* ── live paint (no re-render) ──────────── */
export function paintLive(only, prev){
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
  else if (polled.length && ws.polled_ok === false){ s = "wait"; txt = "Market feed retrying…"; }
  else if (!active().length){ s = "idle"; txt = "Connected"; }
  // a polled source has no socket to connect, so a down socket (ws.connected false) is not a
  // fault when nothing needs a stream: it is Live. "polled" lives in the hover, not the pill.
  else if (!streams.length && polled.length){ s = "live"; txt = "Live"; }
  else if (ws && ws.connected === false && streams.length){ s = "wait"; txt = "Market feed reconnecting…"; }
  if (killed){ s = "stopped"; txt = "Trading stopped"; }
  const polledLive = s === "live" && !streams.length && polled.length;
  if (conn.dataset.s !== s) conn.dataset.s = s;
  if ($("#conn-text").textContent !== txt) $("#conn-text").textContent = txt;
  const u = S.lastMsg ? `Updated ${fmtClock(S.lastMsg, true)}` : "";
  if ($("#upd").textContent !== u) $("#upd").textContent = u;
  paintExpiry();
  const watching = [...((ws && ws.streams) || []), ...((ws && ws.polled) || [])];
  const polledNote = polledLive ? "\nPolled source: prices by polling, no live socket needed." : "";
  conn.title = (killed ? "Trading is stopped: the kill switch is on. No orders are placed until you resume.\n" : "")
    + (watching.length
    ? `Live prices from ${((ws && ws.sources) || ["the market"]).join(", ")}: ${watching.join(", ")}`
    : "Live prices start when you activate a strategy.") + polledNote;
  paintSideState(s, txt, watching.length);
  paintRemote();
  paintStrip();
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
function stripItems(){
  const d = S.data || {}, tr = d.trading || {}, nowMs = now(), RECENT = 10 * 60 * 1000, out = [];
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
    const pnl = isNum(live.unrealized_pnl) ? live.unrealized_pnl : null;
    const dist = positionStopDist(p);
    const near = isNum(dist) && dist <= 1.5;
    const noStop = !isNum(p.stop) && !p.stop_order_id;
    const id = p.strategy ? idOf(p.strategy, p.symbol) : "";
    const fields = [{f: "sym", v: sym + (p.side ? " " + p.side : ""), cls: p.side === "short" ? "down" : "up"}];
    if (noStop) fields.push({f: "nostop", v: "no stop", cls: "warn"});
    if (near) fields.push({f: "near", v: `${dist.toFixed(1)}% to stop`, cls: "warn"});
    if (pnl != null) fields.push({f: "pnl", v: stripUsd(pnl), cls: pnl >= 0 ? "up" : "down"});
    const short = noStop ? `${sym} no stop` : near ? `${sym} ${dist.toFixed(1)}% to stop` : pnl != null ? `${sym} ${stripUsd(pnl)}` : sym;
    out.push({msym: p.symbol, key: "pos:" + (id || sym), u: noStop ? 85 : near ? 80 : 40, cls: (noStop || near) ? "warn" : "",
      goto: "positions", id, lab: noStop ? "No stop" : near ? "Near stop" : "Open", short, fields});
  });
  // 3. a fill or close from the journal in the last few minutes
  (tr.journal || []).filter(e => (e.event === "opened" || e.event === "closed") && isNum(e.at) && nowMs - e.at * 1000 <= RECENT)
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
      fields: [{f: "v", v: `${who} \u00b7 ${ph}${pct}`, cls: "warn"}]});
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
let _stripPrev = new Set(), _stripRot = 0, _stripRotAt = 0;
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
  if (!reduce && restHTML){
    const mask = el.querySelector(".ts-mask"), track = el.querySelector(".ts-track");
    // only when the rest do not fit: duplicate the segment for a seamless loop and start the animation.
    // The duplicate is aria-hidden and inert so its buttons are not reachable by tab or assistive tech.
    if (mask && track && track.scrollWidth > mask.clientWidth + 2){
      track.classList.remove("rm");
      track.innerHTML = `<span class="ts-seg">${restHTML}</span><span class="ts-seg" aria-hidden="true" inert>${restHTML}</span>`;
    }
  }
  // a brief highlight on items that are new since the last rebuild
  const keys = new Set(list.map(i => i.key));
  if (_stripPrev.size) list.forEach(it => { if (!_stripPrev.has(it.key)) el.querySelectorAll(`[data-k="${CSS.escape(it.key)}"]`).forEach(n => { n.classList.add("ts-new"); setTimeout(() => n.classList.remove("ts-new"), 1500); }); });
  _stripPrev = keys;
}

const REMOTE_TIP = {
  read: "You are on the remote link.\nYou can: see everything.\nTo stop or change anything: use the computer that runs the dashboard.",
  view: "You are on the remote link.\nYou can: see everything, and press Stop all trading, which closes every open position at once, or Stop new trades.\nEverything else: on the computer that runs the dashboard.",
  full: "You are on the remote link.\nYou can: everything except entering exchange keys.\nUpdates: every few seconds.",
  keys: "You are on the remote link.\nYou can: everything, keys included.\nKeys typed here pass through the tunnel company's servers.",
};
/* A calm pill that names what the remote link may do. Hidden on this computer's own page. */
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
  if (e.event === "event_pause_set") return "changed the pause around big news";
  if (e.event === "news_check") return e.symbol ? `checked the news for ${e.symbol}` : "checked the news";
  return String(e.event || "").replace(/_/g, " ");
}
/* Item 12 / round 6: the sidebar's per-connection mini-cards and the "Live data" status card are
   gone; the Overview account card carries value, P&L, room and open trades, and the brand header
   below carries the live state. This only paints the brand header now. `watching` is unused. */
export function paintSideState(s, txt, watching){
  // the brand header: the version rides on the title line; the status line is just the state and
  // the last update, with one small state dot (the nav-count dots are gone)
  const ver = $("#brandVer");
  if (ver){ const v = S.data && S.data.version, vh = v ? "v" + esc(v) : ""; if (ver._h !== vh){ ver.innerHTML = vh; ver._h = vh; } }
  const bs = $("#brandStat");
  if (bs){
    const upd = S.lastMsg ? fmtClock(S.lastMsg, true) : "";
    const html = `<i class="nv-dot${s === "live" ? " nv-live" : s === "stopped" ? " nv-stopped" : ""}"></i><span>${esc(txt)}${upd ? " · " + esc(upd) : ""}</span>`;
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
