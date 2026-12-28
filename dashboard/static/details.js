/* Item 6: one shared "Details" window for the long, raw text behind a short error line.
 *
 * The desk shows errors and reasons as one short, plain sentence (the server now puts that in the
 * `error` / `reason` field and the original venue text in a sibling `detail` field). Where a `detail`
 * exists, a small "Details" button opens this window with the original text; where it does not, there
 * is no button and the short sentence stands on its own.
 *
 * The window is appended to <body> on open, so it is not touched by a page repaint or the 2s poll. It
 * closes on Escape, on the backdrop and on the X; focus is trapped inside it and returned on close.
 * Every value shown is escaped, so a hostile venue string can never inject markup. */
import {esc} from "./util.js";

/* A calm, soft notice: one short line, plus a Details button when there is a longer original to show.
   `text` is the short sentence (rendered as given, escaped). `detail` is the original, or null. */
export function detailsNotice(text, detail, opts){
  opts = opts || {};
  const t = String(text == null ? "" : text);
  if (!t && !detailsButton(detail)) return "";
  const tone = opts.tone ? ` ${esc(opts.tone)}` : "";
  return `<div class="detnote${tone}" role="${esc(opts.role || "note")}">`
    + `<span class="detnote-t">${esc(t)}</span>${detailsButton(detail, opts.title, t)}</div>`;
}

/* The Details button on its own, for a line that already has its own wrapper. `say` is the short
   plain sentence; the window shows it first. `facts` is an optional list of [label, value] pairs
   (a stop, a target, a size …) the window shows as a small table, so those figures never sit inline
   on the row as a grey block. Nothing is rendered when there is neither raw detail nor a fact. */
export function detailsButton(detail, title, say, facts){
  const d = detail == null ? "" : String(detail);
  const fx = Array.isArray(facts) ? facts.filter(p => Array.isArray(p) && p.length >= 2) : [];
  if (!d.trim() && !fx.length) return "";
  const s = say == null ? "" : String(say);
  return `<button type="button" class="detbtn" data-detailsopen="${esc(d)}" data-detailstitle="${esc(title || "Details")}"${s ? ` data-detailssay="${esc(s)}"` : ""}${fx.length ? ` data-detailsfacts="${esc(JSON.stringify(fx))}"` : ""}>Details</button>`;
}

/* ── reading structure out of a raw venue error ──────────────────────────────
   No raw JSON on show. From the plain sentence (``say``) and the original venue text we build
   four human parts: what happened, what it means, what you can do, and a few small labelled
   facts (venue, what we asked for in words, the venue's answer code). "What you can do" only
   ever says what the user could check or do, never to claim, buy or trade anything. An error
   no rule knows gets an honest general text. The original text itself is never printed: it
   stays behind the one quiet "Copy technical text" button. */
function detailParse(raw){
  const s = String(raw == null ? "" : raw);
  let venue = null, method = null, path = null, status = null, code = null;
  let m = s.match(/^([A-Z][A-Za-z0-9.]*(?: [A-Z][A-Za-z0-9.]*){0,2})\s+(GET|POST|PUT|DELETE|PATCH)\s+(\S+)\s+failed(?:\s*\((\d{3})\))?/);
  if (m){ venue = m[1]; method = m[2]; path = m[3]; status = m[4] ? Number(m[4]) : null; }
  const cm = s.match(/"code"\s*:\s*"?([A-Za-z0-9_\-]{2,40})/);
  if (cm) code = cm[1];
  return {venue, method, path, status, code};
}
// What the request was after, in plain words, from its method and path. Never a raw path.
function detailAsked(method, path){
  if (!path) return null;
  const p = String(path).toLowerCase(), get = method === "GET" || method == null;
  if (p.includes("position")) return get ? "Read your positions" : "Change a position";
  if (p.includes("order") || p.includes("trade")) return get ? "Read your orders" : "Place or change an order";
  if (p.includes("balance") || p.includes("equity") || p.includes("account") || p.includes("wallet")) return "Read your account";
  if (p.includes("candle") || p.includes("price") || p.includes("market") || p.includes("ticker")) return "Read prices";
  if (p.includes("challenge") || p.includes("eval")) return "Read the evaluation";
  return get ? "Read from the venue" : "Send a request to the venue";
}
// What it means and what you can do, from the HTTP status. Safe, general, never an action on the
// venue itself. Returns [means, canDo].
function detailMeaning(status){
  if (status === 401 || status === 403) return ["The venue did not accept the key for this connection.", "Open Connections and check this connection's key."];
  if (status === 404) return ["The venue could not find what was asked for.", "This often clears on its own. If it keeps happening, check the connection on Connections."];
  if (status === 422 || status === 400) return ["The venue would not accept the request as it was sent. Nothing was changed on the venue.", "Open Connections to check this account's state."];
  if (status === 429) return ["The venue asked us to slow down.", "Nothing to do. Requests go on at a slower pace."];
  if (status != null && status >= 500) return ["The venue had a problem on its side.", "Nothing to do. It is tried again on its own."];
  if (status != null) return ["The venue refused the request.", "Open Connections to check this connection."];
  return ["No plain summary could be worked out for this one.", "If it keeps happening, check the connection on Connections. The full text is on the Copy button."];
}

/* ── the window itself ─────────────────────────────────────────────────────── */
let _open = null, _returnTo = null;

function detailSection(label, body){
  return body ? `<div class="det-sec"><div class="det-sh">${esc(label)}</div><p class="det-p">${esc(body)}</p></div>` : "";
}

function buildWindow(detail, title, say, figures){
  const el = document.createElement("div");
  el.className = "d3-modal det-modal";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-modal", "true");
  el.setAttribute("aria-label", title || "Details");
  const raw = detail == null ? "" : String(detail);
  if (raw) el.dataset.detailraw = raw;
  // the figures of an event (stop, target, size), from the row itself
  const fx = Array.isArray(figures) ? figures.filter(p => Array.isArray(p) && p.length >= 2) : [];
  const figs = fx.length ? `<dl class="det-figs">${fx.map(([k, v]) =>
    `<div class="det-f"><dt>${esc(String(k))}</dt><dd>${esc(String(v))}</dd></div>`).join("")}</dl>` : "";
  const head = `<div class="d3-modalhd"><h2>${esc(title || "Details")}</h2>
      <button class="d3-modalx" data-detailsclose aria-label="Close">${esc("\u2715")}</button></div>`;
  // an event that went as it should has figures and no refusal: no "what it means" to invent
  if (!raw.trim()){
    el.innerHTML = `<div class="d3-modalbox det-box" tabindex="-1">${head}
    <div class="d3-modalbody det-body">${say ? `<p class="det-say">${esc(say)}</p>` : ""}${figs}</div></div>`;
    return el;
  }
  const info = detailParse(detail);
  const happened = String(say || "").trim()
    || String(detail || "").split(/[\n.]/)[0].trim()
    || "The request was refused.";
  const [means, canDo] = detailMeaning(info.status);
  const asked = detailAsked(info.method, info.path);
  const answer = [info.status != null ? String(info.status) : "", info.code || ""].filter(Boolean).join(" ");
  const fact = (k, v) => v ? `<div class="det-fact"><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>` : "";
  const facts = fact("Venue", info.venue) + fact("What we asked for", asked) + fact("Answer code", answer);
  // the raw text is never printed: it is only ever copied, from the one quiet button
  const copy = `<button type="button" class="detbtn ghost det-copy" data-detailscopy>Copy technical text</button>`;
  el.innerHTML = `<div class="d3-modalbox det-box" tabindex="-1">
    ${head}
    <div class="d3-modalbody det-body">
      ${detailSection("What happened", happened)}
      ${detailSection("What it means", means)}
      ${detailSection("What you can do", canDo)}
      ${figs}
      ${facts ? `<dl class="det-facts">${facts}</dl>` : ""}
      <div class="det-foot">${copy}</div>
    </div></div>`;
  return el;
}

export function openDetails(detail, title, say, facts){
  if (typeof document === "undefined") return;
  if (_open) closeDetails();
  _returnTo = document.activeElement;
  _open = buildWindow(detail, title, say, facts);
  document.body.appendChild(_open);
  const box = _open.querySelector(".det-box");
  if (box) box.focus({preventScroll: true});
}

export function closeDetails(){
  if (!_open) return;
  _open.remove();
  _open = null;
  if (_returnTo && _returnTo.focus) try { _returnTo.focus({preventScroll: true}); } catch (e){ /* gone */ }
  _returnTo = null;
}

/** Open the Details window from any element that carries the data-details* attributes, whether it is
 *  the small "Details" button or a whole row made clickable (a plain signal or fill, whose only extra
 *  is its figures). Shared by the click and keyboard handlers so both open the same window. */
function openFromEl(el){
  let facts = null; const fa = el.getAttribute("data-detailsfacts");
  if (fa){ try { facts = JSON.parse(fa); } catch (err){ facts = null; } }
  openDetails(el.getAttribute("data-detailsopen") || "", el.getAttribute("data-detailstitle"), el.getAttribute("data-detailssay") || "", facts);
}
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", e => {
    const open = e.target.closest && e.target.closest("[data-detailsopen], [data-detailsfacts]");
    if (open){ e.preventDefault(); openFromEl(open); return; }
    const copy = e.target.closest && e.target.closest("[data-detailscopy]");
    if (copy && _open){
      e.preventDefault();
      const text = _open.dataset.detailraw || "";
      try { navigator.clipboard.writeText(text); copy.textContent = "Copied"; setTimeout(() => { if (copy.isConnected) copy.textContent = "Copy technical text"; }, 1400); }
      catch (err){ /* clipboard not available */ }
      return;
    }
    if (e.target.closest && e.target.closest("[data-detailsclose]")){ e.preventDefault(); closeDetails(); return; }
    if (_open && e.target === _open) closeDetails();   // a click on the backdrop
  });
  document.addEventListener("keydown", e => {
    // a clickable row (role="button" carrying the facts) opens on Enter or Space, like the button does
    if ((e.key === "Enter" || e.key === " ") && !_open && e.target.closest){
      const row = e.target.closest('[role="button"][data-detailsfacts], [role="button"][data-detailsopen]');
      if (row){ e.preventDefault(); openFromEl(row); return; }
    }
    if (!_open) return;
    if (e.key === "Escape"){ e.preventDefault(); closeDetails(); return; }
    if (e.key === "Tab"){
      const box = _open.querySelector(".det-box"); if (!box) return;
      const f = [...box.querySelectorAll('button,a[href],[tabindex="0"]')].filter(x => !x.disabled && x.offsetParent !== null);
      if (!f.length){ e.preventDefault(); box.focus(); return; }
      const first = f[0], last = f[f.length - 1], a = document.activeElement;
      if (e.shiftKey && (a === first || a === box)){ e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && a === last){ e.preventDefault(); first.focus(); }
    }
  });
}
