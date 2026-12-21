/** The signal feed, and the per-tick updates that do not re-render. */
import {$, DASH, cls, esc, fmtPct, isNum} from "./util.js";
import {S, actCls, actWord, active, byId, fmtClock, fmtDT, fmtFeedTime, fmtP, fmtUsd, idOf, now, p2, sigKey, sigLog, upnl} from "./state.js";
import {accountLabel, exName, markHTML, paintExpiry, stakesTag, venueOf} from "./trading.js";
import {stratHref} from "./desk.js";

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
    return `<div class="frow ${open ? "is-open" : ""}" data-sig="${esc(key)}">
      <button class="fline" data-sigopen="${esc(key)}" aria-expanded="${open}">
        <span class="t">${fmtFeedTime(ts)}</span>
        <span class="a ${actCls(s.action)}">${actWord(s.action)}</span>
        <span class="sym ell">${esc(s.symbol)}</span>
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
      el.textContent = c ? `Range ${fmtP(c.low)} – ${fmtP(c.high)}` : "";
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
  paintMarquee();
}

/* The topbar live ticker, split into two halves so the dashboard reads as alive at a glance:
   the LEFT half is open positions (symbol, side, live P&L); the RIGHT half is what is running now
   (any backtest in progress with its phase, then the live/paper strategies and what each is doing).
   Each item is clickable and opens its page. Real data only; rebuilt only when the text changes so
   the slow scroll never jumps. On a phone only the positions half shows. */
const _mqSym = s => String(s || "").replace(/(USDT|USDC|USD|PERP)$/i, "") || String(s || "");
function mqPositions(){
  const pos = (S.data && S.data.trading && S.data.trading.positions) || [];
  const out = pos.map(p => {
    const sym = _mqSym(p.symbol); if (!sym) return null;
    const live = p.live || {}, pnl = isNum(live.unrealized_pnl) ? live.unrealized_pnl : null;
    const money = pnl != null ? ` <b class="${pnl >= 0 ? "up" : "down"}">${pnl >= 0 ? "+" : "−"}${esc(fmtUsd(Math.abs(pnl)))}</b>` : "";
    const sideCls = p.side === "long" ? "up" : p.side === "short" ? "down" : "mut";
    return {id: p.strategy ? idOf(p.strategy, p.symbol) : "", goto: "desk",
      html: `${esc(sym)}${p.side ? ` <b class="${sideCls}">${esc(p.side)}</b>` : ""}${money}`};
  }).filter(Boolean);
  if (out.length) return out;
  const ws = S.data && S.data.ws, watch = [...((ws && ws.streams) || []), ...((ws && ws.polled) || [])];
  return watch.map(s => ({goto: "desk", html: esc(_mqSym(s))}));
}
function mqRunning(){
  const out = [];
  // a backtest in progress, with its phase, when the snapshot carries one
  const running = (S.data && S.data.running) || (S.data && S.data.ws && S.data.ws.running) || [];
  for (const r of running){
    const sym = _mqSym(r.symbol || ""), ph = esc(r.phase || "running");
    out.push({goto: "library", html: `${esc(r.strategy || sym || "backtest")}${sym ? " " + esc(sym) : ""} <b class="warn">${ph}</b>`});
  }
  // the live / paper strategies and what each is doing right now
  for (const a of active()){
    const sym = _mqSym(a.symbol); if (!sym) continue;
    const st = a.state || "watching";
    const cls = /long/i.test(st) ? "up" : /short/i.test(st) ? "down" : "mut";
    out.push({id: a.id || (a.strategy ? idOf(a.strategy, a.symbol) : ""), goto: "desk",
      html: `${esc(sym)} <b class="${cls}">${esc(st)}</b>`});
  }
  return out;
}
function mqHalfHTML(items, idle){
  if (!items.length) return `<span class="tm-idle">${esc(idle)}</span>`;
  const seg = items.map(it => {
    const attr = it.id ? ` data-id="${esc(it.id)}"` : it.goto ? ` data-goto="${esc(it.goto)}"` : "";
    return `<button class="tm-item" type="button"${attr}>${it.html}</button>`;
  }).join('<span class="tm-dot">·</span>');
  return `<div class="tm-track"><span class="tm-seg">${seg}</span><span class="tm-seg" aria-hidden="true">${seg}</span></div>`;
}
function paintMarquee(){
  const el = $("#marquee");
  if (!el) return;
  const pos = mqPositions(), run = mqRunning();
  const key = JSON.stringify([pos.map(p => p.html), run.map(r => r.html)]);
  if (el.dataset.k === key) return;              // nothing changed: leave the scroll running
  el.dataset.k = key;
  el.innerHTML = `<div class="tm-half tm-pos">${mqHalfHTML(pos, "No open positions")}</div>`
    + `<span class="tm-split" aria-hidden="true"></span>`
    + `<div class="tm-half tm-run">${mqHalfHTML(run, "Nothing running")}</div>`;
  el.classList.add("on");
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
  if (e.event === "kill_switch") return e.on ? "used the kill switch" : "cleared the kill switch";
  if (e.event === "limits_set") return "changed the limits";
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
