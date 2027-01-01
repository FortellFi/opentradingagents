/** Live motion for the dashboard: the numbers count, new rows slide in, a card that changed
 *  gets a soft accent, meters glide, the live account curve grows and a live price keeps a slow
 *  ring. A thin layer ON TOP of the existing render: the page still replaces innerHTML on every
 *  paint; this reads the DOM after the paint, compares to the last paint by a stable key, and
 *  starts only the motion for values that REALLY changed.
 *
 *  No imports (so no cycle with state.js, and a test can define the few globals it reads): the
 *  current view comes from <body data-page> (paint sets it), the theme from <html data-theme>,
 *  liveness from #conn[data-s] and document.hidden.
 *
 *  Honest and calm, by rule:
 *   - only a value that changed moves; an unchanged value never moves, even on a redraw;
 *   - nothing animates on the first paint, a page/tab/theme change, a hidden tab, or within ~250ms
 *     of a click/keypress/change (a toggle, tab, range or sort is not a market change): the page
 *     just shows the current state and this remembers it;
 *   - a redraw in the middle of an animation CONTINUES it: counts and bars run on one rAF loop and
 *     re-find their node by key; row slides and card accents are CSS animations re-applied on the
 *     new node with a negative animation-delay, so a second paint never restarts or snaps them;
 *   - the final value is shown only at the end of a count (the exact page string); the first frame
 *     is stepped synchronously so the new value never flashes before the count starts;
 *   - Motion switch Off (body[data-motion=off]) => everything off, no tint, exact values at once,
 *     static for screenshots and screen readers; prefers-reduced-motion => no motion, but a brief
 *     colour tint may stay; both read live, so flipping either settles the page at once;
 *   - only transform, opacity and colour animate; one rAF loop that stops when idle; no work while
 *     the tab is hidden; focus, selection, menus and scroll are never touched; a list does not slide
 *     while the pointer is over it or over Approve / Skip / Stop. */

/* ── environment (all optional, so a node test can define a subset) ───────────── */
const G = typeof globalThis !== "undefined" ? globalThis : {};
const doc = () => (typeof document !== "undefined" ? document : null);
const nowMs = () => (typeof performance !== "undefined" && performance.now ? performance.now() : Date.now());
function raf(fn){ return typeof requestAnimationFrame === "function" ? requestAnimationFrame(fn) : setTimeout(() => fn(nowMs()), 16); }
function later(fn, ms){ return typeof setTimeout === "function" ? setTimeout(fn, ms) : 0; }
function reducedMotion(){ try { return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion:reduce)").matches; } catch (e){ return false; } }
const MOTION_KEY = "opentradingagents-motion";
function switchOn(){ try { return localStorage.getItem(MOTION_KEY) !== "off"; } catch (e){ return true; } }
function hidden(){ const d = doc(); return !!(d && d.hidden); }

/** The user's switch is on (tint allowed). Full motion also needs the OS not to prefer reduced. */
export function motionOn(){ return switchOn(); }
function animAllowed(){ return switchOn() && !reducedMotion(); }
function tintAllowed(){ return switchOn(); }

/* ── module memory, keyed so it survives innerHTML being replaced ─────────────── */
const M = {
  started: false, lastView: null, lastTheme: null, lastInteract: -1e9,
  nums: new Map(),      // numKey -> {text, val}
  counts: new Map(),    // numKey -> {from, to, t0, dur, shape, target}
  tints: new Map(),     // numKey -> {t0, dir}   (a colour flash, re-applied across paints)
  flips: new Map(),     // listName|rowKey -> {t0, dy}  (a sliding row, re-applied across paints)
  bars: new Map(),      // barKey -> {text}
  barAnims: new Map(),  // barKey -> {from, to, t0, dur, target}
  lists: new Map(),     // listName -> {order:[key], tops:Map(key->offsetTop), nodes, rects}
  enter: new Map(),     // rowKey -> {t0, tone}  (a sliding-in row, re-applied across paints)
  accent: new Map(),    // cardKey -> t0         (a card accent, re-applied across paints)
  accentOrder: [],      // insertion order of accent keys, to cap at two live
  charts: new Map(),    // chartKey -> last payload
  chartAnims: new Map(),// chartKey -> {t0, dur, fromV, at}
  pings: [],            // real events waiting for the next paint
  raf: 0,
};
const ENTER_MS = 900, ACCENT_MS = 900, TINT_MS = 700, FLIP_MS = 200, COUNT_MS = 300, BAR_MS = 500, CHART_MS = 400;   // the CSS durations match
function easeOut(p){ return 1 - Math.pow(1 - p, 3); }
function cssEsc(s){ try { return (G.CSS && CSS.escape) ? CSS.escape(s) : String(s).replace(/["\\\]]/g, "\\$&"); } catch (e){ return String(s).replace(/["\\\]]/g, "\\$&"); } }

/* ── numbers ──────────────────────────────────────────────────────────────── */
function parseNum(t){
  if (t == null) return null;
  const s = String(t).replace(/−/g, "-");
  if (!/\d/.test(s)) return null;
  const neg = /^\s*-/.test(s) || /-\s*\$/.test(s);
  const digits = s.replace(/[^0-9.]/g, "");
  if (digits === "" || digits === ".") return null;
  const v = parseFloat(digits);
  return isFinite(v) ? (neg ? -v : v) : null;
}
function fmtShape(target){
  const s = String(target).replace(/−/g, "-");
  const dot = s.indexOf(".");
  const dec = dot >= 0 ? (s.slice(dot + 1).match(/\d+/) || [""])[0].length : 0;
  return {usd: s.includes("$"), pct: s.includes("%"), signed: /^[+−-]/.test(String(target)), dec};
}
function fmtLike(shape, v){
  const neg = v < 0, abs = Math.abs(v);
  const body = abs.toLocaleString("en-US", {minimumFractionDigits: shape.dec, maximumFractionDigits: shape.dec});
  let sign = "";
  if (neg && Math.round(abs * Math.pow(10, shape.dec)) !== 0) sign = "−";
  else if (shape.signed && v > 0 && Math.round(abs * Math.pow(10, shape.dec)) !== 0) sign = "+";
  return sign + (shape.usd ? "$" : "") + body + (shape.pct ? "%" : "");
}
function numberTargets(root){
  const out = [];
  const push = (el, key, shape) => { if (el && key) out.push({el, key, shape}); };
  root.querySelectorAll(".d3-hero").forEach(hero => {
    const ttl = (hero.querySelector(".d3-herottl") || {}).textContent || "acct";
    hero.querySelectorAll(".d3-n > span.v").forEach(v => {
      const k = (v.previousElementSibling && v.previousElementSibling.textContent) || "";
      push(v, "hero|" + ttl + "|" + k, fmtShape(v.textContent));
    });
  });
  root.querySelectorAll(".pp-row").forEach(row => {
    const pnl = row.querySelector(".pp-pnl");
    const id = (row.querySelector(".pp-sym") || {}).textContent + "|" + (row.querySelector(".pp-side") || {}).textContent
             + "|" + (row.querySelector(".pp-strat") || {}).textContent;
    if (pnl) push(pnl, "pp|" + id, fmtShape(pnl.textContent));
  });
  root.querySelectorAll('.pm-table td[data-label="P&L"]').forEach(td => {
    const tr = td.closest("tr"); if (!tr) return;
    if (tr.querySelector('[data-label="Exit"]')) return;      // a closed trade's result never changes
    const part = l => (tr.querySelector('[data-label="' + l + '"]') || {}).textContent;
    const id = [part("Market"), part("Side"), part("Strategy"), part("Venue"), part("Entry")].join("|");
    push(td, "pm|" + id, fmtShape(td.textContent));
  });
  root.querySelectorAll(".d3-gcard[data-detopen]").forEach(card => {
    card.querySelectorAll(".gp, .pr-pnl2").forEach(n => push(n, "gc|" + card.getAttribute("data-detopen"), fmtShape(n.textContent)));
  });
  // two figures under one key cannot be told apart, and one would be written over the other: such
  // figures are left exactly as the page drew them
  const seen = new Map(); out.forEach(o => seen.set(o.key, (seen.get(o.key) || 0) + 1));
  seen.forEach((n, key) => { if (n > 1){ M.nums.delete(key); M.counts.delete(key); M.tints.delete(key); } });
  return out.filter(o => seen.get(o.key) === 1);
}
function scanNumbers(root, quiet){
  const canAnim = animAllowed(), canTint = tintAllowed();
  for (const {el, key, shape} of numberTargets(root)){
    el.setAttribute("data-mk", key);
    const text = el.textContent, val = parseNum(text), prev = M.nums.get(key);
    if (val == null){ M.nums.set(key, {text, val: null}); M.counts.delete(key); M.tints.delete(key); continue; }
    if (quiet || !prev || prev.val == null){ M.nums.set(key, {text, val}); M.counts.delete(key); M.tints.delete(key); continue; }
    if (prev.text === text){
      if (!(M.counts.has(key) && M.counts.get(key).to === val)) M.counts.delete(key);
      const flash = M.tints.get(key), age = flash ? nowMs() - flash.t0 : 0;
      if (flash && (!canTint || age >= TINT_MS)) M.tints.delete(key); else if (flash) tint(el, flash.dir, age);
      continue;
    }
    // a real change
    if (canAnim){
      const running = M.counts.get(key);
      const from = running ? running.from + (running.to - running.from) * easeOut(Math.min(1, (nowMs() - running.t0) / running.dur)) : prev.val;
      M.counts.set(key, {from, to: val, t0: nowMs(), dur: COUNT_MS, shape, target: text});
    } else {
      M.counts.delete(key);               // reduced/off: no count, the exact text stays
    }
    if (canTint){ const dir = val > prev.val ? "up" : "down"; M.tints.set(key, {t0: nowMs(), dir}); tint(el, dir, 0); }
    M.nums.set(key, {text, val});
  }
}
function tint(el, dir, elapsed){ el.classList.add(dir === "up" ? "m-tint-up" : "m-tint-down"); el.style.animationDelay = (-elapsed).toFixed(0) + "ms"; }
function stepNumbers(t){
  let busy = false; const d = doc(); if (!d) return false;
  for (const [key, c] of [...M.counts]){
    const el = d.querySelector('[data-mk="' + cssEsc(key) + '"]');
    if (!el){ M.counts.delete(key); continue; }
    const p = Math.min(1, (t - c.t0) / c.dur);
    if (p >= 1){ el.textContent = c.target; M.counts.delete(key); }
    else { el.textContent = fmtLike(c.shape, c.from + (c.to - c.from) * easeOut(p)); busy = true; }
  }
  return busy;
}

/* ── meters: driven by the same rAF loop so a second paint continues them ─────── */
function pct(s){ const n = parseFloat(String(s).replace(/[^0-9.]/g, "")); return isFinite(n) ? n : 0; }
function scanBars(root, quiet){
  const canAnim = animAllowed();
  root.querySelectorAll(".pp-bar > i, .bt-prog > i").forEach(i => {
    const host = i.closest(".pp-row, tr, [data-detopen], .bt-prog") || i.parentElement;
    const key = "bar|" + listTag(i.parentElement) + "|" + ((host && host.getAttribute && (host.getAttribute("data-m-key") || host.getAttribute("data-detopen"))) || (host && host.querySelector && (host.querySelector(".pp-sym") || {}).textContent) || "");
    i.setAttribute("data-mkbar", key);
    const target = i.style.width || "", prev = M.bars.get(key);
    if (!quiet && canAnim && prev && prev.text && prev.text !== target && target){
      const running = M.barAnims.get(key);
      const from = running ? running.from + (running.to - running.from) * easeOut(Math.min(1, (nowMs() - running.t0) / running.dur)) : pct(prev.text);
      M.barAnims.set(key, {from, to: pct(target), t0: nowMs(), dur: BAR_MS, target});
    }
    M.bars.set(key, {text: target});
  });
}
function stepBars(t){
  let busy = false; const d = doc(); if (!d) return false;
  for (const [key, a] of [...M.barAnims]){
    const el = d.querySelector('[data-mkbar="' + cssEsc(key) + '"]');
    if (!el){ M.barAnims.delete(key); continue; }
    const p = Math.min(1, (t - a.t0) / a.dur);
    if (p >= 1){ el.style.width = a.target; M.barAnims.delete(key); }
    else { el.style.width = (a.from + (a.to - a.from) * easeOut(p)).toFixed(2) + "%"; busy = true; }
  }
  return busy;
}

/* ── rows (FLIP by offsetTop so a scroll between paints moves nothing) ─────────── */
function pointerFrozen(container){
  try { if (container.matches(":hover") || container.querySelector(":hover")) return true; } catch (e){}
  const d = doc();
  try { if (d && d.querySelector("[data-tr]:hover, .tradectl:hover")) return true; } catch (e){}
  return false;
}
function toneOf(el){
  const t = el.getAttribute && el.getAttribute("data-m-tone");
  if (t) return t;                        // the render tells us the meaning; do not guess
  const c = el.className || "";
  if (/\b(up|long|win|gain)\b/.test(c)) return "green";
  if (/\b(down|short|loss)\b/.test(c)) return "red";
  if (/\b(wait|ask|pending|refused|skip)\b/.test(c)) return "amber";
  return "blue";
}
const LISTS = [
  {name: "feed", rows: '[data-sig]', key: el => el.getAttribute("data-sig"), ghost: false},
  {name: "actions", rows: '.cp-row', key: el => el.getAttribute("data-claudeact"), ghost: false},
  {name: "deskact", rows: '.d3-ev[data-m-key]', key: el => el.getAttribute("data-m-key"), ghost: false},
  {name: "pageact", rows: '.ap-item[data-m-key]', key: el => el.getAttribute("data-m-key"), ghost: false},
  {name: "appr", rows: '.appr', key: el => { const b = el.querySelector("[data-k]"); return b ? b.getAttribute("data-k") : null; }, ghost: true},
  {name: "pos", rows: '.pp-row', key: el => (el.querySelector(".pp-sym") || {}).textContent + "|" + (el.querySelector(".pp-strat") || {}).textContent, ghost: true},
];
function listTag(c){ return c && (c.id || c.className || "l").toString().replace(/\s+/g, "."); }
/* a row's place in its own list: a scroll, a running slide or a bar appearing above the page changes
   nothing here, so only a row that moved among its neighbours slides */
function topOf(el, list){ return (el.offsetTop || 0) - (el.offsetParent === list ? 0 : list.offsetTop || 0); }
function rectOf(el){ try { const r = el.getBoundingClientRect(); return {top: r.top, left: r.left, width: r.width, height: r.height}; } catch (e){ return {top: 0, left: 0, width: 0, height: 0}; } }
function scanLists(root, quiet, crowdForce){
  const canAnim = animAllowed();
  LISTS.forEach(def => {
    const rows = [...root.querySelectorAll(def.rows)];
    if (!rows.length) return;                       // an empty render between two is not a real clear
    const byC = new Map();
    rows.forEach(r => { const c = r.parentElement; if (!c) return; if (!byC.has(c)) byC.set(c, []); byC.get(c).push(r); });
    // a stable per-list name. When a page draws the same list class more than once (one section per
    // day, one timeline per agent), each container should carry its own data-m-list so the lists never
    // share a snapshot and tint each other's rows on the next paint. As a safety net, if two containers
    // would still land on the SAME name (a forgotten data-m-list), add their position so the names stay
    // distinct and a forgotten attribute can never bring the cross-tint fault back.
    const entries = [...byC.entries()];
    const baseName = c => def.name + "@" + (((c.getAttribute && c.getAttribute("data-m-list")) || listTag(c)));
    const counts = new Map();
    entries.forEach(([c]) => { const b = baseName(c); counts.set(b, (counts.get(b) || 0) + 1); });
    const seen = new Map();
    entries.forEach(([container, list]) => {
      const base = baseName(container);
      let name = base;
      if ((counts.get(base) || 0) > 1){ const n = seen.get(base) || 0; seen.set(base, n + 1); name = base + "#" + n; }
      const cur = list.map(r => ({key: def.key(r), el: r})).filter(x => x.key != null);
      const prev = M.lists.get(name);
      const tops = new Map(); cur.forEach(c => tops.set(c.key, topOf(c.el, container)));
      const nodes = def.ghost ? new Map() : null, rects = def.ghost ? new Map() : null;
      if (def.ghost) cur.forEach(c => { try { nodes.set(c.key, c.el.cloneNode(true)); rects.set(c.key, rectOf(c.el)); } catch (e){} });
      const snapshot = () => M.lists.set(name, {order: cur.map(c => c.key), tops, nodes, rects});
      const prevKeys = prev ? new Set(prev.order) : null;
      const fresh = prev ? cur.filter(c => !prevKeys.has(c.key)) : [];
      const crowd = crowdForce || fresh.length > 5;
      if (quiet) cur.forEach(c => M.flips.delete(name + "|" + c.key));
      if (quiet || !prev || pointerFrozen(container)){ snapshot(); return; }
      if (crowd){ if (canAnim && fresh.length) groupTint(container); snapshot(); return; }
      if (!canAnim){ snapshot(); return; }
      fresh.forEach(c => { const tone = toneOf(c.el); M.enter.set(c.key, {t0: nowMs(), tone}); enterRow(c.el, tone, 0); });  // begin a slide-in
      cur.forEach(c => {                                                            // FLIP survivors
        if (!prevKeys.has(c.key)) return;
        const o = prev.tops.get(c.key), n = tops.get(c.key);
        if (o == null || n == null) return;
        const dy = o - n, fk = name + "|" + c.key;
        if (Math.abs(dy) > 1) M.flips.set(fk, {t0: nowMs(), dy});
        const f = M.flips.get(fk), age = f ? nowMs() - f.t0 : 0;
        if (f && age < FLIP_MS) flipRow(c.el, f.dy, age); else M.flips.delete(fk);
      });
      if (def.ghost && prev.nodes){                                                 // ghosts: approvals & positions only
        const curKeys = new Set(cur.map(c => c.key));
        prev.order.forEach(k => { if (!curKeys.has(k)) ghostRow(container, prev.nodes.get(k), prev.rects && prev.rects.get(k)); });
      }
      snapshot();
    });
  });
}
function enterRow(el, tone, elapsed){ el.classList.add("m-enter-" + tone); el.style.animationDelay = (-elapsed).toFixed(0) + "ms"; }
/* re-apply the slide-in on whatever node now carries the key, with a negative delay so a second
   paint continues the same animation instead of restarting it */
function applyEnters(root){
  if (!animAllowed()){ M.enter.clear(); return; }
  for (const [key, rec] of [...M.enter]){
    const node = findByApprKey(root, key) || root.querySelector('[data-sig="' + cssEsc(key) + '"], [data-claudeact="' + cssEsc(key) + '"], [data-m-key="' + cssEsc(key) + '"]')
            || findByPosKey(root, key);
    const elapsed = nowMs() - rec.t0;
    if (!node || elapsed >= ENTER_MS){ M.enter.delete(key); continue; }
    enterRow(node, rec.tone, elapsed);
  }
}
function findByPosKey(root, key){ let hit = null; root.querySelectorAll(".pp-row").forEach(r => { if (hit) return;
  if ((r.querySelector(".pp-sym") || {}).textContent + "|" + (r.querySelector(".pp-strat") || {}).textContent === key) hit = r; }); return hit; }
function findByApprKey(root, key){ let hit = null; root.querySelectorAll(".appr").forEach(r => { if (hit) return;
  const b = r.querySelector("[data-k]"); if (b && b.getAttribute("data-k") === key) hit = r; }); return hit; }
function flipRow(el, dy, elapsed){
  const v = dy.toFixed(1) + "px";
  if (el.style.setProperty) el.style.setProperty("--m-dy", v); else el.style["--m-dy"] = v;
  el.classList.add("m-flip"); el.style.animationDelay = (-elapsed).toFixed(0) + "ms";
}
function ghostRow(container, node, rect){
  if (!node || !rect || !animAllowed()) return;
  const d = doc(); if (!d || !d.body) return;
  node = node.cloneNode ? node.cloneNode(true) : node; if (!node) return;
  node.style.position = "fixed"; node.style.pointerEvents = "none"; node.style.margin = "0";
  node.style.top = rect.top + "px"; node.style.left = rect.left + "px"; node.style.width = rect.width + "px";
  node.style.transition = "opacity .2s ease, transform .2s ease"; node.setAttribute("aria-hidden", "true");
  d.body.appendChild(node);
  raf(() => { node.style.opacity = "0"; node.style.transform = "translateY(6px)"; });
  later(() => { try { d.body.removeChild(node); } catch (e){} }, 260);
}
function groupTint(container){ container.classList.add("m-group"); later(() => container.classList.remove("m-group"), 950); }

/* ── card accent (real events only; at most two at a time; continues across paints) ── */
export function motionPing(kind, strategy, symbol){
  const strat = strategy == null ? "" : String(strategy);
  if (!strat) return;
  M.pings.push({strat, symbol: symbol == null ? "" : String(symbol), kind});
  if (M.pings.length > 8) M.pings.shift();
}
function applyPings(root){
  if (!animAllowed()){ M.pings = []; return; }
  const pings = M.pings; M.pings = [];
  for (const p of pings){
    const key = p.strat + "|" + p.symbol;
    if (M.accent.has(key)) continue;
    if (M.accent.size >= 2) continue;              // at most two; drop the rest, never a light show
    M.accent.set(key, nowMs()); M.accentOrder.push(key);
  }
}
function applyAccents(root){
  if (!animAllowed()){ M.accent.clear(); return; }
  for (const [key, t0] of [...M.accent]){
    const elapsed = nowMs() - t0;
    if (elapsed >= ACCENT_MS){ M.accent.delete(key); continue; }
    const strat = key.slice(0, key.lastIndexOf("|")), sym = key.slice(key.lastIndexOf("|") + 1);
    // the card of this exact strategy and market; a live card stands for all its markets
    const cards = [...root.querySelectorAll("[data-detopen]")].map(c => ({c, v: (c.getAttribute("data-detopen") || "").split("|")}))
      .filter(x => x.v[0] !== "bt" && x.v[1] === strat);
    const el = (cards.find(x => x.v[2] === sym) || cards.find(x => x.v[0] === "live") || {}).c;
    if (!el) continue;
    el.classList.add("m-accent"); el.style.animationDelay = (-elapsed).toFixed(0) + "ms";
  }
}

/* ── the live account curve: glide the last point and grow a new segment ───────── */
function liveNow(){ const d = doc(); if (!d) return false; const c = d.querySelector("#conn"); return !!c && c.getAttribute("data-s") === "live"; }
function readChart(ch){ try { return JSON.parse(decodeURIComponent(ch.getAttribute("data-chart"))); } catch (e){ return null; } }
function scanCharts(root, quiet){
  const canAnim = animAllowed();
  const charts = [...root.querySelectorAll(".hchart.eqc[data-chart]")];
  charts.forEach((ch, idx) => {
    const key = "chart" + idx;
    ch.setAttribute("data-mkchart", key);
    const P = readChart(ch);
    const prev = M.charts.get(key);
    if (!P || P.mode !== "s" || !P.xs || P.xs.length < 2){ M.charts.delete(key); M.chartAnims.delete(key); return; }
    const at = prev ? prev.v.length - 1 : 0, more = prev ? P.v.length - prev.v.length : 0;
    if (quiet || !canAnim || !liveNow() || !prev || prev.start !== P.start || more < 0 || more > 1){
      M.charts.set(key, P); M.chartAnims.delete(key); return;      // another period or account, or not live: show as-is
    }
    // The page has already drawn the new chart on its own scale. Only its end moves: from the value
    // it showed a moment ago to the new one, so the line grows even when a new high rescales it.
    if (more || P.v[P.v.length - 1] !== prev.v[at]){
      const run = M.chartAnims.get(key);
      const fromV = run ? run.fromV + (prev.v[at] - run.fromV) * easeOut(Math.min(1, (nowMs() - run.t0) / run.dur)) : prev.v[at];
      M.chartAnims.set(key, {t0: nowMs(), dur: CHART_MS, fromV, at});
    }
    M.charts.set(key, P);
  });
}
function Y(v, P){ const span = (P.max - P.min) || 1; return (P.max - v) / span * 100; }   // EQH is 100
function lineDFrom(xs, vs, P){ return vs.map((v, i) => (i ? "L" : "M") + xs[i].toFixed(2) + " " + Y(v, P).toFixed(2)).join(" "); }
function areaDFrom(line, xs, P){ const sY = Y(P.start, P).toFixed(2); return line + ` L${xs[xs.length - 1].toFixed(2)} ${sY} L${xs[0].toFixed(2)} ${sY} Z`; }
function paintChart(ch, xs, vs, P){
  const svg = ch.querySelector(".eqc-svg"); if (!svg) return;
  const line = lineDFrom(xs, vs, P), area = areaDFrom(line, xs, P);
  svg.querySelectorAll("path").forEach(pth => {
    const fill = pth.getAttribute("fill");
    if (fill === "none") pth.setAttribute("d", line); else if (fill) pth.setAttribute("d", area);
  });
  const ov = ch.querySelector(".eqc-ov"), dot = ov && ov.querySelector(".m-livedot");
  if (dot){ dot.style.left = xs[xs.length - 1].toFixed(2) + "%"; dot.style.top = Math.max(0, Math.min(100, Y(vs[vs.length - 1], P))).toFixed(1) + "%"; }
}
function stepCharts(t){
  let busy = false; const d = doc(); if (!d) return false;
  for (const [key, a] of [...M.chartAnims]){
    const ch = d.querySelector('[data-mkchart="' + cssEsc(key) + '"]'); const P = M.charts.get(key);
    if (!ch || !P){ M.chartAnims.delete(key); continue; }
    const p = Math.min(1, (t - a.t0) / a.dur), e = easeOut(p);
    paintChart(ch, P.xs, P.v.map((v, i) => i >= a.at ? a.fromV + (v - a.fromV) * e : v), P);
    if (p >= 1) M.chartAnims.delete(key); else busy = true;
  }
  return busy;
}
/* the soft live ring on the last point, live only; stale/disconnected stops it */
function scanLiveDot(root){
  root.querySelectorAll(".hchart.eqc[data-chart]").forEach(ch => {
    const ov = ch.querySelector(".eqc-ov"); if (!ov) return;
    let dot = ov.querySelector(".m-livedot");
    if (!animAllowed() || !liveNow()){ if (dot) dot.remove(); return; }
    const P = readChart(ch);
    if (!P || P.mode !== "s" || !P.xs || !P.xs.length){ if (dot) dot.remove(); return; }
    const i = P.xs.length - 1;
    if (!dot){ dot = doc().createElement("span"); dot.className = "m-livedot"; dot.setAttribute("aria-hidden", "true"); ov.appendChild(dot); }
    dot.style.left = P.xs[i].toFixed(2) + "%";
    dot.style.top = Math.max(0, Math.min(100, Y(P.v[i], P))).toFixed(1) + "%";
  });
}

/* ── the one loop ───────────────────────────────────────────────────────────── */
function stepAll(t){ let busy = false; busy = stepNumbers(t) || busy; busy = stepBars(t) || busy; busy = stepCharts(t) || busy; return busy; }
function kick(){ if (M.raf || hidden()) return; M.raf = raf(loop); }
function loop(){ M.raf = 0; const busy = stepAll(nowMs()); if (busy && !hidden()) M.raf = raf(loop); }

/* ── the single entry point, called at the end of paint() ───────────────────────── */
export function motionAfterPaint(){
  const d = doc(); if (!d) return;
  const body = d.body, html = d.documentElement;
  if (body) body.setAttribute("data-motion", switchOn() ? "on" : "off");
  const root = d.querySelector("#app") || body || d;
  if (!root) return;
  const view = body ? body.getAttribute("data-page") : null;
  const theme = html ? (html.getAttribute("data-theme") || "dark") : "dark";
  const first = !M.started, viewChanged = view !== M.lastView, themeChanged = theme !== M.lastTheme;
  const recentClick = (nowMs() - M.lastInteract) < 250;     // a toggle/tab/range/sort/filter is not a market change
  const quiet = first || viewChanged || themeChanged || hidden() || recentClick;
  try {
    scanNumbers(root, quiet);
    scanBars(root, quiet);
    scanLists(root, quiet, hidden());
    if (quiet) M.pings = []; else { applyPings(root); applyEnters(root); applyAccents(root); }
    scanCharts(root, quiet);
    scanLiveDot(root);
    // step one frame synchronously so a count/bar shows its start value now, never flashing the final
    stepAll(nowMs());
  } catch (e){ /* a motion fault must never blank the page */ }
  M.started = true; M.lastView = view; M.lastTheme = theme;
  if ((M.counts.size || M.barAnims.size || M.chartAnims.size) && !hidden()) kick();
}

/* ── the Motion switch, stored like the theme ─────────────────────────────────── */
export function motionSetting(){ return switchOn() ? "on" : "off"; }
export function setMotion(on){
  try { localStorage.setItem(MOTION_KEY, on ? "on" : "off"); } catch (e){}
  const d = doc(); if (d && d.body) d.body.setAttribute("data-motion", on ? "on" : "off");
}
export function initMotion(){
  const d = doc(); if (!d) return;
  if (d.body) d.body.setAttribute("data-motion", switchOn() ? "on" : "off");
  const touch = () => { M.lastInteract = nowMs(); };
  ["click", "keydown", "change", "input"].forEach(ev => { try { d.addEventListener(ev, touch, true); } catch (e){} });
}

/* test-only handles, not used by the page */
export const __motion = {M, scanNumbers, stepNumbers, scanBars, stepBars, scanLists, applyEnters, applyPings, applyAccents,
  scanCharts, stepCharts, scanLiveDot, parseNum, fmtLike, fmtShape, nowMs,
  reset(){ Object.assign(M, {started: false, lastView: null, lastTheme: null, lastInteract: -1e9});
    [M.nums, M.counts, M.tints, M.flips, M.bars, M.barAnims, M.lists, M.enter, M.accent, M.charts, M.chartAnims].forEach(m => m.clear());
    M.accentOrder.length = 0; M.pings.length = 0; }};
