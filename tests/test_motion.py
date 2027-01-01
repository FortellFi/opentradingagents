"""The live-motion layer (dashboard/static/motion.js), run in node against a tiny DOM shim.

Like the other page tests, this runs the shipped module (imports/exports stripped by the same
`module()` helper) rather than a copy, so a change to motion.js that breaks a rule fails here.
The shim is only as big as the selectors and DOM calls motion.js actually uses; time and the
animation-frame/timeout queues are driven by hand so a count can be observed frame by frame.
"""
import json
import shutil
import subprocess

import pytest

from test_desk_render import STATIC, module

DASHBOARD_HTML = STATIC.parent / "dashboard.html"


# ── 19. the tint / enter / accent keyframes end on the element's own style ─────────
def test_keyframes_do_not_wipe_the_elements_own_style():
    css = DASHBOARD_HTML.read_text()
    block = css[css.index("live motion (motion.js)"):css.index("the live end of the account curve")]
    # the meaning-tint and card-accent keyframes must not have a 100% step that forces the
    # background/box-shadow to transparent: that would wipe a selected row or a card's own fill
    # before snapping back. Each keyframe set ends on the element's resting style instead.
    assert "background:transparent}" not in block
    assert "box-shadow:inset 0 0 0 1px transparent" not in block
    # and the colour-tint keyframes carry no empty 100% step
    assert "100%{}" not in block

pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node runs the page's motion module")

# ── a minimal DOM + environment, enough for motion.js ────────────────────────────
SHIM = r"""
let NOW = 0;                       // the fake clock, in ms
const rafQ = [], timeoutQ = [];
globalThis.performance = {now: () => NOW};
globalThis.requestAnimationFrame = fn => { rafQ.push(fn); return rafQ.length; };
globalThis.cancelAnimationFrame = () => {};
globalThis.setTimeout = (fn, ms) => { timeoutQ.push({fn, at: NOW + (ms || 0)}); return timeoutQ.length; };
function flushRaf(){ const q = rafQ.splice(0); q.forEach(fn => fn(NOW)); }
function flushTimers(){ for (let i = timeoutQ.length - 1; i >= 0; i--){ if (timeoutQ[i].at <= NOW){ const t = timeoutQ.splice(i, 1)[0]; t.fn(); } } }
let STORE = {};
globalThis.localStorage = {getItem: k => (k in STORE ? STORE[k] : null), setItem: (k, v) => { STORE[k] = String(v); }, removeItem: k => { delete STORE[k]; }};
let REDUCED = false;
globalThis.matchMedia = q => ({matches: /reduce/.test(q) ? REDUCED : false});
globalThis.CSS = {escape: s => String(s).replace(/["\\\]]/g, "\\$&")};

// ---- element + tiny selector engine ----
let UID = 0;
class El {
  constructor(tag){ this.tag = String(tag || "div").toLowerCase(); this.uid = ++UID; this.className = ""; this.children = [];
    this.parentElement = null; this.attrs = {}; this._text = ""; this.style = {}; this.isConnected = true;
    this.classList = {
      add: (...c) => { const s = new Set(this.className.split(/\s+/).filter(Boolean)); c.forEach(x => s.add(x)); this.className = [...s].join(" "); },
      remove: (...c) => { const s = new Set(this.className.split(/\s+/).filter(Boolean)); c.forEach(x => s.delete(x)); this.className = [...s].join(" "); },
      contains: c => this.className.split(/\s+/).includes(c),
    };
    this.dataset = new Proxy({}, {
      get: (_, k) => this.attrs["data-" + camel2dash(k)],
      set: (_, k, v) => { this.attrs["data-" + camel2dash(k)] = String(v); return true; },
    });
  }
  get textContent(){ return this.children.length ? this.children.map(c => c.textContent).join("") : this._text; }
  set textContent(v){ this.children = []; this._text = String(v); }
  get outerHTML(){ return "<" + this.tag + ">"; }
  setAttribute(k, v){ this.attrs[k] = String(v); }
  getAttribute(k){ return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k){ return k in this.attrs; }
  removeAttribute(k){ delete this.attrs[k]; }
  get previousElementSibling(){ if (!this.parentElement) return null; const i = this.parentElement.children.indexOf(this); return i > 0 ? this.parentElement.children[i - 1] : null; }
  append(c){ c.parentElement = this; this.children.push(c); return c; }
  appendChild(c){ return this.append(c); }
  removeChild(c){ const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); c.parentElement = null; c.isConnected = false; return c; }
  remove(){ if (this.parentElement) this.parentElement.removeChild(this); }
  cloneNode(){ const n = new El(this.tag); n.className = this.className; n.attrs = {...this.attrs}; n._text = this._text;
    n.children = this.children.map(c => { const cc = c.cloneNode(true); cc.parentElement = n; return cc; }); return n; }
  getBoundingClientRect(){ return this._rect || {top: 0, left: 0, width: 100, height: 20}; }
  get offsetTop(){ return this._otop !== undefined ? this._otop : (this._rect ? this._rect.top : 0); }
  matches(sel){ if (sel === ":hover") return false; return matchCompound(this, parseCompound(sel.split(/[ >]/).pop())); }
  closest(sel){ let n = this; const parts = sel.split(",").map(s => parseCompound(s.trim())); while (n){ if (parts.some(p => matchCompound(n, p))) return n; n = n.parentElement; } return null; }
  querySelector(sel){ return this.querySelectorAll(sel)[0] || null; }
  querySelectorAll(sel){ const out = []; sel.split(",").forEach(s => collect(this, s.trim(), out)); return [...new Set(out)]; }
  get firstElementChild(){ return this.children[0] || null; }
}
function camel2dash(k){ return String(k).replace(/[A-Z]/g, m => "-" + m.toLowerCase()); }
function parseCompound(s){
  s = s.trim(); const m = {tag: null, id: null, cls: [], attrs: [], hover: false};
  if (s.includes(":hover")){ m.hover = true; s = s.replace(":hover", ""); }
  const re = /([#.]?[\w-]+)|\[([^\]]+)\]/g; let x;
  while ((x = re.exec(s))){
    if (x[2]){ const a = x[2].match(/^([\w-]+)(?:=["']?([^"']*)["']?)?$/); m.attrs.push([a[1], a[2] === undefined ? null : a[2]]); }
    else { const t = x[1]; if (t[0] === "#") m.id = t.slice(1); else if (t[0] === ".") m.cls.push(t.slice(1)); else m.tag = t.toLowerCase(); }
  }
  return m;
}
function matchCompound(el, m){
  if (!el || el.uid === undefined) return false;
  if (m.hover) return false;
  if (m.tag && el.tag !== m.tag) return false;
  if (m.id && el.attrs.id !== m.id) return false;
  for (const c of m.cls) if (!el.classList.contains(c)) return false;
  for (const [k, v] of m.attrs){ if (!(k in el.attrs)) return false; if (v !== null && el.attrs[k] !== v) return false; }
  return true;
}
function splitSteps(sel){
  // split on combinators (space / >) but NOT inside [ ... ] (an attribute value may hold a space)
  const steps = []; let cur = "", depth = 0;
  for (let i = 0; i < sel.length; i++){ const ch = sel[i];
    if (ch === "[") depth++; else if (ch === "]") depth--;
    if (depth === 0 && ch === ">"){ if (cur.trim()) steps.push(cur.trim()); steps.push(">"); cur = ""; continue; }
    if (depth === 0 && /\s/.test(ch)){ if (cur.trim()) steps.push(cur.trim()); cur = ""; continue; }
    cur += ch;
  }
  if (cur.trim()) steps.push(cur.trim());
  // re-attach a lone ">" to the following step so a child combinator stays with its compound
  const out = []; for (let i = 0; i < steps.length; i++){ if (steps[i] === ">"){ out.push(">" + (steps[++i] || "")); } else out.push(steps[i]); }
  return out;
}
function collect(root, sel, out){
  // support descendant (space) and child (>) combinators, left to right
  const steps = splitSteps(sel);
  let frontier = [root];
  for (let i = 0; i < steps.length; i++){
    const child = steps[i][0] === ">"; const comp = parseCompound(child ? steps[i].slice(1) : steps[i]);
    const next = [];
    frontier.forEach(node => {
      const pool = child ? node.children : descendants(node);
      pool.forEach(e => { if (matchCompound(e, comp) && !next.includes(e)) next.push(e); });
    });
    frontier = next;
  }
  frontier.forEach(e => { if (e !== root) out.push(e); });
}
function descendants(node){ const out = []; (function walk(n){ n.children.forEach(c => { out.push(c); walk(c); }); })(node); return out; }

function mk(tag, props){ const e = new El(tag); Object.assign(e, props || {}); if (props && props.className) e.className = props.className;
  if (props && props.text) e._text = props.text; if (props && props.attrs) e.attrs = {...props.attrs}; return e; }

const documentEl = new El("html"); const body = new El("body"); documentEl.append(body);
globalThis.document = {
  hidden: false, body, documentElement: documentEl,
  createElement: t => new El(t),
  querySelector: sel => body.querySelector(sel) || (sel === "#conn" ? conn : null),
  querySelectorAll: sel => body.querySelectorAll(sel),
  getElementById: id => body.querySelectorAll("#" + id)[0] || null,
  addEventListener: () => {},
};
// a connection pill so liveNow() can read a live/stale state
const conn = mk("div"); conn.attrs.id = "conn"; conn.setAttribute("data-s", "live"); body.append(conn);
document.querySelector = sel => (sel === "#conn" ? conn : body.querySelector(sel));
function setLive(s){ conn.setAttribute("data-s", s); }
function setClock(t){ NOW = t; }
function tab(hidden){ document.hidden = hidden; }
function setReduced(v){ REDUCED = v; }
function setSwitch(v){ if (v === null) delete STORE["opentradingagents-motion"]; else STORE["opentradingagents-motion"] = v; }
"""


def harness(body_js: str) -> str:
    src = module("motion")
    return SHIM + "\n" + src + "\n" + body_js


def run(body_js: str, tmp_path) -> dict:
    f = tmp_path / "m.js"
    f.write_text(harness(body_js))
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"motion harness crashed:\n{r.stderr}"
    return json.loads(r.stdout)


# builders used by several tests: a hero account card with one money number, and a keyed list
HERO = """
function hero(label, valueText){
  const h = mk("div", {className: "d3-hero"});
  const ttl = mk("span", {className: "d3-herottl", text: "Demo"}); h.append(ttl);
  const n = mk("div", {className: "d3-n"}); h.append(n);
  const k = mk("span", {className: "k", text: label}); n.append(k);
  const v = mk("span", {className: "v"}); v.textContent = valueText; n.append(v);
  return {h, v};
}
function paintHero(label, valueText){ body.children = [conn]; const {h, v} = hero(label, valueText); body.append(h); return v; }
function feedRow(container, sig, cls){ const r = mk("div", {className: "frow " + (cls || "")}); r.setAttribute("data-sig", sig);
  r._rect = {top: 0, left: 0, width: 100, height: 20}; container.append(r); return r; }
"""


# ── 1. a count ends on the exact text the page would show ────────────────────────
def test_count_ends_on_exact_text(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false);
    document.body.setAttribute("data-page", "overview");
    let v = paintHero("Account value", "$100.00"); scanNumbers(body, false, true);   // first: snapshot only
    // second paint with a changed value starts a count
    v = paintHero("Account value", "$123.45");
    document.body.setAttribute("data-page", "overview");
    // emulate afterPaint's non-quiet scan directly
    scanNumbers(body, false, true);
    setClock(50);  stepNumbers(50);  out.mid = document.querySelector('.d3-hero .v').textContent;
    setClock(1000); stepNumbers(1000); out.end = document.querySelector('.d3-hero .v').textContent;
    out.counts = __motion.M.counts.size;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["mid"] != "$123.45"          # mid-count it is between, not the final string
    assert out["mid"].startswith("$10") or out["mid"].startswith("$11")
    assert out["end"] == "$123.45"          # lands on the exact page string
    assert out["counts"] == 0               # finished and cleaned up


# ── 2. a redraw mid-count continues, it does not restart or jump ──────────────────
def test_redraw_midcount_continues(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false);
    document.body.setAttribute("data-page", "overview");
    paintHero("Account value", "$100.00"); scanNumbers(body, false, true);
    paintHero("Account value", "$200.00"); scanNumbers(body, false, true);   // count 100 -> 200
    setClock(150); stepNumbers(150);
    const mid = parseFloat(document.querySelector('.d3-hero .v').textContent.replace(/[^0-9.]/g, ""));
    // a redraw at 150ms that still shows the same target: the node is replaced, scan re-links
    paintHero("Account value", "$200.00");
    const c0 = __motion.M.counts.get([...__motion.M.counts.keys()][0]);
    const t0before = c0.t0;
    scanNumbers(body, false, true);
    const c1 = __motion.M.counts.get([...__motion.M.counts.keys()][0]);
    out.sameTarget = c1.to;
    out.notRestarted = (c1.t0 === t0before);    // t0 unchanged => the count was not restarted
    out.midValue = mid;
    setClock(1000); stepNumbers(1000); out.end = document.querySelector('.d3-hero .v').textContent;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert 100 < out["midValue"] < 200       # genuinely mid-count
    assert out["sameTarget"] == 200
    assert out["notRestarted"] is True       # the same paint target does not restart the count
    assert out["end"] == "$200.00"


# ── 3. no motion on first load / tab switch / hidden / reduced / switch off ───────
def test_no_motion_when_quiet_or_disabled(tmp_path):
    out = run(HERO + r"""
    const out = {};
    function fresh(){ __motion.reset(); setSwitch("on"); setReduced(false); tab(false); document.body.setAttribute("data-page","overview"); paintHero("Account value","$100.00"); }
    // first load, even with a prior value on record, must not animate: the very first paint of a
    // session just shows the state. Pre-seed a prior value, then the first afterPaint is quiet.
    __motion.reset(); setSwitch("on"); document.body.setAttribute("data-page","overview");
    paintHero("Account value","$100.00");
    __motion.M.nums.set("hero|Demo|Account value", {text: "$90.00", val: 90});   // as if seen before
    motionAfterPaint(); out.firstLoadChanged = __motion.M.counts.size;   // first paint -> no count
    // identical value, second paint -> unchanged -> still no count
    paintHero("Account value","$100.00"); motionAfterPaint(); out.firstThenSame = __motion.M.counts.size;
    // tab switch: page changes, value changes, but it is a quiet scan -> no count
    fresh(); scanNumbers(body,false,true);
    document.body.setAttribute("data-page","positions"); paintHero("Account value","$150.00");
    motionAfterPaint(); out.tabSwitch = __motion.M.counts.size;
    // hidden tab
    fresh(); scanNumbers(body,false,true); tab(true); paintHero("Account value","$150.00");
    motionAfterPaint(); out.hidden = __motion.M.counts.size;
    // reduced motion: a change still counts? no -> animAllowed false so scanLists/bars skip; numbers
    // still parse but tint only. We assert no row/accent animation under reduced; numbers may still
    // count (spec: values just change). Verify the switch-off path instead:
    fresh(); scanNumbers(body,false,true); setSwitch("off"); paintHero("Account value","$150.00");
    motionAfterPaint();
    // with the switch off, stepNumbers may still have a count queued but tint is off and body flag set
    out.bodyMotion = document.body.getAttribute("data-motion");
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["firstLoadChanged"] == 0
    assert out["firstThenSame"] == 0
    assert out["tabSwitch"] == 0
    assert out["hidden"] == 0
    assert out["bodyMotion"] == "off"


# ── 4. an unchanged value never animates, even across a redraw ────────────────────
def test_unchanged_value_never_animates(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    paintHero("Account value","$100.00"); scanNumbers(body,false,true);
    for (let i = 0; i < 5; i++){ paintHero("Account value","$100.00"); scanNumbers(body,false,true); }
    out.counts = __motion.M.counts.size;
    out.text = document.querySelector('.d3-hero .v').textContent;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["counts"] == 0
    assert out["text"] == "$100.00"


# ── 5. a reordered, keyed list is not read as all-new ─────────────────────────────
def test_reordered_list_is_not_new(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function paintFeed(order){ body.children = [conn]; const c = mk("div", {className: "frail"}); body.append(c);
      order.forEach((sig, i) => { const r = feedRow(c, sig); r._rect = {top: i * 20, left: 0, width: 100, height: 20}; }); return c; }
    paintFeed(["a","b","c"]); scanLists(body, false, false);
    // same three keys, reordered: no new rows, so no enter animation, only FLIP moves
    const c = paintFeed(["c","a","b"]); scanLists(body, false, false);
    const rows = c.children;
    out.anyEnterTint = rows.some(r => /m-enter-/.test(r.className));
    out.movedWithTransform = rows.some(r => r.classList.contains("m-flip") && parseFloat(r.style["--m-dy"]));
    // now add a genuinely new key at the top -> it enters
    const c2 = paintFeed(["z","c","a","b"]); scanLists(body, false, false);
    const znode = c2.children.find(r => r.getAttribute("data-sig") === "z");
    out.newRowEntered = /m-enter-/.test(znode.className);
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["anyEnterTint"] is False      # a reorder is never treated as new rows
    assert out["movedWithTransform"] is True  # survivors slide from where they were (FLIP)
    assert out["newRowEntered"] is True       # a truly new key does enter


# ── 6. many at once: one group tint, no parade ────────────────────────────────────
def test_many_at_once_is_a_group_not_a_parade(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function paintFeed(keys){ body.children = [conn]; const c = mk("div", {className:"frail"}); body.append(c);
      keys.forEach((s,i) => { const r = feedRow(c, s); r._rect = {top:i*20,left:0,width:100,height:20}; }); return c; }
    paintFeed(["a"]); scanLists(body,false,false);
    // seven brand-new rows arrive at once (> 5): group tint on the container, no per-row enter
    const c = paintFeed(["n1","n2","n3","n4","n5","n6","n7","a"]); scanLists(body,false,false);
    out.group = c.classList.contains("m-group");
    out.perRowEnter = c.children.filter(r => /m-enter-/.test(r.className)).length;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["group"] is True
    assert out["perRowEnter"] == 0


# ── 6b. two day-lists on one page do not tint each other's rows ───────────────────
def test_two_day_lists_do_not_cross_tint(tmp_path):
    # The Activity page draws one <section class="ap-day"> per day. When every day shares the
    # same list name, each day's snapshot overwrites the other's and, on the next paint, the other
    # day's rows all look new and get tinted. Each section carries its own data-m-list, so a
    # repaint with no change tints nothing.
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","activity");
    function apRow(section, key, i){ const r = mk("div", {className:"ap-item"}); r.setAttribute("data-m-key", key);
      r.setAttribute("data-m-tone","blue"); r._rect = {top:i*20,left:0,width:200,height:20}; section.append(r); return r; }
    function paintDays(){ body.children = [conn]; const wrap = mk("div", {className:"ap-timeline"}); body.append(wrap);
      const d1 = mk("section", {className:"ap-day"}); d1.setAttribute("data-m-list","day:Today"); wrap.append(d1);
      apRow(d1, "t1", 0); apRow(d1, "t2", 1);
      const d2 = mk("section", {className:"ap-day"}); d2.setAttribute("data-m-list","day:Yesterday"); wrap.append(d2);
      apRow(d2, "y1", 0); apRow(d2, "y2", 1);
      return wrap; }
    paintDays(); scanLists(body,false,false);           // first paint
    const wrap = paintDays(); scanLists(body,false,false);  // identical repaint: nothing new
    const rows = [...wrap.children].flatMap(sec => sec.children);
    out.anyEntered = rows.some(r => /m-enter-/.test(r.className));
    out.anyGroup = [...wrap.children].some(sec => sec.classList.contains("m-group"));
    out.rowCount = rows.length;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["rowCount"] == 4
    assert out["anyEntered"] is False     # an unchanged repaint tints no row
    assert out["anyGroup"] is False


# ── 6c. the safety net: same list twice with NO data-m-list still does not cross-tint ──
def test_same_list_without_an_attribute_does_not_cross_tint(tmp_path):
    # If a page ever draws the same list class twice and forgets data-m-list, the names must still
    # be told apart by position, so a forgotten attribute can never bring the cross-tint fault back:
    # an unchanged repaint tints nothing.
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","activity");
    function apRow(section, key, i){ const r = mk("div", {className:"ap-item"}); r.setAttribute("data-m-key", key);
      r.setAttribute("data-m-tone","blue"); r._rect = {top:i*20,left:0,width:200,height:20}; section.append(r); return r; }
    function paintDays(){ body.children = [conn]; const wrap = mk("div", {className:"ap-timeline"}); body.append(wrap);
      const d1 = mk("section", {className:"ap-day"}); wrap.append(d1);       // no data-m-list on purpose
      apRow(d1, "t1", 0); apRow(d1, "t2", 1);
      const d2 = mk("section", {className:"ap-day"}); wrap.append(d2);       // same class, no data-m-list
      apRow(d2, "y1", 0); apRow(d2, "y2", 1);
      return wrap; }
    paintDays(); scanLists(body,false,false);           // first paint
    const wrap = paintDays(); scanLists(body,false,false);  // identical repaint: nothing new
    const rows = [...wrap.children].flatMap(sec => sec.children);
    out.anyEntered = rows.some(r => /m-enter-/.test(r.className));
    out.anyGroup = [...wrap.children].some(sec => sec.classList.contains("m-group"));
    out.rowCount = rows.length;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["rowCount"] == 4
    assert out["anyEntered"] is False     # the position suffix keeps the two days' snapshots apart
    assert out["anyGroup"] is False


# ── 7. hover freezes the list (no slide under the pointer) ────────────────────────
def test_hover_freezes_the_list(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function paintFeed(keys){ body.children = [conn]; const c = mk("div", {className:"frail"}); body.append(c);
      keys.forEach((s,i) => { const r = feedRow(c, s); r._rect = {top:i*20,left:0,width:100,height:20}; }); return c; }
    paintFeed(["a","b"]); scanLists(body,false,false);
    // make the container report the pointer is over it
    const c = paintFeed(["z","a","b"]);
    c.matches = sel => sel === ":hover";       // pointer is over this list
    scanLists(body,false,false);
    const z = c.children.find(r => r.getAttribute("data-sig") === "z");
    out.froze = !/m-enter-/.test(z.className) && !z.style.transform;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["froze"] is True


# ── 8. stale / disconnected data stops the live ring ──────────────────────────────
def test_stale_data_stops_the_ring(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function paintChart(){ body.children = [conn]; const ch = mk("div", {className:"hchart eqc"});
      const pay = {mode:"s", xs:[10, 90], v:[100, 110], min:90, max:120};
      ch.setAttribute("data-chart", encodeURIComponent(JSON.stringify(pay)));
      const ov = mk("div", {className:"eqc-ov"}); ch.append(ov); body.append(ch); return ch; }
    // live: a dot with a ring is placed
    let ch = paintChart(); setLive("live"); scanLiveDot(body);
    out.liveDot = !!ch.querySelector(".m-livedot");
    // stale: the pill is no longer "live" -> the dot is removed on the next scan
    ch = paintChart(); setLive("wait"); scanLiveDot(body);
    out.staleDot = !!ch.querySelector(".m-livedot");
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["liveDot"] is True
    assert out["staleDot"] is False


# a positions list that ghosts its leavers, used by the ghost tests
POS = """
function posRow(container, sym, strat, side, danger){
  const r = mk("div", {className: "pp-row"}); r.setAttribute("data-m-tone", side === "short" ? "red" : "green");
  r._otop = container.children.length * 24; r._rect = {top: r._otop, left: 0, width: 200, height: 24};
  const mkt = mk("div", {className: "pp-mkt"}); r.append(mkt);
  const symS = mk("span", {className: "pp-sym"}); symS.textContent = danger ? '<img src=x onerror=BAD>' : sym; mkt.append(symS);
  const st = mk("span", {className: "pp-strat"}); st.textContent = strat; mkt.append(st);
  container.append(r); return r;
}
function paintPos(rows){ body.children = [conn]; const c = mk("div", {className: "pp-rows"}); body.append(c);
  rows.forEach(x => posRow(c, x[0], x[1], x[2], x[3])); return c; }
"""


# ── 9. a ghost of a leaving row (a ghosting list) is a node clone, never re-parsed ──
def test_leaving_row_ghost_is_a_safe_clone(tmp_path):
    out = run(HERO + POS + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    paintPos([["BTC","trend","long",true],["ETH","mean","short",false]]); scanLists(body,false,false);
    // the BTC position leaves; a ghost clone is appended to body, carrying its text verbatim
    paintPos([["ETH","mean","short",false]]); scanLists(body,false,false);
    const ghosts = body.children.filter(n => n.tag === "div" && /pp-row/.test(n.className) && n.style.position === "fixed");
    out.ghostCount = ghosts.length;
    out.ghostText = ghosts.length ? ghosts[0].textContent : "";
    out.noImgElement = ghosts.length ? ghosts[0].querySelectorAll("img").length : 0;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["ghostCount"] == 1
    assert "onerror" in out["ghostText"]     # the literal text is kept
    assert out["noImgElement"] == 0          # never parsed into an element (no XSS via the ghost)


# ── 10. a leaving FEED row does NOT ghost (ghosts are for approvals and positions only) ──
def test_feed_leaver_does_not_ghost(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function paintFeed(keys){ body.children = [conn]; const c = mk("div", {className:"frail"}); body.append(c);
      keys.forEach((s,i) => { const r = feedRow(c, s); r._otop = i*20; r._rect = {top:i*20,left:0,width:100,height:20}; }); return c; }
    paintFeed(["a","b","c"]); scanLists(body,false,false);
    paintFeed(["a","c"]); scanLists(body,false,false);   // "b" leaves a capped feed, as the oldest always does
    const ghosts = body.children.filter(n => n.tag === "div" && n.style.position === "fixed");
    out.ghosts = ghosts.length;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["ghosts"] == 0                 # the feed trims silently; only approvals/positions ghost


# ── 11. numbers obey the switch and reduced-motion: exact value at once, no count ──
def test_numbers_respect_switch_and_reduced(tmp_path):
    out = run(HERO + r"""
    const out = {};
    // switch OFF: a changed value is shown at once, no count, no tint
    setClock(0); __motion.reset(); setSwitch("off"); setReduced(false); tab(false);
    document.body.setAttribute("data-page","overview");
    paintHero("Account value","$100.00"); scanNumbers(body,false);
    let v = paintHero("Account value","$150.00"); scanNumbers(body,false);
    out.offCounts = __motion.M.counts.size;
    out.offText = document.querySelector('.d3-hero .v').textContent;
    out.offTint = /m-tint-/.test(v.className);
    // reduced motion: no count either (the value just changes), but a tint is allowed
    setClock(0); __motion.reset(); setSwitch("on"); setReduced(true); tab(false);
    document.body.setAttribute("data-page","overview");
    paintHero("Account value","$100.00"); scanNumbers(body,false);
    v = paintHero("Account value","$150.00"); scanNumbers(body,false);
    out.redCounts = __motion.M.counts.size;
    out.redText = document.querySelector('.d3-hero .v').textContent;
    out.redTint = /m-tint-/.test(v.className);
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["offCounts"] == 0 and out["offText"] == "$150.00" and out["offTint"] is False
    assert out["redCounts"] == 0 and out["redText"] == "$150.00"
    assert out["redTint"] is True            # reduced motion keeps the brief colour tint


# ── 12. a scroll between two paints must not make settled rows glide ───────────────
def test_scroll_between_paints_does_not_move_rows(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function paintFeed(keys, scrollPx){ body.children = [conn]; const c = mk("div", {className:"frail"}); body.append(c);
      keys.forEach((s,i) => { const r = feedRow(c, s);
        r._otop = i*20;                                   // layout position is unchanged by a scroll
        r._rect = {top: i*20 - (scrollPx||0), left:0, width:100, height:20}; }); return c; }
    paintFeed(["a","b","c"], 0); scanLists(body,false,false);
    // same rows, same order, but the user scrolled 300px between paints (viewport rects shift, layout does not)
    const c = paintFeed(["a","b","c"], 300); scanLists(body,false,false);
    out.anyTransform = c.children.some(r => r.style.transform && r.style.transform.indexOf("translateY") >= 0);
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["anyTransform"] is False       # a scroll is not a reorder: nothing glides


# ── 13. a second paint mid-animation continues the slide and the meter, never restarts ──
def test_motion_continues_across_second_paint(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    // a new feed row slides in at t0; a second paint 50ms later re-applies the slide with a negative delay
    function paintFeed(keys){ body.children = [conn]; const c = mk("div", {className:"frail"}); body.append(c);
      keys.forEach((s,i) => { const r = feedRow(c, s); r._otop = i*20; r._rect={top:i*20,left:0,width:100,height:20}; }); return c; }
    paintFeed(["a"]); scanLists(body,false,false);
    setClock(0); let c = paintFeed(["z","a"]); scanLists(body,false,false);   // z is new -> enters now
    const zEnterStart = __motion.M.enter.get("z").t0;
    setClock(50); c = paintFeed(["z","a"]); scanLists(body,false,false); applyEnters(body);   // repaint mid-slide
    const z = c.children.find(r => r.getAttribute("data-sig") === "z");
    out.enterTone = /m-enter-/.test(z.className);
    out.enterDelay = parseFloat(z.style.animationDelay);     // negative: continues, not restarts
    out.enterT0Same = (__motion.M.enter.get("z").t0 === zEnterStart);
    // a meter glides; a repaint mid-glide keeps the same start time and a value between
    setClock(0); __motion.reset(); setSwitch("on"); document.body.setAttribute("data-page","overview");
    function paintBar(w){ body.children = [conn]; const row = mk("div",{className:"pp-row"});
      const sym = mk("span",{className:"pp-sym",text:"BTC"}); row.append(sym);
      const bar = mk("div",{className:"pp-bar"}); const i = mk("i"); i.style.width = w; bar.append(i); row.append(bar);
      body.append(row); return i; }
    paintBar("20%"); scanBars(body,false);
    paintBar("80%"); scanBars(body,false);               // glide 20 -> 80
    const aKey = [...__motion.M.barAnims.keys()][0]; const t0 = __motion.M.barAnims.get(aKey).t0;
    setClock(150); stepBars(150);
    const midI = body.querySelector(".pp-bar > i"); const midW = parseFloat(midI.style.width);
    paintBar("80%"); scanBars(body,false);               // repaint mid-glide, same target
    out.barT0Same = (__motion.M.barAnims.get([...__motion.M.barAnims.keys()][0]).t0 === t0);
    out.barMid = midW;
    setClock(1000); stepBars(1000); out.barEnd = body.querySelector(".pp-bar > i").style.width;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["enterTone"] is True
    assert out["enterDelay"] < 0              # a negative delay == the slide continues from where it was
    assert out["enterT0Same"] is True
    assert out["barT0Same"] is True           # a repaint does not restart the meter glide
    assert 20 < out["barMid"] < 80
    assert out["barEnd"] == "80%"


# ── 14. the first frame shows the start value, never a flash of the final value ────
def test_first_frame_shows_start_not_final(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    paintHero("Account value","$100.00"); motionAfterPaint();         // first paint: quiet, snapshot
    setClock(100); paintHero("Account value","$200.00"); motionAfterPaint();   // real change
    out.text = document.querySelector('.d3-hero .v').textContent;     // stepped synchronously to t0
    out.counts = __motion.M.counts.size;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["counts"] == 1                 # a count is running
    assert out["text"] != "$200.00"           # the final value never flashed for a frame
    assert out["text"].startswith("$10")      # it shows the start value and counts up from there


# ── 15. a paint just after a click is quiet: a toggle/tab/sort is not a market change ──
def test_recent_click_is_quiet(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    paintHero("Account value","$100.00"); motionAfterPaint();
    // a click happened 100ms ago; the paint it triggers must not count
    setClock(1000); __motion.M.lastInteract = 1000; setClock(1100);
    paintHero("Account value","$200.00"); motionAfterPaint();
    out.afterClick = __motion.M.counts.size;
    // with no recent click, the same change does count
    setClock(5000); __motion.reset(); setSwitch("on"); document.body.setAttribute("data-page","overview");
    paintHero("Account value","$100.00"); motionAfterPaint();
    setClock(6000); paintHero("Account value","$200.00"); motionAfterPaint();
    out.noClick = __motion.M.counts.size;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["afterClick"] == 0             # within 250ms of a click: quiet
    assert out["noClick"] == 1                # otherwise a real change counts


# ── 16. the row tone comes from data-m-tone, not a guess from the class ───────────
def test_row_tone_comes_from_data_attribute(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function paintFeed(keys, tone){ body.children = [conn]; const c = mk("div", {className:"frail"}); body.append(c);
      keys.forEach((s,i) => { const r = feedRow(c, s); r._otop=i*20; r._rect={top:i*20,left:0,width:100,height:20};
        if (tone) r.setAttribute("data-m-tone", tone); r.classList.add("up"); }); return c; }  // class says "up" (green)
    paintFeed(["a"], "red"); scanLists(body,false,false);
    const c = paintFeed(["z","a"], "red"); scanLists(body,false,false);
    const z = c.children.find(r => r.getAttribute("data-sig") === "z");
    out.red = /m-enter-red/.test(z.className);
    out.notGreen = !/m-enter-green/.test(z.className);
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["red"] is True                 # the render's data-m-tone wins
    assert out["notGreen"] is True            # the class ("up") is not used to guess green


# ── 17. the live account curve glides its last point on a same-scale change, not on a rescale ──
def test_account_curve_glides_on_any_scale(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    function drawChart(v, min, max){ body.children = [conn]; const ch = mk("div", {className:"hchart eqc"});
      const pay = {mode:"s", xs:[10,50,90], v:v, min:min, max:max, start:100};
      ch.setAttribute("data-chart", encodeURIComponent(JSON.stringify(pay)));
      const svg = mk("svg", {className:"eqc-svg"}); ch.append(svg);
      const area = mk("path"); area.setAttribute("fill","var(--up)"); area.setAttribute("d","M0 0"); svg.append(area);
      const line = mk("path"); line.setAttribute("fill","none"); line.setAttribute("d","M0 0"); svg.append(line);
      const ov = mk("div", {className:"eqc-ov"}); ch.append(ov); body.append(ch); return ch; }
    setLive("live");
    let ch = drawChart([100,105,110], 90, 120); scanLiveDot(body); scanCharts(body,false);   // first: snapshot
    const dot0 = ch.querySelector(".m-livedot").style.top;
    // same scale, last point moves 110 -> 115: a glide is queued
    ch = drawChart([100,105,115], 90, 120); scanLiveDot(body); scanCharts(body,false);
    out.glideQueued = __motion.M.chartAnims.size;
    setClock(150); stepCharts(150);
    const topMid = parseFloat(ch.querySelector(".m-livedot").style.top);
    out.topMid = topMid;                      // between Y(110)=33.3 and Y(115)=16.7
    setClock(1000); stepCharts(1000);
    out.chartAnimsEnd = __motion.M.chartAnims.size;
    // a new high rescales the chart: the end starts at the old value on the new scale, then climbs
    ch = drawChart([100,105,900], 90, 1000); scanLiveDot(body); scanCharts(body,false); stepCharts(1000);
    out.rescaleTop = parseFloat(ch.querySelector(".m-livedot").style.top);
    setClock(2000); stepCharts(2000); out.rescaleEnd = parseFloat(ch.querySelector(".m-livedot").style.top);
    // another period (fewer points) is shown as it is
    ch = drawChart([900], 90, 1000); ch = drawChart([100,900], 90, 1000); scanCharts(body,false);
    out.otherPeriod = __motion.M.chartAnims.size;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["glideQueued"] == 1
    assert 16.6 < out["topMid"] < 33.4        # the last point is mid-glide
    assert out["chartAnimsEnd"] == 0          # the glide finishes and is cleaned up
    assert abs(out["rescaleTop"] - (1000 - 115) / 910 * 100) < 0.2
    assert abs(out["rescaleEnd"] - (1000 - 900) / 910 * 100) < 0.2
    assert out["otherPeriod"] == 0


# ── 18. the rAF loop never re-adds a tint after a count ends ──────────────────────
def test_loop_does_not_readd_tint(tmp_path):
    out = run(HERO + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    let v = paintHero("Account value","$100.00"); scanNumbers(body,false);
    v = paintHero("Account value","$200.00"); scanNumbers(body,false);
    out.tintAtScan = /m-tint-/.test(v.className);     // the tint is applied once, at scan time
    v.classList.remove("m-tint-up"); v.classList.remove("m-tint-down");
    setClock(1000); stepNumbers(1000);                // run the count to the end
    out.tintReadded = /m-tint-/.test(document.querySelector('.d3-hero .v').className);
    out.end = document.querySelector('.d3-hero .v').textContent;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["tintAtScan"] is True
    assert out["tintReadded"] is False        # the loop never re-adds the tint once the count ends
    assert out["end"] == "$200.00"


def test_a_bar_above_the_page_does_not_slide_the_rows(tmp_path):
    out = run(HERO + r"""
    setClock(0); __motion.reset(); setSwitch("on"); tab(false);
    const draw = (page, keys) => { body.children = [conn]; const c = mk("div", {className: "frail"}); c._otop = page; body.append(c);
      keys.forEach((k, i) => { feedRow(c, k)._otop = page + 30 + i * 20; }); scanLists(body, false, false); return c.children.map(r => r.classList.contains("m-flip")); };
    draw(100, ["a", "b"]);
    console.log(JSON.stringify({bar: draw(152, ["a", "b"]), swap: draw(152, ["b", "a"])}));
    """, tmp_path)
    assert out["bar"] == [False, False]      # the approval bar pushed the page down by 52px
    assert out["swap"] == [True, True]


# ── a strategy card: its own number counts, and only the right card is accented ─────
CARD = """
function card(det, text){ const c = mk("div", {className: "d3-gcard pc"}); c.setAttribute("data-detopen", det);
  c.append(mk("div", {className: "gp up", text})); body.append(c); return c; }
"""


def test_a_card_number_counts_and_keeps_its_flash_over_a_repaint(tmp_path):
    out = run(HERO + CARD + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","overview");
    const draw = t => { body.children = [conn]; return card("live|sample-trend|ZEPH", t); };
    draw("+$10.00"); scanNumbers(body, false);
    let c = draw("+$20.00"); scanNumbers(body, false); setClock(100); stepNumbers(100);
    out.mid = c.querySelector(".gp").textContent;
    c = draw("+$20.00"); scanNumbers(body, false); stepNumbers(100);
    out.midAgain = c.querySelector(".gp").textContent; out.cls = c.querySelector(".gp").className;
    out.delay = parseFloat(c.querySelector(".gp").style.animationDelay);
    c = draw("waiting"); scanNumbers(body, false); stepNumbers(100); out.word = c.querySelector(".gp").textContent;
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert "+$10.00" < out["mid"] < "+$20.00" and out["midAgain"] == out["mid"]
    assert "m-tint-up" in out["cls"] and out["delay"] == -100   # the flash goes on, it does not restart
    assert out["word"] == "waiting"


def test_only_the_card_of_that_strategy_is_accented(tmp_path):
    out = run(HERO + CARD + r"""
    setClock(0); __motion.reset(); setSwitch("on"); tab(false);
    const all = [card("live|sample-trend-two|ZEPH", "x"), card("bt|sample-trend|4", "x"), card("paper|sample-trend|ZEPH", "x"), card("live|sample-trend|ACME", "x")];
    motionPing("trade", "sample-trend", "ZEPH"); applyPings(body); applyAccents(body);
    const first = all.map(c => c.classList.contains("m-accent"));
    all.forEach(c => c.classList.remove("m-accent")); __motion.M.accent.clear();
    motionPing("trade", "sample-trend", "OTHER"); applyPings(body); applyAccents(body);   // a live card holds several markets
    console.log(JSON.stringify({first, second: all.map(c => c.classList.contains("m-accent"))}));
    """, tmp_path)
    assert out["first"] == [False, False, True, False]
    assert out["second"] == [False, False, False, True]


TABLE = r"""
function paintTable(rows){ body.children = [conn]; const t = mk("table", {className: "pm-table"}); body.append(t);
  rows.forEach(cells => { const tr = mk("tr"); t.append(tr);
    Object.entries(cells).forEach(([l, v]) => { const td = mk("td"); td.setAttribute("data-label", l); td.textContent = v; tr.append(td); }); }); return t; }
const pnl = () => document.querySelectorAll('.pm-table td[data-label="P&L"]').map(td => td.textContent);
const settle = () => { setClock(NOW + 5000); stepNumbers(NOW); };
"""


def test_closed_trades_in_one_market_keep_their_own_result(tmp_path):
    """Several closed trades share a market and a strategy. The count-up knew them by those two only,
    so one trade's result was written over another's."""
    out = run(HERO + TABLE + r"""
    const out = {};
    setClock(0); __motion.reset(); setSwitch("on"); tab(false); document.body.setAttribute("data-page","positions");
    const past = [["11.90","12.70","+$47.88"],["12.20","12.10","-$6.12"],["12.00","11.60","-$24.12"]]
      .map(([e, x, p]) => ({Market: "ORBT", Side: "long", Strategy: "atr-breakout", Venue: "Demo", Entry: e, Exit: x, "P&L": p}));
    for (let i = 0; i < 3; i++){ paintTable(past); scanNumbers(body, false); settle(); }
    out.past = pnl();
    // two open positions that look the same on the page: left as drawn, not mixed up
    const open = [["+$10.00"],["-$3.00"]].map(([p]) => ({Market: "ORBT", Side: "long", Strategy: "s", Venue: "Demo", Entry: "10", "P&L": p}));
    for (let i = 0; i < 3; i++){ paintTable(open); scanNumbers(body, false); settle(); }
    out.same = pnl();
    // one open position still counts up to its exact figure
    const one = p => [{Market: "ORBT", Side: "long", Strategy: "s", Venue: "Demo", Entry: "10", "P&L": p}];
    __motion.reset(); setSwitch("on"); paintTable(one("+$10.00")); scanNumbers(body, false);
    paintTable(one("+$20.00")); scanNumbers(body, false); out.counting = __motion.M.counts.size; settle(); out.one = pnl();
    console.log(JSON.stringify(out));
    """, tmp_path)
    assert out["past"] == ["+$47.88", "-$6.12", "-$24.12"]
    assert out["same"] == ["+$10.00", "-$3.00"]
    assert out["counting"] == 1 and out["one"] == ["+$20.00"]
