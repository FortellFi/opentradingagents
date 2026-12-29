/** Remote access: the local page's banner, and the panel that both pages use to set what the
 *  link may do.
 *
 *  Two shapes feed this, each from /api/state:
 *   - the local page reads `S.data.remote_link` (the whole link: on, the link text, counts);
 *   - the remote page reads `S.remote` (only this session's rights, its ceiling and the passphrase).
 *  The server decides every action; this only shows, explains and asks. The passphrase is read
 *  from a password field at the moment of the POST and cleared straight after: it is never put in
 *  a module variable, in storage, in the URL, in a log or in a data attribute, and the form is
 *  never rebuilt while someone is typing in it.
 */
import {$, esc} from "./util.js";
import {S} from "./state.js";
import {askConfirm} from "./trading.js";
import {loadState} from "./live.js";

/* The panel's own state. None of it is a secret: a chosen level and whether the change form is
   open, plus a transient message and a 429 wait. The passphrase itself lives only in the DOM. */
export const RP = {open: false, host: "local", target: null, changePass: false,
                   busy: false, msg: "", msgCls: "", waitUntil: 0, returnTo: null};

const TOKEN = (document.querySelector('meta[name="opentradingagents-token"]') || {}).content || "";
const LEVELS = ["read", "view", "full", "keys"];
const RANK = {read: 0, view: 1, full: 2, keys: 3};
const WORD = {read: "Read only", view: "View and stop", full: "Full control", keys: "Full control and keys"};

async function rpost(path, body){
  const r = await fetch(path, {method: "POST", credentials: "same-origin",
    headers: {"Content-Type": "application/json", "X-Opentradingagents-Token": TOKEN},
    body: JSON.stringify(body || {})});
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error || j.ok === false){
    const e = new Error(String(j.error || `server answered ${r.status}`)); e.data = j; throw e;
  }
  return j;
}

/* The one shape the banner and panel both read, built from whichever of the two state keys is
   present. Returns null when neither is (no remote access on this page at all). */
function model(){
  const L = S.data && S.data.remote_link;
  const R = S.remote;
  if (R && !L){
    const pf = R.passphrase || {}, c = R.ceiling || {};
    return {host: "remote", risk: R.risk || {}, pf,
      forceLevel: R.level, forceSays: R.says, unlocked: !!R.unlocked,
      ceilingLevel: c.level, ceilingSays: c.says, canUnlock: !!R.can_unlock,
      note: R.note || ""};
  }
  if (L){
    const pf = L.passphrase || {};
    return {host: "local", risk: L.risk || {}, pf,
      forceLevel: L.level, forceSays: L.says,
      ceilingLevel: L.level, ceilingSays: L.says, canUnlock: false,
      on: !!L.on, link: L.link || "", tunnelRunning: L.tunnel_running,
      openSessions: L.open_sessions || 0, unlockedSessions: L.unlocked_sessions || 0,
      aboveApproved: !!L.above_approved, config: L.config || {}, approved: L.approved || {},
      rightsNote: L.rights_note || "", newSignInGets: L.new_sign_in_gets || "", note: ""};
  }
  return null;
}
const canSet = M => M.pf.can_set !== undefined ? !!M.pf.can_set : (M.host === "local" ? true : !!M.pf.set);
/* Nothing is shown to someone who never used remote access: no link, no passphrase, nothing
   above what a page approved, and off. */
const used = M => !!(M.on || M.pf.set || M.aboveApproved);

/* ── the local page's banner ─────────────────────────────────────── */
/* Pure: the banner markup for a model, or "" when there is nothing to show. The counts ride in
   the banner string because it holds no form; a changed count just rewrites plain markup. */
export function bannerHTML(M){
  if (!M || M.host !== "local" || !used(M)) return "";
  if (M.on){
    const sess = `${M.openSessions} ${M.openSessions === 1 ? "browser" : "browsers"} signed in · ${M.unlockedSessions} unlocked`;
    return `<div class="banner rbnr" role="region" aria-label="Remote access">
      <div class="grow"><b>Remote access is on.</b> This link is set to ${esc(M.forceSays.replace(/^Remote:\s*/, ""))}.
        <span class="rbnr-sub">${esc(sess)}</span></div>
      <div class="rbnr-acts">
        <button type="button" class="btn sm" data-remote="end">End all sessions</button>
        <button type="button" class="btn sm primary" data-remote="manage">Manage</button>
      </div></div>`;
  }
  const why = M.aboveApproved ? "the link may do less than config.yaml asks until a page approves more"
    : "a passphrase for full control is set";
  return `<div class="banner rbnr" role="region" aria-label="Remote access">
    <div class="grow"><b>Remote access</b> is off, but ${esc(why)}.</div>
    <div class="rbnr-acts"><button type="button" class="btn sm" data-remote="manage">Manage</button></div></div>`;
}
export function paintRemoteBanner(){
  const host = $("#remote-banner");
  if (!host) return;
  const html = bannerHTML(model());
  if (host._h !== html){ host.innerHTML = html; host._h = html; }
}

/* ── the panel (both pages) ──────────────────────────────────────── */
export function openRemotePanel(){
  const M = model();
  if (!M) return;
  RP.open = true;
  RP.host = M.host;
  RP.target = M.ceilingLevel || "read";
  RP.changePass = false;
  RP.msg = ""; RP.msgCls = ""; RP.waitUntil = 0;
  RP.returnTo = document.activeElement;
  paintRemotePanel();
}
export function closeRemotePanel(restore){
  if (!RP.open) return;
  RP.open = false; RP.changePass = false; RP.msg = ""; RP.msgCls = ""; RP.waitUntil = 0;
  clearFields();
  const host = $("#rpanel");
  if (host){ host.innerHTML = ""; host._h = ""; }
  if (restore !== false && RP.returnTo && RP.returnTo.focus){ try { RP.returnTo.focus(); } catch (e){ /* gone */ } }
  RP.returnTo = null;
}
/* Empty every password field. Called after each answer and when the panel closes, so a typed
   passphrase never lingers in the DOM. */
function clearFields(){
  const host = $("#rpanel");
  if (!host) return;
  host.querySelectorAll("input[type=password]").forEach(i => { i.value = ""; });
}

/* The structural markup: everything except the live counts, the message and the countdown, which
   are written into their own nodes so a repaint never rebuilds (and so never clobbers) the form. */
function panelHTML(M){
  const h = M.host === "remote" ? "remote" : "local";
  const cRank = RANK[M.ceilingLevel] ?? 0;
  const tgt = RP.target || M.ceilingLevel || "read";
  const tRank = RANK[tgt] ?? 0;
  const set = !!M.pf.set, cs = canSet(M), unreadable = !!M.pf.unreadable;

  // the level chooser: four options, the one in force marked, the chosen one's risk note shown
  const opts = LEVELS.map(l => `<button type="button" class="rp-lvl${l === tgt ? " on" : ""}" data-remote="lvl" data-l="${l}"
      aria-pressed="${l === tgt}">${esc(WORD[l])}${l === M.ceilingLevel ? ' <span class="rp-now">now</span>' : ""}</button>`).join("");
  const risk = M.risk[tgt] ? `<p class="cxsay" id="rp-risk">${esc(M.risk[tgt])}</p>` : "";

  // the action under the chooser: lower (no passphrase), raise (passphrase), or nothing
  let action = "";
  if (tRank < cRank){
    action = `<div class="rp-act"><button type="button" class="dbtn" data-remote="lower" data-l="${tgt}">Lower to ${esc(WORD[tgt].toLowerCase())}</button>
      <span class="dnote">Lowering needs no passphrase.</span></div>`;
  } else if (tRank > cRank){
    if (!set){
      action = `<p class="dnote" id="rp-act">To raise the link you first set a passphrase, ${M.host === "local" ? "below" : "on the computer that runs the dashboard"}.</p>`;
    } else {
      const conf = tgt === "full" || tgt === "keys";
      action = `<div class="rp-act"><label class="rp-f" for="rp-raise-pass">Your passphrase
          <input class="in" id="rp-raise-pass" type="password" autocomplete="current-password" spellcheck="false" minlength="12"></label>
        <button type="button" class="dbtn primary" data-remote="raise" data-l="${tgt}"${conf ? ' data-confirm="1"' : ""}>Raise to ${esc(WORD[tgt].toLowerCase())}</button></div>`;
    }
  } else {
    action = `<p class="dnote" id="rp-act">This is what the link allows now.</p>`;
  }

  // unlock (remote only): a locked browser lifts itself to the ceiling with the passphrase
  let unlock = "";
  if (M.canUnlock){
    unlock = `<section class="rp-sec"><h4>Unlock full control</h4>
      <p class="dnote">Until you enter the passphrase, this browser can only look and stop trading.</p>
      <div class="rp-act"><label class="rp-f" for="rp-unlock-pass">Your passphrase
          <input class="in" id="rp-unlock-pass" type="password" autocomplete="current-password" spellcheck="false" minlength="12"></label>
        <button type="button" class="dbtn primary" data-remote="unlock">Unlock</button></div></section>`;
  }

  // the passphrase section: set first and clear on this computer's page only, change with the old one
  const clear = `<button type="button" class="dbtn danger" data-remote="clearpass">Clear passphrase</button>`;
  let pass;
  if (unreadable){
    pass = `<p class="cxsay warn">The stored passphrase cannot be read. Clear it${M.host === "local" ? "" : " on the computer that runs the dashboard"}, then set a new one.</p>`
      + (M.host === "local" ? `<div class="rp-act">${clear}</div>` : "");
  } else if (set){
    pass = `<p class="dnote">A passphrase for full control is set${M.pf.set_at ? ` (${esc(when(M.pf.set_at))})` : ""}.</p>`
      + (RP.changePass
        ? `<div class="rp-form">
            <label class="rp-f" for="rp-old">Current passphrase<input class="in" id="rp-old" type="password" autocomplete="current-password" spellcheck="false" minlength="12"></label>
            <label class="rp-f" for="rp-new">New passphrase<input class="in" id="rp-new" type="password" autocomplete="new-password" spellcheck="false" minlength="12"></label>
            <label class="rp-f" for="rp-again">New passphrase again<input class="in" id="rp-again" type="password" autocomplete="new-password" spellcheck="false" minlength="12"></label>
            <p class="dnote">12 or more characters.</p>
            <div class="rp-act"><button type="button" class="dbtn" data-remote="changepass-cancel">Cancel</button>
              <button type="button" class="dbtn primary" data-remote="changepass-save">Change passphrase</button></div></div>`
        : `<div class="rp-act"><button type="button" class="dbtn" data-remote="changepass">Change passphrase</button>${M.host === "local"
          ? `${clear}<span class="dnote">Clear it if you forgot it, or did not set it.</span>` : ""}</div>`);
  } else if (cs){
    pass = `<div class="rp-form">
        <label class="rp-f" for="rp-new">New passphrase<input class="in" id="rp-new" type="password" autocomplete="new-password" spellcheck="false" minlength="12"></label>
        <label class="rp-f" for="rp-again">New passphrase again<input class="in" id="rp-again" type="password" autocomplete="new-password" spellcheck="false" minlength="12"></label>
        <p class="dnote">12 or more characters.</p>
        <div class="rp-act"><button type="button" class="dbtn primary" data-remote="setpass">Set passphrase</button></div></div>`;
  } else {
    pass = `<p class="dnote">No passphrase is set yet. Set the first one on the computer that runs the dashboard. After that, you can raise the link here with it.</p>`;
  }
  const passNote = `<p class="dnote rp-guard">Never give this passphrase to your agent.${set && M.host === "remote" ? " If you did not set it, clear it on the computer that runs the dashboard." : ""}</p>`;

  // local-only sections: the sessions count and the ending of them
  const sessions = M.host === "local" ? `<section class="rp-sec"><h4>Signed-in browsers</h4>
      <p class="dnote"><span id="rp-sess"></span></p>
      <div class="rp-act"><button type="button" class="dbtn danger" data-remote="end">End all sessions</button>
        <span class="dnote">Every signed-in browser is signed out at once.</span></div></section>` : "";

  const note = M.note ? `<p class="cxsay warn">${esc(M.note)}</p>` : "";
  const rights = M.host === "local" && M.rightsNote ? `<p class="cxsay warn">${esc(M.rightsNote)}</p>` : "";

  return `<div class="cxwrap rp-wrap" data-remote="bg"><div class="cx rp" role="dialog" aria-modal="true" aria-labelledby="rp-t">
    <div class="cxhead"><h3 id="rp-t">Remote access</h3>
      <button type="button" class="iconbtn" data-remote="close" aria-label="Close">✕</button>
      <p class="dnote" id="rp-status"></p></div>
    <div class="rp-body">
      <section class="rp-sec"><h4>What the link may do</h4>
        ${note}${rights}
        <div class="rp-levels" role="group" aria-label="Choose what the link may do">${opts}</div>
        ${risk}
        <div id="rp-actwrap">${action}</div></section>
      ${unlock}
      <section class="rp-sec"><h4>Passphrase</h4>${pass}${passNote}</section>
      ${sessions}
    </div>
    <div class="cxfoot"><span class="msg" id="rp-msg" role="status" aria-live="polite"></span>
      <span class="right"><button type="button" class="dbtn" data-remote="close">Close</button></span></div>
  </div></div>`;
}
/* An ISO time as a short, local, plain line. Falls back to the raw text, escaped. */
function when(iso){
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso);
  const M = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const p = n => String(n).padStart(2, "0");
  return `${M[d.getMonth()]} ${d.getDate()}, ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export function paintRemotePanel(){
  const host = $("#rpanel");
  if (!host) return;
  if (!RP.open){ if (host._h !== "") { host.innerHTML = ""; host._h = ""; } return; }
  const M = model();
  if (!M){ closeRemotePanel(); return; }
  const sig = panelHTML(M);
  const active = document.activeElement;
  const typing = active && host.contains(active) && active.tagName === "INPUT";
  const wasClosed = !host._h;
  if (host._h !== sig && !typing){
    host.innerHTML = sig; host._h = sig;
    if (wasClosed) focusInto(host);
  }
  refreshLive(host, M);
}
/* The parts that move on their own every poll or every second: the summary line, the live
   count of signed-in browsers, and the message with its 429 countdown. No input is ever touched
   here, so a half-typed passphrase and the caret survive. */
function refreshLive(host, M){
  const status = host.querySelector("#rp-status");
  if (status){
    const force = (M.forceSays || "").replace(/^Remote:\s*/, "");
    const ceil = (M.ceilingSays || "").replace(/^Remote:\s*/, "");
    const txt = M.host === "remote"
      ? `This browser: ${force}. The link allows up to ${ceil}.`
      : `In force: ${force}.`;
    if (status.textContent !== txt) status.textContent = txt;
  }
  const sess = host.querySelector("#rp-sess");
  if (sess){
    const txt = `${M.openSessions} ${M.openSessions === 1 ? "browser" : "browsers"} signed in, ${M.unlockedSessions} unlocked.`;
    if (sess.textContent !== txt) sess.textContent = txt;
  }
  writeMsg(host);
}
/* Pure: the message node's markup for the panel state now. While a 429 wait is live it shows the
   countdown; the server's own error text is shown exactly as given, only escaped. */
export function msgHTML(now){
  now = now || Date.now();
  let text = RP.msg, cls = RP.msgCls;
  if (RP.waitUntil > now){
    const secs = Math.ceil((RP.waitUntil - now) / 1000);
    text = `Too many tries. Try again in ${secs} second${secs === 1 ? "" : "s"}.`;
    cls = "bad";
  }
  return text ? `<span class="${cls === "bad" ? "bad" : cls === "ok" ? "ok" : ""}">${esc(text)}</span>` : "";
}
function writeMsg(host){
  if (!host) return;
  const el = host.querySelector("#rp-msg");
  if (!el) return;
  if (RP.waitUntil && RP.waitUntil <= Date.now()){   // the wait ran out: drop a stale wait line
    RP.waitUntil = 0; if (RP.msgCls === "bad" && /Try again/.test(RP.msg)){ RP.msg = ""; RP.msgCls = ""; }
  }
  const html = msgHTML();
  if (el._h !== html){ el.innerHTML = html; el._h = html; }
}
function focusInto(host){
  const first = host.querySelector("input, button[data-remote=lvl], .dbtn, .iconbtn");
  if (first && first.focus) try { first.focus(); } catch (e){ /* ignore */ }
}

/* ── actions ─────────────────────────────────────────────────────── */
function say(text, cls){ RP.msg = text || ""; RP.msgCls = cls || ""; RP.waitUntil = 0; writeMsg($("#rpanel")); }
function onErr(e){
  const w = e && e.data && e.data.wait_seconds;
  if (w){ RP.waitUntil = Date.now() + w * 1000; writeMsg($("#rpanel")); return; }
  say(e && e.message ? e.message : "That did not work.", "bad");
}
async function run(fn){
  if (RP.busy) return;
  RP.busy = true;
  // clear on every answer, a refusal too: a wrong passphrase must not stay in the page
  try { await fn(); } catch (e){ onErr(e); } finally { RP.busy = false; clearFields(); }
  await loadState();
  paintRemotePanel();
}
function field(id){ const el = document.getElementById(id); return el ? el.value : ""; }

function doLower(l){ run(async () => { await rpost("/api/remote/lower", {level: l}); RP.target = l; say("Lowered.", "ok"); }); }
function doRaise(l){
  const pass = field("rp-raise-pass");
  run(async () => { await rpost("/api/remote/raise", {level: l, passphrase: pass}); say(`Raised to ${WORD[l].toLowerCase()}.`, "ok"); });
}
function doUnlock(){
  const pass = field("rp-unlock-pass");
  run(async () => { await rpost("/api/remote/unlock", {passphrase: pass}); say("Unlocked. Full actions are on in this browser.", "ok"); });
}
function doSetPass(){
  const body = {new: field("rp-new"), again: field("rp-again")};
  run(async () => { await rpost("/api/remote/passphrase", body); RP.changePass = false; say("Passphrase set.", "ok"); });
}
function doChangePass(){
  const body = {new: field("rp-new"), again: field("rp-again"), old: field("rp-old")};
  run(async () => { await rpost("/api/remote/passphrase", body); RP.changePass = false; say("Passphrase changed. Other unlocked browsers are locked again.", "ok"); });
}
function doClearPass(){
  run(async () => { const j = await rpost("/api/remote/clear-passphrase", {}); const n = j.ended_sessions || 0; RP.changePass = false; RP.target = "read"; say(`Passphrase cleared. The link is read only, and ${n} ${n === 1 ? "browser was" : "browsers were"} signed out.`, "ok"); });
}
function doEnd(){
  if (!RP.open) openRemotePanel();   // pressed on the banner: the answer needs a place to show
  run(async () => { const j = await rpost("/api/remote/end-sessions", {}); const n = j.ended_sessions || 0; say(`${n} ${n === 1 ? "browser was" : "browsers were"} signed out.`, "ok"); });
}

/* one confirm step before raising to full or keys, and before ending every session */
function confirmRaise(l){
  askConfirm({title: l === "keys" ? "Allow full control and keys?" : "Allow full control?",
    danger: true, ok: l === "keys" ? "Allow keys" : "Allow full control", cancel: "Cancel",
    body: `<p>${esc(RP.host === "remote"
      ? "This browser will be able to " + (l === "keys" ? "do everything over the link, keys included." : "do everything over the link except enter keys.")
      : "Any browser with the passphrase will be able to " + (l === "keys" ? "do everything over the link, keys included." : "do everything over the link except enter keys."))}</p>
      <p class="dnote">You can lower it again at any time, which needs no passphrase.</p>`,
    onOk: () => doRaise(l)});
}
function confirmClearPass(){
  askConfirm({title: "Clear the passphrase?", danger: true, ok: "Clear passphrase", cancel: "Cancel",
    body: `<p>The link goes back to read only with keys off, and every signed-in browser is signed out. You can set a new passphrase here afterwards.</p>`,
    onOk: () => doClearPass()});
}
function confirmEnd(){
  askConfirm({title: "End all sessions?", danger: true, ok: "End all sessions", cancel: "Cancel",
    body: `<p>Every signed-in browser is signed out at once and must enter the access code again. The link stays on.</p>`,
    onOk: () => doEnd()});
}

/* ── wiring ──────────────────────────────────────────────────────── */
if (typeof document !== "undefined"){
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-remote]");
    if (!t) return;
    const a = t.dataset.remote;
    if (a === "logout") return;   // owned by app.js
    if (a === "manage"){ e.preventDefault(); openRemotePanel(); return; }
    if (a === "end"){ confirmEnd(); return; }   // on the banner too, with the panel closed
    if (!RP.open) return;         // the rest act only inside an open panel
    if (a === "bg"){ if (e.target === t) closeRemotePanel(); return; }
    if (a === "close"){ closeRemotePanel(); return; }
    if (a === "lvl"){ RP.target = t.dataset.l; say("", ""); paintRemotePanel(); return; }
    if (a === "lower"){ doLower(t.dataset.l); return; }
    if (a === "raise"){ const l = t.dataset.l; if (t.dataset.confirm) confirmRaise(l); else doRaise(l); return; }
    if (a === "unlock"){ doUnlock(); return; }
    if (a === "setpass"){ doSetPass(); return; }
    if (a === "clearpass"){ confirmClearPass(); return; }
    if (a === "changepass"){ RP.changePass = true; say("", ""); paintRemotePanel(); return; }
    if (a === "changepass-cancel"){ RP.changePass = false; clearFields(); say("", ""); paintRemotePanel(); return; }
    if (a === "changepass-save"){ doChangePass(); return; }
  });
  // Enter in a field presses the button that belongs to it.
  document.addEventListener("keydown", e => {
    if (e.key !== "Enter" || !RP.open || !e.target.closest) return;
    const input = e.target.closest("#rpanel input");
    if (!input) return;
    const box = input.closest(".rp-form") || input.closest(".rp-act");
    const go = box && box.querySelector("button.primary");
    if (go){ e.preventDefault(); go.click(); }
  });
  // Escape closes the panel, unless a confirm dialog is open over it (that owns Escape first).
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !RP.open) return;
    if (document.querySelector("#modal .dialog")) return;
    closeRemotePanel();
  });
  // A light focus trap: Tab stays inside the open panel.
  document.addEventListener("keydown", e => {
    if (e.key !== "Tab" || !RP.open) return;
    const host = $("#rpanel"); if (!host) return;
    const f = [...host.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),[tabindex]:not([tabindex="-1"])')].filter(el => el.offsetParent !== null);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first){ e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last){ e.preventDefault(); first.focus(); }
  });
  // the 429 countdown ticks once a second; it only ever writes the message node
  setInterval(() => { if (RP.open && RP.waitUntil) writeMsg($("#rpanel")); }, 1000);
}
