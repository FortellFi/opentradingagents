/** Pages for the long lists: the Activity page, the Agents page's actions, and Past positions and Order
 *  history on the Positions page.
 *
 *  Two parts, both pure view state (nothing here touches a trade):
 *
 *  1. The record. The state snapshot carries only the newest rows, because it is sent often. The whole
 *     record is read once (GET /api/activity) while one of these pages is open, and every row that
 *     arrives after that is added to it, each row once. Each row remembers when it arrived.
 *  2. The pages. Page 1 is live. A later page is held on the rows that were there when the reader left
 *     page 1, so nothing moves while they read; what arrived since is only counted ("3 new").
 *
 *  The page is in the address (#activity/2, #agents/3, #positions/past/2), so Back and a reload land on it. */
import {esc} from "./util.js";
import {S, render} from "./state.js";
import {getJSON} from "./app.js";

/* ── 1. the record ─────────────────────────────────────────────────────────── */
const LPG_REC = {signals: [], journal: [], seq: 0, loaded: false, loading: false, err: false, at: 0, gap: false,
                srcS: null, srcJ: null};
let lpgSeqOf = new WeakMap();          // row -> when it arrived (0: it was there from the start)
const LPG_STALE_MS = 10 * 60 * 1000;   // an open page reads the whole record again this often
const LPG_RETRY_MS = 60 * 1000;        // after a failed read, or when many rows came at once
const LPG_GAP = 50;                    // this many unknown rows in one snapshot: some may have been missed

// what makes two copies of a row the same row. The account and the source's name are worked out by the
// server when it answers, so they are not part of it.
const lpgSigKey = r => `${r.strategy}|${r.symbol}|${r.bar_ts}|${r.action}`;
const lpgRowKey = r => { const {account, source_name, ...own} = r; return JSON.stringify(own); };
const lpgAt = r => +(r.logged_at || r.at) || 0;
const lpgNewest = rows => rows.reduce((m, r) => Math.max(m, lpgAt(r)), 0);

let lpgKnown = {signals: new Map(), journal: new Map()};   // key -> the rows held under it
const lpgKeyFn = kind => kind === "signals" ? lpgSigKey : lpgRowKey;
function lpgIndex(kind){
  const key = lpgKeyFn(kind), m = new Map();
  for (const r of LPG_REC[kind]){ const k = key(r), had = m.get(k); if (had) had.push(r); else m.set(k, [r]); }
  lpgKnown[kind] = m;
}
/* Add the snapshot's rows that are not held yet, in front. Two rows that are equal in every field are
   two events when one list holds both, so equal rows are counted, not dropped. */
function lpgAdd(kind, live, seq){
  const key = lpgKeyFn(kind), known = lpgKnown[kind], seen = new Map(), fresh = [];
  for (const r of live){
    const k = key(r), n = (seen.get(k) || 0) + 1, had = known.get(k); seen.set(k, n);
    if (had && had.length >= n) continue;
    lpgSeqOf.set(r, seq); fresh.push(r);
    if (had) had.push(r); else known.set(k, [r]);
  }
  if (fresh.length) LPG_REC[kind] = fresh.concat(LPG_REC[kind]);
  return fresh.length;
}
/** The record as it is now: every row held, with the snapshot's newest ones in it. The lists are the
 *  same objects until a row is added. */
export function lpgRecord(){
  const d = S.data || {}, sig = d.signal_log || [], jr = (d.trading || {}).journal || [];
  if (sig !== LPG_REC.srcS || jr !== LPG_REC.srcJ){
    const first = LPG_REC.srcS === null, seq = first ? 0 : LPG_REC.seq + 1;
    LPG_REC.srcS = sig; LPG_REC.srcJ = jr;
    const a = lpgAdd("signals", sig, seq), b = lpgAdd("journal", jr, seq);
    if (a || b) LPG_REC.seq = seq;
    if (!first && (a > LPG_GAP || b > LPG_GAP)) LPG_REC.gap = true;
  }
  return LPG_REC;
}
/** The whole record from the server takes the place of what is held. A row already held keeps its
 *  arrival; a row not held is an older one, unless it is newer than all of them. */
export function lpgTake(j){
  if (!j || !Array.isArray(j.signals) || !Array.isArray(j.journal)) throw new Error("no record");
  lpgRecord();
  const seq = LPG_REC.seq + 1; let came = false;
  for (const kind of ["signals", "journal"]){
    const key = lpgKeyFn(kind), known = lpgKnown[kind], newest = lpgNewest(LPG_REC[kind]), used = new Map(), rows = j[kind];
    for (const r of rows){
      const k = key(r), n = used.get(k) || 0, had = (known.get(k) || [])[n]; used.set(k, n + 1);
      const late = !had && newest > 0 && lpgAt(r) > newest;
      if (late) came = true;
      lpgSeqOf.set(r, had ? lpgSeqOf.get(had) || 0 : late ? seq : 0);
    }
    // a row the snapshot sent while the answer was on its way stays
    const kept = [];
    known.forEach((had, k) => { const n = used.get(k) || 0; had.slice(n).forEach(r => kept.push(r)); });
    LPG_REC[kind] = kept.concat(rows);
    lpgIndex(kind);
  }
  if (came) LPG_REC.seq = seq;
  LPG_REC.loaded = true; LPG_REC.err = false; LPG_REC.gap = false;
}
/** Read the whole record when a page that shows it is open: once, and again now and then. */
export function lpgEnsure(force){
  if (typeof document === "undefined" || !document.getElementById || LPG_REC.loading) return;
  const age = Date.now() - LPG_REC.at;
  const due = !LPG_REC.at || force || age > LPG_STALE_MS || ((LPG_REC.err || LPG_REC.gap) && age > LPG_RETRY_MS);
  if (!due) return;
  LPG_REC.loading = true; LPG_REC.at = Date.now();
  getJSON("/api/activity").then(lpgTake).catch(() => { LPG_REC.err = true; })
    .finally(() => { LPG_REC.loading = false; render(); });
}
/** Whether the whole record is here: before that a list holds the newest rows only. */
export function lpgWhole(){ return LPG_REC.loaded; }
/** Only the rows that were there at `upto` (or, with `after`, only those that came later). */
export function lpgUpto(rec, upto, after){
  const keep = r => ((lpgSeqOf.get(r) || 0) > upto) === !!after;
  return {signals: rec.signals.filter(keep), journal: rec.journal.filter(keep)};
}

/* ── 2. the pages ──────────────────────────────────────────────────────────── */
const LPG_SIZES = [25, 50, 100];
const LPG = {per: 50, ap: {p: 1, upto: null, sig: null}, cp: {p: 1, upto: null, sig: null},
             pp: {p: 1, upto: null, sig: null}, ph: {p: 1, upto: null, sig: null}, land: null, addr: null};
const LPG_BASE = {ap: "#activity", cp: "#agents", pp: "#positions/past", ph: "#positions/history"};
const LPG_VIEW = {activity: ["ap"], agents: ["cp"], positions: ["pp", "ph"]};
try { const n = +localStorage.getItem("desk.perpage"); if (LPG_SIZES.includes(n)) LPG.per = n; } catch (e){ /* no store */ }

/** What the address carries after #activity or #agents: "/2" on a later page. */
export function lpgHash(id){ return LPG[id].p > 1 ? "/" + LPG[id].p : ""; }
/** The page named in the address. Moving between pages lands on the top of the list. */
export function lpgRead(id, part){
  const p = /^[1-9]\d{0,5}$/.test(part || "") ? +part : 1;
  if (p === LPG[id].p) return false;
  lpgSet(id, p);
  if (LPG[id].sig !== null) LPG.land = id;   // the list was on screen before: this is a move, not a first load
  return true;
}
/** Opening one of these pages from a menu or a link starts at its newest events. */
export function lpgHome(view){ (LPG_VIEW[view] || []).forEach(id => lpgSet(id, 1)); }
function lpgSet(id, p){
  const g = LPG[id];
  g.p = p;
  if (p <= 1) g.upto = null;   // page 1 is live again
}
/** The page state for a list, given what decides its content (filters, search, account). Changing any
 *  of those goes back to page 1. `upto` is null on page 1, else the arrival the page is held at. */
export function lpgState(id, sig, rec){
  const g = LPG[id];
  if (g.sig !== null && g.sig !== sig && g.p > 1){ lpgSet(id, 1); LPG.addr = id; }
  g.sig = sig;
  if (g.p > 1 && g.upto === null) g.upto = rec.seq;
  return g;
}
/** Cut one page out of the list. `wait`: the page asked for is among older events still on their way.
 *  `together(a, b)`: two rows that follow each other and belong together, so a page never ends between
 *  them (the orders of one trade); such a page is a little longer. */
export function lpgCut(id, items, together){
  const g = LPG[id], starts = [0];
  for (let end = LPG.per; end < items.length; end = starts[starts.length - 1] + LPG.per){
    while (together && end < items.length && together(items[end - 1], items[end])) end++;
    if (end >= items.length) break;
    starts.push(end);
  }
  const pages = starts.length;
  const wait = g.p > 1 && !LPG_REC.loaded && LPG_REC.loading;
  if (g.p > pages && !wait){ lpgSet(id, pages); LPG.addr = id; }
  const from = starts[g.p - 1] || 0, to = starts[g.p] === undefined ? items.length : starts[g.p];
  g.from = from;
  return {id, p: g.p, pages, wait, from, total: items.length, rows: wait ? [] : items.slice(from, to)};
}
/** The page numbers shown: first, last, the current one and its neighbours; 0 stands for a gap. */
export function lpgNumbers(p, pages){
  const want = [...new Set([1, p - 1, p, p + 1, pages])].filter(n => n >= 1 && n <= pages).sort((a, b) => a - b), out = [];
  want.forEach((n, i) => {
    const prev = want[i - 1];
    if (i && n - prev === 2) out.push(n - 1);        // a gap of one page is that page
    else if (i && n - prev > 2) out.push(0);
    out.push(n);
  });
  return out;
}
/** The line above the list on a later page. It is always there on such a page, so the count of new
 *  events appears in it without moving a row. */
export function lpgTop(c, fresh){
  if (c.p <= 1) return "";
  return `<div class="lpg-top"><span>Page ${c.p}${c.wait ? "" : ` of ${c.pages}`}</span>`
    + `<span class="lpg-new" role="status">${fresh > 0 ? `${fresh} new` : ""}</span>`
    + `<button type="button" class="lpg-link" data-lpggo="${c.id}:1">Go to page 1</button></div>`;
}
/** The attributes of the list itself: where focus lands after a page change. */
export function lpgListAttrs(c, what){
  return ` id="lpg-list-${c.id}" tabindex="-1" role="group" aria-label="${esc(what)}${c.pages > 1 ? `, page ${c.p} of ${c.pages}` : ""}"`;
}
/** The bar under the list. Nothing when everything fits on one page. */
export function lpgBar(c, what){
  const late = LPG_REC.err && !LPG_REC.loaded
    ? `<p class="lpg-late" role="status">Older events could not be loaded, only the newest are here.
        <button type="button" class="lpg-link" data-lpgretry>Try again</button></p>` : "";
  if (c.wait || c.pages < 2) return late;
  const go = (p, label, cls, off) => `<button type="button" class="lpg-b ${cls}" data-lpggo="${c.id}:${p}"${off ? " disabled" : ""}>${label}</button>`;
  const nums = lpgNumbers(c.p, c.pages).map(n => n === 0 ? `<span class="lpg-gap" aria-hidden="true">...</span>`
    : `<button type="button" class="lpg-b lpg-num${n === c.p ? " on" : ""}" data-lpggo="${c.id}:${n}" aria-label="Page ${n}"${n === c.p ? ' aria-current="page"' : ""}>${n}</button>`).join("");
  return `${late}<nav class="lpg-bar" aria-label="${esc(what)}, pages">
    <span class="lpg-range">${c.from + 1} to ${c.from + c.rows.length} of ${c.total}</span>
    <div class="lpg-go">${go(c.p - 1, "Previous", "lpg-prev", c.p <= 1)}<div class="lpg-nums">${nums}</div>
      <span class="lpg-of">Page ${c.p} of ${c.pages}</span>${go(c.p + 1, "Next", "lpg-next", c.p >= c.pages)}</div>
    <div class="lpg-per" role="group" aria-label="Events per page"><span class="lpg-perl">Per page</span>${LPG_SIZES.map(n =>
      `<button type="button" class="lpg-b lpg-num${n === LPG.per ? " on" : ""}" data-lpgper="${c.id}:${n}" aria-label="${n} per page" aria-pressed="${n === LPG.per}">${n}</button>`).join("")}</div>
  </nav>`;
}
export const LPG_WAIT = `<p class="lpg-wait" role="status">Loading older events</p>`;

/* A repaint replaces the page's markup. This remembers which control had the focus (and the caret in a
   search box) and gives it back to the same control, or to the same row. */
const lpgQ = v => String(v).replace(/["\\]/g, "\\$&");
function lpgPath(n){
  const own = [...n.attributes].filter(a => a.name.startsWith("data-") && a.name !== "data-m-tone").map(a => `[${a.name}="${lpgQ(a.value)}"]`).join("");
  return n.tagName.toLowerCase() + (n.id ? `[id="${lpgQ(n.id)}"]` : own || (n.classList[0] ? "." + n.classList[0] : ""));
}
export function lpgKeepFocus(el){
  const act = typeof document !== "undefined" ? document.activeElement : null;
  if (!el || !el.contains || !act || act === el || !el.contains(act)) return () => {};
  const row = act.parentElement && act.parentElement.closest("[data-m-key],[data-claudeact],[data-tsel]");
  const path = (row && el.contains(row) ? lpgPath(row) + " " : "") + lpgPath(act);
  const at = Math.max(0, [...el.querySelectorAll(path)].indexOf(act));   // Next and a page number can lead to the same page
  const caret = typeof act.value === "string" ? [act.selectionStart, act.selectionEnd] : null;
  return () => {
    const now = document.activeElement;
    if (now && now !== document.body && now.isConnected) return;   // something else took the focus on purpose
    const all = el.querySelectorAll(path), n = all[at] || all[0];
    if (!n) return;
    n.focus({preventScroll: true});
    if (caret && caret[0] != null){ try { n.setSelectionRange(caret[0], caret[1]); } catch (e){ /* no selection API */ } }
  };
}
/** After a page is painted: the address follows a page that changed by itself (a filter, a shorter
 *  list), and a move between pages brings the top of the list into view with the focus on it. */
export function lpgAfter(id){
  if (typeof document === "undefined" || !document.getElementById) return;
  if (LPG.addr === id){
    LPG.addr = null;
    if ((location.hash + "/").indexOf(LPG_BASE[id] + "/") === 0) history.replaceState(null, "", LPG_BASE[id] + lpgHash(id));
  }
  if (LPG.land !== id) return;
  const list = document.getElementById("lpg-list-" + id);
  if (!list) return;
  LPG.land = null;
  const top = list.previousElementSibling && list.previousElementSibling.classList.contains("lpg-top") ? list.previousElementSibling : list;
  top.scrollIntoView({block: "start"});
  list.focus({preventScroll: true});
}
function lpgClick(e){
  const t = e.target.closest && e.target.closest("[data-lpggo],[data-lpgper],[data-lpgretry]");
  if (!t || t.disabled) return;
  if (t.dataset.lpgretry !== undefined){ lpgEnsure(true); return; }
  const [id, v] = (t.dataset.lpggo || t.dataset.lpgper).split(":"), n = +v, g = LPG[id];
  if (t.dataset.lpgper !== undefined){
    if (n === LPG.per) return;
    // stay at the same events: the page that holds the first row shown now
    lpgSet(id, Math.floor((g.from || 0) / n) + 1);
    LPG.per = n; LPG.land = id;
    try { localStorage.setItem("desk.perpage", String(n)); } catch (err){ /* no store */ }
    history.replaceState(null, "", LPG_BASE[id] + lpgHash(id));
  } else {
    if (n === g.p) return;
    lpgSet(id, n); LPG.land = id;
    history.pushState(null, "", LPG_BASE[id] + lpgHash(id));   // a step of its own, so Back returns here
  }
  render();
}
if (typeof document !== "undefined" && document.addEventListener) document.addEventListener("click", lpgClick);
