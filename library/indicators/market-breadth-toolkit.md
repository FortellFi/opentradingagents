**Market Breadth Toolkit** reads the market's pulse from advance/decline internals: how many of an exchange's issues rose versus fell, and with how much volume behind them. Six thrust measures, each computable on NYSE or NASDAQ data, add up to twelve distinct market perspectives, with divergence detection active out of the box and fixed signal levels you are free to reshape.

## How to Trade the Market Breadth Toolkit?

- **Wait for the thrust**: a [breadth thrust](/library/concept/breadth-thrusts/) is a large impulse in participation, often marking the beginning of a bullish trend.
- **Deemer Breakaway Momentum**: signals when the advancing/declining ratio exceeds 1.97 on 10-day averages or 1.72 on 20-day averages.
- **Zweig measures**: Breadth Thrust divides advancing issues by advancing plus declining; Market Thrust subtracts declining issues times down volume from advancing issues times up volume for a participation-weighted impulse.
- **Whaley thrusts**: Advance Decline Thrust and Up/Down Volume Thrust trigger when readings reach extremes.
- **Divergences**: when price presses on while breadth fades, the toolkit marks the disagreement, a sign participation may be thinning.

The default preset, Zweig's Breadth Thrust with divergences enabled, is a ready-made starting point for monitoring market shifts.

## Market Breadth Toolkit Settings

- **Breadth**: selects one of the six breadth thrust measurement methods.
- **Data**: toggles between NYSE and NASDAQ data.
- **Divergences**: enables or disables detection and exposes its configuration.
- **Use Fixed Levels**, **Top Level** and **Bottom Level**: toggle fixed levels, set top and bottom values, and choose a Levels Style (dashed, dotted, or solid).
- **Breadth Colors** and **Divergence Colors** adapt the styling.

## Frequently Asked Questions

### Can I tune the thrust thresholds?

Yes. Enable fixed levels and set your own top and bottom values to experiment beyond the published ones. Comparing original and adjusted thresholds side by side is a quick way to explore new market approaches.

### How do breadth signals combine with price-based tools?

Breadth counts how many stocks join a move, while [a technicals-based sentiment gauge](/library/indicator/market-sentiment-technicals/) such as Market Sentiment Technicals measures how hard price itself is pushing. Agreement between the two carries more weight than either read alone.

### Is the Market Breadth Toolkit free?

Yes. It sits in the free tier of the LuxAlgo Library, so you can load it from this page at no cost and start reading exchange internals immediately. You can also copy the source code from this page and run it anywhere Pine Script® runs.