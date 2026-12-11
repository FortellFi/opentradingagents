**FRAMA** plots John Ehlers' fractal adaptive moving average: an exponential smoother whose alpha is reset bar by bar by how rough (how fractal) the recent price path is, so one line acts slow in congestion and fast in trends. This build follows the published recipe of FRAMA (the dimension from a two-half box-counting comparison of highs and lows, alpha = exp(−4.6 × (D − 1)) clamped to 0.01–1) and adds an ATR-normalized slope read that splits the tape into bullish, bearish and flat phases.

## How to Trade the FRAMA?

- **Line color** (with Trend Regime Coloring on): bullish above the Flat Threshold, bearish below its negative, flat in congestion. Each phase transition is alertable.
- **Price crossings**: crossings of the Source (the bar midpoint by default) through the line carry more weight when the fractal dimension is low; optional triangles and alerts cover both directions.
- **Gradient intensity**: with Adaptive Gradient on, the line pales as the dimension rises toward 2 (noise) and saturates toward 1 (clean trend).

## FRAMA Settings

- **Source** (default hl2): the published filter smooths the bar midpoint; the dimension is always measured from highs and lows.
- **Window Length** (default 16): even lookback split into two halves for the dimension estimate; odd values round down. Longer windows steady the estimate but notice regime change later.
- **Flat Threshold** (default 0.05): one-bar slope, as a fraction of ATR, below which the line reads flat; raise it to demand steeper trends.
- **ATR Normalization Length** (default 14): ATR window that keeps the threshold consistent across symbols and timeframes.
- **Show Dashboard** (default enabled; Location Top Right, Size Small): regime, fractal dimension, effective alpha and its EMA-equivalent length.
- Style: **Trend Regime Coloring** (on), **Adaptive Gradient** (on), **Price / FRAMA Gradient Fill** (on), **Price Crossing Markers** (off), **Line Width** (2).

## Frequently Asked Questions

### How does FRAMA differ from VIDYA?

Both vary an EMA's speed with conditions, but [VIDYA](/library/indicator/vidya/) scales alpha from a momentum-based efficiency reading while FRAMA derives it from the fractal dimension of the price path itself. FRAMA's exponential map produces sharper transitions between stalled and fast behavior.

### What does the fractal dimension measure?

How completely price filled its recent range: near 1 the path is line-like (trending), near 2 space-filling (noise). The dashboard shows the live value with the alpha and EMA-equivalent length it implies.

### Which window length should I use?

The 16-bar default is the published setting, and the scale-free dimension keeps it consistent across timeframes. Lengthen it for steadier readings on noisy charts rather than retuning per market.