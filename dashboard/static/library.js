/** The Library: indicators, concepts and this repository's ideas. */
import {$, esc, setHTML} from "./util.js";
import {getJSON, writeHash} from "./app.js";
import {S, paint, qs} from "./state.js";

/* ── the Library ────────────────────────────────────────────────────────────
   856 indicators and 801 concepts, by LuxAlgo, each linking back to its page.

   Ingredients, not strategies: you cannot trade "VWAP", you trade rules built on
   it. Nothing here can be backtested until Claude has written entry, exit and
   risk rules around it, so the word "strategy" never appears on a row.

   All of it ships and almost none of it is shown. The top fifty hold half of all
   chart-adds and 106 items have none, so the default order is how many people
   actually use the thing and search reaches the tail.                        */
export const L = {kind: "indicators", q: "", family: null, sort: "popular", limit: 36,
           data: null, about: null, item: null, loading: false, qTimer: 0};
//: Three kinds of thing to build from. Ideas are this repository's own -- whole strategies
//: in words, each documenting when it fails -- and they come from a different endpoint, so
//: they are shaped into the same card here rather than pretending to be indicators.
export const LIB_KINDS = [["indicators", "Indicators"], ["concepts", "Concepts"], ["ideas", "Ideas"]];

export async function libLoad(){
  L.loading = true; paintLibrary(true);
  try {
    if (!L.about) L.about = await getJSON("/api/library/families");
    if (L.kind === "ideas"){
      L.data = ideaCards();
    } else {
      const qs = new URLSearchParams({kind: L.kind, q: L.q, sort: L.sort, limit: L.limit});
      if (L.family) qs.set("family", L.family);
      L.data = await getJSON(`/api/library?${qs}`);
    }
    L.err = null;
  } catch (e){ L.err = e.message; }
  L.loading = false; paintLibrary(true);
}
export async function libOpen(slug){
  if (L.kind === "ideas"){
    const i = (S.ideas || []).find(x => x.name === slug);
    L.item = i ? {kind: "ideas", slug: i.name, name: i.name, says: i.description,
                  article: i.body, by: "ships with opentradingagents",
                  family: (i.tags || [])[0] || "idea", built: i.built,
                  markets: i.markets, timeframe: i.timeframe}
               : {error: `no idea called ${slug}`};
    paintLibrary(true); scrollTo(0, 0);
    return;
  }
  L.item = {loading: true}; paintLibrary(true);
  const kind = L.kind;
  try { L.item = {kind, ...await getJSON(`/api/library/item?kind=${encodeURIComponent(kind)}&slug=${encodeURIComponent(slug)}`)}; }
  catch (e){ L.item = {error: e.message}; }
  paintLibrary(true); scrollTo(0, 0);
}

export function ideaCards(){
  const q = L.q.toLowerCase().trim();
  let rows = (S.ideas || []).filter(i => !q
    || i.name.toLowerCase().includes(q) || (i.description || "").toLowerCase().includes(q)
    || (i.tags || []).some(t => t.toLowerCase().includes(q)));
  if (L.sort === "name") rows = rows.slice().sort((a, b) => a.name.localeCompare(b.name));
  return {kind: "ideas", total: rows.length, offset: 0,
          items: rows.slice(0, L.limit).map(i => ({
            slug: i.name, name: i.name, family: (i.tags || [])[0] || "idea",
            says: i.description || "", used_by: null, chart_adds: null,
            by: "ships with opentradingagents", url: null, image: null,
            built: i.built, timeframe: i.timeframe, markets: i.markets, body: i.body}))};
}

export function libFamilies(){
  const fams = (L.about && L.about.families) || [];
  if (L.kind !== "indicators" || !fams.length) return "";
  return `<div class="chips">
    <button class="chip" data-libfam="" aria-pressed="${!L.family}">Everything</button>
    ${fams.map(f => `<button class="chip" data-libfam="${esc(f.family)}" aria-pressed="${L.family === f.family}">
        ${esc(famWord(f.family))}<span class="n">${f.count}</span></button>`).join("")}</div>`;
}
// the families arrive as slugs; nobody reads "volume-orderflow"
export function famWord(f){ return String(f || "").replace(/-/g, " · ").replace(/\b\w/g, c => c.toUpperCase()); }

export const ARROW = `<svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>`;
export function libCard(i){
  // an indicator is a picture of a chart; a concept is an idea, and a picture of one would
  // be decoration. So they are different cards, as the design has them.
  if (L.kind === "ideas") return `<button class="concard" data-libopen="${esc(i.slug)}">
    <div class="meta" style="font-size:10.5px;font-weight:600;letter-spacing:.07em;text-transform:uppercase;color:var(--ink-3)">
      ${esc((i.markets || []).join(", "))} · ${esc(i.timeframe || "")}</div>
    <h3>${esc(i.name)}</h3><p>${esc(i.says || "")}</p>
    <div class="foot"><span>${i.built ? "ready to run" : "Claude writes it on request"}</span>
      <span class="lnk">Read ${ARROW}</span></div></button>`;
  if (L.kind === "concepts") return `<button class="concard" data-libopen="${esc(i.slug)}">
    <h3>${esc(i.name)}</h3><p>${esc(i.says || "")}</p>
    <div class="foot"><span>${i.used_by ? `${i.used_by} indicator${i.used_by === 1 ? "" : "s"} use it` : "\u2014"}</span>
      <span class="lnk">Read ${ARROW}</span></div></button>`;
  return `<button class="indcard" data-libopen="${esc(i.slug)}">
    ${i.image ? `<div class="thumb"><img src="${esc(i.image)}" alt="" loading="lazy"></div>` : ""}
    <div class="in">
      <div class="meta"><span>${esc(famWord(i.family))}</span>
        <span class="lux"><i></i>${esc(i.by || "LuxAlgo")}</span></div>
      <h3>${esc(i.name)}</h3>
      <p>${esc(i.says || "")}</p>
      <div class="foot">
        <span>${i.chart_adds != null ? `${i.chart_adds.toLocaleString("en-US")} charts` : ""}</span>
        <span class="lnk">Open ${ARROW}</span></div>
    </div></button>`;
}

export function libDetail(){
  const it = L.item;
  if (it.loading) return `<div class="dcard"><div class="dempty">Opening…</div></div>`;
  if (it.error) return `<div class="dcard"><div class="dempty">${esc(it.error)}</div></div>`;
  const ask = it.kind === "ideas" ? `Set up ${it.name} and show me the backtest.`
    : it.kind === "concepts" ? `Build me a strategy that uses ${it.name}.`
    : `Build me a strategy around ${it.name}.`;
  return `<div class="ldetail">
    <div><button class="dbtn" data-libback="1">← Back to the library</button></div>
    <div class="dcard">
      <div class="dhead"><h2>${esc(it.name)}</h2>
        <span class="dtag">${esc(famWord(it.family))}</span>
        ${it.url ? `<a class="dbtn" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">Open on luxalgo.com ↗</a>`
          : `<span class="dtag">${it.built ? "ready to run" : "Claude writes it on request"}</span>`}</div>
      <div class="dbody">
        <p class="lsay">${esc(it.says || "")}</p>
        ${(it.uses || []).length ? `<p class="dnote" style="margin-top:9px">Built on
          ${it.uses.map(u => esc(u)).join(", ")}.</p>` : ""}
        <div class="safe" style="margin-top:13px"><div>
          <b>Ask Claude for it in the chat.</b> Say: "${esc(ask)}" - it writes the rules,
          tests them, and the result lands in step 2 of the Desk.
          ${it.code ? `<br><span class="dnote">Claude writes from the method described below,
            not from the code: that is ${esc(it.code_licence)}, by ${esc(it.by)}.</span>` : ""}
        </div><button class="dbtn" data-libask="${esc(ask)}">Copy</button></div>
      </div>
      ${it.article ? `<div class="dbody" style="border-top:1px solid var(--line)">
        <div class="art">${mdHTML(it.article)}</div></div>` : ""}
      ${it.url ? `<div class="dbody" style="border-top:1px solid var(--line)"><p class="dnote">
        ${esc(it.name)} and the text above are the work of ${esc(it.by)}, shown here with
        attribution. ${it.code ? `The code is ${esc(it.code_licence)}.` : ""}
        See library/LICENSE - that part of the repository is not under its Apache licence.</p></div>` : ""}
    </div></div>`;
}

/* just enough markdown for an article: headings, code, lists, links, emphasis */
export function mdHTML(md){
  // Fenced blocks come out first: they contain blank lines, so splitting paragraphs on
  // blank lines would tear a code block into pieces and lose the fence.
  const fences = [];
  const held = esc(md).replace(/```[\w]*\n([\s\S]*?)```/g,
    (m, code) => `\u0000${fences.push(code) - 1}\u0000`);
  return held.split(/\n{2,}/).map(b => {
    b = b.trim();
    if (!b) return "";
    const only = /^\u0000(\d+)\u0000$/.exec(b);
    if (only) return `<pre>${fences[+only[1]]}</pre>`;
    const h = /^(#{1,4})\s+(.*)$/.exec(b);
    if (h) return `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`;
    if (/^\s*[-*]\s/.test(b))
      return `<ul>${b.split("\n").map(l => l.replace(/^\s*[-*]\s*/, "")).filter(Boolean)
        .map(l => `<li>${inline(l)}</li>`).join("")}</ul>`;
    if (/^\s*\d+\.\s/.test(b))
      return `<ol>${b.split("\n").map(l => l.replace(/^\s*\d+\.\s*/, "")).filter(Boolean)
        .map(l => `<li>${inline(l)}</li>`).join("")}</ol>`;
    return `<p>${inline(b)}</p>`;
  }).join("").replace(/\u0000(\d+)\u0000/g, (m, i) => `<pre>${fences[+i]}</pre>`);
}
export function inline(t){
  return t.replace(/`([^`]+)`/g, "<code>$1</code>")
          .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, a, b) =>
            /^https?:\/\//.test(b) ? `<a href="${b}" target="_blank" rel="noopener noreferrer">${a}</a>` : a)
          .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
}

export function paintLibrary(force){
  const el = $("#library");
  if (!el) return;
  if (!L.data && !L.loading && !L.err) libLoad();
  let html;
  if (L.item){
    html = libDetail();
  } else {
    const d = L.data, total = d ? d.total : 0;
    const shown = d ? d.items.length : 0;
    html = `<p class="lsay"><b>Ingredients, not strategies.</b> Indicators are ready-made tools
        Claude can wire into a strategy. Concepts explain the ideas behind them in plain
        English. You cannot trade one on its own - open it and ask Claude for a strategy
        that uses it.</p>
      <div class="libhead"><label class="lsearch">
        <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
        <input id="libq" type="search" value="${esc(L.q)}" autocomplete="off"
          placeholder="Search the library - liquidity sweep, RSI divergence, supertrend…"></label></div>
      <div class="libfilters">
        <div class="lseg" id="libkind">${LIB_KINDS.map(([k, label]) =>
          `<button data-libkind="${k}" aria-pressed="${L.kind === k}">${label}</button>`).join("")}</div>
        ${L.kind === "indicators" ? `<span class="segdiv"></span>` : ""}
        ${libFamilies()}
      </div>
      <div class="countbar"><i></i>
        <span class="eyebrow">${L.err ? "could not load" : L.loading ? "loading" :
          `${total.toLocaleString("en-US")} ${L.kind}${L.q ? ` matching "${esc(L.q)}"` : ""}`}</span>
        <i></i>
        <div class="lseg sm">
          <button data-libsort="popular" aria-pressed="${L.sort === "popular"}">Most used</button>
          <button data-libsort="newest" aria-pressed="${L.sort === "newest"}">Newest</button>
          <button data-libsort="name" aria-pressed="${L.sort === "name"}">A–Z</button></div></div>
      ${L.err ? `<div class="dcard"><div class="dempty">${esc(L.err)}<br>
          <span class="dnote">The library ships with this repository; if it is missing, the
          install is incomplete.</span></div></div>`
        : !d ? `<div class="dcard"><div class="dempty">Loading…</div></div>`
        : !shown ? `<div class="dcard"><div class="dempty">Nothing matches "${esc(L.q)}".<br>
            <span class="dnote">Try a plainer word - "liquidity" rather than "liquidity sweep
            detector".</span></div></div>`
        : `<div class="lgrid">${d.items.map(libCard).join("")}</div>
           ${total > shown ? `<div style="display:flex;justify-content:center">
             <button class="dbtn" data-libmore="1">Show more (${(total - shown).toLocaleString("en-US")} left)</button></div>` : ""}`}
      <p class="dnote" style="text-align:center">Every item here is the work of
        <a href="https://www.luxalgo.com/library/" target="_blank" rel="noopener noreferrer">LuxAlgo</a>,
        shown with attribution and linking back. See library/LICENSE.</p>`;
  }
  if (force) el._h = null;
  if (setHTML(el, html)){
    const q = $("#libq");
    if (q && L.focusQ){ q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
  }
}

document.addEventListener("click", e => {
  const t = e.target.closest("[data-libkind],[data-libsort],[data-libfam],[data-libopen],[data-libback],[data-libmore],[data-libask],[data-libteaser]");
  if (!t) return;
  const d = t.dataset;
  if (d.libask !== undefined){
    navigator.clipboard && navigator.clipboard.writeText(d.libask);
    t.textContent = "Copied"; setTimeout(() => { t.textContent = "Copy"; }, 1400);
    return;
  }
  if (d.libteaser !== undefined){ S.view = "library"; L.kind = "indicators"; paint(); libOpen(d.libteaser); writeHash(); return; }
  if (d.libopen !== undefined){ libOpen(d.libopen); return; }
  if (d.libback !== undefined){ L.item = null; paintLibrary(true); return; }
  if (d.libmore !== undefined){ L.limit += 36; libLoad(); return; }
  if (d.libkind !== undefined){ L.kind = d.libkind; L.family = null; L.limit = 36; }
  else if (d.libsort !== undefined){ L.sort = d.libsort; L.limit = 36; }
  else if (d.libfam !== undefined){ L.family = d.libfam || null; L.limit = 36; }
  libLoad();
});
document.addEventListener("input", e => {
  if (e.target.id !== "libq") return;
  L.q = e.target.value; L.limit = 36; L.focusQ = true;
  clearTimeout(L.qTimer);
  L.qTimer = setTimeout(libLoad, 220);   // one request per pause, not per keystroke
});
