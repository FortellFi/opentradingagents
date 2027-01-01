/** The goal, at the bottom of the left sidebar.
 *
 * One small block pinned under the menu (just below the account card when there is one): a
 * progress ring, a short name for the goal, and one muted line such as "Step 3 of 5, Paper".
 * It opens a panel UPWARD with the whole path and a Change-goal control. The full goal is in the
 * panel and in the hover; the sidebar never shows "...". Below 900 px, where the sidebar is not a
 * column, the goal is one slim line instead. The goal text is only ever quoted as data.
 */
import {$, esc} from "./util.js";
import {S} from "./state.js";

// The Overview no longer carries the goal card: the goal lives here now. The desk-v3 guard reads
// this flag and keeps the original card only in a non-browser test (where document.body is absent).
if (typeof document !== "undefined" && document.body) document.body.dataset.goalopt = "side";

const KIND_WORD = {learn: "See how it works", test: "Test an idea", trade: "Trade an account"};

function model(){
  const n = (S.data && S.data.next) || null;
  if (!n) return {data: null, hasGoal: false};
  return {data: n, hasGoal: !!(n.goal || n.goal_kind)};
}
function shown(d){ return d.goal || KIND_WORD[d.goal_kind] || ""; }
function steps(d){ return (d && d.steps) || []; }
function progress(d){
  const s = steps(d); if (!s.length) return {n: 0, m: 0, frac: 0, live: false};
  const done = s.filter(x => x.state === "done").length;
  const live = done >= s.length;
  const cur = s.findIndex(x => x.state === "now");
  const n = cur >= 0 ? cur + 1 : done;
  const frac = Math.max(0, Math.min(1, (done + (cur >= 0 ? 0.5 : 0)) / s.length));
  return {n, m: s.length, frac, live};
}
const ring = frac => `<span class="gring" style="--p:${Math.round(frac * 100)}%"></span>`;

// A short name for the goal, so it shows in full with no ellipsis. The agent or the user can set
// one (goal_name); with none, derive it: whole words up to ~22 chars, no trailing filler, no dots.
const TAIL = new Set(["to", "a", "an", "the", "and", "of", "for", "my", "your", "on", "with", "it", "that"]);
function deriveName(goal){
  const words = String(goal || "").trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "";
  let out = [];
  for (const w of words){
    const cand = out.length ? out.join(" ") + " " + w : w;
    if (cand.length > 22) break;
    out.push(w);
  }
  if (!out.length) return words[0].slice(0, 22).replace(/[.,;:]+$/, "");
  while (out.length > 1 && TAIL.has(out[out.length - 1].toLowerCase().replace(/[^\w]/g, ""))) out.pop();
  return out.join(" ").replace(/[.,;:\u2026]+$/, "").trim();
}
function shortName(d, hasGoal){
  if (!hasGoal) return "Set a goal";
  const cap = t => t ? t.charAt(0).toUpperCase() + t.slice(1) : t;
  if (d.goal_name) return cap(d.goal_name);
  return cap(deriveName(d.goal)) || KIND_WORD[d.goal_kind] || "Your goal";
}
function stageWord(d){
  const now = steps(d).find(x => x.state === "now");
  if (now) return now.label;
  return progress(d).live ? "Live" : "";
}
function subLine(d){
  const p = progress(d);
  if (p.live) return "Live";
  const sw = stageWord(d);
  return (p.m ? `Step ${p.n} of ${p.m}` : "") + (sw ? (p.m ? `, ${sw}` : sw) : "");
}

/* the sidebar block (>= 901 px): ring, short name, one muted line */
function sideHTML(d, hasGoal){
  const p = progress(d);
  const sub = hasGoal ? subLine(d) : "Tell your agent your goal";
  return `${ring(hasGoal ? p.frac : 0)}<span class="gs-tx">`
    + `<span class="gs-nm">${esc(shortName(d, hasGoal))}</span>`
    + `<span class="gs-sub">${esc(sub)}</span></span>`;
}
/* the slim one-line form (<= 900 px) */
function barHTML(d, hasGoal){
  if (!hasGoal)
    return `<span class="gb-lab">Goal</span><span class="gb-goal">Set a goal</span>`
      + `<a class="gb-chg" data-view="profile" role="button" tabindex="0">Set</a>`;
  const p = progress(d);
  return `${ring(p.frac)}<span class="gb-goal" title="${esc(shown(d))}">${esc(shortName(d, true))}</span>`
    + `<span class="gb-step">${esc(subLine(d))}</span>`
    + `<a class="gb-chg" data-view="profile" role="button" tabindex="0">Change</a>`;
}

/* the panel, opened upward from the block: the whole path, the full goal, and a Change control */
function panelHTML(d, hasGoal){
  const kind = d.goal_kind ? `<span class="gpl-kind">${esc(KIND_WORD[d.goal_kind] || d.goal_kind)}</span>` : "";
  const goal = hasGoal ? esc(shown(d)) : "No goal yet";
  const stepLis = steps(d).map(s => `<div class="gpl-step ${esc(s.state)}"><span class="gpl-i"></span>${esc(s.label)}</div>`).join("");
  const nl = d.actor === "you" ? "Your move" : "Next";
  const next = d.says ? `<div class="gpl-next"><span class="gpl-nl ${d.actor === "you" ? "you" : ""}">${esc(nl)}</span>${esc(d.says)}</div>` : "";
  const foot = hasGoal
    ? `<div class="gpl-foot"><a class="dbtn" data-view="profile" role="button">Change goal</a></div>`
    : `<div class="gpl-foot"><a class="dbtn primary" data-view="profile" role="button">Set a goal</a></div>`;
  return `<div class="gpl-h"><span>Your goal</span>${kind}</div>
    <div class="gpl-goal">${goal}</div>
    <div class="gpl-steps">${stepLis}</div>${next}${foot}`;
}

let _openTrigger = null;
function closePanel(){
  const panel = $("#goalPanel"), bd = $("#goalPanelBd");
  if (panel) panel.hidden = true;
  if (bd) bd.hidden = true;
  if (_openTrigger){ _openTrigger.setAttribute("aria-expanded", "false"); _openTrigger = null; }
}
function openPanel(trigger){
  const panel = $("#goalPanel"), bd = $("#goalPanelBd");
  if (!panel) return;
  const {data, hasGoal} = model();
  if (!data) return;
  panel.innerHTML = panelHTML(data, hasGoal);
  panel.hidden = false; bd.hidden = false;
  const phone = matchMedia("(max-width:760px)").matches;
  if (phone){
    panel.style.left = "50%"; panel.style.right = "auto"; panel.style.top = "auto";
    panel.style.bottom = "72px"; panel.style.transform = "translateX(-50%)";
  } else {
    // open UPWARD from the block pinned at the sidebar bottom: the panel's foot sits just above it
    const r = trigger.getBoundingClientRect(), w = panel.offsetWidth || 300;
    let left = r.left; if (left + w > innerWidth - 12) left = innerWidth - 12 - w;
    panel.style.left = Math.max(12, left) + "px"; panel.style.right = "auto";
    panel.style.bottom = (innerHeight - r.top + 8) + "px"; panel.style.top = "auto"; panel.style.transform = "none";
  }
  trigger.setAttribute("aria-expanded", "true");
  _openTrigger = trigger;
}

export function paintGoalChrome(){
  const side = $("#goalSide"), bar = $("#goalBar");
  const {data, hasGoal} = model();
  const wide = typeof matchMedia === "function" ? matchMedia("(min-width:901px)").matches : true;
  if (side){
    if (!data || !wide){ side.hidden = true; }
    else {
      side.hidden = false;
      side.innerHTML = sideHTML(data, hasGoal);
      side.title = hasGoal ? shown(data) : "Set a goal";
      side.setAttribute("aria-label", hasGoal ? "Your goal: " + shown(data) : "Set a goal");
    }
  }
  if (bar){
    if (!data || wide){ bar.hidden = true; }
    else {
      bar.hidden = false;
      bar.className = "goalbar" + (hasGoal ? "" : " none");
      bar.innerHTML = barHTML(data, hasGoal);
    }
  }
}

export function wireGoal(){
  document.addEventListener("click", e => {
    if (e.target.closest("#goalSide .gb-chg, #goalBar .gb-chg")){ setTimeout(closePanel, 0); return; }
    const trig = e.target.closest("#goalSide, #goalBar");
    if (trig && !e.target.closest("a[data-view]")){
      e.preventDefault();
      if (_openTrigger === trig) closePanel(); else { closePanel(); openPanel(trig); }
      return;
    }
    if (e.target.closest("#goalPanelBd")){ closePanel(); return; }
    if (e.target.closest("#goalPanel a[data-view]")) setTimeout(closePanel, 0);
    else if (!e.target.closest("#goalPanel")) closePanel();
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") closePanel(); });
  addEventListener("resize", closePanel);
}
