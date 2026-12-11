/** The signal feed, and the per-tick updates that do not re-render. */
import {$, DASH, cls, esc, fmtPct, isNum} from "./util.js";
import {S, actCls, actWord, active, byId, fmtClock, fmtDT, fmtFeedTime, fmtP, idOf, now, p2, sigKey, sigLog, upnl} from "./state.js";
import {aiNoteHTML, paintExpiry} from "./trading.js";

/* ── active: watchlist ──────────────────── */

/* ── active: detail ─────────────────────── */
export function tradeSig(t){ return t ? `${t.side}|${t.entry}|${t.entry_ts}|${t.just_entered ? 1 : 0}` : ""; }

/* ── active: signal feed + account ──────── */
// The feed renders in two places now - the rail here and a card on the Desk - so it is one
// function. Two copies would drift, and the accordion state is shared either way.
export function feedHTML(limit){
  const log = sigLog().slice(0, limit);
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
        <div class="lv">${fmtDT(ts)}${aiNoteHTML(s)}</div>
        ${byId(id) ? `<button class="link" data-id="${esc(id)}">Open ${esc(s.strategy)} →</button>` : ""}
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
    } else if (f === "ppnl"){
      // a paper position's open profit at the live price; the paper run itself, not the backtest
      const e = Number(el.dataset.entry), d = el.dataset.side === "short" ? -1 : 1;
      const v = isNum(it.price) && e ? (it.price - e) / e * 100 * d : null;
      const t = v === null ? "" : fmtPct(v);
      if (el.textContent !== t){ el.textContent = t; el.className = cls(v); }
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
  let s = "live", txt = "Live";
  if (!S.sse){ s = "wait"; txt = S.data ? "Reconnecting…" : "Connecting…"; }
  else if (ws && (ws.polled || []).length && ws.polled_ok === false){ s = "wait"; txt = "Market feed retrying…"; }
  else if (ws && (ws.polled || []).length && !(ws.streams || []).length){ s = "live"; txt = "Live"; }   // polled source: no socket to connect
  else if (ws && ws.connected === false && active().length){ s = "wait"; txt = "Market feed reconnecting…"; }
  else if (!active().length){ s = "idle"; txt = "Connected"; }
  if (conn.dataset.s !== s) conn.dataset.s = s;
  if ($("#conn-text").textContent !== txt) $("#conn-text").textContent = txt;
  const u = S.lastMsg ? `Updated ${fmtClock(S.lastMsg, true)}` : "";
  if ($("#upd").textContent !== u) $("#upd").textContent = u;
  paintExpiry();
  const watching = [...((ws && ws.streams) || []), ...((ws && ws.polled) || [])];
  conn.title = watching.length
    ? `Live prices from ${((ws && ws.sources) || ["the market"]).join(", ")}: ${watching.join(", ")}`
    : "Live prices start when you activate a strategy.";
  paintSideState(s, txt, watching.length);
}

/* The rail's "Live data" card says the same thing as the topbar, in a sentence. */
export function paintSideState(s, txt, watching){
  const dot = $("#sideDot"), el = $("#sideState");
  if (!dot || !el) return;
  const line = s !== "live" ? txt
    : watching ? `Streaming ${watching} market${watching === 1 ? "" : "s"}` : "Live";
  if (dot.dataset.s !== s) dot.dataset.s = s;
  if (el.textContent !== line) el.textContent = line;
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
