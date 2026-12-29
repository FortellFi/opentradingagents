/** The one line on the Activity page that says whether the activity log is as it was written
 *  (dashboard/logchain.py): "unchanged since <date>", the first entry that does not match, or what
 *  could not be checked. Beside it, the short code last sent in the daily message, to compare with
 *  the message itself.
 *
 *  Reads GET /api/log-check at most once a minute while the page is open. It changes nothing. */
import {esc} from "./util.js";
import {itip} from "./state.js";
import {getJSON} from "./app.js";

export const LC = {data: null, at: 0, loading: false};
const LC_REFRESH_MS = 60 * 1000;

function lcEnsure(){
  if (LC.loading || Date.now() - LC.at < LC_REFRESH_MS) return;
  LC.loading = true; LC.at = Date.now();
  getJSON("/api/log-check").then(j => { LC.data = j; }).catch(() => {
    LC.data = {state: "failed", says: "The activity log could not be checked."};   // never silence, never an old "unchanged"
  }).finally(() => {
    LC.loading = false;
    const el = document.getElementById("log-check");
    if (el) el.outerHTML = logCheckLine();
  });
}

const lcWhen = ts => ts ? new Date(ts * 1000).toLocaleString([], {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"}) : "";

export function logCheckLine(){
  if (typeof document !== "undefined" && document.getElementById) lcEnsure();
  const d = LC.data;
  if (!d) return `<p class="ap-log" id="log-check"></p>`;
  const c = d.last_code;
  const code = c ? ` <span class="ap-logcode">Code of ${esc(lcWhen(c.at))}: <b>${esc(c.code)}</b></span>` : "";
  const tone = {unchanged: "", not_started: "", not_checked: " warn"}[d.state] ?? " bad";   // anything else is not fine
  return `<p class="ap-log${tone}" id="log-check"${tone === " bad" ? ' role="alert"' : ""}><span>${esc(d.says)}</span>${code} ${itip(d.honest)}</p>`;
}
