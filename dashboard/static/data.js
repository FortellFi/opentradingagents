/** The Data page: the sources your strategies and your agent can read.
 *
 * Connections is where you trade; this is what can be read. Built-in prices sources are shown as
 * "Built in" and cannot be switched off here. Outside sources (SEC EDGAR, US Treasury) start Off
 * and make no request until you switch them on; some ask for a contact first. Everything is one
 * generic card driven by /api/sources, so a new source appears here with nothing added to the page:
 * its kind icon and colour come from its group, never from its id.
 *
 * The layout keeps every fact reachable while showing little at rest: one short line of what a
 * source gives (its optional ``short``, else its full text) and at most two small facts (covers,
 * used by). Everything else -- what it gives in full, how fresh it is, what is sent and to whom,
 * the terms, pace and limits, the contact field, the official page and the last test result --
 * opens in a "Details" window (a d3-modal), so the card stays short and every card in a row is the
 * same height with its actions aligned along the bottom. The switch sits in the same top-right slot
 * on every card; a status chip shows only when a source needs attention (a missing contact, a
 * limit, an error). Saves and test results show as a small toast that does not move the page;
 * errors stay until dismissed. A contact being typed lives only in the open window and is sent
 * nowhere but by the Save action.
 *
 * Top-level names are prefixed `ds`/`DS` so the render harness, which inlines every module into one
 * scope, sees no clash with the other pages. */
import {$, esc, setHTML} from "./util.js";
import {post, getJSON} from "./app.js";
import {ago, info} from "./state.js";
import {brPaint} from "./bookrecord.js";
import {EC, ecPaint} from "./eventcal.js";

export const DS = {data: null, loading: false, err: null, q: "", filter: "all", msg: null, busy: null,
  modal: null, byId: {}, test: {}, msgTimer: 0,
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
  tradexyz: ["trade.xyz", "tradexyz.png"], yahoo: ["Yahoo Finance", "yahoo.svg"],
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

/** One small toast at the bottom, reusing nothing of the page flow (position:fixed), so a save
 *  never moves the layout. A success clears itself; an error stays until the user dismisses it. */
export function dsSetMsg(text, kind){
  DS.msg = {text, kind: kind || ""};
  if (DS.msgTimer){ clearTimeout(DS.msgTimer); DS.msgTimer = 0; }
  if (kind !== "bad" && typeof setTimeout === "function")
    DS.msgTimer = setTimeout(() => { DS.msg = null; DS.msgTimer = 0; paintData(true); }, 6000);
}
export async function dsSend(body, note){
  DS.busy = body.id; paintData(true);
  try {
    const r = await post("/api/sources", body);
    let text = note || "Saved.", kind = "";
    if (r.result){ text = dsTestWords(body.id, r); DS.test[body.id] = text; }
    if (r.ok === false){ text = `Test failed: ${r.error}`; kind = "bad"; DS.test[body.id] = text; }
    dsSetMsg(text, kind);
  } catch (e){ dsSetMsg(`Not saved: ${e.message}`, "bad"); }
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

/** The contact area, shown inside the Details window under "Settings". The full box with its reason
 *  while a contact is missing; a compact box with the saved (masked) address once one is saved. The
 *  value stays empty in the markup so a repaint never clears what is being typed, and the typed text
 *  is sent nowhere but by the Save action (Enter or the Save button). */
function dsContact(src){
  if (!(src.needs === "contact" && src.on)) return "";
  const why = esc(src.contact_why || "Sent only to this source.");
  const saved = src.has_contact;
  return `<div class="sr-contact">
      <label for="ct-${esc(src.id)}">${saved ? "Your email, sent only to this source" : "Your email, sent only to this source"}</label>
      <div class="sr-contact-row">
        <input id="ct-${esc(src.id)}" type="text" inputmode="email" data-dscontact="${esc(src.id)}"
          value="" placeholder="${esc(saved ? (src.contact_masked || "you@example.com") : "you@example.com")}"
          autocomplete="off" spellcheck="false">
        <button type="button" class="dbtn" data-dscontactsave="${esc(src.id)}">Save</button>
      </div>
      <small class="sr-why">${why}${saved ? " It is set; type a new address to change it." : " Press Save to finish setup."}</small>
    </div>`;
}

/** Whether a source's state is one the user should see at rest (a missing contact, a limit or an
 *  error). "Off" and "Ready" are said by the switch, so they carry no status chip on the card. */
function dsNeedsAttention(src){ return ["needs_contact", "limited", "error"].includes(src.state); }

/** One source card, for an outside source or the news card. ``label`` is the small group chip. The
 *  card shows little: icon, category, name, switch, one short line, up to two facts, and the two
 *  bottom actions (Test when on, Details). Everything else lives in the Details window. */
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
  // At most two facts: what it covers and who uses it. Everything else is in the window.
  const chips = [
    dsChip("Covers", src.covers ? esc(src.covers) : ""),
    dsChip("Used by", dsUsedByShort(src)),
  ].join("");
  const canTest = !src.built_in && src.on && (src.needs !== "contact" || src.has_contact);
  const test = canTest
    ? `<button class="dbtn sr-test" data-dstest="${esc(src.id)}" ${busy ? "disabled" : ""}>${busy ? "Testing…" : "Test"}</button>`
    : "";
  const details = `<button class="dbtn ghost sr-more" data-dsdetails="${esc(src.id)}"
    aria-haspopup="dialog">Details</button>`;
  // A status chip only when the source needs attention; the next step rides with it.
  const attention = dsNeedsAttention(src);
  const next = DS_NEXT[src.state] === null ? esc(src.state_text || "") : DS_NEXT[src.state];
  return `<article class="srcard" id="ds-${esc(src.id)}" data-state="${esc(src.state)}">
    <header class="sr-top">
      <span class="sr-ic tone-${kindTone}">${glyph}</span>
      <div class="sr-id"><span class="sr-glabel">${esc(groupLabel || "")}</span><h3>${esc(src.name)}</h3></div>
      <div class="sr-top-r">${toggle}</div>
    </header>
    ${attention ? `<div class="sr-statline"><span class="sr-stat tone-${tone}"><i></i>${esc(word)}</span>
      ${next ? `<span class="sr-next">${next}</span>` : ""}</div>` : ""}
    <p class="sr-gives">${dsShort(src)}</p>
    ${chips ? `<div class="sr-chips">${chips}</div>` : ""}
    <div class="sr-foot">
      <div class="sr-actions">${test}${details}</div>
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
    <div class="sr-pfoot">
      ${used ? `<p class="sr-puse"><b>Used by</b> ${used}</p>` : "<span></span>"}
      <button class="dbtn ghost sr-more" data-dsdetails="${esc(src.id)}" aria-haspopup="dialog">Details</button>
    </div>
  </article>`;
}

/** The venue proper name for a prices source, so the window title matches the card. */
function dsNameOf(src){ return (DS_PRICE[src.id] || [src.name])[0]; }

/** One labelled group in the Details window; value is already escaped by the caller. */
function dsGroup(label, value){
  return value ? `<div><dt>${esc(label)}</dt><dd>${value}</dd></div>` : "";
}

/** What the source sends, in plain words: nothing for a read-only source, your email for a contact
 *  source. Never names anything the user has not entered. */
function dsSends(src){
  if (src.needs === "contact")
    return esc(src.contact_why || "Your email, sent only to this source so it can reach you about your use.");
  if (src.needs === "key") return "A key you enter, sent only to this source.";
  return "Nothing is sent. The source is read only when you or your agent ask for it, never on a page refresh or while trading.";
}

/** The Details window body for one source (outside or prices): short labelled groups holding
 *  everything the old accordion carried, plus how fresh it is, what is sent and to whom, the
 *  contact field, the official page and the last test result. Nothing is lost. */
export function dsModalHTML(src){
  if (!src) return "";
  const [word, tone] = DS_STATE[src.state] || [src.state, "mut"];
  const [kindTone, glyph] = DS_KIND[src.group] || ["mut", DS_KIND.prices[1]];
  const name = src.group === "prices" ? dsNameOf(src) : src.name;
  const label = (DS.data && DS.data.group_labels && DS.data.group_labels[src.group]) || src.group || "";
  const next = src.built_in ? "" : (DS_NEXT[src.state] === null ? esc(src.state_text || "") : DS_NEXT[src.state]);
  const statusChip = src.built_in
    ? `<span class="sr-stat tone-mut"><i></i>Built in</span>`
    : `<span class="sr-stat tone-${tone}"><i></i>${esc(word)}</span>`;
  // A prices source says what it covers with the same market chips the card shows, not the bare
  // "its markets" phrase; an outside source keeps its plain "Covers" line.
  const isPrice = src.group === "prices";
  const marketChips = isPrice
    ? dsMarkets(src).map(m => `<span class="sr-mchip tone-${dsAssetTone(m)}">${esc(m)}</span>`).join("") : "";
  const coversGroup = isPrice
    ? dsGroup("Markets", marketChips ? `<div class="sr-mchips">${marketChips}</div>` : "")
    : dsGroup("Covers", src.covers ? esc(src.covers) : "");
  const groups = [
    dsGroup("What it gives", src.gives ? esc(src.gives) : ""),
    coversGroup,
    dsGroup("How fresh", src.last_update ? esc(ago(src.last_update * 1000)) : (src.built_in ? "Live, built in" : "")),
    dsGroup("Used by", dsUsedBy(src)),
    dsGroup("What is sent, and to whom", dsSends(src)),
    dsGroup("Pace and limits", src.limits ? esc(src.limits) : ""),
    dsGroup("Terms", src.terms_note ? esc(src.terms_note) : ""),
    dsGroup("Last test result", DS.test[src.id] ? esc(DS.test[src.id]) : ""),
  ].join("");
  const contact = dsContact(src);
  const link = src.official_url
    ? `<a class="dbtn ghost" href="${esc(src.official_url)}" target="_blank" rel="noopener noreferrer">Official page ↗</a>` : "";
  const canTest = !src.built_in && src.on && (src.needs !== "contact" || src.has_contact);
  const busy = DS.busy === src.id;
  const test = canTest
    ? `<button class="dbtn" data-dstest="${esc(src.id)}" ${busy ? "disabled" : ""}>${busy ? "Testing…" : "Test it"}</button>` : "";
  return `<div class="d3-modalbox ds-detbox" tabindex="-1">
    <div class="d3-modalhd">
      <span class="sr-ic tone-${kindTone}">${glyph}</span>
      <div class="ds-dettitle"><span class="sr-glabel">${esc(label)}</span><h2>${esc(name)}</h2></div>
      <button class="d3-modalx" data-dsclose aria-label="Close">${esc("✕")}</button>
    </div>
    <div class="d3-modalbody ds-detbody">
      <div class="ds-detstat">${statusChip}${next ? `<span class="sr-next">${next}</span>` : ""}</div>
      <dl class="sr-dl">${groups}</dl>
      ${contact ? `<div class="ds-detset"><div class="ds-setlab">Settings</div>${contact}</div>` : ""}
      ${test || link ? `<div class="ds-detacts">${test}${link}</div>` : ""}
    </div>
  </div>`;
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
/** A small toast at the bottom (position:fixed, so it never moves the page). Success clears itself;
 *  an error stays until the user dismisses it. */
function dsToast(){
  if (!DS.msg) return "";
  const bad = DS.msg.kind === "bad";
  return `<div class="sr-toastwrap"><div class="sr-toast${bad ? " bad" : ""}" role="${bad ? "alert" : "status"}">
    <span class="sr-toasttx">${esc(DS.msg.text)}</span>
    <button class="sr-toastx" data-dsmsg="x" aria-label="Dismiss">${esc("✕")}</button></div></div>`;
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
    // An index by id, so the Details window can find any source (outside or prices) by its id.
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
        ${info(intro, "More about data sources")}</p>
      ${dsSummary(d)}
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
      ${prices.length ? `<section class="sr-group"><h2>Built-in prices</h2>
        <div class="sr-pgrid">${prices.map(dsPriceRow).join("")}</div></section>` : ""}
      ${dsTools()}
      ${dsToast()}`;
  }
  if (force) el._h = null;
  setHTML(el, html);
  paintDsModal();
  brPaint();   // the order book recorder paints its own card into its holder
  ecPaint();   // the event calendar paints itself into its holder
  dsCmoodLoad();
}

/* ── the Details window ────────────────────────────────────────────────────────
   A body-level d3-modal, so the 2-second page poll (which only rewrites #data) never touches it,
   and a contact being typed inside it is never cleared. The window is repainted from the live data
   on each poll, but setHTML only rewrites when the markup changes, so the caret and focus hold while
   nothing changes. Escape, the backdrop and the X close it; focus is trapped and returned. */
let _dsReturn = null;
export function paintDsModal(){
  if (typeof document === "undefined" || !document.body || !document.createElement) return;
  let root = document.getElementById("ds-detail-modal");
  const src = DS.modal ? DS.byId[DS.modal] : null;
  if (!src){
    if (root){ root.remove(); if (_dsReturn && _dsReturn.focus) _dsReturn.focus(); _dsReturn = null; }
    return;
  }
  if (!root){
    root = document.createElement("div");
    root.id = "ds-detail-modal";
    root.className = "d3-modal ds-detail";
    root.setAttribute("role", "dialog"); root.setAttribute("aria-modal", "true");
    root.setAttribute("aria-label", "Source details");
    document.body.appendChild(root);
    _dsReturn = document.activeElement;
  }
  const changed = setHTML(root, dsModalHTML(src));
  if (changed){ const box = root.querySelector(".d3-modalbox"); if (box && box.focus) box.focus(); }
}
function dsCloseModal(){ DS.modal = null; paintDsModal(); }

/* ── events ── */
document.addEventListener("click", e => {
  const det = e.target.closest("[data-dsdetails]");
  if (det){ DS.modal = det.dataset.dsdetails; paintDsModal(); return; }
  const cls = e.target.closest("[data-dsclose]");
  if (cls){ dsCloseModal(); return; }
  // a click on the backdrop itself (not the box) closes the window
  if (e.target.id === "ds-detail-modal"){ dsCloseModal(); return; }
  const tog = e.target.closest("[data-dstoggle]");
  if (tog){ dsSend({id: tog.dataset.dstoggle, on: tog.dataset.on === "1"},
                   tog.dataset.on === "1" ? "Switched on." : "Switched off."); return; }
  const cs = e.target.closest("[data-dscontactsave]");
  if (cs){ const inp = document.getElementById(`ct-${cs.dataset.dscontactsave}`); if (inp) dsSaveContact(inp); return; }
  const tst = e.target.closest("[data-dstest]");
  if (tst){ dsSend({id: tst.dataset.dstest, test: true}); return; }
  const flt = e.target.closest("[data-dsfilter]");
  if (flt){ DS.filter = flt.dataset.dsfilter; paintData(true); return; }
  const msg = e.target.closest("[data-dsmsg]");
  if (msg){ DS.msg = null; if (DS.msgTimer){ clearTimeout(DS.msgTimer); DS.msgTimer = 0; } paintData(true); return; }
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
  if (!v){ dsSetMsg("Enter a contact, or switch the source off.", "bad"); paintData(true); return; }
  dsSend({id: inp.dataset.dscontact, on: true, contact: v}, "Contact saved.");
}
document.addEventListener("keydown", e => {
  // the Details window: Escape closes it, Tab stays inside it
  if (DS.modal){
    const m = document.getElementById("ds-detail-modal");
    if (m){
      if (e.key === "Escape"){ e.preventDefault(); dsCloseModal(); return; }
      if (e.key === "Tab"){
        const box = m.querySelector(".d3-modalbox");
        const f = box ? [...box.querySelectorAll('a[href],button,input,[tabindex]:not([tabindex="-1"])')]
          .filter(x => !x.disabled && x.offsetParent !== null) : [];
        if (f.length){ const first = f[0], last = f[f.length - 1];
          if (e.shiftKey && document.activeElement === first){ e.preventDefault(); last.focus(); }
          else if (!e.shiftKey && document.activeElement === last){ e.preventDefault(); first.focus(); } }
      }
    }
  }
  const c = e.target.closest && e.target.closest("input[data-dscontact]");
  if (c && e.key === "Enter"){ e.preventDefault(); dsSaveContact(c); }
});
// The contact is sent only by an explicit save (Enter in the field, or the Save button), never on
// blur or by the page poll: a half-typed address must never leave the machine on its own.
