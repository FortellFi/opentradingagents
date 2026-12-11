/** Formatting, escaping and the two DOM helpers everything else leans on.
 *
 * No imports: this is the bottom of the graph. */
export const $ = sel => document.querySelector(sel);
export const esc = s => String(s ?? "").replace(/[&<>"']/g,
  c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
export const MINUS = "−";
export const DASH = "—";
export const isNum = v => typeof v === "number" && isFinite(v);
export const sign = v => v > 0 ? "+" : v < 0 ? MINUS : "";
export const cls = v => v > 0 ? "up" : v < 0 ? "down" : "";
export const fmtPct = (v, d = 2) => isNum(v) ? `${sign(v)}${Math.abs(v).toFixed(d)}%` : DASH;
/** No sign: the sentence around it already says "made", "lost", "Up" or "worst drop". */
export const pct1 = v => isNum(v) ? `${Math.abs(v).toFixed(1)}%` : DASH;
export const lower1 = t => t.charAt(0).toLowerCase() + t.slice(1);
export const trim = (t, n) => t.length > n ? t.slice(0, n - 1).replace(/\s+\S*$/, "") + "…" : t;
/** Write only when it changed: re-setting innerHTML every tick would reset a <select>
 *  mid-choice and lose the caret in a text field. */
export function setHTML(el, html){
  if (!el || el._h === html) return false;
  el.innerHTML = html;
  el._h = html;
  return true;
}
