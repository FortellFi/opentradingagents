/** The event calendar, a section on the Data page: the next scheduled US releases in the user's own
 *  time, the latest past ones, how far the dates are known, and the new trades the event pause held
 *  lately. Read only: the pause itself is set on Your profile (eventpause.js), with a link each way.
 *
 *  Reads GET /api/event-calendar and GET /api/event-pause: local files, never a network call. Only
 *  "Check for changed dates" (POST /api/event-calendar/refresh) reads the official pages, and only of
 *  the sources the user switched on.
 *
 *  Names are prefixed `ec`/`EC` so the render harness, which inlines every module into one scope,
 *  sees no clash. */
import {$, esc, setHTML} from "./util.js";
import {assetMark} from "./assetmark.js";
import {getJSON, post} from "./app.js";
import {itip} from "./state.js";

export const EC = {data: null, pause: null, err: null, loading: false, busy: false, msg: null, all: false, at: 0};
const EC_FRESH_MS = 60000, EC_HOUR = 3600000, EC_SHOWN = 3;

export async function ecLoad(){
  if (EC.loading) return;
  EC.loading = true;
  try {
    EC.data = await getJSON("/api/event-calendar?next=8&past=5"); EC.err = null;
    EC.pause = await getJSON("/api/event-pause");
  } catch (e){ EC.err = e.message; }
  EC.at = Date.now(); EC.loading = false;
  ecPaint();
}

/* How far away an event is, in words. No seconds: this is news days or hours out. */
export function ecWhen(atMs, now){
  const d = atMs - now, a = Math.abs(d);
  const [n, w] = a < EC_HOUR ? [Math.max(1, Math.round(a / 60000)), "minute"]
    : a < 48 * EC_HOUR ? [Math.round(a / EC_HOUR), "hour"] : [Math.round(a / (24 * EC_HOUR)), "day"];
  const s = `${n} ${w}${n === 1 ? "" : "s"}`;
  return d >= 0 ? `in ${s}` : `${s} ago`;
}
const ecLocal = ms => new Date(ms).toLocaleString(undefined,
  {weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit"});
/* A plain calendar day ("2027-12-10"), which has no time and must not shift with the time zone. */
export function ecDay(ymd){
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(ymd || ""));
  return m ? `${Number(m[3])} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m[2] - 1]} ${m[1]}` : "";
}

function ecRow(ev, now){
  return `<li><div class="ec-when"><b>${esc(ecWhen(ev.at_ms, now))}</b><span>${esc(ecLocal(ev.at_ms))}</span></div>
    <div class="ec-what"><b>${esc(ev.name)}</b><span>${esc(ev.local_time || "")}${ev.status === "tentative" ? `, <em>date not confirmed</em>` : ""}</span></div>
    <a class="link" href="${esc(ev.source_url || "")}" target="_blank" rel="noopener noreferrer">${esc(ev.source || "Source")}</a></li>`;
}

export function ecSection(){
  const wrap = body => `<div class="srcard ec-card">${body}</div>`;
  if (EC.err) return wrap(`<p class="sr-gives down" role="alert">The calendar could not be read: ${esc(EC.err)}</p>
    <p class="dnote">While the event pause is on, new trades are held until it can be read.</p>
    <div class="sr-actions"><button type="button" class="dbtn sr-test" data-ecretry>Try again</button></div>`);
  if (!EC.data) return wrap(`<div class="dempty">Loading…</div>`);
  const d = EC.data, p = EC.pause || {}, rule = p.event_pause || {}, now = Date.now();
  const up = (d.upcoming || []).filter(e => e.at_ms >= now), cov = d.coverage || [], held = (p.held_recently || []).slice().reverse();
  const on = (d.sources || []).some(s => s.on);
  return wrap(`${p.now && p.now.held_now ? `<p class="ec-note" role="status">${esc(p.now.says)}</p>` : ""}
    ${(d.warnings || []).map(w => `<p class="ec-note" role="status">${esc(w.says)}</p>`).join("")}
    ${up.length ? `<ul class="ec-list">${(EC.all ? up : up.slice(0, EC_SHOWN)).map(e => ecRow(e, now)).join("")}</ul>`
      : `<p class="sr-gives">No later release is known. Check for changed dates, or update opentradingagents.</p>`}
    ${up.length > EC_SHOWN ? `<button type="button" class="link ec-more" data-ecall aria-expanded="${EC.all}">${EC.all ? "Show fewer" : `Show ${up.length - EC_SHOWN} more`}</button>` : ""}
    <div class="ec-cov"><b>Dates known to${itip("After these days an event is unknown, never read as no event. While the event pause is on, new trades are held there.")}</b>
      ${cov.map(c => `<span>${esc(c.name)}: ${esc(ecDay(c.covered_to_day))}, checked ${esc(ecDay(c.checked_day))}</span>`).join("")}</div>
    ${(d.past || []).length ? `<details class="sr-details"><summary>Latest releases</summary><ul class="ec-list">${d.past.map(e => ecRow(e, now)).join("")}</ul></details>` : ""}
    ${held.length ? `<details class="sr-details"><summary>New trades held lately (${held.length})</summary><ul class="ec-list ec-held">${held.map(h =>
      `<li><b>${assetMark(h.symbol || "")}${esc(h.symbol || "")}</b><span>${esc(h.strategy || "")}</span><span>${esc(ecLocal(Number(h.at) * 1000))}</span></li>`).join("")}</ul></details>` : ""}
    <p class="dnote">The pause that holds new trades around these is ${rule.on ? "on" : "off"}. <a class="link" data-view="profile" role="button" tabindex="0">Set it on Your profile</a></p>
    ${on ? `<div class="sr-actions"><button type="button" class="dbtn sr-test" data-ecrefresh ${EC.busy ? "disabled" : ""}>${EC.busy ? "Checking…" : "Check for changed dates"}</button></div>`
      : `<p class="dnote">To check for changed dates, switch on Fed meeting dates or US jobs and CPI dates above.</p>`}
    ${EC.msg ? `<p class="dnote ${EC.msg.bad ? "down" : ""}" role="status">${esc(EC.msg.text)}</p>` : ""}`);
}

/* Paint into the holder the Data page keeps for it. An opened list stays open over a repaint. */
export function ecPaint(){
  const el = $("#eventcal");
  if (!el) return;
  if (!EC.loading && !EC.busy && Date.now() - EC.at > EC_FRESH_MS) ecLoad();
  const open = [...el.querySelectorAll("details")].map(x => x.open);
  if (setHTML(el, ecSection())) el.querySelectorAll("details").forEach((x, i) => { x.open = !!open[i]; });
}

async function ecRefresh(){
  EC.busy = true; EC.msg = null; ecPaint();
  try {
    const r = await post("/api/event-calendar/refresh", {}), read = (r.results || []).filter(x => !x.skipped);
    EC.msg = {text: read.map(x => x.says).join(" "), bad: read.some(x => !x.ok)};
  } catch (e){ EC.msg = {text: `Not checked: ${e.message}`, bad: true}; }
  EC.busy = false; ecLoad();
}

/* ── events ── */
document.addEventListener("click", ev => {
  const t = ev.target.closest && ev.target.closest("#eventcal button");
  if (!t) return;
  if (t.dataset.ecrefresh !== undefined) return void ecRefresh();
  if (t.dataset.ecretry !== undefined) return void ecLoad();
  if (t.dataset.ecall !== undefined){ EC.all = !EC.all; ecPaint(); }
});
