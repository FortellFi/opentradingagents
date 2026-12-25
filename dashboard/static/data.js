/** The Data page: the sources your strategies and your agent can read.
 *
 * Connections is where you trade; this is what can be read. Built-in prices sources are shown as
 * "Built in" and cannot be switched off here. Outside sources (SEC EDGAR, US Treasury) start Off
 * and make no request until you switch them on; some ask for a contact first. Everything is one
 * generic card driven by /api/sources, so a new source appears here with nothing added to the page.
 *
 * Top-level names are prefixed `ds`/`DS` so the render harness, which inlines every module into one
 * scope, sees no clash with the other pages. */
import {$, esc, setHTML} from "./util.js";
import {post} from "./app.js";
import {ago} from "./state.js";

export const DS = {data: null, loading: false, err: null, q: "", filter: "all", msg: "", busy: null};

/** The label and tone for each source state. */
export const DS_STATE = {
  built_in: ["Built in", "mut"],
  ready: ["Ready", "up"],
  needs_contact: ["Needs a contact", "warn"],
  off: ["Off", "mut"],
  limited: ["Limited", "warn"],
  error: ["Error", "down"],
};

/** The order the page shows groups in: the useful outside sources first, prices last. */
export const DS_ORDER = ["economy", "filings", "market_data", "news", "prices"];

/** A proper name and venue logo for each built-in prices source (logos already ship in venues/). */
export const DS_PRICE = {
  binance: ["Binance", "binance.png"], fortell: ["Fortell", "fortell.svg"],
  phoenix: ["Phoenix", "phoenix.svg"], pacifica: ["Pacifica", "pacifica.svg"],
  "jupiter-perps": ["Jupiter", "jupiter.svg"], hyperliquid: ["Hyperliquid", "hyperliquid.png"],
  tradexyz: ["trade.xyz", "tradexyz.png"], yahoo: ["Yahoo Finance", null],
};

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

/** One source card, for an outside source or the news card. ``label`` is the small group chip. */
export function dsCard(src, groupLabel){
  const [label, tone] = DS_STATE[src.state] || [src.state, "mut"];
  const busy = DS.busy === src.id;
  // Blank out what says nothing: a "needs nothing" row is noise, so only a real need is shown.
  const meta = [];
  if (src.needs && src.needs !== "nothing") meta.push(["Needs", src.needs === "contact" ? "a contact" : "a key"]);
  if (src.covers) meta.push(["Covers", esc(src.covers)]);
  if (src.last_update) meta.push(["Last update", esc(ago(src.last_update * 1000))]);
  meta.push(["Used by", dsUsedBy(src)]);
  const contact = src.needs === "contact" && src.on ? `
    <div class="sr-contact">
      <label for="ct-${esc(src.id)}">Your email, sent only to this source</label>
      <input id="ct-${esc(src.id)}" type="text" inputmode="email" data-dscontact="${esc(src.id)}"
        value="" placeholder="${esc(src.contact_masked || "you@example.com")}" autocomplete="off" spellcheck="false">
      <small class="sr-why">${esc(src.contact_why || "Sent only to this source.")} Press Enter to save.</small>
    </div>` : "";
  const toggle = src.built_in
    ? `<span class="sr-builtin">Built in</span>`
    : `<button class="sr-switch" role="switch" aria-checked="${src.on}" data-dstoggle="${esc(src.id)}"
         data-on="${src.on ? "0" : "1"}" ${busy ? "disabled" : ""}>
         <span class="sr-knob"></span><span class="sr-switch-tx">${src.on ? "On" : "Off"}</span></button>`;
  const canTest = !src.built_in && src.on && (src.needs !== "contact" || src.has_contact);
  const test = canTest
    ? `<button class="dbtn sr-test" data-dstest="${esc(src.id)}" ${busy ? "disabled" : ""}>${busy ? "Testing…" : "Test"}</button>`
    : "";
  const link = src.official_url
    ? `<a class="dbtn ghost" href="${esc(src.official_url)}" target="_blank" rel="noopener noreferrer">Official page ↗</a>` : "";
  // One line for terms and limits together; the rest lives behind the official link.
  const terms = [src.terms_note, src.limits].filter(Boolean).map(esc).join(" ");
  return `<article class="srcard" id="ds-${esc(src.id)}" data-state="${esc(src.state)}">
    <div class="srcard-h">
      <div class="sr-title">${groupLabel ? `<span class="sr-glabel">${esc(groupLabel)}</span>` : ""}
        <h3>${esc(src.name)}</h3><p class="sr-gives">${esc(src.gives)}</p></div>
      <span class="sr-badge tone-${tone}">${esc(label)}</span>
    </div>
    <dl class="sr-meta">${meta.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join("")}</dl>
    ${terms ? `<p class="sr-terms">${terms}</p>` : ""}
    ${contact}
    <div class="sr-actions">${toggle}${test}${link}</div>
    ${src.built_in ? "" : `<p class="sr-note tone-${tone}">${esc(src.state_text || "")}</p>`}
  </article>`;
}

/** A built-in prices source as one compact row: logo, name, what it covers, who uses it. */
export function dsPriceRow(src){
  const [name, logo] = DS_PRICE[src.id] || [src.name, null];
  const mark = logo
    ? `<img class="sr-plogo" src="/static/venues/${logo}" alt="" aria-hidden="true" loading="lazy" onerror="this.remove()">`
    : `<span class="sr-plogo sr-plogo-txt" aria-hidden="true">${esc(name.slice(0, 2))}</span>`;
  return `<li class="sr-prow" id="ds-${esc(src.id)}">
    ${mark}
    <div class="sr-pmain"><span class="sr-pname">${esc(name)}</span>
      <span class="sr-pcover">${esc(src.gives || src.covers || "")}</span></div>
    <span class="sr-puse">${dsUsedBy(src)}</span>
    <span class="sr-builtin">Built in</span></li>`;
}

function dsMatches(src){
  const q = DS.q.trim().toLowerCase();
  if (DS.filter === "on" && !(src.on || src.built_in)) return false;
  if (DS.filter === "off" && (src.on || src.built_in)) return false;
  if (!q) return true;
  return (`${src.name} ${src.gives} ${src.id} ${src.covers || ""}`).toLowerCase().includes(q);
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
    const anyLong = d.sources.length > 8;
    const byGroup = g => (d.by_group[g] || []).filter(dsMatches);
    // The outside sources (and the news card) sit side by side in one grid, each card carrying
    // its own small group chip, instead of a near-empty section per group.
    const cardGroups = ["economy", "filings", "market_data", "news"];
    const cards = cardGroups.flatMap(g => byGroup(g).map(s => dsCard(s, d.group_labels[g]))).join("");
    const prices = byGroup("prices");
    html = `<p class="lsay">Connections is where you trade. Data is what your strategies and your
        agent can read. Prices are built in; outside sources stay off and send nothing until you
        switch them on.</p>
      ${DS.msg ? `<div class="guard"><div>${esc(DS.msg)}</div><button class="dbtn" data-dsmsg="x">Dismiss</button></div>` : ""}
      <div class="sr-controls">
        <input class="sr-search" type="search" placeholder="Search sources" aria-label="Search sources"
          value="${esc(DS.q)}" data-dssearch>
        ${anyLong ? `<div class="sr-filter" role="tablist">
          ${[["all", "All"], ["on", "On"], ["off", "Off"]].map(([v, l]) =>
            `<button role="tab" aria-selected="${DS.filter === v}" data-dsfilter="${v}">${l}</button>`).join("")}
        </div>` : ""}
      </div>
      ${cards ? `<section class="sr-group"><h2>Sources</h2><div class="srs">${cards}</div></section>` : ""}
      ${prices.length ? `<section class="sr-group"><h2>Prices · built in</h2>
        <ul class="sr-prices">${prices.map(dsPriceRow).join("")}</ul></section>` : ""}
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
