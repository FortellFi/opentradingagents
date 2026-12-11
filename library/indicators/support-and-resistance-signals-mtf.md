**Support and Resistance Signals MTF** turns support and resistance zones into a live event feed. It locates swing highs and lows, builds zones around them, then stamps the chart with the four ways price meets a level: breakouts, tests, retests, and rejections. A Detection Timeframe input brings higher-timeframe structure onto the chart you actually trade, and optional Manipulation Zones highlight wicks that briefly push beyond a zone before price closes back within a margin.

## How to Trade the Support and Resistance Signals MTF?

- **Breakouts (non-repainting)**: price extends beyond a level; the signal's tooltip rates the bar's trading activity as high, average, or low against its recent volume average, so you can judge how much force was behind the break.
- **Retests**: after a breakout, price comes back to the level it broke, a classic decision point for entries and exits.
- **Tests**: price touches a zone and holds, evidence of the level's durability.
- **Rejections**: pin-bar patterns on elevated volume, flagged wherever they print, not only at a zone; at a zone they often mark reversals or trend continuation.

Each event is one of the standard level interaction reads, and running detection on a higher timeframe surfaces the levels that matter beyond your chart's own resolution.

## Support and Resistance Signals MTF Settings

- **Detection Timeframe**: scales the Detection Length by the ratio of the chosen timeframe to the chart's, so swings found on chart bars approximate higher-timeframe levels on the current chart.
- **Detection Length**: sets the swing levels detection length.
- **Check Previous Historical S&R Zone**: also checks for signals against the previous support and resistance zone.
- Per-signal options style Breakouts, Tests, Retests, and Rejections (visibility, color, size), and Manipulation Zones have their own toggle, margin, and support and resistance colors.

## Frequently Asked Questions

### How is this different from Levels with Breaks?

[Support and Resistance Levels with Breaks](/library/indicator/support-and-resistance-levels-with-breaks/) filters breaks through a volume oscillator and stops there. This successor rates the break bar's trading activity rather than filtering by it, and widens the signal set to tests, retests, and rejections, all with multi-timeframe detection.

### Do the breakout signals repaint?

No. Breakouts are marked on a non-repainting basis, and each one's tooltip rates the breakout bar's trading activity as high, average, or low so the significance of the move can be weighed as it happens.

### Where can I get the indicator?

It's free on the LuxAlgo Library. From this page you can also load it into Quant, our coding agent, and review how past signals lined up with the levels on your symbol. You can also copy the source code from this page and run it anywhere Pine Script® runs.