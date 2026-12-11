**Island Reversal** hunts one of charting's most distinctive turning patterns: a cluster of bars marooned by a gap on either side, floating above or below the trend that produced it. The island reversal reads as abrupt exhaustion (the market jumped to an extreme, stalled, then jumped back the other way), and this build detects the bullish and bearish versions automatically, with filters that keep only the cleanest formations.

## How to Trade the Island Reversal?

- **Bearish island**: after an uptrend, price gaps up, consolidates, then gaps back down. The stranded bars mark a potential top.
- **Bullish island**: the mirror image at the end of a downtrend (a downside gap, a pause, then an upside gap).
- **Trend filter on**: only top islands in uptrends and bottom islands in downtrends qualify; raising Trend Length demands larger preceding moves.
- **Volume filter on**: requires more volume inside the island than in the prior trend, consistent with participation swelling near turns.

The two range filters shape the island itself. The Horizontality Filter runs a linear-regression R-squared test to demand genuinely sideways trade within the pattern, while the Volatility Filter bounds how wide the island's range may be relative to long-term volatility. Tighter values keep only compact, decisive islands.

## Island Reversal Settings

- **Trend Filter** and **Trend Length**: toggle trend-aware detection and set how large the preceding trend must be.
- **Volume Filter**: toggles the island-versus-trend volume requirement.
- **Horizontality Filter (R²)**: toggle plus threshold for how flat the island must trade.
- **Volatility Filter**: toggle plus multiplier bounding the island's range.
- **Style**: bullish and bearish colors with adjustable transparency.

## Frequently Asked Questions

### Should I run all the filters at once?

Each filter narrows detection, so stacking them yields rarer but cleaner signals. Loosen or disable filters when studying smaller timeframes or thin markets, and tighten them when you only want textbook formations at major extremes.

### What role do the gaps play in the signal?

They are the pattern: the island exists only because price gapped away and then gapped back, leaving anyone who chased the extreme cut off on the wrong side. To study that second, exhausting leg on its own, look at the [Exhaustion Gap](/library/indicator/exhaustion-gap/) tool, which tracks it in isolation.

### How can I access the Island Reversal indicator?

It is included free in the LuxAlgo Library. Loading it into Quant, our coding agent, from this page makes it easy to review detections on markets that gap often. You can also copy the source code from this page and run it anywhere Pine Script® runs.