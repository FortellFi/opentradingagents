/** Formatting, escaping and the two DOM helpers everything else leans on.
 *
 * No imports: this is the bottom of the graph. */
export const $ = sel => document.querySelector(sel);
export const esc = s => String(s ?? "").replace(/[&<>"']/g,
  c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
export const MINUS = "−";
export const DASH = "n/a";
export const isNum = v => typeof v === "number" && isFinite(v);
export const sign = v => v > 0 ? "+" : v < 0 ? MINUS : "";
export const cls = v => v > 0 ? "up" : v < 0 ? "down" : "";
export const fmtPct = (v, d = 2) => isNum(v) ? `${sign(v)}${Math.abs(v).toFixed(d)}%` : DASH;
/** No sign: the sentence around it already says "made", "lost", "Up" or "worst drop". */
export const pct1 = v => isNum(v) ? `${Math.abs(v).toFixed(1)}%` : DASH;
export const trim = (t, n) => t.length > n ? t.slice(0, n - 1).replace(/\s+\S*$/, "") + "…" : t;

/** The one copy-to-clipboard helper for every copy button. On success it swaps an icon button to a
 *  check (a text button to "Copied") and sets the tooltip to "Copied" for ~1.5s; on failure it shows
 *  "Copy failed". The original icon, label and tooltip are always restored, and repeat clicks keep it. */
export const CHECK_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`;
export function copyWithFeedback(btn, text){
  const show = ok => {
    if (btn.dataset.corig == null){ btn.dataset.corig = btn.innerHTML; btn.dataset.ctitle = btn.getAttribute("title") || ""; btn.dataset.clabel = btn.getAttribute("aria-label") || ""; }
    const iconBtn = !btn.textContent.trim();
    if (ok){ btn.innerHTML = iconBtn ? CHECK_ICON : "Copied"; btn.classList.add("copied"); }
    else { btn.innerHTML = iconBtn ? btn.dataset.corig : "Copy failed"; btn.classList.remove("copied"); }
    btn.setAttribute("title", ok ? "Copied" : "Copy failed");
    btn.setAttribute("aria-label", ok ? "Copied" : "Copy failed");
    clearTimeout(btn._ct);
    btn._ct = setTimeout(() => {
      btn.innerHTML = btn.dataset.corig; btn.classList.remove("copied");
      if (btn.dataset.ctitle) btn.setAttribute("title", btn.dataset.ctitle); else btn.removeAttribute("title");
      if (btn.dataset.clabel) btn.setAttribute("aria-label", btn.dataset.clabel); else btn.removeAttribute("aria-label");
      delete btn.dataset.corig; delete btn.dataset.ctitle; delete btn.dataset.clabel;
    }, 1500);
  };
  try {
    const p = navigator.clipboard && navigator.clipboard.writeText(text);
    if (p && typeof p.then === "function") p.then(() => show(true), () => show(false)); else show(!!navigator.clipboard);
  } catch (e){ show(false); }
}

/* ── the real market behind a stock that trades 24/7 ─────────────────────────
   One line in this device's own time zone, from the times the server sends with an open trade
   (dashboard/sessions.py): "US market opens Mon 8:00 PM", "US market open now, closes Tue 2:30 AM",
   "US market closed for Christmas, opens Mon 8:00 PM". Read against the clock here, so it turns at the
   bell without a new read. Empty for a market with no hours (crypto, commodities, FX). */
export function marketHoursText(h, at = Date.now()){
  if (!h || !isNum(h.closes_at)) return "";
  const m = h.market || "The market";
  const clock = ms => { const d = new Date(ms);
    return `${d.toLocaleDateString("en-US", {weekday: "short"})} ${d.toLocaleTimeString("en-US", {hour: "numeric", minute: "2-digit"}).replace(/\s/g, " ")}`; };
  if (at >= h.closes_at) return `${m} closed`;
  if (h.open || (isNum(h.opens_at) && at >= h.opens_at)) return `${m} open now, closes ${h.early_close ? "early " : ""}${clock(h.closes_at)}`;
  if (!isNum(h.opens_at)) return "";
  return h.holiday ? `${m} closed for ${h.holiday}, opens ${clock(h.opens_at)}` : `${m} opens ${clock(h.opens_at)}`;
}
export function marketHoursLine(h){ const t = marketHoursText(h); return t ? `<span class="mkth">${esc(t)}</span>` : ""; }

/** Turn a raw venue/engine error into one short, plain sentence, never shown to the user as
 *  raw JSON or an HTTP method/path/status. Known codes map to fixed wording; otherwise we lift
 *  the venue's own "message"/"error" sentence out of any JSON body; otherwise a generic line.
 *  The RAW text is the caller's to keep behind a tooltip or a details disclosure, never the
 *  headline. Pure and import-free, so every surface (Desk, feed, alerts, strategy page, toasts)
 *  shares one rule. */
export function friendlyError(text){
  // The journal carries the reason as a `reasons` list (sometimes more than one); older rows used
  // `reason` or `error`. Accept the event, the list, or a plain string, and read the first reason.
  if (Array.isArray(text)) text = text[0];
  else if (text && typeof text === "object") text = (text.reasons && text.reasons[0]) || text.reason || text.error || "";
  const s = String(text == null ? "" : text).trim();
  if (!s) return "The order was refused";
  const low = s.toLowerCase();
  if (low.includes("tier_limit") || low.includes("more margin") || low.includes("needs more margin"))
    return "Not enough margin for this size";
  if (low.includes("wrong side of the price")) return "Stop on the wrong side of the price";
  const m = low.match(/(\d+)\s+of\s+(\d+)\s+positions?\s+already\s+open/)
         || low.match(/(\d+)\s+positions?\s+are\s+already\s+open[^0-9]*(\d+)/)
         || low.match(/position limit[^0-9]*(\d+)\D+(\d+)/);
  if (m) return `Position limit reached (${m[1]} of ${m[2]})`;
  if (low.includes("position limit") || low.includes("max_open_positions") || low.includes("already open"))
    return "Position limit reached";
  if (low.includes("429") || low.includes("rate limit") || low.includes("too many requests"))
    return "Rate limited, waiting";
  // A venue that has paused new entries (or is "close only") is NOT a server fault and is never
  // retried: say the venue takes no new trades now, open ones can still be closed, nothing was placed.
  if (low.includes("entries_stopped") || low.includes("entries are paused") || low.includes("entries paused")
      || low.includes("close only") || low.includes("close-only")
      || (low.includes("new positions") && low.includes("close")))
    return "Venue is not taking new trades now; open positions can still be closed. The order was not placed";
  if (/\b50\d\b/.test(low) || low.includes("unavailable") || low.includes("server error")
      || low.includes("bad gateway") || low.includes("gateway timeout") || low.includes("timeout") || low.includes("timed out"))
    return "Exchange server fault, will retry";
  if (low.includes("slippage") || low.includes("moved too far") || low.includes("price drifted") || low.includes(" drift"))
    return "Price moved too far before it filled";
  if (low.includes("insufficient") || low.includes("not enough balance") || low.includes("not enough funds"))
    return "Not enough balance";
  if (low.includes("you skipped")) return "You skipped it";
  if (low.includes("expired")){
    // a signal that went stale before it could trade vs a venue key that has expired: the first is
    // normal, the second needs the key reconnected in the dashboard. Never conflate the two.
    if (!low.includes("signal") && /\bapi[-\s]?key\b|\bkey\b|credential|token|auth/.test(low))
      return "The venue key has expired; reconnect it in the dashboard";
    return "Signal expired before it could trade";
  }
  if (low.includes("no fill") || low.includes("nofill")) return "No fill at the limit price";
  // lift the venue's own human sentence out of a JSON body, else strip the HTTP envelope
  let plain = "";
  const mm = s.match(/"message"\s*:\s*"([^"]+)"/) || s.match(/"error"\s*:\s*"([^"]+)"/);
  if (mm) plain = mm[1];
  else plain = s.replace(/^[A-Za-z]+\s+\/\S*\s*(?:failed|error)?\s*(?:\(\d{3}\))?\s*:?/i, "")
                .replace(/\{[\s\S]*\}/, "").replace(/\(\d{3}\)/, "").trim();
  // split on a sentence end, not on the dot inside a number: "lose $49.80 at its stop" keeps its cents
  plain = (plain || s).split(/[;\n]|\.(?=\s|$)/)[0].trim();
  if (!plain) return "The order was refused";
  plain = plain.charAt(0).toUpperCase() + plain.slice(1);
  return plain.length > 80 ? plain.slice(0, 77) + "…" : plain;
}
/** Write only when it changed: re-setting innerHTML every tick would reset a <select>
 *  mid-choice and lose the caret in a text field. */
export function setHTML(el, html){
  if (!el || el._h === html) return false;
  el.innerHTML = html;
  el._h = html;
  return true;
}
