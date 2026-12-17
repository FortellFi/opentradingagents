/** The Library: indicators, concepts, and the repositories worth reading. */
import {$, esc, setHTML, trim} from "./util.js";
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
           data: null, about: null, item: null, loading: false, qTimer: 0, minImpl: 0,
           source: null};
//: Three kinds of thing to build from: a tool, the idea behind it, and somebody else's
//: project worth reading.
export const LIB_KINDS = [["indicators", "Indicators"], ["concepts", "Concepts"],
                          ["repos", "Repos"]];
//: Where an item comes from. LuxAlgo is the bundled set; Community is contributed content.
export const LIB_SOURCES = [["", "All"], ["luxalgo", "LuxAlgo"], ["community", "Community"]];

export async function libLoad(){
  L.loading = true; paintLibrary(true);
  try {
    if (!L.about) L.about = await getJSON("/api/library/families");
    {
      const qs = new URLSearchParams({kind: L.kind, q: L.q, limit: L.limit,
                                      sort: L.kind === "concepts" ? "used" : L.sort});
      if (L.family) qs.set("family", L.family);
      if (L.source) qs.set("source", L.source);
      if (L.kind === "concepts" && L.minImpl) qs.set("min_implementations", L.minImpl);
      L.data = await getJSON(`/api/library?${qs}`);
    }
    L.err = null;
  } catch (e){ L.err = e.message; }
  L.loading = false; paintLibrary(true);
}
export async function libOpen(slug){
  L.item = {loading: true}; paintLibrary(true);
  const kind = L.kind;
  try { L.item = {kind, ...await getJSON(`/api/library/item?kind=${encodeURIComponent(kind)}&slug=${encodeURIComponent(slug)}`)}; }
  catch (e){ L.item = {error: e.message}; }
  paintLibrary(true); scrollTo(0, 0);
}

export function libFamilies(){
  // a family can be full of indicators and empty of concepts, so each kind has its own counts
  const about = L.about || {};
  const fams = (L.kind === "concepts" ? about.concept_families
                : L.kind === "repos" ? about.repo_tags : about.families) || [];
  if (!fams.length) return "";
  const total = fams.reduce((n, f) => n + f.count, 0);
  return `<div class="libchips">
    <button class="chip" data-libfam="" aria-pressed="${!L.family}">All<span class="n">${total}</span></button>
    ${fams.map(f => `<button class="chip ${f.count ? "" : "off"}" data-libfam="${esc(f.family)}"
        aria-pressed="${L.family === f.family}">${esc(f.name)}<span class="n">${f.count}</span></button>`).join("")}</div>`;
}
/** The Source filter: All · LuxAlgo · Community. Shown once some community content exists for
    the current kind, so a stock install is not cluttered by a one-choice filter -- but also
    whenever a source is already selected, so a filter that empties a kind can never strand
    the user in an unreachable state with no way back to All. */
export function libSources(){
  const counts = ((L.about || {}).sources || {})[L.kind] || {};
  if (!counts.community && !L.source) return "";
  return `<div class="lseg sm" id="libsource" aria-label="Source">${LIB_SOURCES.map(([s, label]) =>
    `<button data-libsource="${s}" aria-pressed="${(L.source || "") === s}">${label}${
      s && counts[s] != null ? `<span class="n">${counts[s]}</span>` : ""}</button>`).join("")}</div>`;
}
/** A community item's badge: who contributed it, and whether a maintainer has verified it. */
export function srcBadge(i){
  if (i.source !== "community") return "";
  const label = i.status === "verified" ? "Verified" : "Experimental";
  const who = i.author ? `@${esc(i.author)}` : "community";
  return `<span class="srcbadge ${i.status === "verified" ? "ok" : ""}"
    title="Community submission, ${label.toLowerCase()}">${who} · ${label}</span>`;
}
/** A slug, when no display name came with it. */
export const famWord = f => String(f || "").replace(/-/g, " ").replace(/\b\w/g, c => c.toUpperCase());

export const ARROW = `<svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>`;
const PLUS = `<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>`;
// The GitHub mark, drawn filled (no external request). A host that is not GitHub falls back
// to a generic code glyph, stroked, so the header still reads as "a repository, somewhere".
const GH_MARK = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 .5C5.37.5 0 5.87 0 12.5c0 5.3 3.44 9.8 8.21 11.39.6.11.82-.26.82-.58 0-.29-.01-1.05-.02-2.06-3.34.73-4.04-1.61-4.04-1.61-.55-1.39-1.34-1.76-1.34-1.76-1.09-.75.08-.73.08-.73 1.2.08 1.84 1.24 1.84 1.24 1.07 1.84 2.81 1.31 3.5 1 .11-.78.42-1.31.76-1.61-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.24-3.22-.12-.3-.54-1.52.12-3.17 0 0 1.01-.32 3.3 1.23a11.5 11.5 0 0 1 6 0c2.29-1.55 3.3-1.23 3.3-1.23.66 1.65.24 2.87.12 3.17.77.84 1.24 1.91 1.24 3.22 0 4.61-2.81 5.62-5.49 5.92.43.37.81 1.1.81 2.22 0 1.6-.01 2.9-.01 3.29 0 .32.22.7.83.58A12.01 12.01 0 0 0 24 12.5C24 5.87 18.63.5 12 .5z"/></svg>`;
const CODE_MARK = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 6l-6 6 6 6M16 6l6 6-6 6"/></svg>`;
export function repoHost(url){
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e){ return "github.com"; }
}
const libDate = d => d
  ? new Date(d + "T00:00:00").toLocaleDateString("en-US", {month: "short", day: "numeric", year: "numeric"})
  : "";

/** 126138 -> "126,138": the full count, because the gap between repos is the point. */
/** GitHub's star outline, sized with the text: the "★" glyph renders tiny in the mono face. */
const STAR = `<svg class="starico" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path fill="currentColor" d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"/></svg>`;
const libStars = n => n.toLocaleString("en-US");

/** A repository: code somebody else wrote, so the card is text - who, what, why, in what. */
export function repoCard(i){
  const full = `${i.owner}/${i.name}`;
  const host = repoHost(i.url);
  const isGH = /(^|\.)github\.com$/.test(host);
  return `<article class="repocard">
    <div class="repohd"><span class="repomk${isGH ? "" : " repomk-line"}">${isGH ? GH_MARK : CODE_MARK}</span>
      <h3><span class="repoowner">${esc(i.owner)}/</span>${esc(i.name)}${srcBadge(i)}</h3></div>
    <p class="reposays">${esc(i.says || "")}</p>
    <blockquote class="repowhy">${esc(i.why || "")}</blockquote>
    <div class="repometa">${i.stars ? `<span class="repostars" title="GitHub stars">${STAR}${libStars(i.stars)}</span>·` : ""}<span>${esc(i.language)}</span>·<span>${esc(i.licence)}</span></div>
    <div class="repofoot">
      <a href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">Open on ${esc(host)} ${ARROW}</a>
      <button class="addbtn" data-libask="Look at ${esc(full)} and tell me what from it is worth porting into a strategy here."
        title="Hand it to Claude" aria-label="Hand ${esc(full)} to Claude">${PLUS}</button>
    </div></article>`;
}

export function libCard(i){
  if (L.kind === "repos") return repoCard(i);
  // An indicator is a picture of a chart, so it gets one. A concept is an idea, and a
  // picture of an idea is decoration, so it gets its family and how many tools use it.
  if (L.kind === "concepts"){
    const foot = i.used_by ? `${i.used_by} implementation${i.used_by === 1 ? "" : "s"}`
                           : "Reference entry";
    return `<article class="concard" data-libopen="${esc(i.slug)}" tabindex="0" role="button">
      <span class="eyebrow">${esc(i.family_name || famWord(i.family))}${srcBadge(i)}</span>
      <h3>${esc(i.name)}</h3><p>${esc(i.says || "")}</p>
      <div class="cardfoot"><span>${esc(foot)}</span>${ARROW}</div></article>`;
  }
  return `<article class="indcard" data-libopen="${esc(i.slug)}">
    ${i.image ? `<div class="thumb"><img src="${esc(i.image)}" alt="${esc(i.name)} on a chart" loading="lazy" onerror="this.closest('.thumb,.th,.lheromedia')?.classList.add('imgfail');this.remove()"></div>` : ""}
    <div class="cardin">
      <div class="meta"><span class="lux">${esc(i.by || "LuxAlgo")}</span>${
        i.source === "community" ? srcBadge(i) : `·<span>${esc(libDate(i.date))}</span>`}</div>
      <h3>${esc(i.name)}</h3><p>${esc(i.says || "")}</p>
      <div class="cardfoot">
        <button class="lnk" data-libopen="${esc(i.slug)}">View indicator ${ARROW}</button>
        <button class="addbtn" data-libask="Build me a strategy around ${esc(i.name)}."
          title="Hand it to Claude" aria-label="Hand ${esc(i.name)} to Claude">${PLUS}</button>
      </div></div></article>`;
}

/* ── the detail page ──────────────────────────────────────────────────────────────────
   Human-friendly and visual at the top, the full text folded into a "For agents" section
   below. Everything is built generically from what the API returns, so one renderer serves
   all 856 indicators and 801 concepts with no per-item work. */

const SICONS = {
  info:    `<circle cx="12" cy="12" r="9"/><path d="M12 8h.01M11 12h1v4h1"/>`,
  signal:  `<path d="M3 12h4l3-8 4 16 3-8h4"/>`,
  settings:`<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l1.6 1.6M17.4 17.4L19 19M19 5l-1.6 1.6M6.6 17.4L5 19"/>`,
  question:`<circle cx="12" cy="12" r="9"/><path d="M9.5 9.2a2.5 2.5 0 0 1 4.5 1.4c0 1.6-2 2-2 3.4M12 17h.01"/>`,
  warn:    `<path d="M12 3l9 16H3z"/><path d="M12 9v4M12 16h.01"/>`,
  map:     `<circle cx="12" cy="12" r="2.4"/><circle cx="5" cy="6" r="1.5"/><circle cx="19" cy="7" r="1.5"/><circle cx="18" cy="18" r="1.5"/><circle cx="6" cy="18" r="1.5"/><path d="M10 11L6.4 7M14 11l3.6-4M14 13l3 4M10 13l-3.4 4"/>`,
};
const sico = k => `<svg viewBox="0 0 24 24" aria-hidden="true" class="sico">${SICONS[k] || SICONS.info}</svg>`;
const capWords = s => String(s || "").replace(/\b\w/g, c => c.toUpperCase());
const firstSentences = (t, n) => {
  const clean = String(t || "").replace(/\s+/g, " ").trim();
  const m = clean.match(/[^.!?]+[.!?]+/g);
  return m ? m.slice(0, n).join(" ").trim() : clean;
};
/* A snippet for the "How it reads" cards: the article's words without its link plumbing,
   which is noise at a glance. The full text, links intact, stays in the For-agents section. */
const plainClean = t => String(t || "")
  .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")             // [text](url) -> text
  .replace(/\s*\((?:https?:)?\/\/[^)]*\)/g, "")        // bare (url) parenthetical -> gone
  .replace(/https?:\/\/\S+/g, "")                      // any stray bare url -> gone
  .replace(/```+/g, "")                                // a code-fence marker caught in a snippet
  .replace(/\s{2,}/g, " ").trim();

/* ── glance extraction: a one-line takeaway and a few chips, from the article only ──
   Never invents: the takeaway is the section's first sentence trimmed, and the chips are
   lifted from its bold terms, defaults, numbers and short list items. The full prose lives
   in the For-agents section. */
export function sectionTakeaway(section){
  // drop bullet markers first, so a list-led section reads as a sentence, not "- ..."
  const text = plainClean(String(section.text || "").replace(/^[ \t]*[-*]\s+/gm, ""));
  const one = firstSentences(text, 1);
  if (one) return trim(one, 120);
  const b = (section.bullets || [])[0];
  return b ? trim(plainClean(b), 90) : "";
}
const CHIP_STOP = new Set(["and", "or", "the", "of", "to", "with", "until", "by", "a", "an",
  "for", "in", "on", "at", "is", "are", "as", "per", "than", "that", "this", "it", "its"]);
export function sectionChips(section){
  const chips = [];
  const push = c => {
    c = String(c).replace(/[*_`]/g, "").replace(/\s+/g, " ").trim().replace(/[.,;:]+$/, "");
    if (c && c.split(" ").length <= 8 && !chips.some(x => x.toLowerCase() === c.toLowerCase()))
      chips.push(c);
  };
  const raw = section.text || "";
  // 1. a bold term, with its (default …) value folded in when there is one
  let m; const bold = /\*\*([^*]+)\*\*(?:\s*\((?:default\s+)?([^)]{1,22})\))?/g;
  while ((m = bold.exec(raw)) && chips.length < 5)
    push(m[1] + (m[2] ? " " + m[2] : ""));
  // 2. a number or percentage with a word of context (e.g. "70% of volume", "5 bars")
  const txt = plainClean(raw); const num = /(\d+(?:\.\d+)?)\s*(%|[a-z][a-z-]{2,})?(?:\s+(?:of\s+)?([a-z][a-z-]{2,}))?/gi;
  while ((m = num.exec(txt)) && chips.length < 6){
    const pct = m[2] === "%";
    const ctx = [pct ? "" : m[2], m[3]].filter(w => w && !CHIP_STOP.has(w.toLowerCase()));
    if (!pct && !ctx.length) continue;            // a bare number, or one with only a stop-word, is noise
    push([m[1] + (pct ? "%" : ""), ...ctx].join(" "));
  }
  return chips.slice(0, 3);
}

/* ── schematic illustrations: ~10 generic diagrams chosen by family/cluster ──
   Labelled "Illustration" and marked up as images with a title and description, so no one
   reads them as this item's real data. One sensible default for families without a type. */
export const SCHEM_LABELS = {profile: "volume profile", oscillator: "oscillator",
  bands: "volatility band", trend: "trend / moving average", structure: "market structure",
  flow: "order flow", time: "sessions", ml: "statistical", wave: "wave", glyph: "price"};
export function schematicKey(it){
  const hay = `${it.family || ""} ${it.cluster || ""} ${it.name || ""}`.toLowerCase();
  if (/level|value area|value-area|volume profile|volume-profile|\bpoc\b|support|resist/.test(hay)) return "profile";
  if (/momentum|oscillat|\brsi\b|stoch|overbought|oversold|\bcci\b|\bmacd\b/.test(hay)) return "oscillator";
  if (/volatil|\bband\b|envelope|\batr\b|keltner|bollinger|squeeze/.test(hay)) return "bands";
  if (/\btrend\b|moving average|\bma\b|\bema\b|\bsma\b|crossover|supertrend/.test(hay)) return "trend";
  if (/structure|reversal|\bsmc\b|\bict\b|pivot|\bbreak\b|pattern|harmonic|elliott|wyckoff/.test(hay)) return "structure";
  if (/volume|flow|order|delta|breadth|sentiment|liquidit/.test(hay)) return "flow";
  if (/time|season|session/.test(hay)) return "time";
  if (/machine|learning|statistic|probab|regression|cluster|meta/.test(hay)) return "ml";
  if (/wave|cycle/.test(hay)) return "wave";
  return "glyph";
}
const SCHEM_BODY = {
  profile: `<path class="hi" d="M78 12V78" stroke-dasharray="3 3"/><path d="M40 26H150M40 64H150" stroke-dasharray="3 3"/>
    <g class="fill"><rect x="22" y="22" width="20" height="8"/><rect x="22" y="33" width="34" height="8"/><rect x="22" y="44" width="52" height="8" class="acc"/><rect x="22" y="55" width="30" height="8"/><rect x="22" y="66" width="16" height="8"/></g>
    <text x="118" y="22" class="lab">VAH</text><text x="118" y="50" class="lab acc">POC</text><text x="118" y="76" class="lab">VAL</text>`,
  oscillator: `<path d="M12 26H150M12 64H150" stroke-dasharray="3 3"/>
    <path class="hi" d="M12 60C28 20 44 20 60 45S92 78 108 45 140 22 150 30"/>
    <text x="14" y="22" class="lab">OB</text><text x="14" y="76" class="lab">OS</text>`,
  bands: `<path d="M14 26C50 18 110 18 150 26" stroke-dasharray="3 3"/><path d="M14 64C50 72 110 72 150 64" stroke-dasharray="3 3"/>
    <path class="hi" d="M14 46C40 30 56 60 80 44S120 34 150 46"/>`,
  trend: `<path d="M14 66L150 30"/><path class="hi" d="M14 72L46 54 70 60 96 36 120 44 150 20"/>
    <circle class="acc dot" cx="83" cy="45" r="4"/>`,
  structure: `<path class="hi" d="M16 70L46 34 74 56 104 22 134 48"/>
    <circle class="acc dot" cx="46" cy="34" r="3.5"/><circle class="acc dot" cx="74" cy="56" r="3.5"/><circle class="acc dot" cx="104" cy="22" r="3.5"/>
    <text x="42" y="26" class="lab">1</text><text x="70" y="70" class="lab">2</text><text x="100" y="15" class="lab">3</text>
    <path d="M30 56H150" stroke-dasharray="4 3"/>`,
  flow: `<path d="M14 45H150" stroke-dasharray="3 3"/>
    <g class="fill"><rect x="24" y="30" width="10" height="15" class="acc"/><rect x="42" y="45" width="10" height="12"/><rect x="60" y="22" width="10" height="23" class="acc"/><rect x="78" y="45" width="10" height="18"/><rect x="96" y="34" width="10" height="11" class="acc"/><rect x="114" y="45" width="10" height="9"/><rect x="132" y="38" width="10" height="7" class="acc"/></g>`,
  time: `<g class="fill2"><rect x="16" y="24" width="34" height="42" rx="3"/><rect x="63" y="24" width="34" height="42" rx="3" class="acc"/><rect x="110" y="24" width="34" height="42" rx="3"/></g>
    <path class="hi" d="M16 52L50 40 97 56 144 34"/>`,
  ml: `<path d="M18 72H150M18 72V18" /><g class="fill"><circle cx="40" cy="58" r="3"/><circle cx="54" cy="50" r="3" class="acc"/><circle cx="68" cy="54" r="3"/><circle cx="82" cy="40" r="3" class="acc"/><circle cx="98" cy="44" r="3"/><circle cx="112" cy="32" r="3" class="acc"/><circle cx="130" cy="30" r="3"/></g><path class="hi" d="M34 64L138 26" stroke-dasharray="4 3"/>`,
  wave: `<path class="hi" d="M16 64L44 30 64 50 96 20 118 46 146 24"/>
    <text x="40" y="24" class="lab">A</text><text x="60" y="64" class="lab">B</text><text x="92" y="14" class="lab">C</text>`,
  glyph: `<path d="M20 48H148" stroke-dasharray="3 3"/>
    <g class="fill"><rect x="34" y="34" width="8" height="24"/><rect x="36" y="28" width="4" height="36"/><rect x="62" y="40" width="8" height="18" class="acc"/><rect x="64" y="32" width="4" height="34"/><rect x="90" y="30" width="8" height="22"/><rect x="92" y="24" width="4" height="34"/><rect x="118" y="42" width="8" height="14" class="acc"/><rect x="120" y="36" width="4" height="26"/></g>`,
};
export function schematic(key){
  const k = SCHEM_BODY[key] ? key : "glyph";
  const label = SCHEM_LABELS[k];
  return `<svg class="schematic" viewBox="0 0 164 90" role="img"
    aria-label="Illustration: a generic ${label} schematic, not real data">
    <title>Illustration: generic ${label} schematic</title>
    <desc>A simplified diagram of the idea, not this item's real market data.</desc>
    ${SCHEM_BODY[k]}</svg>`;
}
function illo(it, cls){
  const k = schematicKey(it);
  return `<figure class="${cls}">${schematic(k)}
    <figcaption>Illustration · generic ${esc(SCHEM_LABELS[k])} schematic, not real data</figcaption></figure>`;
}

/* Which icon a section earns, from its own heading only. The icon is a hint; the words
   stay LuxAlgo's, so nothing is invented. */
function sectionIcon(title){
  const t = String(title).toLowerCase();
  if (/setting|parameter|input|config/.test(t)) return "settings";
  if (/question|faq|q&a/.test(t)) return "question";
  if (/watch|caveat|limit|repaint|risk|pitfall|mistake/.test(t)) return "warn";
  if (/trade|signal|entry|exit|how to|how do|use|read|strateg/.test(t)) return "signal";
  return "info";
}

/* Split an article into its lead (the text before the first heading, the H1 title dropped
   because the hero already carries the name) and its ## / ### sections with their bullets. */
export function artSections(md){
  const out = {lead: "", sections: []};
  let cur = null, buf = [];
  const flush = () => {
    const text = buf.join("\n").trim();
    if (cur){ cur.text = text; out.sections.push(cur); }
    else if (!out.lead) out.lead = text;
    buf = [];
  };
  for (const ln of String(md || "").split("\n")){
    const h = /^(#{1,3})\s+(.*)$/.exec(ln);
    if (h && h[1].length === 1){ flush(); continue; }   // the article's H1: the hero names it
    if (h){ flush(); cur = {title: h[2].trim(), bullets: [], text: ""}; continue; }
    buf.push(ln);
  }
  flush();
  for (const s of out.sections)
    s.bullets = s.text.split("\n").map(l => l.trim())
      .filter(l => /^[-*]\s+/.test(l)).map(l => l.replace(/^[-*]\s+/, ""));
  return out;
}

/* "How it reads": one glance card per section - a one-line takeaway and up to three chips,
   both lifted from the article's own words. The full prose is in For agents. */
function howItReads(art, schemFig){
  const secs = art.sections.filter(s => s.bullets.length || s.text).slice(0, 6);
  if (!secs.length && !schemFig) return "";
  const cards = secs.map(s => {
    const take = sectionTakeaway(s);
    const chips = sectionChips(s);
    if (!take && !chips.length) return "";
    return `<div class="iccard"><div class="ichd">${sico(sectionIcon(s.title))}
      <h4>${esc(s.title)}</h4></div>
      ${take ? `<p class="ictake">${inline(esc(take))}</p>` : ""}
      ${chips.length ? `<div class="icchips">${chips.map(c =>
        `<span class="icchip">${esc(c)}</span>`).join("")}</div>` : ""}</div>`;
  }).filter(Boolean).join("");
  return `<section class="dcard"><div class="dbody">
    <div class="eyebrow">How it reads</div>
    ${schemFig || ""}
    ${cards ? `<div class="icgrid">${cards}</div>` : ""}</div></section>`;
}

function statTile(label, value){
  if (value == null || value === "" || value === 0) return "";
  return `<div class="statile"><span class="sv">${esc(String(value))}</span>
    <span class="sl">${esc(label)}</span></div>`;
}

/* family › cluster › tier: where a concept sits. Only the parts it actually has. */
function breadcrumb(it){
  const parts = [famWord(it.family), it.cluster, it.tier].filter(Boolean).map(capWords);
  if (!parts.length) return `<span class="dtag">${esc(famWord(it.family))}</span>`;
  return `<nav class="lcrumb" aria-label="Where this concept sits">${parts.map((p, i) =>
    `${i ? `<span class="sep" aria-hidden="true">›</span>` : ""}<span>${esc(p)}</span>`).join("")}</nav>`;
}

/* A small radial graph: the item at the centre, its neighbours around it. Each neighbour is
   a real button, so it opens on click and on Enter/Space, with a readable label. The spokes
   are decorative and hidden from assistive tech. */
function relMap(center, nb){
  const n = nb.length;
  if (!n) return "";
  const R = n <= 4 ? 33 : 39;
  const place = nb.map((x, i) => {
    const a = (-90 + i * 360 / n) * Math.PI / 180;
    return {...x, px: 50 + R * Math.cos(a), py: 50 + R * Math.sin(a)};
  });
  const wires = place.map(p =>
    `<line x1="50%" y1="50%" x2="${p.px.toFixed(1)}%" y2="${p.py.toFixed(1)}%"/>`).join("");
  const word = k => k === "concepts" ? "concept" : "indicator";
  // the visible label may be kind-prefixed to tell a same-named twin from the centre; the
  // full name rides on title and aria-label, and the label wraps to two lines in CSS
  const dots = place.map(p => `<button class="relnode ${p.cls}${p.primary ? " primary" : ""}"
    data-libopen="${esc(p.slug)}" data-openkind="${p.kind === "concepts" ? "concepts" : "indicators"}"
    style="left:${p.px.toFixed(1)}%;top:${p.py.toFixed(1)}%" title="${esc(p.name)}"
    aria-label="Open ${word(p.kind)} ${esc(p.name)}"><span>${esc(trim(p.label || p.name, 36))}</span></button>`).join("");
  return `<figure class="relmap">
    <figcaption class="sr-only">Relationship map for ${esc(center.name)}</figcaption>
    <svg class="relwire" aria-hidden="true"><title>Relationship map</title>${wires}</svg>
    <span class="relnode relcenter" aria-hidden="true"><span>${esc(trim(center.name, 20))}</span></span>
    ${dots}</figure>`;
}

/* The indicators that implement a concept, as a thumbnail grid. */
function conceptThumbs(list){
  if (!list.length) return "";
  const cards = list.slice(0, 12).map(n => `<button class="libthumb" data-libopen="${esc(n.slug)}"
      data-openkind="indicators" aria-label="Open indicator ${esc(n.name)}">
      ${n.image ? `<span class="th"><img src="${esc(n.image)}" alt="" loading="lazy" onerror="this.closest('.thumb,.th,.lheromedia')?.classList.add('imgfail');this.remove()"></span>`
        : `<span class="th noimg" aria-hidden="true">${sico("signal")}</span>`}
      <span class="tn">${esc(trim(n.name, 30))}</span></button>`).join("");
  const more = list.length > 12 ? `<p class="dnote centre">+${list.length - 12} more implementations.</p>` : "";
  return `<div class="thumbwrap"><div class="eyebrow">Indicators that implement it</div>
    <div class="thumbgrid">${cards}</div>${more}</div>`;
}

function libDetail(){
  const it = L.item;
  if (it.loading) return `<div class="dcard"><div class="dempty">Opening…</div></div>`;
  if (it.error) return `<div class="dcard"><div class="dempty">${esc(it.error)}</div></div>`;
  const isConcept = it.kind === "concepts";
  const ask = isConcept ? `Build me a strategy that uses ${it.name}.`
    : `Build me a strategy around ${it.name}.`;
  const art = artSections(it.article || "");

  // the neighbours that become spokes on the map
  let nb;
  if (isConcept){
    nb = (it.implemented_by || []).slice().sort((a, b) => (b.chart_adds || 0) - (a.chart_adds || 0))
          .map(x => ({...x, cls: "n-ind"}))
      .concat((it.related_items || []).map(x => ({...x, cls: "n-con"})));
  } else {
    nb = (it.concepts || []).map(c => ({slug: c.slug, name: c.name, kind: "concepts",
            primary: !!c.primary, cls: "n-con"})).sort((a, b) => (b.primary ? 1 : 0) - (a.primary ? 1 : 0))
      .concat((it.related_items || []).slice().sort((a, b) => (b.chart_adds || 0) - (a.chart_adds || 0))
            .map(x => ({...x, cls: "n-ind"})));
  }
  // dedupe the map: drop the item itself and repeated slugs, and when a neighbour shares the
  // centre's name (an indicator and its same-named concept), prefix its kind so the two
  // labels are not identical rather than showing the name twice
  const centreName = String(it.name || "").toLowerCase();
  const seen = new Set();
  nb = nb.filter(x => {
    if (x.slug === it.slug && x.kind === it.kind) return false;
    const key = x.kind + ":" + x.slug;
    if (seen.has(key)) return false; seen.add(key); return true;
  }).map(x => ({...x, label: String(x.name || "").toLowerCase() === centreName
    ? (x.kind === "concepts" ? "Concept: " : "Indicator: ") + x.name : x.name}));
  const shown = nb.slice(0, 9);
  const moreN = nb.length - shown.length;

  // the hero is always visual: the indicator's real chart where there is one, otherwise a
  // generic family schematic (which is also the concept hero, since concepts have no image)
  const media = (!isConcept && it.image)
    ? `<figure class="lheromedia"><img src="${esc(it.image)}" alt="${esc(it.name)} shown on a chart"
         loading="lazy" onerror="this.closest('.thumb,.th,.lheromedia')?.classList.add('imgfail');this.remove()"><figcaption>Chart by ${esc(it.by || "LuxAlgo")}</figcaption></figure>`
    : illo(it, "lheromedia schem");
  const topRow = isConcept ? breadcrumb(it) : `<span class="dtag">${esc(famWord(it.family))}</span>`;
  const openLink = it.url ? `<a class="dbtn ghost" href="${esc(it.url)}" target="_blank"
      rel="noopener noreferrer">Open on luxalgo.com ↗</a>` : "";
  const tiles = (isConcept
    ? [statTile("Implementations", (it.implemented_by || []).length || it.used_by),
       statTile("Related ideas", (it.related_items || []).length),
       statTile("Cluster", it.cluster)]
    : [statTile("Chart adds", it.chart_adds != null ? libStars(it.chart_adds) : null),
       statTile("Added", libDate(it.date)),
       statTile("Concepts", (it.concepts || []).length),
       statTile("Related", (it.related_items || []).length)]).join("");
  const guard = `<div class="guard"><div>
    <b>Ask Claude for it in the chat.</b> Say: "${esc(ask)}" - it writes the rules, tests
    them, and the result lands in step 2 of the Desk.
    ${it.code ? `<br><span class="dnote">Claude writes from the method, not from the code:
      that is ${esc(it.code_licence)}, by ${esc(it.by)}.</span>` : ""}
    </div><button class="dbtn primary" data-libask="${esc(ask)}">Copy</button></div>`;

  const relHTML = relMap(it, shown);
  const thumbs = isConcept ? conceptThumbs(it.implemented_by || []) : "";
  const relSection = (relHTML || thumbs) ? `<section class="dcard"><div class="dbody">
      <div class="eyebrow">${isConcept ? "Where it is used" : "How it connects"}</div>
      ${relHTML}
      ${moreN > 0 ? `<p class="dnote centre">+${moreN} more in the list below.</p>` : ""}
      ${thumbs}</div></section>` : "";

  const forAgents = `<details class="dcard agents">
    <summary><span class="eyebrow">For agents</span>
      <span class="dnote">The full text Claude reads - article, definition${it.code ? ", code reference" : ""} and links.</span></summary>
    <div class="dbody">
      ${isConcept && it.says ? `<p class="dnote"><b>Definition.</b> ${esc(it.says)}</p>` : ""}
      ${it.article ? `<div class="art">${mdHTML(it.article)}</div>`
        : `<p class="dnote">No article ships for this item.</p>`}
      ${it.code ? `<p class="dnote">Pine source on file: <code>library/code/${esc(it.slug)}.pine</code>,
        ${esc(it.code_licence)}, by ${esc(it.by)}. Claude writes from the method, not from this code.</p>` : ""}
      <p class="dnote">${esc(it.name)} and the text above are the work of ${esc(it.by || "LuxAlgo")},
        shown with attribution.${it.url ? ` <a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">LuxAlgo library page ↗</a>.` : ""}
        See library/LICENSE - that part of the repository is not under its Apache licence.</p>
    </div></details>`;

  return `<div class="ldetail">
    <div><button class="dbtn" data-libback="1">← Back to the library</button></div>
    <section class="dcard lhero">
      ${media}
      <div class="lherobody">
        <div class="lherotop">${topRow}${openLink}</div>
        <h2>${esc(it.name)}</h2>
        ${it.says ? `<p class="llead">${esc(it.says)}</p>` : ""}
        ${tiles ? `<div class="statrow">${tiles}</div>` : ""}
        ${guard}
      </div>
    </section>
    ${howItReads(art, (!isConcept && it.image) ? illo(it, "howschem") : "")}
    ${relSection}
    ${forAgents}</div>`;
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

/* What the active tab holds, as a quiet underlined term: hover or focus shows the meaning.
   The old intro paragraph said all three at once, above the search, every visit. */
const TERMS = {
  indicators: ["What is an indicator?", "Indicators are ready-made tools Claude can wire into a strategy. None is tradeable on its own - open one and ask Claude for a strategy that uses it."],
  concepts: ["What is a concept?", "Concepts explain the ideas behind indicators in plain English - what a value area or a liquidity sweep is. Open one and ask Claude for a strategy built on it."],
  repos: ["What are repos?", "Open-source trading projects worth reading. Code somebody else wrote: hand one to Claude and it says what is worth porting into a strategy here."],
};
function termHTML(){
  const [label, text] = TERMS[L.kind] || TERMS.indicators;
  return `<button type="button" class="tipterm" data-tip="${esc(text)}" aria-label="${esc(label + " " + text)}">${esc(label)}</button>`;
}

/* Copy feedback that fits the button it lands on: the round "+" on a card shows a check
   (writing "Copied" into a 28px circle overflowed it), a text button says "Copied". Either
   way the original is restored, and repeat clicks never lose it. */
const CHECK = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`;
function copiedFeedback(btn){
  if (btn.dataset.orig == null){ btn.dataset.orig = btn.innerHTML; btn.dataset.origLabel = btn.getAttribute("aria-label") || ""; }
  const icon = !btn.textContent.trim();
  btn.innerHTML = icon ? CHECK : "Copied";
  btn.classList.add("copied");
  btn.setAttribute("aria-label", "Copied - paste it into the Claude chat");
  clearTimeout(btn._ct);
  btn._ct = setTimeout(() => {
    btn.innerHTML = btn.dataset.orig; btn.classList.remove("copied");
    if (btn.dataset.origLabel) btn.setAttribute("aria-label", btn.dataset.origLabel); else btn.removeAttribute("aria-label");
    delete btn.dataset.orig; delete btn.dataset.origLabel;
  }, 1400);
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
    html = `<div class="libhead"><label class="lsearch">
        <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
        <input id="libq" type="search" value="${esc(L.q)}" autocomplete="off"
          placeholder="Search the library - SMC, liquidity, RSI divergence, supertrend…"></label></div>
      <div class="libfilters">
        <div class="lseg" id="libkind">${LIB_KINDS.map(([k, label]) =>
          `<button data-libkind="${k}" aria-pressed="${L.kind === k}">${label}</button>`).join("")}</div>
        ${termHTML()}
        ${libSources()}
      </div>
      ${libFamilies()}
      ${L.kind === "concepts" ? `<div class="implrow">
        <span class="eyebrow">Implementations</span>
        <div class="lseg sm">${[[0, "Any"], [1, "1+"], [2, "2+"], [5, "5+"]].map(([n, label]) =>
          `<button data-libimpl="${n}" aria-pressed="${L.minImpl === n}">${label}</button>`).join("")}</div>
        </div>` : ""}
      <div class="countbar"><i></i>
        <span class="eyebrow">${L.err ? "could not load" : L.loading ? "loading"
          : `${total.toLocaleString("en-US")} ${L.kind.replace(/s$/, "")}${total === 1 ? "" : "s"}`}</span>
        <i></i>
        ${L.kind === "indicators" ? `<div class="lseg sm">
          <button data-libsort="popular" aria-pressed="${L.sort === "popular"}">Relevant</button>
          <button data-libsort="newest" aria-pressed="${L.sort === "newest"}">Newest</button>
          <button data-libsort="name" aria-pressed="${L.sort === "name"}">A–Z</button></div>` : ""}</div>
      ${L.err ? `<div class="dcard"><div class="dempty">${esc(L.err)}<br>
          <span class="dnote">The library ships with this repository; if it is missing, the
          install is incomplete.</span></div></div>`
        : !d ? `<div class="dcard"><div class="dempty">Loading…</div></div>`
        : !shown ? `<div class="dcard"><div class="dempty">Nothing matches "${esc(L.q)}".<br>
            <span class="dnote">Try "liquidity", "volume" or "structure" - or just ask Claude.</span></div></div>`
        : `<div class="lgrid">${d.items.map(libCard).join("")}</div>
           ${total > shown ? `<div style="display:flex;justify-content:center">
             <button class="dbtn" data-libmore="1">Show more (${(total - shown).toLocaleString("en-US")} left)</button></div>` : ""}`}
      ${L.kind === "repos" ? "" : `<p class="dnote" style="text-align:center">Every item here is the work of
        <a href="https://www.luxalgo.com/library/" target="_blank" rel="noopener noreferrer">LuxAlgo</a>,
        shown with attribution and linking back. See library/LICENSE.</p>`}`;
  }
  if (force) el._h = null;
  if (setHTML(el, html)){
    const q = $("#libq");
    if (q && L.focusQ){ q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
  }
}

document.addEventListener("click", e => {
  const t = e.target.closest("[data-libkind],[data-libsort],[data-libfam],[data-libsource],[data-libopen],[data-libback],[data-libmore],[data-libask],[data-libteaser],[data-libimpl]");
  if (!t) return;
  const d = t.dataset;
  if (d.libask !== undefined){
    navigator.clipboard && navigator.clipboard.writeText(d.libask);
    copiedFeedback(t);
    return;
  }
  if (d.libteaser !== undefined){ S.view = "library"; L.kind = "indicators"; paint(); libOpen(d.libteaser); writeHash(); return; }
  if (d.libopen !== undefined){
    // a node on a detail page can point at the other kind (a concept from an indicator, an
    // indicator from a concept): switch kind first so the grid behind it is right too
    if (d.openkind && d.openkind !== L.kind){ L.kind = d.openkind; L.family = null; L.minImpl = 0; L.data = null; }
    libOpen(d.libopen); writeHash(); return;
  }
  if (d.libback !== undefined){ L.item = null; paintLibrary(true); return; }
  if (d.libmore !== undefined){ L.limit += 36; libLoad(); return; }
  if (d.libimpl !== undefined){ L.minImpl = +d.libimpl; L.limit = 36; }
  else if (d.libkind !== undefined){ L.kind = d.libkind; L.family = null; L.source = null; L.minImpl = 0; L.limit = 36; }
  else if (d.libsort !== undefined){ L.sort = d.libsort; L.limit = 36; }
  else if (d.libsource !== undefined){ L.source = d.libsource || null; L.family = null; L.limit = 36; }
  else if (d.libfam !== undefined){ L.family = d.libfam || null; L.limit = 36; }
  libLoad();
});
document.addEventListener("input", e => {
  if (e.target.id !== "libq") return;
  L.q = e.target.value; L.limit = 36; L.focusQ = true;
  clearTimeout(L.qTimer);
  L.qTimer = setTimeout(libLoad, 220);   // one request per pause, not per keystroke
});
// Enter/Space opens a focused card or relationship node that is not itself a native control,
// so the concept cards and the map are reachable without a mouse.
document.addEventListener("keydown", e => {
  if (e.key !== "Enter" && e.key !== " ") return;
  const t = e.target.closest && e.target.closest("[data-libopen],[data-libteaser]");
  if (!t || t.tagName === "BUTTON" || t.tagName === "A") return;   // those fire on their own
  e.preventDefault();
  if (t.click) t.click();
});
