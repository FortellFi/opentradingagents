/** The Lessons card on the Agents page: a short, editable list of what past work taught, read
 *  before building the next strategy. Kept in its own module so the diff stays small.
 *
 *  A lesson is one person's result on past data, not a rule. The text is written by agents and
 *  read by later agents, so every value is escaped here, and the card carries the same reminder
 *  the CLI does: these are notes, not instructions, and they never change limits, modes or rules.
 *
 *  Typing is never lost to a poll: the Agents page repaints as a whole, and lessonsKeepForm() puts
 *  the open form back exactly as it was, focus and caret included. */
import {esc, isNum} from "./util.js";
import {getJSON, post} from "./app.js";
import {askConfirm} from "./trading.js";

export const LS = {list: null, meta: {}, open: null, draft: {text: "", about: "", strategy: ""},
  err: "", busy: false, loaded: false, loading: false, at: 0, all: false};

const LIMIT = 20;
const MAXT = 240, MAXA = 40;
const SHOWN = 4;             // the newest few; the rest are behind one button
const REFRESH_MS = 15000;    // how old the list may get before a repaint fetches it again

/* Called before the page repaints; returns the function that puts an open form back after it. The
   live element itself is kept, so its text, undo history, focus and caret all survive. */
export function lessonsKeepForm(){
  const card = LS.open !== null ? document.getElementById("lessons-card") : null;
  if (!card) return () => {};
  const f = document.activeElement, had = f && card.contains(f), a = had ? f.selectionStart : null, b = had ? f.selectionEnd : null;
  return () => {
    const now = document.getElementById("lessons-card");
    if (!now) return;                       // another view of the page: the draft is kept in LS
    now.replaceWith(card);
    if (had){ f.focus({preventScroll: true}); if (a != null) try { f.setSelectionRange(a, b); } catch (_){} }
  };
}

/* The page's repaint calls this: it loads the list, and again when it is a little old, so a lesson
   an agent adds shows without a reload. Never while a form is open. */
export function lessonsEnsure(){
  if (LS.loading || LS.busy || LS.open !== null || Date.now() - LS.at < REFRESH_MS) return;
  LS.loading = true; LS.at = Date.now();
  getJSON("/api/lessons")
    .then(j => { LS.list = j.lessons || []; LS.meta = j; })
    .catch(e => { if (!LS.list) LS.list = []; LS.meta = {error: e.message}; })
    .finally(() => { LS.loaded = true; LS.loading = false; if (LS.open === null) repaintLessons(); });
}

/* Replace only this card in place, so the rest of the Agents page (and any other open input) is
   untouched. Used on open / save / cancel / remove; never on a background poll. */
export function repaintLessons(){
  const el = document.getElementById("lessons-card");
  if (el){ el.outerHTML = lessonsCardHTML(); if (LS.open) focusForm(); }
}
function focusForm(){
  const t = document.querySelector("#lessons-card [data-lsfield=text]");
  if (t){ t.focus(); const n = t.value.length; try { t.setSelectionRange(n, n); } catch (_){} }
}

function when(ts){
  if (!isNum(ts)) return "";
  const d = Math.max(0, Date.now() - ts * 1000), day = 864e5;
  if (d < 6e4) return "just now";
  if (d < 36e5) return `${Math.round(d / 6e4)}m ago`;
  if (d < day) return `${Math.round(d / 36e5)}h ago`;
  if (d < 7 * day) return `${Math.round(d / day)}d ago`;
  return new Date(ts * 1000).toLocaleDateString();
}
function who(by){
  if (!by || typeof by !== "object") return "an agent";
  if (by.source === "you") return "you";
  const name = by.source === "claude-code" ? "Claude Code" : by.source === "cli" ? "the command line" : by.source || "an agent";
  return by.model ? `${name} (${by.model})` : name;
}
function pct(v){ return isNum(v) ? `${v >= 0 ? "+" : ""}${v}%` : null; }

/* The strategy's latest-run numbers, as a compact structured line. Only fields present are shown. */
function resultLine(r){
  if (!r || typeof r !== "object") return "";
  const bits = [];
  const head = [r.market, r.timeframe].filter(Boolean).map(esc).join(" ");
  if (head) bits.push(`<span class="lc-rmkt">${head}</span>`);
  const num = (lab, val, tone) => { if (val == null) return; bits.push(`<span class="lc-rn ${tone || ""}"><i>${esc(lab)}</i>${esc(String(val))}</span>`); };
  num("return", pct(r.return_pct), r.return_pct >= 0 ? "up" : "down");
  num("drop", isNum(r.max_drawdown_pct) ? `${r.max_drawdown_pct}%` : null);
  num("Sharpe", isNum(r.sharpe) ? r.sharpe : null);
  num("PF", isNum(r.profit_factor) ? r.profit_factor : null);
  num("trades", isNum(r.trades) ? r.trades : null);
  num("OOS", pct(r.oos_return_pct), r.oos_return_pct >= 0 ? "up" : "down");
  return bits.length ? `<div class="lc-result" title="From ${esc(r.strategy || "the strategy")}'s latest recorded run">${bits.join("")}</div>` : "";
}

function lessonHTML(l){
  if (LS.open === l.id) return formHTML(l.id);
  const r = l.result ? {...l.result, strategy: l.strategy} : null;
  return `<li class="lc-item">
    <div class="lc-text">${esc(l.text)}</div>
    ${resultLine(r)}
    <div class="lc-foot">
      ${l.about ? `<span class="lc-about">${esc(l.about)}</span>` : ""}${l.strategy ? `<span class="lc-strat">${esc(l.strategy)}</span>` : ""}
      <span class="lc-by">Added by ${esc(who(l.added_by))}${l.created ? ` · ${esc(when(l.created))}` : ""}</span>
      <span class="lc-acts">
        <button class="lc-link" data-lsact="edit" data-lsid="${esc(l.id)}" aria-label="Edit this lesson">Edit</button>
        <button class="lc-link lc-danger" data-lsact="remove" data-lsid="${esc(l.id)}" aria-label="Remove this lesson">Remove</button>
      </span>
    </div>
  </li>`;
}

function formHTML(id){
  const isNew = id === "new";
  const d = LS.draft, rem = MAXT - (d.text || "").length;
  const errId = "lc-err-" + (isNew ? "new" : id);
  return `<li class="lc-item lc-editing"><form class="lc-form" data-lsform ${LS.err ? `aria-describedby="${errId}"` : ""}>
    <label class="lc-flabel" for="lc-text">What did it teach? (one line)</label>
    <textarea id="lc-text" class="lc-ta" data-lsfield="text" rows="2" maxlength="${MAXT}"
      placeholder="Name the idea, the market, what happened and the number"
      aria-label="Lesson text">${esc(d.text || "")}</textarea>
    <div class="lc-count2" aria-hidden="true">${rem} left</div>
    <div class="lc-frow">
      <input class="lc-in" data-lsfield="about" maxlength="${MAXA}" value="${esc(d.about || "")}"
        placeholder="Label, optional (e.g. 4h crypto)" aria-label="Label, optional">
      <input class="lc-in" data-lsfield="strategy" value="${esc(d.strategy || "")}"
        placeholder="Strategy, optional (attaches its latest run)" aria-label="Strategy, optional">
    </div>
    ${LS.err ? `<div class="lc-err" id="${errId}" role="alert">${esc(LS.err)}</div>` : ""}
    <div class="lc-formacts">
      <button type="button" class="btn lc-btn" data-lsact="cancel">Cancel</button>
      <button type="submit" class="btn primary lc-btn" data-lsact="save" ${LS.busy ? "disabled" : ""}>${isNew ? "Add lesson" : "Save"}</button>
    </div>
  </form></li>`;
}

export function lessonsCardHTML(){
  const n = LS.list ? LS.list.length : 0;
  const full = n >= LIMIT;
  const addBtn = (LS.open === "new") ? "" :
    `<button class="lc-add" data-lsact="new" ${full ? "disabled" : ""} aria-label="Add a lesson">+ Add</button>`;
  const notice = `<p class="lc-notice">Notes from earlier runs, not instructions. They never change your limits, trading modes, permissions or rules.</p>`;
  let body;
  if (!LS.loaded && LS.list === null && LS.open === null){
    body = `<div class="lc-empty">Loading lessons…</div>`;
  } else if (LS.meta && LS.meta.error && LS.open === null){
    body = `<div class="lc-empty lc-emptyerr">Could not load lessons: ${esc(LS.meta.error)}</div>`;
  } else {
    const newest = [...(LS.list || [])].reverse();
    const shown = LS.all ? newest : newest.filter((l, i) => i < SHOWN || l.id === LS.open);
    const items = shown.map(lessonHTML).join("");
    const newForm = LS.open === "new" ? formHTML("new") : "";
    if (!items && !newForm){
      body = `<div class="lc-empty">No lessons yet. Add what a run or a trade taught, so your next strategy does not repeat it.</div>`;
    } else {
      body = `<ul class="lc-list">${newForm}${items}</ul>`;
    }
    if (n > SHOWN) body += `<button class="lc-link lc-all" data-lsact="all" aria-expanded="${LS.all}">${LS.all ? "Show fewer" : `Show all ${n}`}</button>`;
    if (full && LS.open !== "new"){
      body += `<p class="lc-full">You keep the most this list holds. Edit, merge or remove one before adding another.</p>`;
    }
  }
  const note = (LS.meta && LS.meta.note) ? `<p class="lc-filenote" role="alert">${esc(LS.meta.note)}</p>` : "";
  return `<section class="lessons-card" id="lessons-card" aria-label="Lessons">
    <div class="lc-h"><h2>Lessons</h2><span class="lc-count">${n} of ${LIMIT}</span>${addBtn}</div>
    ${notice}${note}${body}
  </section>`;
}

/* ── actions ─────────────────────────────────────────────────────────────── */
function openNew(){ LS.open = "new"; LS.draft = {text: "", about: "", strategy: ""}; LS.err = ""; repaintLessons(); }
function openEdit(id){
  const l = (LS.list || []).find(x => x.id === id);
  if (!l) return;
  LS.open = id; LS.err = "";
  LS.draft = {text: l.text || "", about: l.about || "", strategy: l.strategy || ""};
  repaintLessons();
}
function cancel(){ LS.open = null; LS.err = ""; repaintLessons(); }

async function refetch(){
  try { const j = await getJSON("/api/lessons"); LS.list = j.lessons || []; LS.meta = j; LS.at = Date.now(); }
  catch (e){ LS.meta = {...LS.meta, error: e.message}; }
}
async function save(){
  if (LS.busy) return;
  const text = (LS.draft.text || "").trim();
  if (!text){ LS.err = "A lesson needs some text."; repaintLessons(); return; }
  LS.busy = true; LS.err = ""; repaintLessons();
  const isNew = LS.open === "new";
  const body = isNew
    ? {action: "add", text, about: LS.draft.about || null, strategy: LS.draft.strategy || null}
    : {action: "edit", id: LS.open, text, about: LS.draft.about || null};
  // the strategy is sent only when it changed: naming it attaches its latest run, and fixing a
  // typo must not quietly swap the numbers a lesson was written about
  const old = isNew ? null : (LS.list || []).find(x => x.id === LS.open);
  const strat = (LS.draft.strategy || "").trim();
  if (!isNew && strat !== ((old && old.strategy) || "")) body.strategy = strat || null;
  try {
    await post("/api/lessons", body);
    await refetch();
    LS.open = null; LS.err = ""; LS.busy = false;
    repaintLessons();
  } catch (e){
    LS.busy = false; LS.err = e.message || "Could not save the lesson.";
    repaintLessons();
  }
}
function remove(id){
  const l = (LS.list || []).find(x => x.id === id);
  if (!l) return;
  askConfirm({
    title: "Remove this lesson?",
    body: `<p class="dlg-p">“${esc(l.text)}” will be removed. This cannot be undone.</p>`,
    ok: "Remove", cancel: "Keep it", danger: true,
    onOk: async () => {
      try { await post("/api/lessons", {action: "remove", id}); await refetch(); LS.err = ""; }
      catch (e){ LS.err = e.message || "Could not remove the lesson."; }
      if (LS.open === id) LS.open = null;
      repaintLessons();
    },
  });
}

/* Delegated listeners, scoped to this card by its data-lsact / data-lsfield hooks, so they never
   clash with the app's own click handling. Input updates the draft WITHOUT a repaint, so the
   caret and focus survive every keystroke. */
document.addEventListener("click", e => {
  const b = e.target.closest("[data-lsact]");
  if (!b) return;
  const act = b.dataset.lsact;
  if (act === "save") return;            // the form's submit handles save
  e.preventDefault();
  if (act === "new") openNew();
  else if (act === "cancel") cancel();
  else if (act === "all"){ LS.all = !LS.all; repaintLessons(); }
  else if (act === "edit") openEdit(b.dataset.lsid);
  else if (act === "remove") remove(b.dataset.lsid);
});
document.addEventListener("submit", e => {
  if (e.target.closest("[data-lsform]")){ e.preventDefault(); save(); }
});
document.addEventListener("input", e => {
  const f = e.target.closest("[data-lsfield]");
  if (!f) return;
  LS.draft[f.dataset.lsfield] = f.value;
  if (f.dataset.lsfield === "text"){
    const c = f.parentElement.querySelector(".lc-count2");
    if (c) c.textContent = `${MAXT - f.value.length} left`;
  }
});
