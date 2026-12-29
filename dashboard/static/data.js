/** The Data page: the sources your strategies and your agent can read.
 *
 * Connections is where you trade; this is what can be read. Built-in prices sources are shown as
 * "Built in" and cannot be switched off here. Outside sources (SEC EDGAR, US Treasury) start Off
 * and make no request until you switch them on; some ask for a contact first. Everything is one
 * generic card driven by /api/sources, so a new source appears here with nothing added to the page:
 * its kind icon and colour come from its group, never from its id.
 *
 * The layout keeps every fact reachable while showing little at rest: one short line of what a
 * source gives (its optional ``short``, else its full text), the rest as small labelled chips, and
 * the terms, pace, limits and full description folded into a "Details" part that opens in place.
 * Status is a coloured dot and one word; a next step shows only when there is one. The switch sits
 * in the same top-right slot on every card.
 *
 * Top-level names are prefixed `ds`/`DS` so the render harness, which inlines every module into one
 * scope, sees no clash with the other pages. */
import {$, esc, setHTML} from "./util.js";
import {post, getJSON} from "./app.js";
import {ago} from "./state.js";
import {brPaint} from "./bookrecord.js";
import {EC, ecPaint} from "./eventcal.js";

export const DS = {data: null, loading: false, err: null, q: "", filter: "all", msg: "", busy: null, byId: {},
  // the three data tools below the sources: the fund build step, the news words for a market, and
  // the crypto mood value with its attribution. Typed values live in state so a 2-second repaint
  // never clears them (the input markup renders from here, like the search box).
  tool: {fund: {sym: "", plan: null, res: null, busy: false, err: null, poll: 0},
         news: {sym: "", phrase: "", res: null, busy: false, err: null},
         cmood: {res: null, busy: false, loaded: false, err: null}},
  toolFocus: null};

/** The label and tone for each source state (the coloured status dot and its one word). */
export const DS_STATE = {
  built_in: ["Built in", "mut"],
  ready: ["Ready", "up"],
  needs_contact: ["Needs a contact", "warn"],
  off: ["Off", "mut"],
  limited: ["Limited", "warn"],
  error: ["Error", "down"],
};

/** The one next step for each state, in plain words. An empty string means the status word alone
 *  says enough (nothing to do). ``null`` means use the source's own ``state_text`` (limited and
 *  error carry a live reason, like a back-off time). */
const DS_NEXT = {
  built_in: "",
  ready: "",
  needs_contact: "Add your email below to finish setup.",
  off: "Switch it on and your agent can read it.",
  limited: null,
  error: null,
};

/** The order the page shows groups in: the useful outside sources first, prices last. */
export const DS_ORDER = ["economy", "filings", "market_data", "news", "prices"];

/** The kind icon and colour for each group. A new source in a known group picks these up with no
 *  page change; an unknown group falls back to a neutral tile. */
const DS_KIND = {
  economy: ["up", '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 11l4-4 3 3 5-6"/><path d="M11 4h3v3"/></svg>'],
  filings: ["accent", '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2h5l3 3v9H4z"/><path d="M9 2v3h3M6 8h4M6 11h3"/></svg>'],
  market_data: ["claude", '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13V8M7 13V4M11 13V10"/></svg>'],
  news: ["warn", '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 6v4l7 3V3L3 6zM10 6a2 2 0 010 4"/></svg>'],
  prices: ["mut", '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3v10M11 3v10M3 6h4v5H3zM9 5h4v4H9z"/></svg>'],
};

/** A proper name and venue logo for each built-in prices source (logos already ship in venues/). */
export const DS_PRICE = {
  binance: ["Binance", "binance.png"], fortell: ["Fortell", "fortell.svg"],
  phoenix: ["Phoenix", "phoenix.svg"], pacifica: ["Pacifica", "pacifica.svg"],
  "jupiter-perps": ["Jupiter", "jupiter.svg"], hyperliquid: ["Hyperliquid", "hyperliquid.png"],
  tradexyz: ["trade.xyz", "tradexyz.png"], yahoo: ["Yahoo Finance", null],
};

/** The colour of a market chip, by asset class, so the chips carry meaning in both themes. An
 *  unknown market is neutral. */
const DS_ASSET = {
  crypto: "accent", sol: "accent", eth: "accent", btc: "accent",
  "us stocks": "up", etfs: "up", indices: "up", stocks: "up",
  commodities: "warn", fx: "claude",
  perps: "mut", spot: "mut",
};
function dsAssetTone(label){ return DS_ASSET[String(label).toLowerCase()] || "mut"; }

/** The markets a prices source covers, read generically out of its description only when the
 *  registry does not state them (new sources should carry an explicit ``markets`` list). */
const DS_MARKETS = [
  ["Crypto", /\bcrypto\b/i], ["US stocks", /\bus stocks?\b/i], ["ETFs", /\betfs?\b/i],
  ["Indices", /\bindices|indexes?\b/i], ["Commodities", /\bcommodit/i], ["FX", /\bfx\b/i],
  ["Perps", /\bperps?\b/i], ["Spot", /\bspot\b/i],
];
function dsMarkets(src){
  if (src.markets && src.markets.length) return src.markets;
  const t = `${src.gives || ""} ${src.covers || ""}`;
  return DS_MARKETS.filter(([, re]) => re.test(t)).map(([w]) => w);
}

export async function dsLoad(){
  DS.loading = true;
  // POST, not GET: the list reveals settings, so it goes through the page token like every action.
  try { DS.data = await post("/api/sources", {}); DS.err = null; }
  catch (e){ DS.err = e.message; }
  DS.loading = false; paintData(true);
}

export async function dsSend(body, note){
  DS.busy = body.id; paintData(true);
  try {
    const r = await post("/api/sources", body);
    DS.msg = note || "Saved.";
    if (r.result) DS.msg = dsTestWords(body.id, r);
    if (r.ok === false) DS.msg = `Test failed: ${r.error}`;
  } catch (e){ DS.msg = `Not saved: ${e.message}`; }
  DS.busy = null; EC.at = 0;   // the calendar shows whether its two sources are on
  await dsLoad();              // reload so each card shows its fresh state
}

function dsTestWords(id, r){
  const res = r.result || {};
  if (id === "sec-edgar" && res.tickers) return `SEC EDGAR works: ${res.tickers.toLocaleString()} tickers reachable.`;
  if (id === "sec-insiders" && res.tickers) return `Insider buying works: SEC reachable, ${res.tickers.toLocaleString()} tickers.`;
  if (id === "cftc" && res.markets != null) return `Big traders' positions works: ${res.markets} markets, latest report ${res.latest_report || "?"}.`;
  if (id === "us-treasury" && res.days != null) return `US Treasury works: ${res.days} days this year, latest ${res.latest_date || "?"}.`;
  return "The source answered.";
}

/** Who uses a source, in full, for Details. */
function dsUsedBy(src){
  const strategies = (src.strategies || []);
  if (strategies.length)
    return `${strategies.length} strateg${strategies.length === 1 ? "y" : "ies"}: ${strategies.map(esc).join(", ")}`;
  return src.used_by ? esc(src.used_by) : "";
}

/** A link to a strategy's own page. The name is data: encoded for the href, escaped for the text. */
function dsStratLink(name){
  return `<a class="sr-slink" href="#strategy/${encodeURIComponent(name)}">${esc(name)}</a>`;
}

/** The "Used by" chip value: one or two strategies are named and linked; more are counted; a plain
 *  phrase is kept as is. */
function dsUsedByShort(src){
  const s = src.strategies || [];
  if (s.length && s.length <= 2) return s.map(dsStratLink).join(", ");
  if (s.length) return `${s.length} strategies`;
  return src.used_by ? esc(src.used_by) : "";
}

/** The one short line under the title: the registry's ``short`` when present, else the full text
 *  (never a clipped sentence that would end in an ellipsis). */
function dsShort(src){ return esc(src.short || src.gives || ""); }

/** One small labelled chip, value already escaped by the caller when it may contain user text. */
function dsChip(label, value){
  return value ? `<span class="sr-chip"><b>${esc(label)}</b>${value}</span>` : "";
}

/** The contact area: the full box with its reason while a contact is missing; one compact editable
 *  line, with the reason in an (i) hover, once a contact is saved. */
function dsContact(src){
  if (!(src.needs === "contact" && src.on)) return "";
  const why = esc(src.contact_why || "Sent only to this source.");
  if (!src.has_contact)
    return `<div class="sr-contact">
      <label for="ct-${esc(src.id)}">Your email, sent only to this source</label>
      <input id="ct-${esc(src.id)}" type="text" inputmode="email" data-dscontact="${esc(src.id)}"
        value="" placeholder="you@example.com" autocomplete="off" spellcheck="false">
      <small class="sr-why">${why} Press Enter to save.</small>
    </div>`;
  return `<div class="sr-contact sr-contact-min">
    <label for="ct-${esc(src.id)}">Email</label>
    <input id="ct-${esc(src.id)}" type="text" inputmode="email" data-dscontact="${esc(src.id)}"
      value="" placeholder="${esc(src.contact_masked || "you@example.com")}" autocomplete="off" spellcheck="false">
    <span class="sr-i" tabindex="0" role="img" aria-label="About this contact"
      title="${why} Edit the field and press Enter to change it.">i</span>
  </div>`;
}

/** One source card, for an outside source or the news card. ``label`` is the small group chip. */
export function dsCard(src, groupLabel){
  const [word, tone] = DS_STATE[src.state] || [src.state, "mut"];
  const [kindTone, glyph] = DS_KIND[src.group] || ["mut", DS_KIND.prices[1]];
  const busy = DS.busy === src.id;
  // The switch sits in the same top-right slot on every card; a built-in card shows "Built in" there.
  const toggle = src.built_in
    ? `<span class="sr-builtin">Built in</span>`
    : `<button class="sr-switch" role="switch" aria-checked="${src.on}" data-dstoggle="${esc(src.id)}"
         data-on="${src.on ? "0" : "1"}" ${busy ? "disabled" : ""}>
         <span class="sr-knob"></span><span class="sr-switch-tx">${src.on ? "On" : "Off"}</span></button>`;
  // Facts as small chips instead of sentences; the full forms live in Details.
  const chips = [
    dsChip("Covers", src.covers ? esc(src.covers) : ""),
    dsChip("Used by", dsUsedByShort(src)),
    dsChip("Updated", src.last_update ? esc(ago(src.last_update * 1000)) : ""),
  ].join("");
  const canTest = !src.built_in && src.on && (src.needs !== "contact" || src.has_contact);
  const test = canTest
    ? `<button class="dbtn sr-test" data-dstest="${esc(src.id)}" ${busy ? "disabled" : ""}>${busy ? "Testing…" : "Test"}</button>`
    : "";
  const link = src.official_url
    ? `<a class="dbtn ghost" href="${esc(src.official_url)}" target="_blank" rel="noopener noreferrer">Official page ↗</a>` : "";
  // The one next step: a fixed friendly line, or the source's own live reason for limited/error.
  // Empty means the status word alone says enough.
  const next = src.built_in ? "" : (DS_NEXT[src.state] === null ? esc(src.state_text || "") : DS_NEXT[src.state]);
  // Terms, pace, limits, the full "used by" and the full description fold into Details.
  const details = [];
  if (src.needs && src.needs !== "nothing") details.push(["Needs", src.needs === "contact" ? "a contact (your email)" : "a key"]);
  if (dsUsedBy(src)) details.push(["Used by", dsUsedBy(src)]);
  if (src.gives) details.push(["What it gives", esc(src.gives)]);
  if (src.terms_note) details.push(["Terms", esc(src.terms_note)]);
  if (src.limits) details.push(["Pace &amp; limits", esc(src.limits)]);
  const detail = details.length
    ? `<details class="sr-details"><summary>Details</summary>
         <dl class="sr-dl">${details.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl></details>`
    : "";
  return `<article class="srcard" id="ds-${esc(src.id)}" data-state="${esc(src.state)}">
    <header class="sr-top">
      <span class="sr-ic tone-${kindTone}">${glyph}</span>
      <div class="sr-id"><span class="sr-glabel">${esc(groupLabel || "")}</span><h3>${esc(src.name)}</h3></div>
      <div class="sr-top-r">${toggle}</div>
    </header>
    ${src.built_in ? "" : `<div class="sr-statline"><span class="sr-stat tone-${tone}"><i></i>${esc(word)}</span>
      ${next ? `<span class="sr-next">${next}</span>` : ""}</div>`}
    <p class="sr-gives">${dsShort(src)}</p>
    ${chips ? `<div class="sr-chips">${chips}</div>` : ""}
    ${dsContact(src)}
    <div class="sr-foot">
      ${test || link ? `<div class="sr-actions">${test}${link}</div>` : ""}
      ${detail}
    </div>
  </article>`;
}

/** A built-in prices source as one compact grid card: logo, name, the markets it covers as coloured
 *  chips, its one-line description (so a phone shows it too) and who uses it. */
export function dsPriceRow(src){
  const [name, logo] = DS_PRICE[src.id] || [src.name, null];
  const mark = logo
    ? `<img class="sr-plogo" src="/static/venues/${logo}" alt="" aria-hidden="true" loading="lazy" onerror="this.remove()">`
    : `<span class="sr-plogo sr-plogo-txt" aria-hidden="true">${esc(name.slice(0, 2))}</span>`;
  const markets = dsMarkets(src).map(m => `<span class="sr-mchip tone-${dsAssetTone(m)}">${esc(m)}</span>`).join("");
  const used = dsUsedByShort(src);
  return `<article class="sr-pcard" id="ds-${esc(src.id)}">
    <div class="sr-phead">${mark}<span class="sr-pname">${esc(name)}</span><span class="sr-builtin">Built in</span></div>
    ${markets ? `<div class="sr-mchips">${markets}</div>` : ""}
    <p class="sr-pcover">${esc(src.gives || src.covers || "")}</p>
    ${used ? `<p class="sr-puse"><b>Used by</b> ${used}</p>` : ""}
  </article>`;
}

function dsMatches(src){
  const q = DS.q.trim().toLowerCase();
  if (DS.filter === "on" && !(src.on || src.built_in)) return false;
  if (DS.filter === "off" && (src.on || src.built_in)) return false;
  if (!q) return true;
  return (`${src.name} ${src.gives} ${src.id} ${src.covers || ""}`).toLowerCase().includes(q);
}

/** The top summary row: how many outside sources are on, how many need attention, how many
 *  strategies read outside data, and the built-in price count. Counted from ``by_group`` so it
 *  works whatever the server sends. Each tile carries a small meaningful-coloured icon. */
function dsSummary(d){
  const all = DS_ORDER.flatMap(g => d.by_group[g] || []);
  const outside = all.filter(s => !s.built_in);
  const on = outside.filter(s => s.on).length;
  const attention = outside.filter(s => ["needs_contact", "limited", "error"].includes(s.state)).length;
  const strategies = new Set();
  outside.forEach(s => (s.strategies || []).forEach(n => strategies.add(n)));
  const prices = (d.by_group.prices || []).length;
  // The small line follows the state, so "send nothing until on" is not said when all are on.
  let onSub = "none yet";
  if (outside.length) onSub = on === outside.length ? "all on" : on === 0 ? "all off, send nothing" : `${outside.length - on} off, send nothing`;
  const SUM_IC = {
    on: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 13a0 0 0 010 0M4.5 9.5a5 5 0 017 0M2 7a8 8 0 0112 0"/><circle cx="8" cy="12.5" r="1.1" fill="currentColor" stroke="none"/></svg>',
    attn: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2l6 11H2z"/><path d="M8 6.5v3.5"/><circle cx="8" cy="11.6" r="0.8" fill="currentColor" stroke="none"/></svg>',
    strat: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2l1.6 3.4L13 6l-2.5 2.4L11 12 8 10.2 5 12l.5-3.6L3 6l3.4-.6z"/></svg>',
    price: DS_KIND.prices[1],
  };
  const tile = (glyph, itone, k, v, s, cls) => `<div class="sr-sum ${cls || ""}">
    <span class="sr-sic tone-${itone}">${glyph}</span>
    <div class="sr-sum-b"><span class="k">${k}</span><span class="v">${v}</span><span class="s">${s}</span></div></div>`;
  return `<div class="sr-summary">
    ${tile(SUM_IC.on, "accent", "Outside sources on", `${on}<i>/${outside.length}</i>`, onSub, "")}
    ${tile(SUM_IC.attn, attention ? "warn" : "mut", "Needs attention", attention, attention ? "a contact, a limit or an error" : "all set", attention ? "warn" : "")}
    ${tile(SUM_IC.strat, "up", "Strategies reading data", strategies.size, strategies.size ? "use outside sources" : "none yet", "")}
    ${tile(SUM_IC.price, "claude", "Price sources", prices, "built in, always available", "")}
  </div>`;
}

/* ── the data tools (below the sources) ──────────────────────────────────────────
   Three small tools that act on the new sources: build big fund holdings for one stock, set the
   news search words for a market and read its tone, and read the one crypto mood value with its
   attribution. Each one works only when its source is on; a key or contact is never prefilled.
   They act on a deliberate button press (POST, token-checked), never on a page refresh. */

/* Is a source on? Read from the loaded source list by id. */
function dsIsOn(id){ const s = DS.byId[id]; return !!(s && s.on); }

/* One tool card shell: an icon, a title, a short line and a body. */
function dsToolCard(id, title, note, body){
  return `<article class="ds-tool" id="dstool-${id}">
    <div class="ds-toolhd"><h3>${esc(title)}</h3></div>
    <p class="ds-toolnote">${esc(note)}</p>
    <div class="ds-toolbody">${body}</div></article>`;
}

/* A plain "this source is off / needs a contact" line, when a tool cannot run yet. */
function dsToolOff(res, offWord){
  if (res && res.on === false) return `<p class="ds-tooloff">${esc(res.says || offWord)}</p>`;
  if (res && res.ready === false) return `<p class="ds-tooloff">${esc(res.says || "This needs the SEC contact under Data above.")}</p>`;
  return "";
}

/* What a failed read says: the plain line and the reason, or "" when it did not fail. */
function dsReadFail(res){ return res && res.error ? [res.says, res.error].filter(Boolean).join(" ") : ""; }

function dsFundCard(){
  const f = DS.tool.fund;
  const on = dsIsOn("sec-13f");
  let body;
  if (!on) body = `<p class="ds-tooloff">Big fund holdings is off. Switch it on above, then build it for a stock here.</p>`;
  else {
    const input = `<div class="ds-toolrow ds-toolrow2">
      <input type="text" class="ds-toolin" data-dsfund value="${esc(f.sym)}" placeholder="a stock, e.g. AAPL" aria-label="Stock ticker for fund holdings" autocomplete="off" spellcheck="false">
      <button class="dbtn" data-dsfundplan ${f.busy ? "disabled" : ""}>${f.busy && !f.plan ? "Checking…" : "See the download"}</button></div>`;
    let detail = "";
    // a failed read of the SEC page, or a build that could not read a data set, is said in full
    const bad = f.err || dsReadFail(f.res) || (f.res && f.res.job && !f.res.job.running && f.res.job.error) || "";
    if (bad) detail = `<p class="ds-toolerr" role="alert">${esc(bad)}</p>`;
    else if (f.res && f.res.job && f.res.job.running) detail = `<p class="ds-toolrun"><span class="ds-spin" aria-hidden="true"></span>Downloading and reading the data sets, one at a time…</p>`;
    else if (f.res && f.res.says && f.res.quarters_built) detail = `<p class="ds-toolok">${esc(f.res.says)}</p>`;
    else if (f.plan){
      const p = f.plan;
      detail = `<div class="ds-plan">
        <p class="ds-plansay">${esc(p.says || "")}</p>
        <button class="dbtn" data-dsfundbuild ${f.busy ? "disabled" : ""}>${f.busy ? "Starting…" : (p.download_mb ? "Build it" : "Nothing to download")}</button></div>`;
    }
    body = input + (dsToolOff(f.res, "Big fund holdings is off.")) + detail;
  }
  return dsToolCard("fund", "Build big fund holdings", "Choose a US stock and build how many big funds hold it, quarter by quarter, from the SEC's 13F data sets.", body);
}

function dsNewsCard(){
  const n = DS.tool.news;
  const on = dsIsOn("gdelt");
  let body;
  if (!on) body = `<p class="ds-tooloff">News mood is off. Switch it on above, then read the news for a market here.</p>`;
  else {
    const input = `<div class="ds-toolrow ds-toolrow2">
      <input type="text" class="ds-toolin ds-toolin-sm" data-dsnewssym value="${esc(n.sym)}" placeholder="market, e.g. AAPL" aria-label="Market symbol" autocomplete="off" spellcheck="false">
      <input type="text" class="ds-toolin" data-dsnewsphrase value="${esc(n.phrase)}" placeholder="exact search words, e.g. &quot;Apple Inc&quot;" aria-label="News search words" autocomplete="off">
      <button class="dbtn" data-dsnewsread ${n.busy ? "disabled" : ""}>${n.busy ? "Reading…" : "Read the news"}</button></div>`;
    let detail = "";
    const bad = n.err || dsReadFail(n.res);
    if (bad) detail = `<p class="ds-toolerr" role="alert">${esc(bad)}</p>`;
    else if (n.res && n.res.news){
      const nw = n.res.news;
      detail = `<div class="ds-newsres">
        ${nw.error ? `<p class="ds-toolerr" role="alert">The news could not be read this time: ${esc(nw.error)}</p>` : ""}
        ${nw.error && !nw.known ? "" : `<p class="ds-toolok">${esc(nw.says || "")}</p>`}
        ${nw.attribution ? `<p class="ds-attr">${esc(nw.attribution)}</p>` : ""}</div>`;
    }
    body = input + `<p class="dnote ds-toolhint">A ticker is never searched on its own. Give the exact words so the tone is about the right company.</p>` + detail;
  }
  return dsToolCard("news", "News search words for a market", "Give the exact words to search for a market, and read the tone of recent news for it. The words are not saved here.", body);
}

function dsCmoodCard(){
  const c = DS.tool.cmood;
  const on = dsIsOn("crypto-fng");
  let body;
  if (!on) body = `<p class="ds-tooloff">Crypto mood is off. Switch it on above to read it here.</p>`;
  else {
    const cm = c.res && c.res.crypto_mood;
    // not read: say so plainly, never echo the server's CLI-command hint into the page
    let val = `<p class="dnote">Not read yet.</p>`;
    if (cm && cm.known && cm.crypto_mood != null){
      val = `<div class="ds-cmood">
        <span class="ds-cmoodv">${esc(cm.crypto_mood)}<i> / 100</i></span>
        <span class="ds-cmoodlab">${esc(cm.label || "")}</span></div>
        <p class="ds-attr">${esc(cm.attribution || "")}</p>`;
    } else if (cm && cm.attribution){
      val = `<p class="dnote">Not read yet.</p><p class="ds-attr">${esc(cm.attribution)}</p>`;
    }
    const bad = c.err || dsReadFail(c.res) || (cm && cm.error) || "";
    if (bad) val += `<p class="ds-toolerr" role="alert">Crypto mood could not be read this time: ${esc(bad)}</p>`;
    body = `${val}<button class="dbtn" data-dscmood ${c.busy ? "disabled" : ""}>${c.busy ? "Reading…" : "Read now"}</button>`;
  }
  return dsToolCard("cmood", "Crypto mood", "One Fear and Greed number for the whole crypto market, shown with its source.", body);
}

function dsTools(){
  if (!(DS.byId["sec-13f"] || DS.byId["gdelt"] || DS.byId["crypto-fng"])) return "";
  return `<section class="sr-group ds-tools"><h2>Data tools</h2>
    <p class="dnote ds-toolsintro">These act on a button press, never on a page refresh. A key or contact is never filled in for you.</p>
    <div class="ds-toolgrid">${dsFundCard()}${dsNewsCard()}${dsCmoodCard()}</div></section>`;
}

/* ── tool actions ── */
async function dsFundPlan(){
  const f = DS.tool.fund; const sym = (f.sym || "").trim();
  if (!sym){ f.err = "Enter a stock ticker."; paintData(true); return; }
  f.busy = true; f.err = null; f.plan = null; f.res = null; paintData(true);
  try {
    const r = await post("/api/funds", {symbol: sym});
    f.res = r;
    if (r.needs_confirm && r.plan) f.plan = r.plan;
    else if (r.on === false || r.ready === false){ /* dsToolOff shows the message */ }
  } catch (e){ f.err = e.message; }
  f.busy = false; paintData(true); dsFocusTool();
}
async function dsFundBuild(){
  const f = DS.tool.fund; const sym = (f.sym || "").trim();
  f.busy = true; f.err = null; paintData(true);
  try {
    await post("/api/funds", {symbol: sym, confirm: true});
    f.plan = null; dsFundPoll(sym);
  } catch (e){ f.err = e.message; }
  f.busy = false; paintData(true);
}
function dsFundPoll(sym){
  const f = DS.tool.fund;
  if (f.poll) clearInterval(f.poll);
  const tick = async () => {
    try {
      const r = await getJSON("/api/funds?symbol=" + encodeURIComponent(sym));
      f.res = r;
      if (!(r.job && r.job.running)){ clearInterval(f.poll); f.poll = 0; }
    } catch (e){ clearInterval(f.poll); f.poll = 0; f.err = e.message; }
    paintData(true);
  };
  tick();
  f.poll = setInterval(tick, 2500);
}
async function dsNewsRead(){
  const n = DS.tool.news; const sym = (n.sym || "").trim(), phrase = (n.phrase || "").trim();
  if (!sym){ n.err = "Enter a market symbol."; paintData(true); return; }
  n.busy = true; n.err = null; n.res = null; paintData(true);
  try { n.res = await post("/api/mood", {symbol: sym, phrase: phrase || undefined}); }
  catch (e){ n.err = e.message; }
  n.busy = false; paintData(true); dsFocusTool();
}
async function dsCmoodRead(){
  const c = DS.tool.cmood;
  c.busy = true; c.err = null; paintData(true);
  try { c.res = await post("/api/mood", {}); c.loaded = true; }
  catch (e){ c.err = e.message; }       // the previous value stays, with the reason under it
  c.busy = false; paintData(true);
}
/* read the stored crypto mood once when the page opens, without a request to the source (GET) */
async function dsCmoodLoad(){
  const c = DS.tool.cmood;
  if (c.loaded || c.busy || !dsIsOn("crypto-fng")) return;
  c.loaded = true;
  try { c.res = await getJSON("/api/mood"); paintData(true); } catch (e){ /* shown as no value yet */ }
}

/* keep the caret in the tool input the user was typing in, across a forced repaint */
function dsFocusTool(){
  if (!DS.toolFocus) return;
  const i = document.querySelector(`[${DS.toolFocus}]`);
  if (i){ i.focus(); if (i.setSelectionRange) i.setSelectionRange(i.value.length, i.value.length); }
}

export function paintData(force){
  const el = $("#data");
  if (!el) return;
  if (!DS.data && !DS.loading && !DS.err) return dsLoad();
  let html;
  if (DS.err) html = `<div class="dcard"><div class="dempty">${esc(DS.err)}</div></div>`;
  else if (!DS.data) html = `<div class="dcard"><div class="dempty">Loading…</div></div>`;
  else {
    const d = DS.data;
    DS.byId = {};
    DS_ORDER.forEach(g => (d.by_group[g] || []).forEach(s => { DS.byId[s.id] = s; }));
    const byGroup = g => (d.by_group[g] || []).filter(dsMatches);
    // The outside sources (and the news card) sit side by side in one grid, each card carrying
    // its own small group chip, instead of a near-empty section per group.
    const cardGroups = ["economy", "filings", "market_data", "news"];
    const cards = cardGroups.flatMap(g => byGroup(g).map(s => dsCard(s, d.group_labels[g]))).join("");
    const prices = byGroup("prices");
    const nothing = !cards && !prices.length;
    const intro = "Connections is where you trade. Prices are built in; outside sources stay off and "
      + "send nothing until you switch them on. They are read only when you or your agent ask for "
      + "them, never from a page refresh or while trading, and a source that fails can never stop or "
      + "delay a trade.";
    html = `<p class="lsay">Data is what your strategies and your agent can read.
        <span class="sr-i" tabindex="0" role="img" aria-label="More about data sources" title="${esc(intro)}">i</span></p>
      ${dsSummary(d)}
      ${DS.msg ? `<div class="guard"><div>${esc(DS.msg)}</div><button class="dbtn" data-dsmsg="x">Dismiss</button></div>` : ""}
      <div class="sr-controls">
        <input class="sr-search" type="search" placeholder="Search sources" aria-label="Search sources"
          value="${esc(DS.q)}" data-dssearch>
        <div class="sr-filter" role="tablist">
          ${[["all", "All"], ["on", "On"], ["off", "Off"]].map(([v, l]) =>
            `<button role="tab" aria-selected="${DS.filter === v}" data-dsfilter="${v}">${l}</button>`).join("")}
        </div>
      </div>
      ${nothing ? `<div class="dcard"><div class="dempty">No sources match. Clear the search or the filter.</div></div>` : ""}
      ${cards ? `<section class="sr-group"><h2>Sources</h2><div class="srs">${cards}</div></section>` : ""}
      <section class="sr-group"><h2>Order book</h2><div class="srs" id="bookrecord"></div></section>
      <section class="sr-group"><h2>Event calendar</h2><div id="eventcal"></div></section>
      ${prices.length ? `<section class="sr-group"><h2>Prices · built in</h2>
        <div class="sr-pgrid">${prices.map(dsPriceRow).join("")}</div></section>` : ""}
      ${dsTools()}`;
  }
  if (force) el._h = null;
  setHTML(el, html);
  brPaint();   // the order book recorder paints its own card into its holder
  ecPaint();   // the event calendar paints itself into its holder
  dsCmoodLoad();
}

/* ── events ── */
document.addEventListener("click", e => {
  const tog = e.target.closest("[data-dstoggle]");
  if (tog){ dsSend({id: tog.dataset.dstoggle, on: tog.dataset.on === "1"},
                   tog.dataset.on === "1" ? "Switched on." : "Switched off."); return; }
  const tst = e.target.closest("[data-dstest]");
  if (tst){ dsSend({id: tst.dataset.dstest, test: true}); return; }
  const flt = e.target.closest("[data-dsfilter]");
  if (flt){ DS.filter = flt.dataset.dsfilter; paintData(true); return; }
  const msg = e.target.closest("[data-dsmsg]");
  if (msg){ DS.msg = ""; paintData(true); return; }
  // the data tools
  if (e.target.closest("[data-dsfundplan]")){ dsFundPlan(); return; }
  if (e.target.closest("[data-dsfundbuild]")){ dsFundBuild(); return; }
  if (e.target.closest("[data-dsnewsread]")){ dsNewsRead(); return; }
  if (e.target.closest("[data-dscmood]")){ dsCmoodRead(); return; }
});
document.addEventListener("input", e => {
  const s = e.target.closest && e.target.closest("[data-dssearch]");
  if (s){ DS.q = s.value; paintData(true); const i = $("[data-dssearch]"); if (i){ i.focus(); i.setSelectionRange(i.value.length, i.value.length); } return; }
  // the data tool inputs: keep the value in state and refocus, so a 2-second repaint never clears it
  const t = e.target.closest && e.target.closest("[data-dsfund],[data-dsnewssym],[data-dsnewsphrase]");
  if (t){
    if (t.hasAttribute("data-dsfund")){ DS.tool.fund.sym = t.value; DS.toolFocus = "data-dsfund"; }
    else if (t.hasAttribute("data-dsnewssym")){ DS.tool.news.sym = t.value; DS.toolFocus = "data-dsnewssym"; }
    else { DS.tool.news.phrase = t.value; DS.toolFocus = "data-dsnewsphrase"; }
    paintData(true); dsFocusTool();
  }
});
function dsSaveContact(inp){
  const v = (inp.value || "").trim();
  if (!v){ DS.msg = "Enter a contact, or switch the source off."; paintData(true); return; }
  dsSend({id: inp.dataset.dscontact, on: true, contact: v}, "Contact saved.");
}
document.addEventListener("keydown", e => {
  const c = e.target.closest && e.target.closest("input[data-dscontact]");
  if (c && e.key === "Enter"){ e.preventDefault(); dsSaveContact(c); }
});
document.addEventListener("change", e => {
  const c = e.target.closest && e.target.closest("input[data-dscontact]");
  if (c) dsSaveContact(c);
});
