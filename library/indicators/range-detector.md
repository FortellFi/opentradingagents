**Range Detector** finds sideways ranges automatically and draws them as they form, sparing traders the manual work of boxing consolidation by hand. Each zone is anchored back to where the range began, a gray background stamps the exact bar of detection, and a dotted midline marks the equilibrium between the extremities.

## How to Trade the Range Detector?

- **Blue extremities**: the range is intact. Both boundaries are unbroken and edge-to-edge rotation remains in play.
- **Green extremities**: price has broken above the upper boundary, pointing to a potential uptrend.
- **Red extremities**: price has broken below the lower boundary, hinting at a developing downtrend.
- **Dotted midline**: the halfway mark between range maximum and minimum, a useful reference for judging rotations.

Extremities extend until a new range is detected, so previously broken levels keep serving as support and resistance long after the range resolves. When a fresh range overlaps an existing one, the two are merged and the earlier extremities are updated, keeping the chart coherent even in choppy conditions.

## Range Detector Settings

- **Minimum Range Length**: the minimum number of bars required before a range can be detected.
- **Range Width**: an ATR multiplier controlling detected width. Lower values isolate smaller ranges, higher values can produce false positives.
- **ATR Length**: the lookback of the Average True Range that defines that width.

## Frequently Asked Questions

### How does the Range Detector identify a range?

It checks whether every close within a user-defined window stays confined between the window's average close plus or minus an ATR-derived value. Once that holds for enough bars, the zone is highlighted in real time with its extremities and midline.

### Can I trade breakouts with it?

Yes, the extremity coloring is the cue, turning green or red the moment price escapes the zone. For a candle-level companion, [Range Breakout Signals (Intrabar)](/library/indicator/range-breakout-signals-intrabar/) times breaks from individual ranging candles.

### What does the Range Detector cost?

Nothing. It is free in the LuxAlgo Library, and you can load it into Quant, our coding agent, from this page to explore it further. You can also copy the source code from this page and run it anywhere Pine Script® runs.