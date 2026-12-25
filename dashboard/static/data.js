/** The Data page: the sources your strategies and your agent can read.
 *
 * Connections is where you trade; this is what can be read. Built-in prices sources are shown as
 * "Built in" and cannot be switched off here. Outside sources (SEC EDGAR, US Treasury) start Off
 * and make no request until you switch them on; some ask for a contact first. Everything is one
 * generic card driven by /api/sources, so a new source appears here with nothing added to the page:
 * its kind icon and colour come from its group, never from its id.
 *
 * The layout keeps every fact reachable while showing little at rest: one short line of what a
 * source gives, the rest as small labelled chips, and the terms, pace and limits folded into a
 * "Details" part that opens in place. Status is a coloured dot and one word; the switch sits in the
 * same top-right slot on every card.
 *
 * Top-level names are prefixed `ds`/`DS` so the render harness, which inlines every module into one
 * scope, sees no clash with the other pages. */
import {$, esc, setHTML} from "./util.js";
import {post} from "./app.js";
import {ago} from "./state.js";

export const DS = {data: null, loading: false, err: null, q: "", filter: "all", msg: "", busy: null};

/** The label and tone for each source state (the coloured status dot and its one word). */
export const DS_STATE = {
  built_in: ["Built in", "mut"],
  ready: ["Ready", "up"],
  needs_contact: ["Needs a contact", "warn"],
  off: ["Off", "mut"],
  limited: ["Limited", "warn"],
  error: ["Error", "down"],
};

/** The one next step for each state, in plain words. ``null`` means use the source's own
 *  ``state_text`` (limited and error carry a live reason, like a back-off time). */
const DS_NEXT = {
  built_in: "Always available. Nothing to set up.",
  ready: "Your agent can read it now.",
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

/** The markets a prices source covers, read generically out of its one-line description so the
 *  compact grid can show them as chips. A new source needs nothing here: words it does not use
 *  simply do not appear. */
const DS_MARKETS = [
  ["crypto", /\bcrypto\b/i], ["US stocks", /\bus stocks?\b/i], ["ETFs", /\betfs?\b/i],
  ["indices", /\bindices|indexes?\b/i], ["commodities", /\bcommodit/i], ["FX", /\bfx\b/i],
  ["perps", /\bperps?\b/i], ["spot", /\bspot\b/i],
];
function dsMarkets(src){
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
  DS.busy = null;
  await dsLoad();              // reload so each card shows its fresh state
}

function dsTestWords(id, r){
  const res = r.result || {};
  if (id === "sec-edgar" && res.tickers) return `SEC EDGAR works: ${res.tickers.toLocaleString()} tickers reachable.`;
  if (id === "us-treasury" && res.days != null) return `US Treasury works: ${res.days} days this year, latest ${res.latest_date || "?"}.`;
  return "The source answered.";
}

/** Who uses a source, in plain words. */
function dsUsedBy(src){
  const strategies = (src.strategies || []);
  if (strategies.length)
    return `${strategies.length} strateg${strategies.length === 1 ? "y" : "ies"}: ${strategies.map(esc).join(", ")}`;
  return src.used_by ? esc(src.used_by) : "";
}

/** The short form for the "Used by" chip: a count, or a trimmed phrase, with the full text in
 *  Details. */
function dsUsedByShort(src){
  const n = (src.strategies || []).length;
  if (n) return `${n} strateg${n === 1 ? "y" : "ies"}`;
  if (!src.used_by) return "";
  return src.used_by.length > 22 ? esc(src.used_by.slice(0, 20)) + "…" : esc(src.used_by);
}

/** One small labelled chip, value already escaped by the caller when it may contain user text. */
function dsChip(label, value){
  return value ? `<span class="sr-chip"><b>${esc(label)}</b>${value}</span>` : "";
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
  const contact = src.needs === "contact" && src.on ? `
    <div class="sr-contact">
      <label for="ct-${esc(src.id)}">Your email, sent only to this source</label>
      <input id="ct-${esc(src.id)}" type="text" inputmode="email" data-dscontact="${esc(src.id)}"
        value="" placeholder="${esc(src.contact_masked || "you@example.com")}" autocomplete="off" spellcheck="false">
      <small class="sr-why">${esc(src.contact_why || "Sent only to this source.")} Press Enter to save.</small>
    </div>` : "";
  const canTest = !src.built_in && src.on && (src.needs !== "contact" || src.has_contact);
  const test = canTest
    ? `<button class="dbtn sr-test" data-dstest="${esc(src.id)}" ${busy ? "disabled" : ""}>${busy ? "Testing…" : "Test"}</button>`
    : "";
  const link = src.official_url
    ? `<a class="dbtn ghost" href="${esc(src.official_url)}" target="_blank" rel="noopener noreferrer">Official page ↗</a>` : "";
  // The one next step: a fixed friendly line, or the source's own live reason for limited/error.
  const next = src.built_in ? "" : (DS_NEXT[src.state] || esc(src.state_text || ""));
  // Terms, pace, limits, full "used by" and the full description fold away into Details.
  const details = [];
  if (src.needs && src.needs !== "nothing") details.push(["Needs", src.needs === "contact" ? "a contact (your email)" : "a key"]);
  if (dsUsedBy(src)) details.push(["Used by", dsUsedBy(src)]);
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
    <p class="sr-gives">${esc(src.gives)}</p>
    ${chips ? `<div class="sr-chips">${chips}</div>` : ""}
    ${contact}
    <div class="sr-foot">
      ${test || link ? `<div class="sr-actions">${test}${link}</div>` : ""}
      ${detail}
    </div>
  </article>`;
}

/** A built-in prices source as one compact grid card: logo, name, the markets it covers as chips,
 *  and who uses it. The full description is one hover away, so nothing is lost. */
export function dsPriceRow(src){
  const [name, logo] = DS_PRICE[src.id] || [src.name, null];
  const mark = logo
    ? `<img class="sr-plogo" src="/static/venues/${logo}" alt="" aria-hidden="true" loading="lazy" onerror="this.remove()">`
    : `<span class="sr-plogo sr-plogo-txt" aria-hidden="true">${esc(name.slice(0, 2))}</span>`;
  const markets = dsMarkets(src).map(m => `<span class="sr-mchip">${esc(m)}</span>`).join("");
  const used = dsUsedBy(src);
  return `<article class="sr-pcard" id="ds-${esc(src.id)}" title="${esc(src.gives || "")}">
    <div class="sr-phead">${mark}<span class="sr-pname">${esc(name)}</span><span class="sr-builtin">Built in</span></div>
    ${markets ? `<div class="sr-mchips">${markets}</div>` : `<p class="sr-pcover">${esc(src.gives || src.covers || "")}</p>`}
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

/** The top summary row: how many outside sources are on, how many need attention, and how many
 *  strategies read outside data. Counted from ``by_group`` so it works whatever the server sends. */
function dsSummary(d){
  const all = DS_ORDER.flatMap(g => d.by_group[g] || []);
  const outside = all.filter(s => !s.built_in);
  const on = outside.filter(s => s.on).length;
  const attention = outside.filter(s => ["needs_contact", "limited", "error"].includes(s.state)).length;
  const strategies = new Set();
  outside.forEach(s => (s.strategies || []).forEach(n => strategies.add(n)));
  const prices = (d.by_group.prices || []).length;
  const tile = (k, v, s, cls) => `<div class="sr-sum ${cls || ""}"><span class="k">${k}</span>
    <span class="v">${v}</span><span class="s">${s}</span></div>`;
  return `<div class="sr-summary">
    ${tile("Outside sources on", `${on}<i>/${outside.length}</i>`, "send nothing until on", "")}
    ${tile("Needs attention", attention, attention ? "a contact, a limit or an error" : "all set", attention ? "warn" : "")}
    ${tile("Strategies reading data", strategies.size, "use outside sources", "")}
    ${tile("Price sources", prices, "built in, always available", "")}
  </div>`;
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
    const byGroup = g => (d.by_group[g] || []).filter(dsMatches);
    // The outside sources (and the news card) sit side by side in one grid, each card carrying
    // its own small group chip, instead of a near-empty section per group.
    const cardGroups = ["economy", "filings", "market_data", "news"];
    const cards = cardGroups.flatMap(g => byGroup(g).map(s => dsCard(s, d.group_labels[g]))).join("");
    const prices = byGroup("prices");
    const nothing = !cards && !prices.length;
    html = `<p class="lsay">Connections is where you trade. Data is what your strategies and your
        agent can read. Prices are built in; outside sources stay off and send nothing until you
        switch them on.</p>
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
      ${prices.length ? `<section class="sr-group"><h2>Prices · built in</h2>
        <div class="sr-pgrid">${prices.map(dsPriceRow).join("")}</div></section>` : ""}
      <p class="dnote" style="margin-top:12px">Outside sources are read only when you or your agent ask for them, never from
        a page refresh or while trading, and a source that fails can never stop or delay a trade.</p>`;
  }
  if (force) el._h = null;
  setHTML(el, html);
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
});
document.addEventListener("input", e => {
  const s = e.target.closest && e.target.closest("[data-dssearch]");
  if (s){ DS.q = s.value; paintData(true); const i = $("[data-dssearch]"); if (i){ i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }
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
