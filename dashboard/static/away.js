/** Away alerts: the card on the Connections page and its "Add" dialog (dashboard/alerts.py).
 *
 * An address or a bot token is a secret. It is typed only here, sent once to the server, kept in
 * this page's memory only until it is saved, and never shown back: the server answers with a
 * masked form (the host and the last 4 characters). Everything the server sends is escaped. */
import {$, esc, friendlyError, setHTML} from "./util.js";
import {post} from "./app.js";
import {S, fmtFeedTime, itip} from "./state.js";

const SERVICES = [["slack", "Slack"], ["discord", "Discord"], ["telegram", "Telegram"], ["ntfy", "ntfy"], ["json", "Webhook"]];
const LEVELS = [["urgent", "Urgent", "No stop at the venue · a close failed · an order's result unknown · loss limit reached · kill switch · a venue or the engine not answering"],
                ["decisions", "Decisions", "An approval waiting, with its expiry · a news check waiting for you"],
                ["trades", "Trades", "Opened · closed, with the result in R"],
                ["daily", "Daily", "One summary a day, at a time you set"]];
const DEFAULTS = {urgent: true, decisions: true, trades: false, daily: false};
const HELP = {
  slack: ["Webhook address", "https://hooks.slack.com/services/…", "Slack: Apps · Incoming Webhooks · Add to a channel."],
  discord: ["Webhook address", "https://discord.com/api/webhooks/…", "Discord: channel settings · Integrations · Webhooks."],
  ntfy: ["Topic address", "https://ntfy.sh/your-long-random-topic", "Anyone who knows the topic can read it: pick a long random one."],
  json: ["Webhook address", "https://…", "A POST of plain JSON: level, kind, title, text, at."],
};
export const AW = {open: null, form: null, busy: {}, msg: {}, err: "", saving: false, daily: null};

function status(){ return (S.data && S.data.trading && S.data.trading.alerts) || null; }
function keep(res){ if (res && res.channels && S.data && S.data.trading) S.data.trading.alerts = res; }
const t = ts => ts ? esc(fmtFeedTime(ts * 1000)) : "never";
const kv = (k, v, cls) => `<div class="pl-kv"><span class="pl-k">${k}</span><span class="pl-v ${cls || ""}">${v}</span></div>`;

function chanHTML(c){
  const busy = AW.busy[c.name], m = AW.msg[c.name];
  const state = !c.on ? ["", "Off"] : c.failing ? ["bad", "Failing"] : c.last_sent ? ["good", "Sending"] : ["", "Not sent yet"];
  const lv = LEVELS.map(([k, label, tip]) => `<button type="button" data-aw="level" data-name="${esc(c.name)}" data-k="${k}" aria-pressed="${!!(c.levels || {})[k]}" title="${esc(tip)}">${label}</button>`).join("");
  return `<div class="prow aw-row${c.on ? "" : " off"}">
    <div class="prow-head"><button type="button" class="pswitch" role="switch" aria-label="Send to ${esc(c.name)}" aria-checked="${!!c.on}" data-aw="onoff" data-name="${esc(c.name)}"><span class="psw-dot"></span></button>
      <span class="prow-t aw-t"><b>${esc(c.name)}</b></span>
      <span class="dtag ${state[0]}">${state[1]}</span></div>
    <div class="prow-body">
      <div class="pl-kvs aw-kvs">${kv("Service", esc(c.service_name || c.service))}${kv("Address", esc(c.masked || "hidden"))}${kv("Last sent", t(c.last_sent))}
        ${kv("Last failure", c.last_failure ? `${t(c.last_failure_at)} · ${esc(c.last_failure)}` : "none", c.failing ? "down" : "")}
        ${c.queued ? kv("Waiting", String(c.queued)) : ""}${c.dropped_late ? kv("Dropped late", String(c.dropped_late)) : ""}</div>
      <div class="aw-lv"><span class="seg" role="group" aria-label="What ${esc(c.name)} gets">${lv}</span>
        <span class="aw-flag">${c.amounts ? "Amounts on" : "No amounts"}${c.local_ok ? " · own network" : ""}</span></div>
      <div class="vc-acts"><button class="dbtn" data-aw="test" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "test" ? "Sending…" : "Send test"}</button>
        <button class="dbtn danger" data-aw="remove" data-name="${esc(c.name)}" ${busy ? "disabled" : ""}>${busy === "remove" ? "Removing…" : "Remove"}</button></div>
      ${m ? `<span class="msg ${m.ok ? "up" : "down"}" role="status">${esc(m.text)}</span>` : ""}
    </div></div>`;
}
function pingHTML(p){
  const tip = "An outside monitor (a cron or heartbeat check) is called every few minutes, only while the engine really finishes its rounds. When this computer sleeps or the engine hangs, the calls stop and that service warns you.";
  if (!p) return `<div class="prow off aw-row"><div class="prow-head"><span class="prow-t">Still-alive ping${itip(tip)}</span>
      <button class="dbtn" data-aw="ping-add">Set</button></div>
      <div class="prow-body"><span class="pf-off">Off. Nothing tells you if this computer sleeps.</span></div></div>`;
  const held = p.held_since, bad = p.last_failure && (!p.last_sent || p.last_failure_at > p.last_sent);
  const state = held ? ["bad", "Held: engine stuck"] : bad ? ["bad", "Failing"] : p.last_sent ? ["good", "Calling"] : ["", "Not called yet"];
  return `<div class="prow aw-row"><div class="prow-head"><span class="prow-t">Still-alive ping${itip(tip)}</span><span class="dtag ${state[0]}">${state[1]}</span></div>
    <div class="prow-body"><div class="pl-kvs aw-kvs">${kv("Address", esc(p.masked || "hidden"))}${kv("Every", `${esc(String(p.every_minutes))} min`)}
      ${kv("Last call", t(p.last_sent))}${kv("Last failure", p.last_failure ? `${t(p.last_failure_at)} · ${esc(p.last_failure)}` : "none", bad ? "down" : "")}
      ${held ? kv("Held since", t(held), "down") : ""}</div>
      <div class="vc-acts"><button class="dbtn danger" data-aw="ping-remove" ${AW.busy._ping ? "disabled" : ""}>${AW.busy._ping ? "Removing…" : "Remove"}</button></div></div></div>`;
}
export function awayCardHTML(a){
  a = a || {channels: [], ping: null, daily_at: "20:00"};
  const cs = a.channels || [], n = cs.length;
  const failing = cs.filter(c => c.on && c.failing).length;
  const note = n ? `${n} channel${n === 1 ? "" : "s"}${failing ? ` · <span class="down">${failing} failing</span>` : ""}` : "off · nothing is sent";
  const tip = "Sent from this computer while the dashboard runs.\nNo keys, account numbers or order ids.\nNo money amounts unless you switch them on.\nNo links: a message cannot act on trading.";
  const daily = AW.daily != null ? AW.daily : (a.daily_at || "20:00");
  const body = n ? `<div class="prows">${cs.map(chanHTML).join("")}${pingHTML(a.ping)}
      <div class="aw-daily"><label for="aw-daily">Daily summary at</label><input class="pf-num aw-time" id="aw-daily" data-awd="1" type="time" value="${esc(daily)}">
        <span class="pf-off">this computer's time</span><button class="dbtn pf-save" data-aw="daily" ${daily === a.daily_at ? "disabled" : ""}>Save</button></div></div>`
    : `<div class="dbody aw-empty"><p class="dnote">No channel yet. With none, nothing is sent and nothing runs.</p>
        <p class="dnote">Pick a service you already use: Slack, Discord, Telegram, ntfy or any webhook.</p></div>
       <div class="prows">${pingHTML(a.ping)}</div>`;
  return `<div class="dcard" id="away-card"><div class="dhead"><h2>Away alerts${itip(tip)}</h2><span class="dnote">${note}</span>
      <button class="dbtn" data-aw="add">Add</button></div>${body}${AW.err ? `<p class="pf-err aw-err" role="alert">${esc(AW.err)}</p>` : ""}</div>`;
}

function modalHTML(){
  const f = AW.form, ping = AW.open === "ping";
  const q = (title, inner, help) => `<section class="cxq"><h4>${title}</h4>${help ? `<p class="help">${help}</p>` : ""}${inner}</section>`;
  const local = `<div class="cxrow"><label for="aw-local" style="order:2"><input id="aw-local" data-awf="allow_local" type="checkbox"${f.allow_local ? " checked" : ""} style="width:auto;margin-right:.5em"> My own receiver on my network</label></div>
    ${f.allow_local ? `<p class="cxsay warn">This lets it reach addresses inside your network. Tick it only for a receiver you run yourself.</p>` : ""}`;
  const secretRow = (id, ff, label, ph) => `<div class="cxrow"><label for="${id}">${label}</label><input class="in" id="${id}" data-awf="${ff}" type="password" placeholder="${esc(ph)}" autocomplete="off" spellcheck="false"></div>`;
  let body;
  if (ping){
    body = q("Monitor address", secretRow("aw-url", "url", "Address", "https://hc-ping.com/…"),
      "From a cron or heartbeat monitor you already use. Set its period to 5 minutes plus some grace.") + q("Network", local);
  } else {
    const h = HELP[f.service];
    const secret = f.service === "telegram"
      ? secretRow("aw-token", "token", "Bot token", "123456:ABC…") + secretRow("aw-chat", "chat_id", "Chat id", "a number, or @channel")
      : secretRow("aw-url", "url", h[0], h[1]);
    const lv = LEVELS.map(([k, label, tip]) => `<div class="cxrow"><label for="aw-l-${k}" style="order:2"><input id="aw-l-${k}" data-awf="lv.${k}" type="checkbox"${f.levels[k] ? " checked" : ""} style="width:auto;margin-right:.5em"> <b>${label}</b> <span class="aw-lvh">${esc(tip)}</span></label></div>`).join("");
    body = q("Service", `<span class="seg aw-svc" role="group" aria-label="Service">${SERVICES.map(([k, l]) => `<button type="button" data-aw="svc" data-k="${k}" aria-pressed="${f.service === k}">${l}</button>`).join("")}</span>`)
      + q("Name", `<div class="cxrow"><label for="aw-name">Call it</label><input class="in" id="aw-name" data-awf="name" maxlength="32" placeholder="phone" autocomplete="off" spellcheck="false" style="max-width:220px"></div>`)
      + q("Where it goes", secret, f.service === "telegram" ? "Make a bot with @BotFather, send it one message, then use your chat id." : esc(h[2]))
      + q("What to send", lv + `<div class="cxrow"><label for="aw-amt" style="order:2"><input id="aw-amt" data-awf="amounts" type="checkbox"${f.amounts ? " checked" : ""} style="width:auto;margin-right:.5em"> Include money amounts (P&amp;L in USD)</label></div>`,
        "Money amounts are off by default: a result comes in R, with the market.")
      + q("Network", local);
  }
  return `<div class="cxwrap" data-aw="bg"><div class="cx" role="dialog" aria-modal="true" aria-labelledby="aw-t">
    <div class="cxhead"><h3 id="aw-t">${ping ? "Still-alive ping" : "Add an away alert"}</h3>
      <span class="dnote">Kept in ${esc((S.data && S.data.trading && S.data.trading.keys_stored_in) || "a private store")}. Shown back masked. Your agent never sees it.</span>
      <button class="iconbtn" data-aw="close" aria-label="Close">×</button></div>
    ${body}
    <div class="cxfoot"><span class="msg">${AW.err ? `<span class="bad">${esc(AW.err)}</span>` : "HTTPS only. Nothing is sent until you save."}</span>
      <span class="right"><button class="dbtn" data-aw="close">Cancel</button><button class="dbtn primary" data-aw="save" ${AW.saving ? "disabled" : ""}>${AW.saving ? "Checking…" : "Save"}</button></span></div>
  </div></div>`;
}

export function paintAway(){
  const el = document.getElementById("tr-away");
  if (el) setHTML(el, awayCardHTML(status()));
  const m = $("#awmodal"); if (!m) return;
  const fresh = setHTML(m, AW.open ? modalHTML() : "");
  if (AW.open){
    document.body.classList.add("cx-open");
    m.querySelectorAll("[data-awf]").forEach(i => {   // the typed values live in AW.form, never in the HTML
      const k = i.dataset.awf; if (i.type === "checkbox") return;
      const v = String(AW.form[k] ?? ""); if (i.value !== v) i.value = v;
    });
    if (fresh){ const first = m.querySelector("[data-awf=name], [data-awf=url]"); if (first) first.focus(); }
  } else if (!($("#cxmodal") || {}).innerHTML) document.body.classList.remove("cx-open");
}
function openForm(kind){
  AW.open = kind; AW.err = ""; AW.saving = false;
  AW.form = {service: "slack", name: "", url: "", token: "", chat_id: "", amounts: false, allow_local: false, levels: {...DEFAULTS}};
  paintAway();
}
function closeForm(){ AW.open = null; AW.form = null; AW.err = ""; paintAway(); }
async function act(name, busy, path, body, okText){
  AW.busy[name] = busy; AW.msg[name] = null; AW.err = ""; paintAway();
  try {
    const res = await post(path, body); keep(res);
    if (res.tests){ const r = res.tests[0] || {}; AW.msg[name] = {ok: !!r.sent, text: r.says || ""}; }
    else if (okText) AW.msg[name] = {ok: true, text: okText};
  } catch (e){ if (busy === "remove" || name === "_ping") AW.err = friendlyError(e.message); else AW.msg[name] = {ok: false, text: e.message}; }
  finally { AW.busy[name] = null; paintAway(); }
}
async function save(){
  const f = AW.form; if (!f) return;
  AW.saving = true; AW.err = ""; paintAway();
  try {
    const body = AW.open === "ping" ? {url: f.url, allow_local: !!f.allow_local}
      : {name: f.name.trim(), service: f.service, levels: f.levels, amounts: !!f.amounts, allow_local: !!f.allow_local,
         ...(f.service === "telegram" ? {token: f.token.trim(), chat_id: f.chat_id.trim()} : {url: f.url.trim()})};
    const res = await post(AW.open === "ping" ? "/api/alerts/ping" : "/api/alerts/add", body);
    keep(res); AW.form = null; AW.open = null;   // the typed secret is dropped from memory here
  } catch (e){ AW.err = e.message; }
  finally { AW.saving = false; paintAway(); }
}
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-aw]"); if (!b) return;
  const a = b.dataset.aw, n = b.dataset.name;
  if (a === "bg" && e.target !== b) return;
  if (a === "add") openForm("channel");
  else if (a === "ping-add") openForm("ping");
  else if (a === "close" || a === "bg") closeForm();
  else if (a === "svc"){ AW.form.service = b.dataset.k; AW.form.url = ""; AW.form.token = ""; AW.form.chat_id = ""; AW.err = ""; paintAway(); }
  else if (a === "save") save();
  else if (a === "test") act(n, "test", "/api/alerts/test", {name: n});
  else if (a === "remove") act(n, "remove", "/api/alerts/remove", {name: n});
  else if (a === "onoff") act(n, "set", "/api/alerts/set", {name: n, on: b.getAttribute("aria-checked") !== "true"});
  else if (a === "level") act(n, "set", "/api/alerts/set", {name: n, levels: {[b.dataset.k]: b.getAttribute("aria-pressed") !== "true"}});
  else if (a === "ping-remove") act("_ping", "remove", "/api/alerts/ping", {remove: true});
  else if (a === "daily"){ const v = AW.daily; act("_daily", "set", "/api/alerts/daily", {at: v}).then(() => { AW.daily = null; paintAway(); }); }
});
document.addEventListener("input", e => {
  const i = e.target;
  if (i.dataset && i.dataset.awd){ AW.daily = i.value; const s = document.querySelector("[data-aw=daily]"); if (s) s.disabled = !i.value || i.value === (status() || {}).daily_at; return; }
  if (!(i.dataset && i.dataset.awf && AW.form)) return;
  const k = i.dataset.awf;
  if (k.startsWith("lv.")) AW.form.levels[k.slice(3)] = i.checked;
  else if (i.type === "checkbox"){ AW.form[k] = i.checked; if (k === "allow_local") paintAway(); }
  else AW.form[k] = i.value;
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && AW.open) closeForm(); });
