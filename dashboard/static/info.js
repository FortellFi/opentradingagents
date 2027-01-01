/** One shared info button and its popover, used everywhere.
 *
 *  `info(text, label)` returns the only info-icon markup in the app: a small circled "i"
 *  (class `.itip`) that opens a short readable popover on hover, click, tap and keyboard focus.
 *  The popover (#tipbox) is a single body-level box, so it escapes panels and drawers that clip
 *  overflow and sits above windows in z-order. It flips above/below near an edge, stays inside
 *  the window, wraps at about 280px, closes on Escape, on an outside click and on leaving, and
 *  survives the page's periodic repaint without flicker (it reattaches to a live icon by its
 *  stable data-tip when the old node is replaced).
 *
 *  `itip` is kept as an alias so the many existing call sites need no change. */
import {$, esc} from "./util.js";

/* The markup. One look everywhere: same size, upright "i", colour, spacing and vertical centring.
   A click on the icon must never trigger the control it sits in, so it is a real <button> and the
   click handler below stops the event. */
export const info = (text, label) => text
  ? `<button type="button" class="itip" aria-label="${esc(label || "More information")}" aria-expanded="false" data-tip="${esc(text)}"></button>`
  : "";
export const itip = info;

export const TIP = {el: null, pinned: false, key: null};

export function showTip(el, pinned){
  const box = $("#tipbox");
  if (!box) return;
  if (TIP.el && TIP.el !== el) hideTip(true);
  TIP.el = el; TIP.pinned = !!pinned; TIP.key = el.dataset.tip || "";
  box.textContent = el.dataset.tip || ""; box.hidden = false;
  el.setAttribute("aria-describedby", "tipbox"); el.setAttribute("aria-expanded", "true");
  position(el, box);
}
function position(el, box){
  const r = el.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
  const vw = document.documentElement.clientWidth, vh = innerHeight;
  // above when it fits, else below: never over the icon's own row
  const top = r.top - h - 8 >= 8 ? r.top - h - 8 : Math.min(r.bottom + 8, Math.max(8, vh - h - 8));
  box.style.top = top + "px";
  box.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, vw - w - 8)) + "px";
}
export function hideTip(force){
  if (!TIP.el || (TIP.pinned && !force)) return;
  if (TIP.el.isConnected){ TIP.el.removeAttribute("aria-describedby"); TIP.el.setAttribute("aria-expanded", "false"); }
  TIP.el = null; TIP.pinned = false; TIP.key = null;
  const box = $("#tipbox"); if (box) box.hidden = true;
}
/* .jar / .tipterm / .vc-nl also carry a data-tip and share this one popover; .jdelay (the
   signal-to-order line under a trade) carries the delay breakdown the same way. */
export const tipOf = e => e.target && e.target.closest ? e.target.closest(".itip,.jar,.tipterm,.vc-nl,.jdelay") : null;

// hover and focus reveal the popover only on devices that truly hover with a fine pointer; on
// touch it shows on a deliberate tap (the click handler pins it) and dismisses when you tap away
const CAN_HOVER = window.matchMedia("(hover:hover) and (pointer:fine)").matches;
document.addEventListener("mouseover", e => { if (!CAN_HOVER) return; const t = tipOf(e); if (t && !TIP.pinned) showTip(t, false); });
document.addEventListener("mouseout", e => { if (!CAN_HOVER) return; if (tipOf(e)) hideTip(false); });
document.addEventListener("focusin", e => { if (!CAN_HOVER) return; const t = tipOf(e); if (t && !(TIP.pinned && TIP.el === t)) showTip(t, false); });
document.addEventListener("focusout", e => { if (!CAN_HOVER) return; if (tipOf(e)) hideTip(true); });
document.addEventListener("click", e => {
  const t = tipOf(e);
  if (!t){ hideTip(true); return; }
  e.preventDefault(); e.stopPropagation();
  if (TIP.el === t && TIP.pinned) hideTip(true); else showTip(t, true);
}, true);
document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip(true); });
addEventListener("scroll", () => hideTip(true), true);
addEventListener("resize", () => hideTip(true));

/* The page repaints about every 2s and may replace the icon node under an open popover. Rather
   than flicker the box off, hop it to the fresh icon that carries the same text, keeping it in
   place. Called from the paint loop (see state.js). */
export function keepTip(){
  if (!TIP.el || TIP.el.isConnected) return;
  const key = TIP.key;
  const next = key ? [...document.querySelectorAll(".itip,.jar,.tipterm,.vc-nl,.jdelay")].find(n => n.dataset.tip === key) : null;
  if (next){ const pinned = TIP.pinned; TIP.el = null; showTip(next, pinned); }
  else hideTip(true);
}

// On touch devices a native title tooltip can appear on tap and linger. Strip title attributes as
// content renders so none shows; the structured popover above replaces them.
if (!CAN_HOVER){
  const stripTitles = n => { if (!n || n.nodeType !== 1) return;
    if (n.hasAttribute("title")) n.removeAttribute("title");
    if (n.querySelectorAll) n.querySelectorAll("[title]").forEach(m => m.removeAttribute("title")); };
  if (document.body) stripTitles(document.body);
  new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(stripTitles))).observe(document.documentElement, {childList: true, subtree: true});
}
