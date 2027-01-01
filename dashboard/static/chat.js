/** "Ask your agent" chat panel. Self-contained: it owns the round button, the docked panel and the
 *  phone sheet. The button's colour follows the tiny `chat` field in /api/state (acOnState, called
 *  from live.js). The panel body polls /api/chat only while it is open.
 *
 *  Agent text is untrusted. It is rendered as escaped text with a small set of marks (see
 *  RENDERER below) and https links that show their real address. Never raw HTML.
 *
 *  All top-level names here start with `ac` so nothing clashes when the test harness inlines
 *  every module into one scope. The logos come from the shared agentmarks.js. */
import {AGENT_GENERIC, agentBrand, markSpan} from "./agentmarks.js";

const acToken = (document.querySelector('meta[name="opentradingagents-token"]') || {}).content || "";
let acOpen = false;
let acPoll = 0;
let acData = {messages: [], summary: {state: "not_listening", session: null, agent: null, waiting: 0, last_status: null, ask: false}, given: null, perms: null, proposal: null};
const acOverLink = !!document.querySelector('meta[name="opentradingagents-remote"]');   // this page came over the remote link
let acRemote = acOverLink;  // true when the dashboard is being viewed from another computer: the chat is not there
let acCtxOn = true;
let acConfirmClear = false;
let acBusy = false;       // a box decision is in flight
let acSettings = false;   // "What your agent may do" is open in place of the chat

/* ── small helpers (unique names) ── */
function acEsc(s){ return String(s == null ? "" : s).replace(/[&<>"']/g, c => (
  {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c])); }

function acEl(id){ return document.getElementById(id); }

async function acGet(url){
  const r = await fetch(url, {cache: "no-store", headers: {"X-Opentradingagents-Token": acToken}});
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error){ const e = new Error(j.error || `server answered ${r.status}`); e.status = r.status; e.data = j; throw e; }
  return j;
}
async function acPostJSON(path, body){
  const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json", "X-Opentradingagents-Token": acToken}, body: JSON.stringify(body || {})});
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error){ const e = new Error(j.error || `server answered ${r.status}`); e.data = j; throw e; }
  return j;
}

/* The current page, for the context chip. Read from the page title the app keeps updated. */
function acPageName(){ const h = acEl("pageTitle"); return (h && h.textContent.trim()) || "Dashboard"; }

/* RENDERER:START. Untrusted agent text -> a small, safe markdown subset.
   Rules that keep it safe (see tests/test_chat_render.py):
   - every character is escaped first; only a fixed set of tags is then built, none with any
     attribute taken from the text;
   - links are https:// or in-page #name only, shown with their real address on hover, never
     javascript:/data:/file:, never link text that hides a different target;
   - no images, no raw HTML, no classes or styles from the text;
   - hard caps on length, lines, list depth and table size so hostile input cannot hang it. */

const AC_MAX_CHARS = 24000;      // whole message cap
const AC_MAX_LINES = 600;        // block-parser line cap
const AC_MAX_CELLS = 2000;       // table cell cap
const AC_MAX_INLINE = 12000;     // per-line inline cap
/* the only in-page targets a [label](#name) link may jump to: an exact list of known pages.
   Anything else is shown as plain text, never a navigating control. */
const AC_PAGES = new Set(["overview", "desk", "positions", "activity", "whatif", "agents",
  "library", "connections", "data", "profile", "settings"]);
/* zero-width, bidi-control and default-ignorable characters: stripped ONCE at the entry point,
   before any block parsing, so code blocks, table cells, quotes and link labels are all covered
   and can never hide or reorder what the text appears to say. Covers the Unicode bidi controls
   (LRM/RLM/ALM, the embeddings/overrides U+202A..U+202E, the isolates U+2066..U+2069) and the
   common default-ignorable formatters (soft hyphen, zero-width space/joiner, word joiner, BOM,
   line/paragraph separators, Mongolian vowel separator, the interlinear annotation marks). */
const AC_STRIP = /[\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u206f\u3164\ufeff\uffa0\ufff9-\ufffb]/g;
function acStrip(s){ return String(s == null ? "" : s).replace(/\u0000/g, "").replace(AC_STRIP, ""); }

/* a signed money or percent figure, so a gain shows green and a loss red. A leading + or -,
   or parentheses for a negative, is what makes it "signed"; a bare 12% is left neutral. */
function acSignClass(t){
  const s = String(t).trim();
  if (s.length > 40) return "";   // a real figure is short; also bounds the checks below to O(1)
  if (/^[(（]\s*\$?\d[\d,]*\.?\d*\s*%?\s*[)）]$/.test(s)) return "neg";   // (1,234.5) book style
  const m = /^([+\-\u2212])\s*\$?\d[\d,]*\.?\d*\s*%?$/.exec(s);
  if (m) return (m[1] === "+") ? "pos" : "neg";
  return "";
}
function acNumWrap(t){
  const cls = acSignClass(t);
  return cls ? `<span class="acsign ${cls}">${acEsc(t)}</span>` : acEsc(t);
}

/* one safe link element, or the escaped text when the target is not allowed. ``hasLabel`` is
   true for a markdown [label](target) link, where we always also show the real host in quiet
   text so the label can never hide where the link goes. */
/* the host a label would point to if it is itself an address, else "" */
function acLabelHost(s){
  s = String(s).trim();
  if (!s) return "";
  let cand = s;
  if (/^https?:\/\//i.test(s)){ /* keep */ }
  else if (/^[a-z0-9.-]+\.[a-z]{2,}(?:[\/:?#]|$)/i.test(s)) cand = "https://" + s;
  else return "";
  const U = (typeof URL === "function") ? URL : null; if (!U) return "";
  try { return new U(cand).hostname; } catch (e){ return ""; }
}
function acLink(href, label, hasLabel){
  href = acStrip(String(href)).trim();
  const text = acStrip(label == null ? "" : String(label));
  const fallback = (text && text.trim()) ? text : href;
  // in-page jump: only an exact known page name becomes a navigating control
  if (href[0] === "#"){
    const name = href.slice(1).toLowerCase();
    if (AC_PAGES.has(name))
      return `<button type="button" class="acnav" data-acnav="${acEsc(name)}" title="${acEsc("Go to " + name)}">${acInlineLite(fallback)}</button>`;
    return acInlineLite(fallback);
  }
  // the raw authority must hold no credential separator or backslash before we trust the parser
  const rawAuthority = href.replace(/^https:\/\//i, "").split(/[\/?#]/)[0];
  if (/[@\\]/.test(rawAuthority)) return acInlineLite(fallback);
  // parse strictly: https only, no user/password, a real host; build the href from the parse
  let u; const U = (typeof URL === "function") ? URL : null;
  if (!U) return acInlineLite(fallback);
  try { u = new U(href); } catch (e){ return acInlineLite(fallback); }
  if (u.protocol !== "https:" || u.username || u.password || !u.hostname) return acInlineLite(fallback);
  const host = u.hostname;      // the URL parser returns an IDN host in its xn-- (punycode) form
  const safeHref = u.href;      // the parsed, normalised address
  const A = (txt, title) => `<a href="${acEsc(safeHref)}" target="_blank" rel="noopener noreferrer" title="${acEsc(title || safeHref)}">${txt}</a>`;
  // a bare link always shows the parsed address, never the raw typed text
  if (!hasLabel) return A(acEsc(safeHref));
  // a labelled link: if the label itself reads as an address to a DIFFERENT host, show the real
  // address instead of the label; either way, show the real host beside it in quiet text
  let anchorText = (text && text.trim()) ? text : safeHref;
  const lh = acLabelHost(text);
  if (lh && lh !== host) anchorText = safeHref;
  const body = anchorText === safeHref ? acEsc(safeHref) : acInlineLite(anchorText);
  return A(body) + ` <span class="achost">(${acEsc(host)})</span>`;
}

/* inline marks with NO link handling (used inside link labels, so links never nest) */
function acInlineLite(raw){
  let s = acEsc(acStrip(String(raw)).slice(0, AC_MAX_INLINE));
  s = s.replace(/`([^`]{1,400})`/g, (_, c) => "<code>" + c + "</code>");
  s = s.replace(/\*\*([^*]{1,400}?)\*\*/g, (_, b) => "<b>" + b + "</b>");
  s = s.replace(/(^|[^*\w])\*([^*\n]{1,400}?)\*(?!\w)/g, (_, pre, i) => pre + "<i>" + i + "</i>");
  s = s.replace(/(^|[^_\w])_([^_\n]{1,400}?)_(?!\w)/g, (_, pre, i) => pre + "<i>" + i + "</i>");
  return s;
}

/* full inline: code, bold, italic, links (markdown then bare https), on one line of text */
function acInline(raw){
  raw = acStrip(String(raw == null ? "" : raw).replace(/\u0000/g, "")).slice(0, AC_MAX_INLINE);
  // pull finished pieces (code spans, then markdown links) out first so nothing inside them is
  // re-read as a mark or a link. Each placeholder holds complete, already-safe HTML.
  const done = [];
  const park = html => { done.push(html); return "\u0000C" + (done.length - 1) + "\u0000"; };
  let s = raw.replace(/`([^`]{1,400})`/g, (_, c) => park("<code>" + acEsc(c) + "</code>"));
  s = s.replace(/\[([^\]\n]{0,300})\]\(([^)\s]{1,600})\)/g, (_, label, href) => park(acLink(href, label, true)));
  // escape the remainder, then build bold/italic and bare links. Bold is parked as an opaque
  // placeholder BEFORE italic runs, so a stray "*" can never pair across a bold span and leave
  // crossing <b>/<i> tags; every produced span is therefore balanced.
  s = acEsc(s);
  s = s.replace(/\*\*([^*]{1,400}?)\*\*/g, (_, b) => park("<b>" + acNumWrap(acUnesc(b)) + "</b>"));
  s = s.replace(/(^|[^*\w])\*([^*\n]{1,400}?)\*(?!\w)/g, (_, pre, it) => pre + "<i>" + it + "</i>");
  s = s.replace(/(^|[^_\w])_([^_\n]{1,400}?)_(?!\w)/g, (_, pre, it) => pre + "<i>" + it + "</i>");
  s = s.replace(/(https:\/\/[^\s<]{1,600})/g, (m) => {
    const u = m.replace(/[.,;:)\]]+$/, "");
    return park(acLink(u, u, false)) + acEsc(m.slice(u.length));
  });
  // one last pass so a bare link parked inside the previous step is restored too
  s = s.replace(/\u0000C(\d+)\u0000/g, (_, i) => (done[i] != null ? done[i] : ""));
  return s;
}
function acUnesc(s){ return String(s).replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'"); }

/* a markdown table (header row, a --- separator, body rows) into a scrollable table.
   Numeric-looking columns are right-aligned; signed money/percent cells get a colour. */
function acTableHtml(rows){
  if (!rows.length) return "";
  const split = r => { let c = r.trim(); if (c[0] === "|") c = c.slice(1); if (c[c.length - 1] === "|") c = c.slice(0, -1);
    return c.split("|").map(x => x.trim()); };
  const head = split(rows[0]);
  const aligns = rows.length > 1 ? split(rows[1]).map(c => /^:-+:$/.test(c) ? "center" : (/-+:$/.test(c) ? "right" : (/^:-+/.test(c) ? "left" : ""))) : [];
  const body = rows.slice(2);
  let cells = 0;
  const numCol = [];
  for (const r of body){ const cs = split(r); cs.forEach((v, i) => { if (/^[(+\-\u2212]?\s*\$?\d/.test(v)) numCol[i] = (numCol[i] || 0) + 1; }); }
  const al = i => aligns[i] || (numCol[i] >= Math.max(1, body.length - 1) ? "right" : "left");
  const th = head.map((h, i) => `<th class="al-${al(i)}">${acInline(h)}</th>`).join("");
  let trs = "";
  for (const r of body){
    const cs = split(r);
    trs += "<tr>" + cs.map((v, i) => {
      if (++cells > AC_MAX_CELLS) return "";
      const right = al(i) === "right";
      return `<td class="al-${al(i)}${right ? " num" : ""}">${right ? acNumWrap(v) : acInline(v)}</td>`;
    }).join("") + "</tr>";
    if (cells > AC_MAX_CELLS) break;
  }
  return `<div class="actable"><table><thead><tr>${th}</tr></thead><tbody>${trs}</tbody></table></div>`;
}

/* block-level parse: paragraphs, small headings, lists (one level of nesting), tables, quotes,
   code blocks (with a copy button), dividers. Returns safe HTML. */
let acCodeSeq = 0;
/* public entry: always starts at depth 0 and ignores any extra argument (so a stray
   array index from `list.map(acFormat)` can never be read as a nesting depth) */
function acFormat(text){ return acBlocks(text, 0); }
function acBlocks(text, depth){
  depth = depth || 0;
  // strip hidden/bidi characters ONCE here, before any block parsing, so code blocks, table
  // cells and quotes are all covered by the same cleaning
  let src = (depth === 0 ? acStrip(text) : String(text == null ? "" : text)).replace(/\r\n?/g, "\n");
  // a very deeply nested quote (hostile input) is shown as plain escaped text, not recursed
  if (depth > 5) return "<p>" + acEsc(src).replace(/\n/g, "<br>") + "</p>";
  if (src.length > AC_MAX_CHARS) src = src.slice(0, AC_MAX_CHARS);
  const lines = src.split("\n");
  if (lines.length > AC_MAX_LINES) lines.length = AC_MAX_LINES;
  const out = [];
  let i = 0;
  // ONE shared predicate per block type, used both to start the block and to end a paragraph,
  // so the two can never disagree and strand the loop
  // Every predicate below is a linear check (no overlapping or nested quantifiers), so a very
  // long hostile line cannot make it backtrack. A separator/divider line is judged on its
  // stripped form against a single character class.
  const isBlank = s => !s.trim();
  const isFence = s => /^\s*```/.test(s);
  const isHeading = s => /^#{1,6}\s+/.test(s);              // the hashes must be at the line start
  const isDivider = s => { const t = s.replace(/\s+/g, ""); return /^-{3,}$/.test(t) || /^\*{3,}$/.test(t) || /^_{3,}$/.test(t); };
  const isQuote = s => /^\s*>\s?/.test(s);
  const isListItem = s => /^\s*(?:[-*+]|\d{1,3}[.)])\s+/.test(s);
  const isTableRow = s => s.indexOf("|") >= 0 && /\S/.test(s);
  const isSep = s => s != null && s.indexOf("|") >= 0 && s.indexOf("-") >= 0 && /^[\s:|-]+$/.test(s);
  const isTableStart = k => isTableRow(lines[k]) && isSep(lines[k + 1]);
  const isBlockStart = k => isHeading(lines[k]) || isDivider(lines[k]) || isQuote(lines[k]) || isFence(lines[k]) || isListItem(lines[k]) || isTableStart(k);
  while (i < lines.length){
    const ln = lines[i];
    if (isBlank(ln)){ i++; continue; }
    if (isFence(ln)){
      const buf = []; i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])){ buf.push(lines[i]); i++; }
      if (i < lines.length) i++;            // closing fence, if present
      const id = "accode" + (acCodeSeq++);
      out.push(`<div class="accode"><button type="button" class="accopy" data-accopytxt="${id}" aria-label="Copy code">${acCopyIcon()}Copy</button><pre id="${id}"><code>${acEsc(buf.join("\n"))}</code></pre></div>`);
      continue;
    }
    if (isHeading(ln)){
      const h = /^(#{1,6})\s+(.*)$/.exec(ln);
      const lvl = Math.min(h[1].length, 3) + 2;
      out.push(`<h${lvl} class="ach ach${h[1].length > 3 ? 3 : h[1].length}">${acInline(h[2])}</h${lvl}>`); i++; continue;
    }
    if (isDivider(ln)){ out.push(`<hr class="achr">`); i++; continue; }
    if (isQuote(ln)){
      const buf = [];
      while (i < lines.length && isQuote(lines[i])){ buf.push(lines[i].replace(/^\s*>\s?/, "")); i++; }
      out.push(`<blockquote class="acq">${acBlocks(buf.join("\n"), depth + 1)}</blockquote>`);
      continue;
    }
    if (isTableStart(i)){
      const buf = [lines[i], lines[i + 1]]; i += 2;
      while (i < lines.length && isTableRow(lines[i]) && lines[i].trim() && !isSep(lines[i])){ buf.push(lines[i]); i++; }
      out.push(acTableHtml(buf));
      continue;
    }
    if (isListItem(ln)){
      const before = i;
      const [html, next] = acListHtml(lines, i); out.push(html);
      i = next > before ? next : before + 1;    // always advance, even if the list parser stalls
      continue;
    }
    // paragraph: always take the current line, then plain continuation lines. This branch is the
    // only fall-through, and it consumes at least one line, so the loop can never stall.
    const buf = [ln]; i++;
    while (i < lines.length && !isBlank(lines[i]) && !isBlockStart(i)){ buf.push(lines[i]); i++; }
    out.push(`<p>${buf.map(acInline).join("<br>")}</p>`);
  }
  return out.join("");
}

/* a single list (its items, each possibly with one nested sub-list) */
function acListHtml(lines, start){
  const first = /^(\s*)(?:[-*+]|\d{1,3}[.)])\s+/.exec(lines[start]);
  const baseIndent = first[1].length;
  const ordered = /^\s*\d/.test(lines[start]);
  let i = start, items = "", count = 0;
  while (i < lines.length && count < 400){
    const m = /^(\s*)((?:[-*+])|\d{1,3}[.)])\s+(.*)$/.exec(lines[i]);
    if (!m || !lines[i].trim()) break;
    const indent = m[1].length;
    if (indent < baseIndent) break;
    if (indent >= baseIndent + 2){ break; } // handled as a nested list below, not here
    let content = acInline(m[3]);
    i++; count++;
    // a nested list directly under this item (one level only)
    if (i < lines.length && /^(\s*)(?:[-*+]|\d{1,3}[.)])\s+/.test(lines[i]) && /^(\s+)/.test(lines[i]) && RegExp("^\\s{" + (baseIndent + 2) + ",}").test(lines[i])){
      const sub = acSubListHtml(lines, i, baseIndent + 2);
      content += sub.html; i = sub.next;
    }
    items += `<li>${content}</li>`;
  }
  return [`<${ordered ? "ol" : "ul"} class="aclist">${items}</${ordered ? "ol" : "ul"}>`, i];
}
function acSubListHtml(lines, start, minIndent){
  const ordered = /^\s*\d/.test(lines[start]);
  let i = start, items = "", count = 0;
  while (i < lines.length && count < 200){
    const m = /^(\s*)((?:[-*+])|\d{1,3}[.)])\s+(.*)$/.exec(lines[i]);
    if (!m) break;
    if (m[1].length < minIndent) break;
    items += `<li>${acInline(m[3])}</li>`; i++; count++;
  }
  return {html: `<${ordered ? "ol" : "ul"} class="aclist sub">${items}</${ordered ? "ol" : "ul"}>`, next: i};
}
function acCopyIcon(){ return `<svg viewBox="0 0 24 24" fill="none"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 012-2h10"/></svg>`; }

/* user's own message: plain text, line breaks kept, no marks, no links built from it */
function acPlain(text){
  return acStrip(text).split(/\n{2,}/).map(p => `<p>${acEsc(p).replace(/\n/g, "<br>")}</p>`).join("");
}
/* RENDERER:END */

/* ── state words ── */
const AC_STATE = {
  listening: {cls: "", word: "Listening", dot: "on",
              note: "Keep your agent session open to chat here."},
  working: {cls: "work", word: "Working", dot: "work",
            note: "Your agent is working. New messages wait in line."},
  not_listening: {cls: "off", word: "Not listening", dot: "",
                  note: "Chat is paused until your agent is listening again."},
};
function acStateInfo(s){ return AC_STATE[s] || AC_STATE.not_listening; }

/* ── the button dot, driven by /api/state ── */
export function acOnState(d){
  const c = (d && d.chat) || null;
  if (!c) return;
  acData.summary = Object.assign({}, acData.summary, {state: c.state, waiting: c.waiting, ask: !!c.ask});
  acPaintButton();
}
function acPaintButton(){
  const b = acEl("askBtn"); if (!b) return;
  const s = acData.summary || {};
  b.classList.toggle("open", acOpen);
  // While the panel is open the newest message is on screen, so the unread count is cleared.
  const n = acOpen ? 0 : (s.waiting || 0);
  // A waiting permission box needs attention even with no unread user message: show a "!" mark.
  const attn = !acOpen && !!s.ask;
  b.classList.toggle("attn", attn);
  // The icon colour is the state: green listening, amber working or waiting on your answer,
  // grey not listening. No dot anywhere; the colour alone carries it.
  const tone = (s.state === "working" || attn) ? "work" : s.state === "listening" ? "on" : "off";
  if (b.dataset.tone !== tone) b.dataset.tone = tone;
  const words = {on: "Ask your agent, listening", work: "Ask your agent, working", off: "Ask your agent, not listening"};
  const aria = words[tone] || "Ask your agent";
  if (b.getAttribute("aria-label") !== aria) b.setAttribute("aria-label", aria);
  const bdg = b.querySelector(".bdg");
  if (bdg){
    const label = n ? String(n) : (attn ? "!" : "");
    bdg.textContent = label; bdg.hidden = !label;
    bdg.classList.toggle("mark", !n && attn);
  }
}

/* ── open / close ── */
/* where the top bar with Stop all trading ends now: on a narrow window the panel starts there */
function acPlace(){
  const bar = document.querySelector(".topbar"), p = acEl("askPanel");
  if (acOpen && bar && p) p.style.setProperty("--ac-top", Math.max(0, Math.round(bar.getBoundingClientRect().bottom)) + "px");
}
function acToggle(on){
  acOpen = on === undefined ? !acOpen : on;
  const p = acEl("askPanel");
  if (p) p.hidden = !acOpen;
  document.body.classList.toggle("ac-open", acOpen);
  acPlace();
  acPaintButton();
  if (acOpen){ acEnsureBuilt(); acRefresh(); acStartPoll(); setTimeout(() => { const t = acEl("acInput"); if (t) t.focus(); }, 30); }
  else acStopPoll();
}
function acStartPoll(){ acStopPoll(); acPoll = setInterval(acRefresh, 2000); }
function acStopPoll(){ if (acPoll){ clearInterval(acPoll); acPoll = 0; } }

async function acRefresh(){
  try {
    const j = await acGet("/api/chat?last=200");
    acRemote = false;
    acData.messages = j.messages || [];
    acData.summary = Object.assign({}, acData.summary, j.summary || {});
    acData.given = j.given || null;
    acData.perms = j.perms || null;
    acData.proposal = j.proposal || null;
    // a new box (or none) starts with no confirmation, no tick and no held choice
    if (!acData.proposal || acData.proposal.id !== acBoxId) acResetBox(acData.proposal && acData.proposal.id);
    acPaintHeader();
    acPaintBody();
    acPaintButton();
    const ta = acEl("acInput");
    if (ta) ta.placeholder = acData.summary.state === "not_listening" ? "Write a message, it waits for your agent" : "Reply to your agent";
  } catch (e){
    if (e && e.status === 403 && e.data && (e.data.remote || e.data.remote_refused)){ acRemote = true; acPaintBody(); }
    /* otherwise the dot still shows state from /api/state; a transient read failure is quiet */
  }
}

/* ── build the shell once ── */
function acEnsureBuilt(){
  const p = acEl("askPanel"); if (!p || p.dataset.built) return;
  p.dataset.built = "1";
  p.innerHTML = `
    <div class="ask-grab" aria-hidden="true"></div>
    <div class="ask-hd" id="acHd"></div>
    <div class="ask-body" id="acBody"><div class="ask-feed" id="acFeed"></div></div>
    <button class="ask-newpill" id="acNewPill" type="button" hidden><svg viewBox="0 0 24 24"><path d="M12 5v14M6 13l6 6 6-6"/></svg>New reply</button>
    <div class="ask-ft">
      <div class="ask-foothead">
        <div class="ctxchip" id="acCtx"><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 5h16M4 12h16M4 19h10"/></svg><span id="acCtxName"></span><button class="rm" id="acCtxRm" title="Remove page context" aria-label="Remove page context"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>
        <button class="ask-clear" id="acClear"><svg viewBox="0 0 24 24"><path d="M4 7h16M9 7V5h6v2M7 7l1 13h8l1-13"/></svg>Clear</button>
      </div>
      <div class="ask-confirm" id="acClearConfirm" hidden><span>Clear the chat here? Your agent no longer sees it either. The file on this computer keeps it.</span><button class="danger" id="acClearYes">Clear</button><button id="acClearNo">Keep</button></div>
      <div class="composer" id="acComposer">
        <textarea id="acInput" rows="1" placeholder="Reply to your agent" aria-label="Message your agent"></textarea>
        <button class="send" id="acSend" aria-label="Send"><svg viewBox="0 0 24 24"><path d="M5 12l14-7-5 16-3-7-6-2z"/></svg></button>
      </div>
      <div class="ask-err" id="acErr" hidden></div>
    </div>`;
  acEl("acCtxRm").addEventListener("click", () => { acCtxOn = false; acPaintCtx(); });
  acEl("acClear").addEventListener("click", () => { acConfirmClear = true; acPaintClear(); });
  acEl("acClearNo").addEventListener("click", () => { acConfirmClear = false; acPaintClear(); });
  acEl("acClearYes").addEventListener("click", acDoClear);
  acEl("acSend").addEventListener("click", acSend);
  const pill = acEl("acNewPill");
  if (pill) pill.addEventListener("click", () => { const sc = acEl("acBody"); if (sc) sc.scrollTop = sc.scrollHeight; acNewReply = false; pill.hidden = true; });
  const ta = acEl("acInput");
  ta.addEventListener("input", () => { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 150) + "px"; acPaintComposer(); });
  ta.addEventListener("keydown", e => {
    // Enter sends; Shift+Enter is a newline; an input-method composition never sends
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229){ e.preventDefault(); acSend(); }
  });
  acPaintCtx(); acPaintClear(); acPaintComposer();
}

function acPaintCtx(){ const c = acEl("acCtx"); if (!c) return; c.hidden = !acCtxOn; acEl("acCtxName").textContent = "About: " + acPageName(); }
function acPaintClear(){ const c = acEl("acClearConfirm"); if (c) c.hidden = !acConfirmClear; }
function acPaintComposer(){ const ta = acEl("acInput"), comp = acEl("acComposer"); if (comp) comp.classList.toggle("dim", !(ta && ta.value.trim())); }

/* ── header ── */
let acLastHead = "";         // the header as last painted
/* The brand of a named agent we hold a logo for, or null: then the neutral robot stands in. */
function acBrand(name){
  if (!acLabelOk(name)) return null;
  const br = agentBrand(name);
  return br.key === "other" || br.key === "cli" ? null : br;
}
/* the small mark on a reply: the logo of the agent that wrote it, which can be another one than the
   agent listening now */
function acReplyMark(m){
  const br = acBrand(m.agent);
  return markSpan(br || AGENT_GENERIC, {cls: "acwho-mk", aria: br ? br.name : ""});
}
function acPaintHeader(){
  const hd = acEl("acHd"); if (!hd) return;
  const s = acData.summary || {};
  const info = acStateInfo(s.state);
  const agent = "Your agent";   // agent-neutral label; the specific agent name shows below
  // a known agent has its proper name, and its logo while it listens; else the neutral robot
  const br = acBrand(s.agent);
  // Prefer the agent's own name; fall back to a session label; otherwise show nothing.
  const sub = br ? acEsc(br.name)
            : (s.agent && acLabelOk(s.agent)) ? acEsc(s.agent)
            : (s.session ? acEsc("session " + s.session) : "");
  const ses = sub ? `<span class="ses">${sub}</span>` : "";
  const av = br && s.state !== "not_listening"
    ? markSpan(br, {cls: "ask-av ask-av-brand", aria: ""})
    : `<div class="ask-av"><svg viewBox="0 0 24 24"><rect x="5" y="8" width="14" height="11" rx="2.5"/><path d="M12 8V4.5M9.5 13h.01M14.5 13h.01M8.5 19v2M15.5 19v2"/></svg></div>`;
  const html = `
    <div class="ask-hdtop">
      ${av}
      <div class="ask-id"><b>${agent}</b>${ses}</div>
      <button class="ask-gear${acSettings ? " on" : ""}" id="acGear" aria-pressed="${acSettings}" aria-label="What your agent may do" title="What your agent may do"><svg viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="3"/><path d="M19.4 13a1.7 1.7 0 00.3 1.9l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.9-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.6 1.7 1.7 0 00-1.9.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.9 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1A1.7 1.7 0 004.7 8.6a1.7 1.7 0 00-.3-1.9l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.9.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.9-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.9V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z"/></svg></button>
      <button class="ask-x" id="acClose" aria-label="Close chat"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
    </div>
    <div><span class="lv ${info.cls}">${info.word}</span></div>
    <div class="ask-note"><svg viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg><span>${acEsc(info.note)}</span></div>
    <div class="ask-permsum"><span>${acEsc(acPermSummary())}</span><button type="button" class="ask-permlink" id="acPermLink">${acSettings ? "Back to the chat" : "Change"}</button></div>`;
  if (html === acLastHead) return;   // unchanged: the buttons keep the focus, and a slow click still lands
  acLastHead = html;
  hd.innerHTML = html;
  const x = acEl("acClose"); if (x) x.addEventListener("click", () => acToggle(false));
  const g = acEl("acGear"); if (g) g.addEventListener("click", acToggleSettings);
  const pl = acEl("acPermLink"); if (pl) pl.addEventListener("click", acToggleSettings);
}

/* ── body ── */
let acLastSig = "";          // signature of the last paint, to skip a needless repaint
let acStepsOpen = new Set(); // which progress-step runs are expanded
let acNewReply = false;      // an agent reply arrived while the user was reading higher up
let acShownBox = null;       // the box already brought into view
let acLastAgentId = null;    // newest agent message id seen, to notice a fresh reply

/* a short relative time, with the absolute time kept for the title tooltip */
function acAgo(at){
  const t = Number(at) * 1000; if (!t) return "";
  const d = (Date.now() - t) / 1000;
  if (d < 45) return "just now";
  if (d < 5400) return Math.max(1, Math.round(d / 60)) + " min ago";
  if (d < 86400) return Math.round(d / 3600) + " h ago";
  return Math.round(d / 86400) + " d ago";
}
function acAbs(at){ const t = Number(at) * 1000; if (!t) return ""; try { return new Date(t).toLocaleString(); } catch (e){ return ""; } }

function acPaintBody(force){
  const scroller = acEl("acBody");
  const body = acEl("acFeed"); if (!body || !scroller) return;
  const ft = acEl("acComposer") && acEl("acComposer").parentElement;
  const pill = acEl("acNewPill");
  if (acRemote){
    body.innerHTML = `<div class="sysnote"><b>Chat works only on the computer that runs the dashboard.</b> You are viewing this dashboard from another computer, so the chat cannot be read or used here.</div>`;
    if (ft) ft.style.display = "none"; if (pill) pill.hidden = true; acLastSig = "remote";
    return;
  }
  if (acSettings){
    const html = acSettingsHtml();
    if (!force && acLastSig === html) return;   // nothing changed: keep the scroll, the focus and the ticks
    acLastSig = html;
    if (ft) ft.style.display = "none"; if (pill) pill.hidden = true;
    body.innerHTML = html;
    return;
  }
  if (ft) ft.style.display = "";
  const s = acData.summary || {};
  const msgs = acData.messages || [];

  // signature: if nothing that shows has changed, leave the DOM alone so selection and scroll hold
  const sig = JSON.stringify([
    msgs.map(m => [m.id, m.kind, (m.text || "").length, m.to || 0]),
    s.state, s.last_status || "", s.waiting || 0,
    acData.proposal && [acData.proposal, acConfirmStep, acTick, acBoxMsg],   // the whole box: a changed row or a block shows at once
    Array.from(acStepsOpen),
  ]);
  if (!force && sig === acLastSig) return;
  acLastSig = sig;

  const atBottom = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 48;
  const answered = new Set(msgs.filter(m => m.from === "agent" && m.to).map(m => m.to));
  let html = "";
  let lastSession = null;
  let workingShown = false;
  let runSeq = 0;
  if (msgs.length) html += `<div class="daydiv">Chat</div>`;
  for (let i = 0; i < msgs.length; i++){
    const m = msgs[i];
    if (m.from === "agent" && m.session && m.session !== lastSession && lastSession !== null){
      html += `<div class="daydiv join">New session joined</div>` + acGivenNote();
    }
    if (m.from === "agent" && m.session) lastSession = m.session;

    if (m.from === "user"){
      const waiting = !answered.has(m.id);
      let q = "";
      if (waiting && s.state === "working"){
        q = workingShown ? `<div class="qtag">Queued, read when it finishes</div>`
                         : `<div class="qtag">Working on this</div>`;
        workingShown = true;
      } else if (waiting && s.state === "not_listening"){
        q = `<div class="qtag wait">Waiting, not sent yet</div>`;
      }
      html += `<div class="msg me"><div class="bub" title="${acEsc(acAbs(m.at))}">${acPlain(m.text)}</div></div>${q}`;
    } else if (m.kind === "status"){
      // collapse a run of consecutive progress lines into the latest, earlier ones behind "Show steps"
      const run = [m];
      while (i + 1 < msgs.length && msgs[i + 1].from === "agent" && msgs[i + 1].kind === "status"){ run.push(msgs[++i]); }
      html += acStepsHtml(run, runSeq++, s);
    } else if (m.kind === "note"){
      html += acNoteHtml(m);
    } else {
      html += acReplyHtml(m);
    }
  }
  // a live progress line for work in flight that has not yet been journalled as a status row
  if (s.state === "working" && s.last_status && !(msgs.length && msgs[msgs.length - 1].kind === "status")){
    html += `<div class="prog live"><span class="shimmer">${acEsc(acStrip(s.last_status))}</span></div>`;
  }
  if (s.state === "not_listening") html += acClosedChoices(s);
  if (!msgs.length && s.state !== "not_listening" && !acData.proposal){
    html += `<div class="sysnote">No messages yet. Ask your agent anything about what you see on the dashboard.</div>`;
  }
  if (acData.proposal) html += acBoxHtml(acData.proposal);
  body.innerHTML = html;

  // find the newest agent reply; a fresh one while reading higher up offers a "New reply" button
  const agents = msgs.filter(m => m.from === "agent" && m.kind !== "status" && m.kind !== "note");
  const newestId = agents.length ? agents[agents.length - 1].id : null;
  const gotNewReply = newestId && newestId !== acLastAgentId;
  acLastAgentId = newestId;

  const box = acData.proposal && acData.proposal.id !== acShownBox ? body.querySelector("[data-acbox]") : null;
  acShownBox = acData.proposal ? acData.proposal.id : null;
  if (box){
    // a new box is read from its first row: when it is taller than the panel its top shows, never only
    // its buttons. After that the user's own scroll position is kept.
    scroller.scrollTop = scroller.scrollHeight;
    const over = scroller.getBoundingClientRect().top - box.getBoundingClientRect().top;
    if (over > 0) scroller.scrollTop -= over + 8;
    acNewReply = false;
  } else if (atBottom){
    scroller.scrollTop = scroller.scrollHeight;
    acNewReply = false;
  } else if (gotNewReply){
    acNewReply = true;
  }
  if (pill) pill.hidden = !acNewReply;
}

/* one agent reply: full width, rich text, with a copy button and a time shown on hover */
function acReplyHtml(m){
  const id = "acr-" + acEsc(m.id || "");
  return `<div class="reply"><div class="who">${acReplyMark(m)}Your agent</div>
    <div class="rich" id="${id}">${acFormat(m.text)}</div>
    <div class="rmeta"><time title="${acEsc(acAbs(m.at))}">${acEsc(acAgo(m.at))}</time>
      <button type="button" class="rcopy" data-accopytxt="${id}" aria-label="Copy reply">${acCopyIcon()}<span>Copy</span></button></div></div>`;
}

/* a run of progress lines: the latest shows live; any earlier ones hide behind "Show steps" */
function acStepsHtml(run, seq, s){
  const latest = run[run.length - 1];
  const live = s.state === "working";
  const open = acStepsOpen.has(seq);
  let earlier = "";
  if (run.length > 1){
    const items = run.slice(0, -1).map(r => `<div class="pstep"><time title="${acEsc(acAbs(r.at))}">${acEsc(acAgo(r.at))}</time><span>${acEsc(acStrip(r.text))}</span></div>`).join("");
    earlier = `<button type="button" class="psteps" data-acsteps="${seq}">${open ? "Hide steps" : "Show steps (" + (run.length - 1) + ")"}</button>${open ? `<div class="psteplist">${items}</div>` : ""}`;
  }
  return `<div class="prog${live ? " live" : " done"}">${earlier}<span class="${live ? "shimmer" : ""}">${acEsc(acStrip(latest.text))}</span></div>`;
}

/* a session or agent label may hold only these characters: the same rule the server enforces,
   checked again here before a label is ever shown inside a copyable command */
function acLabelOk(s){ return typeof s === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(s); }
/* a real Claude Code session id is a UUID; only then can we offer a true resume command */
function acIsUuid(s){ return typeof s === "string" && /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/.test(s); }

/* The two ways back when the agent is not listening. A real resume command (claude --resume <id>)
   is only shown when the agent gave a genuine session id (a UUID); a free label is not a session
   id, so it gets plain words. No command is shown for other agents, whose resume we cannot cite. */
function acClosedChoices(s){
  let reopen;
  if (acIsUuid(s.session) && acLabelOk(s.session)){
    const cmd = "claude --resume " + s.session;
    reopen = `<div class="choice"><h4>Reopen the same session</h4>
      <p>Keeps the full conversation. If you started your agent with Claude Code, run this where you started it.</p>
      <div class="cmd"><code id="acResumeCmd">${acEsc(cmd)}</code>${acCopyBtn("acResumeCmd")}</div></div>`;
  } else {
    reopen = `<div class="choice"><h4>Reopen the same session</h4>
      <p>Reopen your agent where you started it, with its own history, then tell it to start listening again with <code>opentradingagents chat wait</code>.</p></div>`;
  }
  const joinText = "Join my opentradingagents dashboard chat and read what was handed over: run `opentradingagents chat handover`, then `opentradingagents chat wait`.";
  const newses = `<div class="choice"><h4>Start a new session</h4>
    <p>A fresh session. Paste this to your agent and it picks up the saved dashboard chat, your goal and current step.</p>
    <div class="cmd wrap"><code id="acJoinCmd">${acEsc(joinText)}</code>${acCopyBtn("acJoinCmd")}</div></div>`;
  return `<div class="sysnote"><b>Your agent is not listening.</b> Your message is kept and is sent when it is back.</div>
    <div class="sysnote-sub">Running strategies are not affected.</div>${reopen}${newses}`;
}
/* "What your agent was given": the real items from the handover data, not a fixed sentence. */
function acGivenNote(){
  const g = acData.given || {};
  const rows = [];
  if (g.goal) rows.push(["Goal", g.goal]);
  if (g.step) rows.push(["Step", g.step]);
  if (g.strategies != null) rows.push(["Strategies", String(g.strategies)]);
  if (g.lessons) rows.push(["Lessons", String(g.lessons)]);
  if (g.messages != null) rows.push(["Chat messages", String(g.messages)]);
  const items = rows.map(([k, v]) => `<div class="giv"><span>${acEsc(k)}</span><b>${acEsc(acStrip(v))}</b></div>`).join("");
  const body = items || "the goal, the strategies and the recent chat";
  return `<div class="sysnote given"><b>What your agent was given.</b> A new session took over. It was handed:${items ? "" : " " + body}
    ${items ? `<div class="givlist">${items}</div>` : ""}
    <span class="givnote">Anything said only in the old session is not included.</span></div>`;
}
/* ── the permission box: the dashboard's own data, three choices ──
   The box is tied to its id. Every click sends that id; the server compares it under its lock and
   runs exactly the request it stored. When the id changes, every flag below starts again. */
let acBoxId = null;          // the box the flags below belong to
let acConfirmStep = null;    // "real" | "always_real" | "loosen": the one extra confirmation showing
let acPendingChoice = null;  // the choice held back for that confirmation
let acTick = false;          // the user's own tick to go past a practice run that is not ready
let acBoxMsg = "";           // a short line from the last click (for example "tick the box first")

/* settings view state */
let acGroupConfirm = false, acGroupStep = null, acGroupTicks = new Set();
let acAddOpen = null;        // the money row whose "Add account" list is open
let acAddConfirm = null;     // {kind, id, name}: adding a real money account, waiting for the extra yes

function acResetBox(id){ acBoxId = id || null; acConfirmStep = null; acPendingChoice = null; acTick = false; acBoxMsg = ""; }

function acMoney(real, practice){
  if (real) return `<span class="mtag real">Real money</span>`;
  if (practice) return `<span class="mtag practice">Practice</span>`;
  return "";
}

function acConfirmText(p, step){
  const where = p.account ? " on " + p.account : "";
  if (step === "loosen") return "Raising a limit loosens your protection on all accounts. Allow this raise?";
  if (step === "always_real") return "Real money: allow " + (p.label || "this") + where + " every time, with no box?";
  return "Real money: " + (p.label || "this action") + where + ". Allow it?";
}

/* which extra confirmation a choice needs before it is sent, if any */
function acStepFor(p, choice){
  if (choice === "deny") return null;
  if (p.confirm === "loosen") return "loosen";
  if (choice === "always" && p.real && p.grantable) return "always_real";
  if (p.confirm === "real") return "real";
  return null;
}

function acBoxHtml(p){
  const rows = (p.rows || []).map(r => {
    const tone = ["warn", "real", "ok"].includes(r[2]) ? " " + r[2] : "";
    return `<div class="bxrow${tone}"><span>${acEsc(acStrip(r[0]))}</span><b>${acEsc(acStrip(r[1]))}</b></div>`;
  }).join("");
  const blocked = p.blocked ? `<div class="bxwarn">${acEsc(p.blocked)}</div>` : "";
  const tick = (p.needs_tick && !p.blocked) ? `<label class="bxtick"><input type="checkbox" data-actick="1"${acTick ? " checked" : ""}>
      <span>I read the practice run result and still want to take it live.</span></label>` : "";
  const msg = acBoxMsg ? `<div class="bxmsg">${acEsc(acBoxMsg)}</div>` : "";
  let foot;
  if (acConfirmStep){
    foot = `<div class="bxconfirm"><span>${acEsc(acConfirmText(p, acConfirmStep))}</span>
      <button class="bx danger solid" data-acconfirm="1">Yes, allow</button>
      <button class="bx second" data-accancel="1">Cancel</button></div>`;
  } else if (p.blocked){
    foot = `<div class="bxbtns"><button class="bx second" data-acdo="deny">Dismiss</button></div>`;
  } else {
    const hold = p.needs_tick && !acTick ? " disabled" : "";
    const always = p.can_always
      ? `<button class="bx${p.real ? " danger" : ""}" data-acdo="always"${hold}>${acEsc(p.always_word || "Always allow")}</button>` : "";
    foot = `<div class="bxbtns">
      <button class="bx primary" data-acdo="allow_once"${hold}>Allow once</button>${always}
      <button class="bx second" data-acdo="deny">Don't allow</button></div>`;
  }
  const note = p.kind !== "raise_limit" ? "" : `<div class="bxnote">A raise always asks you, and it applies to all accounts.</div>`;
  return `<div class="askbox${p.real ? " real" : ""}" data-acbox="1">
    <div class="bxhd"><svg viewBox="0 0 24 24" fill="none"><path d="M12 3l8 4v5c0 4.5-3.2 7.6-8 9-4.8-1.4-8-4.5-8-9V7l8-4z"/></svg>
      <div><b>Allow this action?</b><span>${acEsc(p.label || "An action")} ${acMoney(p.real, p.practice)}</span></div></div>
    <div class="bxrows">${rows}</div>${blocked}${tick}${note}${msg}${foot}</div>`;
}

/* an action note posted by the dashboard (done, refused, cancelled, unclear): a calm line, not a bubble */
function acNoteHtml(m){
  const t = acStrip(m.text);
  const cls = /^Done:/.test(t) ? "ok" : (/^(Refused|Could not|Cancelled|Unclear)/.test(t) ? "warn" : "mute");
  return `<div class="actnote ${cls}"><span>${acEsc(t)}</span></div>`;
}

/* ── the permissions settings view ── */
function acModeWord(m){ return {allow: "Always allow", ask: "Ask each time", never: "Never"}[m] || m; }

function acAcctLine(a){ return `${acEsc(a.name)} ${a.real ? `<span class="mtag real">Real money</span>` : `<span class="mtag practice">Practice</span>`}`; }

function acGroupHtml(pm){
  const group = pm.group || "custom";
  if (!acGroupConfirm){
    const b = (c, w) => `<button class="seg${group === c ? " on" : ""}" aria-pressed="${group === c}" data-acgroup="${c}">${w}</button>`;
    return `<div class="setseg">${b("allow", "Always allow")}${b("ask", "Ask each time")}${b("never", "Never")}
      ${group === "custom" ? `<span class="segcustom">Custom</span>` : ""}</div>`;
  }
  const cv = pm.covers || {};
  const accts = pm.accounts || [];
  const box = a => `<label class="chk"><input type="checkbox" data-acgrouptick="${acEsc(a.id)}"${acGroupTicks.has(a.id) ? " checked" : ""}> ${acAcctLine(a)}</label>`;
  const prac = accts.filter(a => !a.real), real = accts.filter(a => a.real);
  const list = (xs, word) => xs.length ? `<div class="setacc"><span class="setsub${word === "Real money" ? " real" : ""}">${word}</span>${xs.map(box).join("")}</div>` : "";
  const realTicked = real.filter(a => acGroupTicks.has(a.id)).map(a => a.name);
  let foot;
  if (acGroupStep === "real"){
    foot = `<div class="bxconfirm"><span>${acEsc("Real money: " + realTicked.join(", ") + ". These run there with no box. Allow?")}</span>
      <button class="bx danger solid" data-acgroupdo="real">Yes, allow</button><button class="bx second" data-acgroupback="1">Back</button></div>`;
  } else {
    foot = `<div class="setconfirm-b"><button class="bx primary" data-acgroupdo="1">Confirm</button><button class="bx second" data-acgroupcancel="1">Cancel</button></div>`;
  }
  return `<div class="setconfirm"><b>Set every action to Always allow?</b>
    <p>These run with no box: ${acEsc((cv.plain || []).join(", "))}.</p>
    <p>These can use money. They run with no box only on the accounts you tick: ${acEsc((cv.per_account || []).join(", "))}.</p>
    ${accts.length ? list(prac, "Practice") + list(real, "Real money") : `<p class="mute">No account is connected yet.</p>`}
    <p class="mute">${acEsc((cv.always_asks || []).join(", "))} always asks.</p>${foot}</div>`;
}

/* a small × as the shared close/remove icon (never a bare letter) */
const AC_X = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>`;

function acGrantsHtml(r){
  if (!r.grantable){
    return r.money ? `<div class="grnote">Always asks. A raise loosens your protection on all accounts.</div>` : "";
  }
  // each granted account is a small chip with its stakes tag and a remove ×
  const chips = (r.grants || []).map(g =>
    `<span class="acct-chip${g.connected ? "" : " ghost"}">${acAcctLine(g)}${g.connected ? "" : ` <em>not connected</em>`}
      <button class="chip-x" data-acgrantrm="${acEsc(r.kind)}|${acEsc(g.id)}" aria-label="Remove ${acEsc(g.name)}">${AC_X}</button></span>`).join("");
  let add;
  if (acAddConfirm && acAddConfirm.kind === r.kind){
    add = `<div class="bxconfirm"><span>${acEsc("Real money: allow " + r.label + " on " + acAddConfirm.name + " every time, with no box?")}</span>
      <button class="bx danger solid" data-acaddyes="1">Yes, allow</button><button class="bx second" data-acaddno="1">Cancel</button></div>`;
  } else if (acAddOpen === r.kind){
    const opts = (r.addable || []).map(a => `<button class="addacct" data-acadd="${acEsc(r.kind)}|${acEsc(a.id)}">${acAcctLine(a)}</button>`).join("");
    add = `<div class="addlist">${opts || `<span class="mute">Every connected account is already on the list.</span>`}
      <button class="bx second" data-acaddclose="1">Done</button></div>`;
  } else {
    add = `<button class="bx second" data-acaddopen="${acEsc(r.kind)}">Add account</button>`;
  }
  const off = r.mode === "never" ? `<div class="grnote">Never is set, so these accounts are not used.</div>` : "";
  return `<div class="grants${r.mode === "never" ? " off" : ""}"><span class="grhd">Always allow on these accounts</span>
    <div class="chiprow">${chips}${add}</div>${off}</div>`;
}

/* The long permissions note becomes two readable lines (the first and the security line), with the
   detail in the middle moved behind the shared info button. The security sentence ("this guards a
   well-behaved agent, it is not a lock") stays on the page. itip markup matches the platform's. */
function acItip(text){ return text ? `<button type="button" class="itip" aria-label="More information" aria-expanded="false" data-tip="${acEsc(text)}"></button>` : ""; }
function acNoteSplit(note){
  const parts = String(note || "").split(/(?<=[.!?])\s+/).filter(Boolean);
  if (!parts.length) return "";
  const secIdx = parts.findIndex(p => /not a lock/i.test(p));
  const lead = parts[0];
  const sec = secIdx >= 0 ? parts[secIdx] : "";
  const rest = parts.filter((p, i) => i !== 0 && i !== secIdx).join(" ");
  const line2 = sec ? `<p class="setnote-l">${acEsc(sec)}${rest ? acItip(rest) : ""}</p>`
    : (rest ? `<p class="setnote-l">${acEsc(rest)}</p>` : "");
  return `<div class="setnote"><p class="setnote-l">${acEsc(lead)}</p>${line2}</div>`;
}

/* Show the permissions in place of the chat, or go back to it. */
function acToggleSettings(){
  acSettings = !acSettings; acShownBox = null;
  acPaintHeader(); acPaintBody(true);
  const sc = acEl("acBody"); if (!sc) return;
  if (acSettings) sc.scrollTop = 0;                                // each view starts where it is read
  else if (!acData.proposal) sc.scrollTop = sc.scrollHeight;
}

/* The one-line summary shown in the chat header beside the link to the permissions. */
function acPermSummary(){
  const g = (acData.perms || {}).group;
  if (g === "allow") return "Your agent may do what you allowed";
  if (g === "ask") return "Your agent asks you each time";
  if (g === "never") return "Your agent may not act";
  if (g === "custom") return "What your agent may do is set per action";
  return "What your agent may do";
}

/* one action row: the name and its risk tag on the left, the choice aligned on the right, and (for a
   money action) the per-account chips on a line below. The chosen option carries a meaningful colour
   through its on-<mode> class (allow green, ask amber, never grey). */
function acActRow(r){
  const segs = (r.modes || []).map(m =>
    `<button class="seg sm${r.mode === m ? " on on-" + acEsc(m) : ""}" aria-pressed="${r.mode === m}" data-acperm="${acEsc(r.kind)}:${acEsc(m)}">${acModeWord(m)}</button>`).join("");
  const tag = r.money ? `<span class="mtag real">Can use money</span>`
    : r.reduces ? `<span class="mtag calm">Lowers risk</span>` : "";
  const acct = r.money ? `<div class="actrow-acct">${acGrantsHtml(r)}</div>` : "";
  return `<div class="actrow"><div class="actrow-n"><b>${acEsc(r.label)}</b>${tag}</div>
    <div class="actrow-seg"><div class="setseg">${segs}</div></div>${acct}</div>`;
}
function acSettingsHtml(){
  const pm = acData.perms;
  if (!pm) return `<div class="sysnote">Loading your permissions…</div>`;
  const all = pm.rows || [];
  const bucket = r => r.money ? "money" : (r.reduces ? "calm" : "practice");
  const GROUPS = [["calm", "Lowers risk"], ["practice", "On paper"], ["money", "Can use money"]];
  const table = GROUPS.map(([key, label]) => {
    const rs = all.filter(r => bucket(r) === key);
    return rs.length ? `<div class="actgrp"><div class="actgrp-h">${label}</div>${rs.map(acActRow).join("")}</div>` : "";
  }).join("");
  return `<div class="setwrap">
    <div class="setgroup"><span class="setgl">All write actions</span>${acGroupHtml(pm)}</div>
    <div class="acttable">${table}</div>
    ${acNoteSplit(pm.note || "")}</div>`;
}

async function acDecide(choice, confirmed){
  const p = acData.proposal;
  if (acBusy || !p || p.id !== acBoxId) return;
  const step = acStepFor(p, choice);
  if (step && confirmed !== step){ acConfirmStep = step; acPendingChoice = choice; acBoxMsg = ""; acPaintBody(); return; }
  acBusy = true;
  try {
    const body = {id: acBoxId, choice, anyway: !!acTick};
    if (confirmed === "real" || confirmed === "always_real") body.confirm_real = true;
    if (confirmed === "loosen") body.confirm_loosen = true;
    const r = await acPostJSON("/api/chat/decide", body);
    if (r.outcome === "confirm_real"){ acConfirmStep = choice === "always" ? "always_real" : "real"; acPendingChoice = choice; acPaintBody(); return; }
    if (r.outcome === "confirm_loosen"){ acConfirmStep = "loosen"; acPendingChoice = choice; acPaintBody(); return; }
    if (r.outcome === "needs_tick"){ acConfirmStep = null; acBoxMsg = "Tick the box first if you still want to take it live."; acPaintBody(); return; }
    acResetBox(null);
    if (r.warning) acSay(r.warning);
  } catch (e){ acBoxMsg = "Could not send your answer: " + e.message; }
  finally { acBusy = false; }
  acRefresh();
}

async function acPerm(body){
  try {
    const r = await acPostJSON("/api/chat/perm", body);
    if (r && r.rows) acData.perms = r;
    return r || {};
  } catch (e){ return {error: e.message}; }
}
async function acSetPerm(kind, mode){ await acPerm({kind, mode}); acRefresh(); }
async function acGroupSend(choice, confirmReal){
  const r = await acPerm({group: choice, accounts: choice === "allow" ? Array.from(acGroupTicks) : [], confirm_real: !!confirmReal});
  if (r.outcome === "confirm_real"){ acGroupStep = "real"; acPaintBody(); return; }
  acGroupConfirm = false; acGroupStep = null; acRefresh();
}
async function acAddGrant(kind, id, confirmReal){
  const r = await acPerm({add_grant: {kind, id}, confirm_real: !!confirmReal});
  if (r.outcome === "confirm_real"){
    const a = ((acData.perms || {}).accounts || []).find(x => x.id === id) || {name: "this account"};
    acAddConfirm = {kind, id, name: a.name}; acPaintBody(); return;
  }
  acAddConfirm = null; acAddOpen = null; acRefresh();
}
async function acRemoveGrant(kind, id){ await acPerm({remove_grant: {kind, id}}); acRefresh(); }

function acCopyBtn(targetId){
  return `<button class="cp" data-accopy="${targetId}"><svg viewBox="0 0 24 24" fill="none"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 012-2h10"/></svg>Copy</button>`;
}

/* clicks inside the panel body: copy buttons, the box and the permissions */
function acBodyClick(e){
  const hit = sel => e.target.closest && e.target.closest(sel);
  const tick = hit("[data-actick]");
  if (tick){ acTick = !!tick.checked; acBoxMsg = ""; acPaintBody(); return; }
  const doBtn = hit("[data-acdo]");
  if (doBtn){ if (!doBtn.disabled) acDecide(doBtn.getAttribute("data-acdo")); return; }
  if (hit("[data-acconfirm]")){ const s = acConfirmStep; acConfirmStep = null; acDecide(acPendingChoice || "allow_once", s); return; }
  if (hit("[data-accancel]")){ acConfirmStep = null; acPendingChoice = null; acPaintBody(); return; }
  const perm = hit("[data-acperm]");
  if (perm){ const [k, m] = perm.getAttribute("data-acperm").split(":"); acSetPerm(k, m); return; }
  const grp = hit("[data-acgroup]");
  if (grp){
    const c = grp.getAttribute("data-acgroup");
    if (c === "allow"){
      // practice accounts start ticked; real money accounts start unticked
      acGroupTicks = new Set((((acData.perms || {}).accounts) || []).filter(a => !a.real).map(a => a.id));
      acGroupConfirm = true; acGroupStep = null; acPaintBody();
    } else acGroupSend(c, false);
    return;
  }
  const gt = hit("[data-acgrouptick]");
  if (gt){ const id = gt.getAttribute("data-acgrouptick"); if (gt.checked) acGroupTicks.add(id); else acGroupTicks.delete(id); acGroupStep = null; return; }
  const gd = hit("[data-acgroupdo]");
  if (gd){ acGroupSend("allow", gd.getAttribute("data-acgroupdo") === "real"); return; }
  if (hit("[data-acgroupback]")){ acGroupStep = null; acPaintBody(); return; }
  if (hit("[data-acgroupcancel]")){ acGroupConfirm = false; acGroupStep = null; acPaintBody(); return; }
  const ao = hit("[data-acaddopen]");
  if (ao){ acAddOpen = ao.getAttribute("data-acaddopen"); acAddConfirm = null; acPaintBody(); return; }
  if (hit("[data-acaddclose]")){ acAddOpen = null; acPaintBody(); return; }
  const ad = hit("[data-acadd]");
  if (ad){ const [k, id] = ad.getAttribute("data-acadd").split("|"); acAddGrant(k, id, false); return; }
  if (hit("[data-acaddyes]")){ if (acAddConfirm) acAddGrant(acAddConfirm.kind, acAddConfirm.id, true); return; }
  if (hit("[data-acaddno]")){ acAddConfirm = null; acPaintBody(); return; }
  const gr = hit("[data-acgrantrm]");
  if (gr){ const [k, id] = gr.getAttribute("data-acgrantrm").split("|"); acRemoveGrant(k, id); return; }
  const steps = hit("[data-acsteps]");
  if (steps){ const k = Number(steps.getAttribute("data-acsteps")); if (acStepsOpen.has(k)) acStepsOpen.delete(k); else acStepsOpen.add(k); acPaintBody(true); return; }
  const cp = e.target.closest && e.target.closest("[data-accopy]");
  if (cp){
    const el = acEl(cp.dataset.accopy); const text = el ? el.textContent : "";
    const done = () => { cp.classList.add("done"); cp.lastChild.textContent = "Copied"; setTimeout(() => { cp.classList.remove("done"); cp.lastChild.textContent = "Copy"; }, 1400); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, () => {});
    else done();
    return;
  }
  // copy a reply or a code block by its rendered text
  const cpt = e.target.closest && e.target.closest("[data-accopytxt]");
  if (cpt){
    const el = acEl(cpt.getAttribute("data-accopytxt")); const text = el ? (el.innerText || el.textContent || "") : "";
    const lbl = cpt.querySelector("span");
    const done = () => { cpt.classList.add("done"); if (lbl) lbl.textContent = "Copied"; setTimeout(() => { cpt.classList.remove("done"); if (lbl) lbl.textContent = "Copy"; }, 1400); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, () => {});
    else done();
    return;
  }
  // an in-page link in a reply: move the page but keep the chat open
  const nav = hit("[data-acnav]");
  if (nav){ const name = nav.getAttribute("data-acnav"); if (AC_PAGES.has(name)) location.hash = "#" + name; return; }
}

/* ── send ── */
function acSay(text){ const err = acEl("acErr"); if (err){ err.hidden = !text; err.textContent = text; } }
async function acSend(){
  const ta = acEl("acInput"); if (!ta) return;
  const text = ta.value.trim(); if (!text) return;
  acSay("");
  try {
    await acPostJSON("/api/chat/send", {text, page: acCtxOn ? acPageName() : null});
    ta.value = ""; ta.style.height = "auto"; acPaintComposer(); ta.focus();
    acRefresh();
  } catch (e){
    const key = !!(e.data && e.data.refused);
    if (key){ ta.value = ""; ta.style.height = "auto"; acPaintComposer(); }   // a pasted key does not stay on the screen
    acSay(key ? e.message : "Could not send: " + e.message);
  }
}
async function acDoClear(){
  try { await acPostJSON("/api/chat/clear", {}); } catch (e){ /* refresh shows the truth */ }
  acConfirmClear = false; acPaintClear(); acRefresh();
}

/* ── boot ── */
function acBoot(){
  const btn = acEl("askBtn");
  if (btn && acOverLink){ btn.hidden = true; return; }   // the server refuses the chat over the link
  if (btn) btn.addEventListener("click", () => acToggle());
  document.addEventListener("click", e => {
    if (e.target.closest && e.target.closest("#askPanel")) acBodyClick(e);
  });
  // keep the context chip name fresh when the page changes under an open panel
  addEventListener("hashchange", () => { if (acOpen) acPaintCtx(); });
  addEventListener("resize", acPlace); addEventListener("scroll", acPlace, true);
  acPaintButton();
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", acBoot);
else acBoot();
