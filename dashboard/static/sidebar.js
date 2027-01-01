/* The left sidebar can collapse to a narrow rail (logo, version, the open control, the page icons
 * and the goal ring) and open again to the full list. The choice is remembered and applied before
 * the first paint (an inline script in the page head sets data-side on <html>), so there is no jump
 * on load. This module only wires the toggle, keeps the aria state and the hover labels in step, and
 * lets the charts take the freed or returned width. Nothing in the sidebar is removed: the page
 * names become hover labels, the nav counts become small corner badges, and the account notice and
 * goal stay reachable as icons. The nav items are read from the DOM, never a hardcoded list, so a
 * page added elsewhere is carried along. */
import {$} from "./util.js";

const KEY = "ota.side";
const root = () => document.documentElement;
export const sideCollapsed = () => root().getAttribute("data-side") === "collapsed";

function apply(on, persist){
  root().setAttribute("data-side", on ? "collapsed" : "open");
  const btn = $("#sideToggle");
  if (btn){
    btn.setAttribute("aria-expanded", on ? "false" : "true");
    const word = on ? "Expand sidebar" : "Collapse sidebar";
    btn.setAttribute("aria-label", word);
    btn.title = word;
  }
  // collapsed: the page name is only a hover label, read from each item's own text (not a fixed list)
  document.querySelectorAll(".side .nav button").forEach(b => {
    const name = (b.textContent || "").trim();
    if (on && name) b.title = name; else b.removeAttribute("title");
  });
  if (persist){ try { localStorage.setItem(KEY, on ? "collapsed" : "open"); } catch (e){} }
  // the body now has more or less room: let the charts redraw to it
  try { window.dispatchEvent(new Event("resize")); } catch (e){}
}

export function wireSidebar(){
  // honour the pre-paint choice (default open) and bring the aria state and hover labels into step
  apply(sideCollapsed(), false);
  const btn = $("#sideToggle");
  if (btn) btn.addEventListener("click", () => apply(!sideCollapsed(), true));
  // an optional shortcut: "[" toggles, but never while typing in a field
  document.addEventListener("keydown", e => {
    if (e.key !== "[" || e.metaKey || e.ctrlKey || e.altKey) return;
    const t = e.target || {}, tag = (t.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || t.isContentEditable) return;
    e.preventDefault(); apply(!sideCollapsed(), true);
  });
}
