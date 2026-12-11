**Relative Strength Scatter Plot** places user-selected symbols on a four-quadrant graph of comparative relative strength against momentum, both measured versus a benchmark of your choice. Inspired by relative rotation graphs, it shows at a glance which markets lead, which are fading, and which are quietly building strength.

## How to Trade the Relative Strength Scatter Plot?

- **Green quadrant**: leading the benchmark, strong relative strength ratio with positive momentum.
- **Gray quadrant**: still ahead on strength but momentum is decaying, leadership at risk.
- **Blue quadrant**: lagging in strength while momentum improves, candidates rotating toward leadership.
- **Red quadrant**: lagging on both counts, the weakest corner of the graph.
- **Trails**: each symbol drags a configurable history behind it, so you watch its rotation through the quadrants rather than a single snapshot.

The RS-Ratio starts from the symbol's strength relative to the benchmark, smoothed with a linearly weighted moving average, normalized against a second WMA, and scaled by 100. RS-Momentum is derived from the ratio between the RS-Ratio and its own WMA, again scaled by 100: position on the X-axis, its momentum on the Y-axis.

## Relative Strength Scatter Plot Settings

- **Calculation Window**: the lookback used to compute the RS-Ratio and RS-Momentum metrics.
- **Symbols**: the tickers to plot, each line with its own visibility and color controls.
- **Benchmark**: the reference symbol, typically an index, that every computation compares against.
- **Trail Length**: how many historical data points each symbol displays.
- **Scatter Plot Resolution**: the horizontal breadth of the graph.

## Frequently Asked Questions

### What does a symbol sitting in the red quadrant mean?

It is trailing the benchmark in both relative strength and momentum. Watch whether its trail bends toward the blue quadrant. Improving momentum while still lagging is often the first step of a rotation back toward leadership.

### Is this an official Relative Rotation Graph?

No. It is inspired by Relative Rotation Graphs® but has no affiliation with JOOS Holdings B.V. It is LuxAlgo's own scatter construction of relative strength ratio versus momentum.

### How can I access it, and is there a crypto-focused alternative?

The indicator is free in the LuxAlgo Library. If your interest is crypto market share rather than rotation, the [Relative Crypto Dominance Polar Chart](/library/indicator/relative-crypto-dominance-polar-chart/) compresses dominance for up to ten coins into one polar view. You can also copy the source code from this page and run it anywhere Pine Script® runs.