/** Which ideas pay off: the page at #ideaspay, opened from the Auto ideas header. It reads /api/ideas
 *  (which kinds of strategies pass today's rules, from the runs, deployments, journal and lessons
 *  already on file) and /api/ideas/next (one honest suggestion of what kind to test next, redrawable).
 *  It is a report: it starts nothing and changes no setting, and no group is called out unless the
 *  API says it stands out.
 *
 *  Top-level names are prefixed `ip`/`IP` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {$, esc, setHTML, copyWithFeedback} from "./util.js";
import {getJSON} from "./app.js";
import {info} from "./state.js";

export const IP = {data: null, loading: false, err: null, next: null, nextLoading: false, excluded: []};

const IP_GROUPS = [["family", "Kind"], ["asset_class", "Asset class"], ["timeframe", "Timeframe"]];
const IP_WORD = {mean_reversion: "mean reversion", funding_positioning: "funding and positioning"};
const ipWord = f => IP_WORD[f] || String(f || "").replace(/_/g, " ");
const ipName = f => f === "etf" ? "ETF" : ipWord(f).replace(/^[a-z]/, c => c.toUpperCase());

export async function ipLoad(){
  if (IP.loading) return;
  IP.loading = true;
  try { IP.data = await getJSON("/api/ideas"); IP.err = null; }
  catch (e){ IP.err = e.message; }
  IP.loading = false;
  ipPaint();
  if (!IP.next && IP.data && IP.data.ok && IP.data.tried) ipDrawNext(false);
}

export async function ipDrawNext(redraw){
  if (IP.nextLoading) return;
  IP.nextLoading = true; ipPaint();
  const ex = redraw && IP.next && IP.next.family ? IP.excluded.concat([IP.next.family]) : IP.excluded;
  try {
    const q = "/api/ideas/next?n=1" + (ex.length ? "&exclude=" + encodeURIComponent(ex.join(",")) : "")
      + (redraw ? "&seed=" + Math.floor(Math.random() * 1e9) : "");
    const r = await getJSON(q);
    IP.excluded = ex;
    IP.next = (r.suggestions && r.suggestions[0]) ? {...r.suggestions[0], says: r.says} : {says: r.says, empty: true};
  } catch (e){ IP.next = {says: e.message, empty: true}; }
  IP.nextLoading = false;
  ipPaint();
}

function ipPct(v){ return v == null ? "n/a" : Math.round(v * 100) + "%"; }

function ipGroupTable(d, key, label){
  const rows = (d.groups && d.groups[key]) || [];
  if (!rows.length) return "";
  const body = rows.map(g => {
    const stand = g.stands_out;                          // "above" | "below" | null, only when the API says so
    const tone = stand === "above" ? "up" : stand === "below" ? "down" : "";
    const flag = stand ? `<span class="ip-stand ${tone}">${stand === "above" ? "stands out" : "below the rest"}</span>` : "";
    return `<tr class="${stand ? "ip-rstand" : ""}">
      <td class="ip-gname">${esc(ipName(g.group))}${flag}</td>
      <td>${g.passed}<span class="ip-of"> / ${g.tried}</span></td>
      <td class="ip-range">${g.range ? `${ipPct(g.range.low)}<span class="ip-to">to</span>${ipPct(g.range.high)}` : "n/a"}</td>
    </tr>`;
  }).join("");
  return `<div class="ip-gcard"><div class="ip-gh">By ${esc(label.toLowerCase())}</div>
    <table class="ip-tbl"><thead><tr><th>${esc(label)}</th><th>Passed</th><th>Likely range ${info("The share that pass, pulled toward the overall share so a tiny sample does not read as 50%, shown as its 10th to 90th percentile.", "Likely range")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function ipNext(){
  if (IP.nextLoading && !IP.next) return `<div class="ip-nextcard"><div class="ip-nexth">What to test next</div><p class="dnote">Drawing one…</p></div>`;
  const n = IP.next;
  if (!n) return "";
  const head = `<div class="ip-nexthead"><div class="ip-nexth">What to test next ${info("One kind drawn by chance from its likely range, favouring what has paid off and leaving room for little-tried kinds. It only suggests: choosing where to look does not make a result less likely to be luck.", "What to test next")}</div>
    <button type="button" class="dbtn ghost ip-redraw" data-ipredraw ${IP.nextLoading ? "disabled" : ""}>${IP.nextLoading ? "Drawing…" : "Draw another"}</button></div>`;
  if (n.empty || !n.family){
    return `<div class="ip-nextcard">${head}<p class="ip-nextsays">${esc(n.says || "Nothing new to suggest.")}</p></div>`;
  }
  const phrase = `${ipWord(n.family)} on ${n.asset_class} ${n.timeframe}`;
  const title = phrase.replace(/^./, c => c.toUpperCase());   // sentence case, not Title Case
  const ask = `Write and backtest a ${ipWord(n.family)} strategy on ${n.asset_class} ${n.timeframe}, with costs, and tell me if it passes.`;
  // the title already says the kind, so drop a leading repeat of it from the line below
  let reason = String(n.reason || n.says || "");
  const dup = new RegExp("^" + phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\.?\\s*", "i");
  reason = reason.replace(dup, "").replace(/^./, c => c.toUpperCase());
  return `<div class="ip-nextcard">${head}
    <div class="ip-suggest"><b class="ip-stitle">${esc(title)}</b>
      <p class="ip-reason">${esc(reason)}</p></div>
    <button type="button" class="dbtn" data-ipask="${esc(ask)}">Copy for your agent</button></div>`;
}

export function ipPaint(){
  const el = $("#ideaspay");
  if (!el) return;
  let html;
  if (IP.err) html = `<div class="ip-card"><div class="dempty">${esc(IP.err)}</div></div>`;
  else if (IP.loading && !IP.data) html = `<div class="ip-card"><div class="dempty">Reading your runs…</div></div>`;
  else if (!IP.data) html = "";
  else {
    const d = IP.data;
    const head = `<div class="ip-head">
      <h2>Which ideas pay off</h2>
      ${info("Each strategy counted once, by the main run of each market it declares, judged by today's pass rules. A report from the runs, paper and live records already on file; it starts nothing and changes no setting.", "Which ideas pay off")}</div>`;
    if (!d.ok || !d.tried){
      html = `<div class="ip-block">${head}<div class="ip-card"><p class="ip-conc">${esc(d.conclusion || "Nothing on record with costs charged yet. Backtest an idea with costs first.")}</p></div></div>`;
    } else {
      const headline = `<div class="ip-headline"><span class="ip-big">${d.passed}<i> / ${d.tried}</i></span>
        <span class="ip-hl-tx">strategies pass today's rules (${ipPct(d.passed / d.tried)})</span></div>`;
      const tables = IP_GROUPS.map(([k, l]) => ipGroupTable(d, k, l)).join("");
      const latest = d.compared_with_latest && d.compared_with_latest.says
        ? `<p class="ip-note">${esc(d.compared_with_latest.says)}</p>` : "";
      const after = d.after && d.after.says ? `<p class="ip-note">After the backtest: ${esc(d.after.says.replace(" (add --paper)", ""))}</p>` : "";
      html = `<div class="ip-block">${head}
        ${headline}
        <p class="ip-conc">${esc(String(d.conclusion || "").replace(/^\d+ of \d+ strategies pass today's rules\. /, ""))}</p>
        <div class="ip-grid">${tables}</div>
        ${ipNext()}
        ${latest}${after}
        <p class="ip-luck">${esc(d.luck || "")}</p></div>`;
    }
  }
  setHTML(el, html);
}

/* ── events ── */
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", e => {
    const rd = e.target.closest && e.target.closest("[data-ipredraw]");
    if (rd){ ipDrawNext(true); return; }
    const ask = e.target.closest && e.target.closest("[data-ipask]");
    if (ask){ copyWithFeedback(ask, ask.dataset.ipask); return; }
  });
}

/* The page: a way back to the Desk and the report. `opened`: the person just came to it, so it is read
   again, with the report it had on screen until then. */
const IP_BACK = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6"/></svg>`;
export function paintPayoff(opened){
  const el = $("#v-ideaspay");
  if (!el) return;
  setHTML(el, `<div class="ip-page">
      <div class="ip-pageback"><a class="dbtn ghost" href="#desk">${IP_BACK}Back to the Desk</a></div>
      <div id="ideaspay"></div></div>`);
  if (opened || (!IP.data && !IP.err)) ipLoad();
  ipPaint();
}
