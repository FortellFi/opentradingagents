**Anchored Powered KAMA** rebuilds KAMA around calendar anchors: the adaptive average restarts each Hourly, Daily, Weekly, Monthly, or Yearly period, a power exponent deepens its flattening in sideways tape, and standard-deviation bands computed from the KAMA itself mark the period's extremes. One glance separates trending conditions from ranging ones.

## How to Trade the Anchored Powered KAMA?

- **Flat KAMA**: a horizontal average signals a ranging market. Anticipate reversals at the outer bands rather than chasing moves.
- **Sloped KAMA**: a rising or falling average marks trend; wait for pullbacks toward the KAMA and trade in the direction of its slope.
- **Band structure**: defaults plot solid bands at 2x deviations and dashed at 1x, grading how stretched price is within the current anchor period.

Anchoring is what makes it multi-timeframe: Hourly suits charts up to 2 minutes, Daily up to 15 minutes, Weekly up to 1 hour, Monthly up to 4 hours, and Yearly beyond that, with an automated option that picks the optimal period for your chart. It follows the anchored moving average principle, so every period gets its own clean read, and deviations are computed with Welford's algorithm. If auto-selection is disabled, keep the anchor aligned with the chart timeframe to avoid display errors.

## Anchored Powered KAMA Settings

- **Anchor Period**: Hourly, Daily, Weekly, Monthly, or Yearly.
- **Source**: the data series feeding the calculation.
- **Power Exponent** (default 2): the efficiency ratio is raised to this power to set the smoothing; higher values flatten the average more in sideways markets.
- **Bands Multiplier**: standard-deviation multiplier for the outer bands, with inner bands drawn at one less.

## Frequently Asked Questions

### What does the power exponent actually do?

It amplifies the filtering applied during sideways stretches, so the average goes quieter when price is going nowhere while still tracking directional moves. Lower values let the average follow price more closely, while the default of 2 emphasizes range detection.

### How does it compare with other adaptive averages?

Both adapt their smoothing to conditions, just differently. This build drives Kaufman's efficiency logic through a power exponent and calendar anchors, while the [Trend Regularity Adaptive Moving Average](/library/indicator/trend-regularity-adaptive-moving-average/) adapts on a rolling basis without anchor resets.

### Is the Anchored Powered KAMA free to use?

It is. Grab it from the LuxAlgo Library at no cost, and run it in Quant, our coding agent, directly from this page to see how anchor periods behave on your markets. You can also copy the source code from this page and run it anywhere Pine Script® runs.