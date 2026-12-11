**Fair Value Gap Absorption Indicator** watches each fair value gap after it forms, not just when it prints. Detection uses the classic three-candle pattern (a large central candle whose neighbors' wicks fail to overlap it), and the tool then keeps that imbalance highlighted until a new gap surfaces, measuring how much of the void price has worked back through along the way.

## How to Trade the Fair Value Gap Absorption Indicator?

- **New imbalance appears**: a displacement candle has left untraded space; expect price to be drawn back toward it before the move resumes.
- **Mitigation percentage climbs**: the gap is being repaired bar by bar. The overlay shows exactly how much absorption has occurred, a process that often spans several candles.
- **Gap fully absorbed**: with the inefficiency repaired, continuation in the original trend direction becomes the working scenario.
- **Historical gaps on**: keep prior imbalances visible to study how the instrument you trade typically treats them.

## Fair Value Gap Absorption Indicator Settings

- **Fair Value Gap Width Filter**: a multiplier that filters detections by gap size, tuning sensitivity up or down.
- **Display Percentage of Mitigation**: overlays the percent of each imbalance already absorbed directly on the chart.
- **Historical Fair Value Gaps**: keeps past gaps on display for review.
- Color options cover bullish and bearish imbalances and their mitigation states.

## Frequently Asked Questions

### Why is the width filter quiet early in the chart?

The filter is built on a fixed-length ATR calculation and needs 144 candles of data before it can act. Until that history exists, detections display without size filtering.

### How is this different from a standard gap detector?

A standard detector draws every gap and clears it when filled. This build concentrates on the current imbalance and quantifies its absorption in percent, trading breadth for depth. If you want the wide-angle map instead, [Liquidity Voids (FVG)](/library/indicator/liquidity-voids-fvg/) covers it.

### What does access cost?

Nothing. The indicator is free through the LuxAlgo Library, and it can be opened in Quant, our coding agent, straight from this page for hands-on testing. You can also copy the source code from this page and run it anywhere Pine Script® runs.