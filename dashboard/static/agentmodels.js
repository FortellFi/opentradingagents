/** Preferred model per kind of work (#settings/agent): a small saved preference your agent reads
 *  before a kind of work. It is NOT the app running a model. The one line at the top says so: this
 *  app runs no AI model itself, your agent does; nothing in the project acts on these yet; and the
 *  app records the model your agent says it used and cannot check it.
 *
 *  Per kind: what it covers in a few words, the choice (a model picker, modelpick.js, or the default
 *  "whatever my agent uses"), and the model that kind last used from the journal, with a plain note
 *  when the last used differs from the preferred one. The picker's list comes from a public source,
 *  never hardcoded; the default is the panel's first choice, and a small "Use default" reset stays.
 *
 *  Reads /api/agent-models and writes one kind at a time with POST /api/agent-models. Choosing a model
 *  saves at once and says so with the shared toast; an error stays at the field. Over the remote link it
 *  is shown but not editable, with one line saying where to change it (hereOnly in state.js).
 *
 *  Top-level names are prefixed `am`/`AM` so the render harness, which inlines every module into one
 *  scope, sees no clash with the other pages. */
import {$, esc, setHTML} from "./util.js";
import {post, getJSON} from "./app.js";
import {hereOnly, remoteCan} from "./state.js";
import {mpTrigger, mpRegister, mpClose} from "./modelpick.js";
import {showToast} from "./alerts.js";

export const AM = {data: null, loading: false, err: null, busy: null, msg: null, _t: 0};

/* A one-line summary for a jump list: how many kinds the person has chosen a model for. */
export function amSummary(){
  const ks = AM.data && AM.data.kinds;
  const n = ks ? ks.filter(k => !k.is_default).length : 0;
  return {id: "set-models", name: "Preferred models", word: ks ? (n ? `${n} chosen` : "default") : "…", tone: ""};
}

export async function amLoad(force){
  if (AM.loading) return;
  AM.loading = true;
  try { const j = await getJSON("/api/agent-models"); AM.data = j.agent_models; AM.err = null; }
  catch (e){ AM.err = e.message; }
  AM.loading = false;
  amPaint();
}

function amWhen(at){
  if (!at) return "";
  const d = new Date(at * 1000);
  if (isNaN(d.getTime())) return "";
  return d.toLocaleDateString(undefined, {year: "numeric", month: "short", day: "numeric"});
}

export function amPaint(){
  const el = $("#set-models");
  if (!el) return;
  if (!AM.data && !AM.loading && !AM.err){ amLoad(); return; }
  let html;
  if (AM.err) html = `<div class="am-card"><div class="dempty">${esc(AM.err)}</div></div>`;
  else if (!AM.data) html = `<div class="am-card"><div class="dempty">Loading…</div></div>`;
  else html = amBody();
  setHTML(el, html);
}

function amBody(){
  const d = AM.data;
  const ro = !remoteCan("here");   // the server takes this from this computer only, at every level of the link
  const problem = d.problem ? `<p class="am-problem" role="alert">${esc(d.problem)}</p>` : "";
  // register each kind's picker (idempotent) before its trigger is rendered
  if (!ro) (d.kinds || []).forEach(k => mpRegister("am-" + k.key, {
    label: "Preferred model for " + k.label,
    value: k.preferred || "",
    repaint: amPaint,
    onpick: v => amSet(k.key, v),
  }));
  const rows = (d.kinds || []).map(k => amRow(k, ro)).join("");
  // No title here: the card header above already reads "Preferred models". Just the one-line truth,
  // the rows, and (per kind) what it covers and where it last ran.
  return `<div class="am-card">
    <p class="am-truth">${esc(d.truth || "")}</p>
    ${problem}
    ${hereOnly(`<div class="am-rows">${rows}</div>`)}
  </div>`;
}

/* The one status line under a kind: a gentle mismatch when the last used differs from the preferred
   and was recorded since it was set; else where it last ran, or that the app records nothing here. */
function amStatusLine(k){
  const last = k.last_used;
  if (k.mismatch && last){
    const when = amWhen(last.at);
    return `<p class="am-mismatch">You asked for ${esc(k.preferred)}. Last used: ${esc(last.model)}${when ? `, ${esc(when)}` : ""}.</p>`;
  }
  if (k.records_none) return `<p class="am-last">The app does not record these.</p>`;
  if (last){
    const when = amWhen(last.at);
    return `<p class="am-last">Last used ${esc(last.model)}${when ? ` on ${esc(when)}` : ""}.</p>`;
  }
  return `<p class="am-last">Last used not recorded.</p>`;
}

function amRow(k, ro){
  const def = AM.data.default_text || "whatever my agent uses";
  const val = k.preferred || "";
  // "Use default" only when something is set (the panel's first choice also resets); no Save button.
  const resetBtn = (!ro && val)
    ? `<button type="button" class="dbtn ghost am-reset" data-amreset="${esc(k.key)}" ${AM.busy ? "disabled" : ""}>Use default</button>` : "";
  const field = ro
    ? mpTrigger("am-" + k.key, {value: k.preferred_text && !k.is_default ? k.preferred : "", placeholder: def, ro: true})
    : mpTrigger("am-" + k.key, {value: val, placeholder: def, label: "Preferred model for " + k.label});
  const choice = ro
    ? `<span class="am-field">${field}</span>`
    : `<span class="am-field">${field}${resetBtn}</span>`;
  const msg = (AM.msg && AM.msg.kind === k.key)
    ? `<p class="am-msg ${AM.msg.bad ? "bad" : "ok"}" role="status">${esc(AM.msg.text)}</p>` : "";
  return `<div class="am-row">
    <div class="am-rlab"><b>${esc(k.label)}</b><small>${esc(k.covers)}</small></div>
    <div class="am-rchoice">${choice}
      ${amStatusLine(k)}
      ${msg}
    </div>
  </div>`;
}

/* Save one kind, only when the value really changed from what is stored. Choosing saves at once; a
   shared toast says so, and an error stays inline at the field. */
async function amSet(kind, model){
  const cur = (AM.data.kinds.find(x => x.key === kind) || {});
  if ((cur.preferred || "") === (model || "").trim()) return;   // nothing changed
  AM.busy = kind; AM.msg = null; amPaint();
  try {
    const j = await post("/api/agent-models", {kind, model});
    AM.data = j.agent_models; AM.busy = null; AM.msg = null;
    amPaint();
    showToast({title: "Saved.", sub: "Your agent uses it from its next task.", glyph: "signal", ms: 4000, always: true});
  } catch (err){ AM.busy = null; AM.msg = {kind, text: err.message, bad: true}; amPaint(); }
}

/* ── events (scoped to #set-models) ── */
if (typeof document !== "undefined" && document.addEventListener){
  document.addEventListener("click", e => {
    if (!(e.target.closest && e.target.closest("#set-models"))) return;
    const r = e.target.closest("[data-amreset]");
    if (r){ mpClose(); amSet(r.dataset.amreset, ""); return; }
  });
}

/* Mount point, called from settings.js when the Your agent section is shown. */
export function amMount(el){
  if (!el) return;
  if (!AM.data && !AM.loading) amLoad();
  else amPaint();
}
