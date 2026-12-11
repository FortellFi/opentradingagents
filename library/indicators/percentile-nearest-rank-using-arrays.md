**Percentile Nearest Rank Using Arrays** computes a rolling percentile rank the direct way: gather the last *Length* values, sort them, and return the value below which *Percentage*% of the window sits. Created with Alex Grover, it is less a signal generator than a statistical primitive from the order-statistic filters family: one input turns the same engine into a rolling median, a quartile envelope, or a rolling extreme.

## How to Trade the Percentile Nearest Rank Using Arrays?

- **Percentage 50**: plots the rolling median, a robust read of trend direction that a single outlier can't drag around.
- **Percentage 100**: returns the rolling maximum. For the rolling minimum, pick a percentage that rounds to the first rank (4 to 9 at the default Length of 15), because 0 wraps around to the maximum. These extremes are the statistics underneath stochastic normalization and Donchian-style channels.
- **Percentage 75 / 25**: the upper and lower rolling quartiles, bracketing the middle half of recent values.

Run two instances to frame a channel. The original release demonstrates a 75/25 interquartile band computed over a 100-bar window.

## Percentile Nearest Rank Using Arrays Settings

- **Length**: the rolling window: how many past data points are ranked.
- **Percentage**: the 0-100 threshold; the output is the value with Percentage% of the window below it.
- **Src**: the series the percentile is computed on.

## Frequently Asked Questions

### How exactly is the percentile computed?
The most recent Length values are sorted in ascending order and the element at index round(Percentage / 100 × Length) − 1 is returned, the subtraction adjusting for zero-based array indexing. That is the nearest-rank convention: the output is always an actual observed value, never an interpolation.

### Which classic tools can it reproduce?
Percentage 100 yields the rolling maximum and a percentage that rounds to the first rank (4 to 9 at the default Length of 15) yields the rolling minimum, the extremes that drive Donchian channels and the [Stochastic](/library/indicator/stochastic/), while 50 gives the rolling median. That makes it a compact base layer for building or sanity-checking channel and normalization logic.

### How do I access this indicator?
This indicator is free in the LuxAlgo Library. From this page you can also drop it into Quant, our coding agent, and experiment with windows and thresholds. You can also copy the source code from this page and run it anywhere Pine Script® runs.