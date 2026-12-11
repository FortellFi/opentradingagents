The **Choppiness Index** quantifies whether price is trending or ranging on a 0 to 100 scale. It sums true ranges across the lookback, measures that total against the window's overall high-low span, and log-normalizes the ratio so the theoretical bounds hold at any length. Congested, overlapping bars drive the index toward 100; efficient travel in one direction pulls it toward 0. The build plots E.W. Dreiss's standard formula without alteration, using the classic length of 14 and the conventional 61.8 and 38.2 reference bands with a shaded zone between them.

## How to Trade the Choppiness Index?

- **CHOP above the Upper Band (61.8)**: congested tape: favor range tactics, fade extremes, stand down on fresh trend entries.
- **CHOP below the Lower Band (38.2)**: efficiently directional movement: trend entries and trailing exits have the wind at their back.
- **Inside the shaded band**: ambiguous conditions; neither regime has claimed the tape.
- **Rolling over from high readings**: after a long stay above the upper band, a downturn hints the congestion is resolving. Watch for breakout attempts.
- **Rising during an open trend trade**: persistence is fading, a common cue to tighten stops or take partials.

The index summarizes the whole lookback and reacts with a delay: even an explosive breakout bar takes a few bars to pull it down.

## Choppiness Index Settings

- **Length** (default 14): the window for both the true-range sum and the highest-high to lowest-low span. Shorter lengths re-classify quickly but flicker; longer ones give stable calls later.
- **Upper Band** (default 61.8): the threshold above which readings count as choppy.
- **Lower Band** (default 38.2): the threshold below which readings count as trending.

## Alerts

The script declares two alert conditions: **Trending Market**, when the index crosses below the lower band, and **Choppy Market**, when it crosses above the upper band.

## Frequently Asked Questions

### Does the Choppiness Index show trend direction?

No. A hard, efficient sell-off reads as trending just like a clean rally, and quiet drift reads choppy regardless of lean. Pair it with a directional tool, and let CHOP decide whether trend tactics should be trusted.

### How is the Choppiness Index different from ADX?

ADX rises with persistent directional movement and carries the +DI/-DI direction lines; CHOP rises with congestion and has no direction. Together they can vote: low CHOP with rising ADX is a stronger trend claim than either alone.

### Why are the bands set at 61.8 and 38.2?

The levels are Fibonacci conventions rather than statistical properties, and both are plain inputs here. Widening the gap between the bands reduces false regime flips; narrowing it makes the index commit to a label more often.