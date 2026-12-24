/** "Do nearby settings work too?" - a report-only robustness card for the backtest detail
 *  page, sitting inside "Is the edge real?" with the other context cards.
 *
 *  A strategy that only works at its one exact set of parameters was probably fitted to the
 *  past. This card nudges each numeric setting a little and shows how many neighbours still
 *  make money with at least half the steadiness. It is NOT an optimiser: it never names,
 *  ranks or suggests a best setting, and it never changes the verdict. The plain word leads,
 *  the jargon is a quiet sub-label, exactly like the neighbouring cards. Numbers over prose.
 *
 *  The data comes from dashboard/nearby.py, saved with the run. Runs saved before this check
 *  existed carry no `nearby`, so the card renders nothing and the page is unchanged.
 */
import {DASH, esc, isNum, pct1} from "./util.js";

const LABEL = {steady: "good", mixed: "warn", fragile: "bad"};
const LABEL_WORD = {steady: "Steady", mixed: "Mixed", fragile: "Fragile"};

/** A number formatted for a cell or a hover, signed for returns. */
const num = (v, d = 1) => isNum(v) ? v.toFixed(d) : DASH;
const ret = v => isNum(v) ? `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}%` : DASH;

/** The real change as a signed whole percent, e.g. "-20%". */
const chg = v => isNum(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}%` : "";

/** One nudged value as a small cell: a mark and the actual value, coloured held or not held.
 *  The mark (not colour alone) carries the same split for a colour-blind reader. The hover is
 *  the cell's own numbers, short and structured, and names the real change. Everything from a
 *  user's file (the value, the reason) is escaped; the tooltip is also rendered as text, not
 *  HTML (state.js showTip uses textContent), so a hostile reason is safe there too. */
function cell(c){
  const val = esc(String(c.value));
  if (!c.ran){
    const tip = `value ${val}${c.change_pct != null ? ` (${chg(c.change_pct)})` : ""} · could not run: ${c.reason || "no result"}`;
    return `<span class="nbcell na jar" data-tip="${esc(tip)}"><span class="mk" aria-hidden="true">–</span>${val}</span>`;
  }
  if (c.same){
    const tip = `value ${val}${c.change_pct != null ? ` (${chg(c.change_pct)})` : ""} · no effect, same result as the base run`;
    return `<span class="nbcell same jar" data-tip="${esc(tip)}">`
      + `<span class="mk" aria-hidden="true">=</span>`
      + `<span class="vh" style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)">no effect </span>`
      + `${val}</span>`;
  }
  const held = !!c.held;
  const tip = `value ${val}${c.change_pct != null ? ` (${chg(c.change_pct)})` : ""} · return ${ret(c.return_pct)} · `
    + `worst drop ${pct1(c.max_drawdown_pct)} · steadiness ${num(c.sharpe, 2)} · `
    + `${isNum(c.trades) ? c.trades : DASH} trades`;
  const mark = held ? "✓" : "✗";
  const word = held ? "held" : "did not hold";
  return `<span class="nbcell ${held ? "held" : "miss"} jar" data-tip="${esc(tip)}">`
    + `<span class="mk" aria-hidden="true">${mark}</span>`
    + `<span class="vh" style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)">${word} </span>`
    + `${val}</span>`;
}

/** One parameter: its own value, then a cell per nudged value, sorted low to high by value. */
function row(r){
  const ordered = (r.cells || []).slice().sort((a, b) => (a.value || 0) - (b.value || 0));
  const cells = ordered.map(cell).join("");
  return `<div class="nbrow"><div class="nblab"><b>${esc(String(r.param))}</b> <small>at ${esc(String(r.value))}</small></div>
    <div class="nbcells">${cells || `<span class="dnote">nothing to vary</span>`}</div></div>`;
}

export function nearbyCard(nb){
  if (!nb) return "";                                  // a run saved before this check: show nothing
  const head = (tag, note) => `<div class="dhead"><h2>Do nearby settings work too?</h2>${tag}${note}</div>`;

  // No edge to test, or no numeric settings: a quiet note, no label, no grid.
  if (!nb.has_edge || !nb.label){
    return `<div class="dcard">${head("", `<span class="dnote">robustness check</span>`)}
      <div class="dbody"><p class="dnote" style="margin:0">${esc(nb.says || "")}</p></div></div>`;
  }

  const c = nb.counts || {};
  const tag = `<span class="dtag ${LABEL[nb.label] || ""}">${esc(LABEL_WORD[nb.label] || nb.label)}, `
    + `${isNum(c.held) ? c.held : DASH} of ${isNum(c.ran) ? c.ran : DASH}</span>`;
  const rows = (nb.rows || []).map(row).join("");
  const notChecked = (nb.not_checked || []).length
    ? `<p class="dnote" style="margin-top:10px">Not checked: `
      + nb.not_checked.map(x => `${esc(String(x.param))} (${esc(x.reason)})`).join("; ") + `.</p>`
    : "";
  const notes = (nb.notes || []).length
    ? `<p class="dnote" style="margin-top:6px">${nb.notes.map(esc).join(" ")}</p>` : "";
  // Only when the base run itself passed: otherwise "N also clear your pass rules" reads as a
  // nudge to pick another setting, which this check must never do.
  const passLine = (nb.base_passes && isNum(c.held_pass))
    ? ` ${c.held_pass} of ${isNum(c.ran) ? c.ran : DASH} also clear your pass rules.` : "";

  return `<div class="dcard">${head(tag, `<span class="dnote">report only - never changes the verdict</span>`)}
    <div class="dbody">
      <div class="nbgrid">${rows}</div>
      <p class="dnote" style="margin-top:12px">${esc(nb.says || "")}${passLine}</p>
      ${notes}${notChecked}</div></div>`;
}
