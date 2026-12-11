**Williams A/D** accumulates a simple per-bar verdict (how much ground the close won from the true low on up-closes, or surrendered from the true high on down-closes) into the running line Larry Williams read for quiet accumulation and distribution. This is the first faithful rendering of Williams A/D in its original price-only form: the line colors by its own direction, an optional moving average smooths it, and regular divergences against price are detected from pivots, drawn dashed and labeled.

## How to Trade the Williams A/D?

- **Bullish divergence**: price stamps a lower low but the line bottoms higher, the primary application, alerted when the confirming pivot completes.
- **Bearish divergence**: a higher price high against a lower high on the line, likewise drawn and alerted.
- **Smoothing crosses**: the line crossing its moving average reads slope-regime turns after long drifts, with alerts both ways.

Only direction, slope and divergence carry information, never the absolute level.

## Williams A/D Settings

- **Volume-Weighted Variant** (default off): the original uses no volume at all; enable to multiply each bar's contribution by volume.
- **Smoothing Method** (default EMA) and **Smoothing Length** (default 20): the moving average of the line; None disables it.
- **Show Divergences** (default on): draw and label regular divergences.
- **Pivot Lookback** (default 5): bars each side confirming a pivot on the line; higher values return more significant pivots, later.
- **Maximum Pivot Distance** (default 60): furthest apart two compared pivots may sit.
- Style: **Directional Coloring** (on) and **Gradient Fill** (on) between line and smoothing.

## Frequently Asked Questions

### How is Williams A/D different from the Accumulation/Distribution Line?

The [Accumulation/Distribution](/library/indicator/accumulation-distribution/) line scales every bar's contribution by volume and by the close's position inside that bar's range. Williams' construction ignores volume and measures the close against the true low or high (extended across gaps by the previous close), so gaps register, and volume stays optional.

### Why does the line's value look arbitrary?

Because it is: the sum is seeded at zero on the first loaded bar, so more history shifts every reading. The build leaves the scale raw on purpose: slope, turns and divergence are the whole read; comparisons across symbols mean nothing.

### When should I enable the volume weighting?

When each bar's verdict should scale with participation rather than bar anatomy alone. The price-only default is the faithful original; the weighted variant behaves more like other cumulative volume-flow lines while keeping the up-close and down-close logic.