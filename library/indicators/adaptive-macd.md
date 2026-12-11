**Adaptive MACD** rebuilds MACD for markets that refuse to stay trending. A rolling R-squared coefficient continuously measures how directional price has been, and that reading drives a blending weight that reshapes the filter itself: high values keep it close to the traditional calculation and preserve long-term trends, low values shift it toward short-cycle detection so consolidation stops printing false momentum. The familiar anatomy survives intact: MACD line, signal line, histogram.

## How to Trade the Adaptive MACD?

- **MACD line above 0**: bullish momentum in force; below 0, the downtrend read applies.
- **Histogram**: the gap between MACD and signal lines. Watch it for crossovers and transitions in momentum.
- **Divergences**: highs or lows in price left unconfirmed by the oscillator flag potential reversals, read exactly as on the classic.

With matched fast and slow lengths, the adaptive version reacts to genuine structural change while filtering range noise: adaptive parameterization doing the regime work a fixed filter cannot.

## Adaptive MACD Settings

- **R2 Period**: observation window for the R-squared coefficient; larger periods classify trend versus range on a broader horizon.
- **Fast**: the short EMA interval. Lower values sharpen sensitivity.
- **Slow**: the long EMA interval. Higher values weight prolonged moves.
- **Signal**: smoothing applied to derive the signal line from the MACD line.

## Frequently Asked Questions

### When does it behave differently from the classic MACD?

In sideways conditions. While the market trends, the high R-squared reading keeps it near traditional behavior; when direction fades, the filter leans cyclical and screens out the whipsaws a fixed-parameter MACD prints in consolidation.

### Which traders is it built for?

Momentum and swing traders who want fewer noise signals in range-bound stretches, and systematic users who need one oscillator that adjusts to market structure instead of maintaining two tuned variants. If lag bothers you more than noise, [Zero Lag MACD](/library/indicator/zero-lag-macd/) attacks that trade-off instead.

### How do I access the Adaptive MACD?

Adaptive MACD is free on the LuxAlgo Library. From this page you can also open it in Quant, our coding agent, and experiment with the R2 Period on your usual markets. You can also copy the source code from this page and run it anywhere Pine Script® runs.