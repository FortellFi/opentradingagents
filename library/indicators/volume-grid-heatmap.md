**Volume Grid Heatmap** converts a lookback window into a two-dimensional heat grid: rows are price levels, columns are time intervals, and each cell's color intensity reflects the volume traded there. Where a volume profile collapses the window into a single volume-at-price silhouette, the grid preserves the time axis, so a hot level reveals whether it was built by one violent burst or by steady interest across the whole range. Each bar's volume is distributed proportionally over the price rows its range overlaps, the grid is normalized against its busiest cell, and perceptually uniform colormaps keep the intensity scale honest.

## How to Trade the Volume Grid Heatmap?

- **Bright cells**: heavy participation at that price and time, zones that often act as support, resistance, or price magnets on a revisit; watch for bounces, absorption, or clean breaks.
- **Horizontal clusters**: sustained trade at one price across many intervals builds the kind of high-volume nodes that define structure rather than noise.
- **Isolated or vertical brightness**: a lone bright cell points to a sharp spike from news, liquidations, or aggressive orders; a vertical stack shows activity packed into one time window. Both lean short-term.

Typical uses include confirming breakout retests, refining pullback entries and stop placement, and fading moves away from strong liquidity clusters in range-bound conditions.

## Volume Grid Heatmap Settings

- **Lookback Bars**: the historical window measured. Shorter suits intraday work, longer exposes structural liquidity for swing trading.
- **Rows (Price)**: vertical precision; more rows sharpen individual levels, fewer merge them into broader zones.
- **Columns (Time)**: horizontal precision; more columns pinpoint when volume arrived, fewer simplify the overview.
- **Heatmap Theme / Transparency**: six perceptually uniform palettes (Viridis, Inferno, Magma, Plasma, Cividis, Turbo) plus grid opacity.

## Frequently Asked Questions

### What does the grid show that a profile can't?

A profile aggregates volume by price alone; the grid answers at what price and when. If you want the interval-by-interval idea with a point of control per column, the [Volume Profile Matrix](/library/indicator/volume-profile-matrix/) takes that route.

### Which markets suit it best?

Any liquid market with a reliable volume feed: crypto, equities, indices, futures. Liquidity clustering is most meaningful on heavily traded instruments.

### How do I get the Volume Grid Heatmap?

It's free to use via the LuxAlgo Library, no subscription needed. Add it to your chart and it slots into clean layouts and multi-indicator workflows alike. You can also copy the source code from this page and run it anywhere Pine Script® runs.