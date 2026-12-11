The **Momentum Cycle Sentry** renders momentum as something you can watch breathe: a mirrored oscillator plotted symmetrically around a zero line, built from three nested layers of EMA smoothing, whose cloud width expands as a move gains velocity and contracts as participation fades. Color carries the bias (teal for bullish conditions, coral for bearish) while adaptive volatility corridors replace the fixed thresholds of classic oscillators.

## How to Trade the Momentum Cycle Sentry?

- **Expanding teal cloud**: bullish momentum accelerating, trend-continuation conditions.
- **Expanding coral cloud**: the bearish equivalent.
- **Narrowing cloud**: weakening momentum or pre-breakout compression.
- **Neon Path glow**: when momentum cools against the trend, the candles dim and a dotted trace follows the pullback along the curve and its mirror, with X markers on the zero line anchoring its duration. Watch for re-expansion near equilibrium to rejoin the trend.
- **Dynamic OB/OS corridors**: standard-deviation zones flag statistically stretched conditions; curvature back toward zero from inside them is the mean-reversion cue.

## Momentum Cycle Sentry Settings

- **Base Length**: lookback of the momentum engine: shorter is faster, longer smooths toward macro cycles.
- **Smoothing**: EMA smoothing intensity across the layered structure.
- **Magnitude**: scales the oscillator's height for chart visibility.
- **Retracement Sensitivity**: how aggressively cooling cycles are detected.
- **OB/OS Lookback / Inner Multiplier / Outer Multiplier**: the volatility window and the two corridor boundaries.
- Style options cover bullish/bearish colors, base transparency, and candle coloring synced to the oscillator.

## Frequently Asked Questions

### Is it a trend-following or mean-reversion tool?

Both roles work: follow expanding clouds with the trend, or fade extremes when the oscillator curls back from the outer corridors. Because the corridors scale with volatility, readings stay relevant across quiet and fast markets alike.

### How does it relate to other LuxAlgo momentum tools?

It belongs to the library's [momentum family](/library/family/momentum/), alongside builds like the [Adaptive Momentum Oscillator](/library/indicator/adaptive-momentum-oscillator/). What sets the Sentry apart is the mirrored cloud, the retracement glow, and the standard-deviation corridors.

### Where can I get the Momentum Cycle Sentry?

It is freely available from the LuxAlgo Library. The page also supports launching it in Quant, our coding agent, to test momentum-cycle ideas immediately. You can also copy the source code from this page and run it anywhere Pine Script® runs.