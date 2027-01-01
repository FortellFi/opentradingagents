/** A shared model picker, used by the preferred-model rows (agentmodels.js) and by Auto ideas
 *  (autoideas.js). A field that looks like the others; a click opens a panel with a search box, a row
 *  of company chips, the default ("Whatever my agent uses"), the models used here before, and each
 *  company with its newest few models and "Show all". Typing a name that is not listed offers
 *  "Use "…"". Arrows, Enter and Escape work; on a narrow screen the panel is a dimmed sheet from the
 *  bottom with a close button. It never moves the page: the panel is one body-level popover, so a row
 *  re-render never destroys an open panel; it is capped to the room on screen and opens upward when
 *  there is more room there, and it follows or closes when the page scrolls.
 *
 *  The list is NOT hardcoded. It comes from GET /api/model-list (model_list.py, a public source cached
 *  on disk). A filter limits it to the models a program can run. The field and the panel show the
 *  readable name ("Claude Opus 5.6") with the id small beside it; the stored value is the id.
 *
 *  Consumers register a field with mpRegister(id, {filter, onpick, value, repaint}) and render
 *  mpTrigger(id, …). When a choice is made the panel calls onpick(value) and closes; the value is the
 *  model's own id, the alias word (e.g. "sonnet"), the typed text, or "" for the default.
 *
 *  Top-level names are prefixed `mp`/`MP` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {esc} from "./util.js";
import {getJSON} from "./app.js";
import {modelMark, markSpan} from "./agentmarks.js";

// the maker's official mark for a model vendor, small, before a chip or row label. The label already
// names the maker in words, so the mark is decorative. A maker we hold no mark for shows a neutral one.
function mpMark(vendor){ const m = modelMark(vendor); return markSpan({logo: m.logo, color: m.color, name: ""}, {cls: "mp-logo", aria: ""}); }
const mpVendorOf = id => String(id || "").split("/")[0];

export const MP = {
  reg: {},            // id -> {filter, onpick, value, placeholder, label, repaint}
  open: null,         // the open field id, or null
  cats: {},           // filter key -> {loading, data, err, pollT, at}
  index: {},          // value -> {name, id} across loaded catalogs, for the field's readable name
  search: "",
  company: "",        // a chosen company's vendor, or "" for all
  more: false,        // the company chips row expanded
  active: -1,         // index into the panel's visible options
  showAll: {},        // vendor key -> true when its full list is shown
  anchor: null,       // the trigger element the panel is under
};

const MP_DEFAULT = "Whatever my agent uses";
const MP_FILTER_KEY = f => f || "_all";
const MP_CHEV = '<svg class="mp-chev" viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
const MP_CHECK = '<svg class="mp-check" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
const MP_DAY = 24 * 60 * 60 * 1000;

/* Register (or re-register, idempotent) one field. Call this each time the row is painted. */
export function mpRegister(id, cfg){
  MP.reg[id] = Object.assign({filter: null, onpick: () => {}, value: "", placeholder: MP_DEFAULT,
                              label: "", repaint: null}, cfg || {});
}

/* What a stored value reads as in the field: the readable name (from a loaded list) with the id small,
   or the id alone when the list has not named it, or the default placeholder when empty. */
function mpShown(value, placeholder){
  if (!value) return {name: placeholder || MP_DEFAULT, id: "", def: true};
  const hit = MP.index[value.toLowerCase && value.toLowerCase()] || MP.index[value];
  if (hit) return {name: hit.name, id: hit.alias ? "" : hit.id, def: false, sub: hit.alias ? "newest" : ""};
  return {name: value, id: "", def: false};
}

/* The closed field: a button that opens the panel, or a plain value when read-only. */
export function mpTrigger(id, {value, placeholder, ro, label} = {}){
  const s = mpShown(value, placeholder);
  if (ro) return `<span class="mp-rovalue">${esc(s.name)}${s.id ? ` <small>${esc(s.id)}</small>` : ""}</span>`;
  return `<button type="button" class="mp-trigger${s.def ? " mp-isdef" : ""}" data-mp-open="${esc(id)}"
    aria-haspopup="listbox" aria-expanded="${MP.open === id ? "true" : "false"}"
    ${label ? `aria-label="${esc(label)}"` : ""}>
    <span class="mp-tval"><span class="mp-tname">${esc(s.name)}</span>${s.id ? `<span class="mp-tid">${esc(s.id)}</span>` : ""}</span>
    ${MP_CHEV}</button>`;
}

/* ── the body-level popover and backdrop ── */

function mpEl(){
  if (typeof document === "undefined" || !document.body) return null;
  let el = document.getElementById("mp-pop");
  if (!el){
    el = document.createElement("div");
    el.id = "mp-pop"; el.className = "mp-pop"; el.hidden = true;
    document.body.appendChild(el);
  }
  return el;
}

function mpBackdrop(show){
  if (typeof document === "undefined" || !document.body) return;
  let b = document.getElementById("mp-backdrop");
  if (!b){ b = document.createElement("div"); b.id = "mp-backdrop"; b.className = "mp-backdrop"; b.hidden = true; document.body.appendChild(b); }
  b.hidden = !show;
}

function mpCat(filter){
  const key = MP_FILTER_KEY(filter);
  if (!MP.cats[key]) MP.cats[key] = {loading: false, data: null, err: null, pollT: 0, at: 0};
  return MP.cats[key];
}

function mpIndex(data){
  (data && data.groups || []).forEach(g => (g.models || []).forEach(m => {
    MP.index[m.id] = {name: m.name, id: m.id, alias: m.alias, resolves: m.resolves};
    if (m.id.toLowerCase) MP.index[m.id.toLowerCase()] = MP.index[m.id];
  }));
}

async function mpFetch(filter, {refresh} = {}){
  const c = mpCat(filter);
  if (c.loading) return;
  c.loading = true; mpPaint();
  try {
    const qs = [];
    if (filter) qs.push("program=" + encodeURIComponent(filter));
    if (refresh) qs.push("refresh=1");
    const j = await getJSON("/api/model-list" + (qs.length ? "?" + qs.join("&") : ""));
    c.data = j.model_list; c.err = (c.data && c.data.could_not_load) ? (c.data.note || "could not load") : null;
    c.at = Date.now();
    mpIndex(c.data);
  } catch (e){ c.err = e.message; c.at = Date.now(); }
  c.loading = false;
  mpPaint();
  // refresh the closed triggers now the list can name their values
  const cfg = MP.reg[MP.open]; if (cfg && cfg.repaint) try { cfg.repaint(); } catch (e){ /* ignore */ }
  const d = c.data;
  if (d && d.refreshing && MP.open){
    clearTimeout(c.pollT);
    c.pollT = setTimeout(() => { if (MP.open) mpFetch(filter); }, 1500);
  }
}

export function mpOpenField(id, anchor){
  const cfg = MP.reg[id];
  if (!cfg) return;
  MP.open = id; MP.anchor = anchor || MP.anchor; MP.search = ""; MP.company = ""; MP.more = false;
  MP.active = -1; MP.showAll = {};
  const c = mpCat(cfg.filter);
  // an open page keeps the list it once read: ask again when the copy is a day old, or the last read failed
  const tooOld = c.at && (Date.now() - c.at) > MP_DAY;
  const needs = !c.data || c.err || (c.data && c.data.stale) || tooOld;
  if (needs && !c.loading) mpFetch(cfg.filter); else mpPaint();
  if (typeof requestAnimationFrame !== "undefined")
    requestAnimationFrame(() => { const s = document.querySelector("#mp-pop .mp-search"); if (s) s.focus(); });
}

export function mpClose(){
  MP.open = null; MP.active = -1; MP.anchor = null;
  const el = mpEl(); if (el){ el.hidden = true; el.innerHTML = ""; el.classList.remove("mp-sheet"); }
  mpBackdrop(false);
}

function mpOptions(){
  const el = mpEl();
  return el ? Array.from(el.querySelectorAll("[data-mp-pick]")) : [];
}

function mpWhen(at){
  if (!at) return "";
  const d = new Date(at * 1000);
  return isNaN(d.getTime()) ? "" : d.toLocaleDateString(undefined, {year: "numeric", month: "short", day: "numeric"});
}

function mpMatches(m, s){
  return !s || m.name.toLowerCase().includes(s) || m.id.toLowerCase().includes(s);
}
function mpGroupMatches(g, s){
  return !s || (g.company || "").toLowerCase().includes(s) || (g.product || "").toLowerCase().includes(s)
    || g.models.some(m => mpMatches(m, s));
}
function mpChipLabel(g){
  return g.product && g.product.toLowerCase() !== (g.company || "").toLowerCase()
    ? `${g.product}, ${g.company}` : g.company;
}

function mpOpt(value, name, {sub, note, cur, mark} = {}){
  // `sub` is the id, small on the right on one line; `note` is a muted line under the name (the
  // default's "Your agent chooses" and an alias's "moves to new versions by itself"). `mark` is the
  // maker's brand logo, shown before the name on a model row.
  const lg = mark || "";
  const inner = note
    ? `<span class="mp-optl col"><span class="mp-optn">${lg}${esc(name)}</span><span class="mp-optnote">${esc(note)}</span></span>`
    : `<span class="mp-optl"><span class="mp-optn">${lg}${esc(name)}</span>${sub ? `<span class="mp-optid">${esc(sub)}</span>` : ""}</span>`;
  return `<button type="button" role="option" class="mp-opt${note ? " col" : ""}" data-mp-pick="${esc(value)}" aria-selected="${cur ? "true" : "false"}">
    ${inner}${cur ? MP_CHECK : ""}</button>`;
}

function mpBody(){
  const cfg = MP.reg[MP.open] || {};
  const c = mpCat(cfg.filter);
  const d = c.data;
  const cur = (cfg.value || "").trim();
  const s = MP.search.trim().toLowerCase();
  let opts = "";

  // default (clears to "whatever my agent uses")
  if (!MP.company && (!s || MP_DEFAULT.toLowerCase().includes(s)))
    opts += `<div class="mp-sect">Default</div>` + mpOpt("", MP_DEFAULT, {note: "Your agent chooses", cur: !cur});

  const groups = (d && d.groups) || [];

  // company chips, from the data: All, the first few, then More
  if (groups.length > 1){
    const chips = [`<button type="button" class="mp-chip${MP.company ? "" : " on"}" data-mp-co="">All</button>`];
    const shown = MP.more ? groups : groups.slice(0, 6);
    shown.forEach(g => chips.push(`<button type="button" class="mp-chip${MP.company === g.vendor ? " on" : ""}" data-mp-co="${esc(g.vendor)}">${mpMark(g.vendor)}${esc(mpChipLabel(g))}</button>`));
    if (!MP.more && groups.length > 6) chips.push(`<button type="button" class="mp-chip mp-chipmore" data-mp-more="1">More</button>`);
    opts += `<div class="mp-chips">${chips.join("")}</div>`;
  }

  if (groups.length){
    // used here before (hidden when a company is chosen or a search is on)
    if (!MP.company && !s){
      const used = [];
      groups.forEach(g => g.models.forEach(m => { if (m.used_here) used.push(m); }));
      used.sort((a, b) => b.created - a.created);
      if (used.length){
        opts += `<div class="mp-sect">Used here before</div>`;
        used.slice(0, 6).forEach(m => { opts += mpOpt(m.id, m.name, {sub: m.id, cur: m.id === cur, mark: mpMark(mpVendorOf(m.id))}); });
      }
    }
    // companies
    groups.forEach(g => {
      if (MP.company && g.vendor !== MP.company) return;
      if (!mpGroupMatches(g, s)) return;
      // a search keeps the matching models; if only the company/product name matched, show them all
      const matched = s ? g.models.filter(m => mpMatches(m, s)) : g.models;
      const use = matched.length ? matched : g.models;
      if (!use.length) return;
      const expanded = MP.company === g.vendor || s || MP.showAll[g.vendor];
      const show = expanded ? use : use.slice(0, 5);
      opts += `<div class="mp-sect">${esc(mpChipLabel(g))}</div>`;
      const gmark = mpMark(g.vendor);
      show.forEach(m => {
        if (m.alias) opts += mpOpt(m.id, m.name, {note: `now ${m.resolves}, moves to new versions by itself`, cur: m.id === cur, mark: gmark});
        else opts += mpOpt(m.id, m.name, {sub: m.id, cur: m.id === cur, mark: gmark});
      });
      if (!expanded && use.length > show.length)
        opts += `<button type="button" class="mp-showall" data-mp-all="${esc(g.vendor)}">Show all ${use.length} ${esc(g.company)} models</button>`;
    });
  }

  // "Use "typed"" when the search text is not an id already in the list
  if (s){
    const exact = groups.some(g => g.models.some(m => m.id.toLowerCase() === s));
    if (!exact && /^[\w.:/@-]+$/.test(MP.search.trim()))
      opts += mpOpt(MP.search.trim(), `Use "${MP.search.trim()}"`, {sub: "type a model id", cur: MP.search.trim() === cur});
  }

  if (!opts.includes("mp-opt") && !(d && d.could_not_load))
    opts += `<div class="mp-empty">No model matches that. Type an id to use it.</div>`;

  let foot = "";
  if (c.loading && !d) foot = `<div class="mp-foot">Loading the model list…</div>`;
  else if (d && d.filtered_empty) foot = `<div class="mp-foot">${esc(d.note || "No model here can run through this program.")}</div>`;
  else if (d && d.could_not_load) foot = `<div class="mp-foot">${esc(d.note || "The list could not be loaded. Type the model your agent uses.")}</div>`;
  else {
    const date = d && d.fetched_at ? mpWhen(d.fetched_at) : "";
    const note = (d && d.refreshing) ? "Refreshing" : (d && d.note) || (c.err ? "Could not refresh; showing the saved copy." : "");
    foot = `<div class="mp-foot"><span>${date ? "Model list from " + esc(date) : ""}${note ? (date ? ", " : "") + esc(note) : ""}</span>
      <button type="button" class="mp-refresh" data-mp-refresh="1" ${c.loading ? "disabled" : ""}>Refresh</button></div>`;
  }

  const sheetX = `<button type="button" class="mp-x" data-mp-close="1" aria-label="Close"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>`;
  return `<div class="mp-head">
      <input type="text" class="mp-search" placeholder="Search models" value="${esc(MP.search)}"
        spellcheck="false" autocomplete="off" aria-label="Search models" role="combobox" aria-expanded="true" aria-controls="mp-listbox">
      ${sheetX}
    </div>
    <div class="mp-list" id="mp-listbox" role="listbox">${opts}</div>
    ${foot}`;
}

/* The field the panel belongs to. The page repaints itself every few seconds and then the button that
   was pressed is gone, with another one in its place: a removed element measures as 0,0, so the panel
   would jump to the corner. Look the field up again by its name; null when it is no longer on the page. */
export function mpAnchor(){
  const a = MP.anchor;
  if (a && a.isConnected !== false) return a;
  MP.anchor = MP.open ? Array.from(document.querySelectorAll("[data-mp-open]")).find(b => b.dataset.mpOpen === MP.open) || null : null;
  return MP.anchor;
}

function mpPosition(el){
  const anchor = mpAnchor();
  if (!anchor || !anchor.getBoundingClientRect || !el.getBoundingClientRect) return;
  const narrow = typeof window !== "undefined" && window.innerWidth && window.innerWidth <= 560;
  el.classList.toggle("mp-sheet", !!narrow);
  mpBackdrop(!!narrow && !!MP.open);
  if (narrow){ el.style.left = ""; el.style.top = ""; el.style.width = ""; el.style.maxHeight = ""; return; }
  const r = anchor.getBoundingClientRect();
  const sx = (typeof window !== "undefined" ? window.scrollX : 0) || 0;
  const sy = (typeof window !== "undefined" ? window.scrollY : 0) || 0;
  const vh = (typeof window !== "undefined" ? window.innerHeight : 800) || 800;
  const margin = 16, gap = 6;
  const below = vh - r.bottom - margin, above = r.top - margin;
  const openUp = below < 240 && above > below;
  const room = Math.max(openUp ? above : below, 160);
  el.style.width = Math.max(r.width, 300) + "px";
  el.style.left = (r.left + sx) + "px";
  el.style.maxHeight = room + "px";
  const h = el.offsetHeight || 0;
  el.style.top = (openUp ? (r.top + sy - h - gap) : (r.bottom + sy + gap)) + "px";
}

export function mpPaint(){
  const el = mpEl();
  if (!el) return;
  if (!MP.open){ el.hidden = true; el.innerHTML = ""; mpBackdrop(false); return; }
  if (MP.anchor && !mpAnchor()){ mpClose(); return; }   // the field left the page: so does its panel
  // the search box is drawn anew each time (the list arrived, a letter was typed): the cursor stays in it
  const was = el.querySelector && el.querySelector(".mp-search");
  const typing = !!was && document.activeElement === was, caret = typing ? was.selectionStart : null;
  const list = el.querySelector && el.querySelector(".mp-list"), scrolled = list ? list.scrollTop : 0;
  el.hidden = false;
  el.innerHTML = mpBody();
  mpPosition(el);
  if (typing){ const n = el.querySelector(".mp-search"); if (n){ n.focus(); n.setSelectionRange(caret, caret); } }
  const now = scrolled && el.querySelector(".mp-list"); if (now) now.scrollTop = scrolled;
  const o = mpOptions();
  o.forEach((b, i) => { const on = i === MP.active; b.classList.toggle("on", on); });
}

function mpPick(value){
  const cfg = MP.reg[MP.open];
  const cb = cfg && cfg.onpick;
  mpClose();
  if (cb) cb(value);
}

/* ── events ── */
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", e => {
    const open = e.target.closest && e.target.closest("[data-mp-open]");
    if (open){ e.preventDefault();
      if (MP.open === open.dataset.mpOpen) mpClose(); else mpOpenField(open.dataset.mpOpen, open);
      return;
    }
    const onBackdrop = e.target.closest && e.target.closest("#mp-backdrop");
    const inPop = e.target.closest && e.target.closest("#mp-pop");
    if (onBackdrop){ mpClose(); return; }
    if (!inPop){ if (MP.open) mpClose(); return; }
    if (e.target.closest("[data-mp-close]")){ mpClose(); return; }
    const pick = e.target.closest("[data-mp-pick]");
    if (pick){ mpPick(pick.getAttribute("data-mp-pick")); return; }
    const co = e.target.closest("[data-mp-co]");
    if (co){ MP.company = co.getAttribute("data-mp-co"); MP.active = -1; mpPaint(); return; }
    if (e.target.closest("[data-mp-more]")){ MP.more = true; mpPaint(); return; }
    const all = e.target.closest("[data-mp-all]");
    if (all){ MP.showAll[all.dataset.mpAll] = true; mpPaint(); return; }
    if (e.target.closest("[data-mp-refresh]")){ const cfg = MP.reg[MP.open] || {}; mpFetch(cfg.filter, {refresh: true}); return; }
  });
  document.addEventListener("input", e => {
    const s = e.target.closest && e.target.closest("#mp-pop .mp-search");
    if (s){ MP.search = s.value; MP.company = ""; MP.active = -1; mpPaint();
      const l = document.querySelector("#mp-pop .mp-list"); if (l) l.scrollTop = 0; }
  });
  document.addEventListener("keydown", e => {
    if (!MP.open || !(e.target.closest && e.target.closest("#mp-pop"))) return;
    const o = mpOptions();
    if (e.key === "Escape"){ e.preventDefault(); e.stopImmediatePropagation();   // only the panel, not the window it stands in
      const a = mpAnchor(); mpClose(); if (a && a.focus) a.focus(); return; }
    if (e.key === "ArrowDown"){ e.preventDefault(); MP.active = Math.min(o.length - 1, MP.active + 1); mpPaint(); mpScrollTo(); return; }
    if (e.key === "ArrowUp"){ e.preventDefault(); MP.active = Math.max(0, MP.active - 1); mpPaint(); mpScrollTo(); return; }
    if (e.key === "Enter"){ e.preventDefault();
      // the active option, else the first shown match, else the typed name (never nothing)
      if (MP.active >= 0 && o[MP.active]) mpPick(o[MP.active].getAttribute("data-mp-pick"));
      else if (o.length){ const first = o.find(b => (b.getAttribute("data-mp-pick") || "") !== ""); mpPick((first || o[0]).getAttribute("data-mp-pick")); }
      else if (MP.search.trim()) mpPick(MP.search.trim());
      return; }
  });
  if (typeof window !== "undefined" && window.addEventListener){
    const onScroll = () => {
      if (!MP.open) return;
      const el = mpEl(); if (!el) return;
      const a = mpAnchor();
      if (!a){ mpClose(); return; }
      if (a.getBoundingClientRect){
        const r = a.getBoundingClientRect();
        const vh = (window.innerHeight || 800);
        if (r.bottom < 0 || r.top > vh){ mpClose(); return; }   // scrolled out of view: close
      }
      mpPosition(el);
    };
    window.addEventListener("resize", onScroll);
    window.addEventListener("scroll", onScroll, true);          // capture: also for scrolling containers
  }
}

function mpScrollTo(){
  const act = mpOptions()[MP.active];
  if (act && act.scrollIntoView) act.scrollIntoView({block: "nearest"});
}
