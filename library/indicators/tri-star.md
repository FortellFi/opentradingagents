**Tri-star** hunts one of the rarest candlestick reversals with matching strictness. Three consecutive doji must each pass two body tests, the last candle before them must close on the trend side of a moving average, and the middle doji must gap beyond its neighbors, the defining feature of the tri-star, before a label, box and dashed stop line appear. Every strict pattern is then tracked forward to a confirming close, a timeout or an invalidation.

## How to Trade the Tri-star?

- **Pattern completes**: the third doji seals the signal (conviction has drained from the trend), a caution flag, not yet an entry.
- **Confirmation**: a decisive close beyond the third doji inside the confirmation window prints a triangle; the middle doji's extreme provides the stop.
- **Invalidation**: a close accepted beyond the middle doji extreme reinstates the prior trend and crosses the setup out, even after confirmation.
- **Loose variant**: optionally flags three doji stalling at an extreme without the clean gap, a milder note for confluence, drawn lighter and without stop tracking.

## Tri-star Settings

- **Maximum Doji Body %** (default 5): body ceiling as a share of the bar's range. Anything larger is a spinning top.
- **Maximum Body vs Average** (default 0.25) **x SMA** (default 14): each body must also stay under this multiple of the average real body.
- **Gap Basis** (default Real Bodies): the classical body-gap star rule; Full Candles (incl. Wicks) demands a shadow-inclusive gap.
- **Detect Loose Tri-Stars** (default off): adds the gapless variant.
- **Trend SMA Length** (default 50): average establishing the preceding advance or decline.
- **Confirmation Window (Bars)** (default 3): bars allowed for the confirming close.
- Style: **Highlight Pattern Candles** (on) and **Stop / Invalidation Level** (on).

## Frequently Asked Questions

### How does a tri-star differ from an Abandoned Baby?

The [Abandoned Baby](/library/indicator/abandoned-baby/) strands one doji between two decisive candles that gap away on both sides, an indecisive bar inside a directional story. The tri-star is three indecisive bars with the gap in the middle, which is why the build insists on separate confirmation.

### Why do I almost never see a strict signal?

A strict tri-star needs three straight bars with near-equal opens and closes plus a gapping middle doji, a combination liquid markets rarely print. Loosening the doji or gap rules manufactures signals out of ordinary chop, which the loose variant contains.

### What happens if the confirmation window expires?

The tracked setup is dropped quietly (no triangle, no cross) and its stop line stops extending. A fresh strict tri-star in the same direction replaces whatever is still tracked.