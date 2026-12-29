/** "Why so few trades?" - a report-only funnel for the backtest detail page, sitting inside
 *  "Is the edge real?" with the other context cards.
 *
 *  When a backtest makes far fewer trades than the pass rules want, the honest next move is
 *  not to loosen a random filter (that is curve fitting, and every change is a new try in the
 *  luck check), it is to SEE where the candles went. This card shows the funnel in numbers
 *  first - candles, flat and asked, entry signals, trades - then, when the code can tell them
 *  apart, the top few places a hold was decided, each with its count and a thin share bar.
 *  Numbers over prose, short structured hovers, exactly like the neighbouring cards.
 *
 *  The data comes from dashboard/fewtrades.py, saved with the run only when --why-few ran, so
 *  a run without it carries no `why_few` and this card renders nothing. All code text (a
 *  condition, a reason, a source line) is escaped.
 */
import {esc, isNum} from "./util.js";

const shareTxt = v => isNum(v) ? Math.round(v * 100) + "%" : "";

const fwNum = n => isNum(n) ? n.toLocaleString("en-US") : "n/a";

/** The shortest honest name for a place: the strategy's own reason, else the nearest `if`, else
 *  what it means. Only code is set as code. Escaped for safe HTML. */
function placeLabel(p){
  const code = p.condition, words = p.reason || p.where || "one place";
  return code ? `<code>${esc(String(code))}</code>` : `<span class="fwwords">${esc(String(words))}</span>`;
}

export function whyFewCard(wf){
  if (!wf) return "";                                   // a run without the funnel: show nothing
  const head = `<div class="dhead"><h2>Why so few trades?</h2></div>`;
  // Refused (a rank strategy): a quiet sentence, no funnel.
  if (wf.available === false)
    return `<div class="dcard">${head}<div class="dbody"><p class="dnote" style="margin:0">${esc(wf.says || "")}</p></div></div>`;

  const tile = (label, n, sub, tip) => `<div class="btv-tile"><div class="btv-tl jar" data-tip="${esc(tip)}">${esc(label)}</div>`
    + `<div class="btv-tb">${fwNum(n)}</div><div class="btv-ts">${esc(sub)}</div></div>`;
  const sig = wf.entry_signals || 0, made = wf.became_trade || 0;
  const tiles = `<div class="btv-tiles fwtiles">`
    + tile("Candles", wf.candles, `${fwNum(wf.not_asked)} warm-up`, "Every candle in the backtest. Warm-up: too early for the rules to be asked, and the last one.")
    + tile("In a trade", wf.in_trade, "holding a position", "Candles spent holding a position. A long hold leaves fewer chances to enter.")
    + tile("Free to enter", wf.flat_asked, `${fwNum(wf.flat_hold)} held back`, "No position open, and the rules were asked.")
    + tile("Entry signals", sig, sig && made === sig ? "all became trades" : `${fwNum(made)} became trades`, "Free candles where the rules said to enter.")
    + `</div>`;

  const r = wf.refused || {};
  const lost = [[r.stop_gap, "opened past the stop"], [r.at_target, "opened at or past the target"],
                [r.no_stop, "had no stop"], [r.size_zero, "had a size of zero"],
                [wf.short_not_allowed, "short, switched off"], [wf.event_pause, "held by the event pause"]].filter(([n]) => n > 0);
  const refused = lost.length ? `<div class="fwsub dnote">Refused</div><p class="fwline">${lost.map(([n, w]) => `${fwNum(n)} ${esc(w)}`).join(" · ")}</p>` : "";

  let holds = "";
  const pooled = wf.holds_by === "pooled", places = (wf.hold_places || []).slice(0, 5);
  if (!pooled && wf.flat_hold && (wf.holds_by === "reason" || wf.holds_by === "code") && places.length){
    const max = Math.max(1, ...places.map(p => p.count || 0)), more = (wf.hold_places || []).length - places.length;
    holds = `<div class="fwsub dnote">What held it back${more > 0 ? ` (top 5 of ${places.length + more})` : ""}</div><div class="fwbars">`
      + places.map(p => `<div class="fwrow"><div class="fwrl"${isNum(p.line) ? ` data-tip="${esc("signal.py, line " + p.line)}"` : ""}>${placeLabel(p)}</div>
        <div class="fwbar" aria-hidden="true"><b style="width:${Math.max(3, Math.round((p.count || 0) / max * 100))}%"></b></div>
        <div class="fwrc">${fwNum(p.count)}<small>${shareTxt(p.share)}</small></div></div>`).join("") + `</div>`;
  } else if (!pooled && wf.flat_hold && wf.holds_by === "one_place"){
    holds = `<p class="dnote" style="margin:14px 0 0">This strategy decides in one place, so the code cannot tell its conditions apart.</p>`;
  }
  const none = pooled && (wf.no_signal_markets || []).length
    ? `<div class="fwsub dnote">No entry signal on</div><p class="fwline">${wf.no_signal_markets.map(m => esc(String(m))).join(", ")}</p>` : "";
  return `<div class="dcard">${head}<div class="dbody">${tiles}${holds}${refused}${none}</div></div>`;
}
