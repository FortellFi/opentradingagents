# Linear-regression Channel

A Trend concept (Channels, lines & geometry) in the LuxAlgo Library, with 6 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Linear-regression Channel?

A linear-regression channel fits a straight line to price over a fixed lookback using ordinary least squares, the same fit described under [linear regression](https://www.luxalgo.com/library/concept/linear-regression/): the line that minimizes the sum of squared vertical distances to the closes. Parallel boundaries are then offset above and below that midline, most often by a multiple of the standard deviation of the residuals (how far closes actually sat from the line), sometimes by the maximum deviation, measured to the furthest high or low, so the channel encloses every bar in the window. The midline is the window's statistical trend; the offsets describe the typical spread around it.

Reading one is mechanical. The slope gives trend direction and steepness, the width gives volatility around that trend, and price's position inside the channel says how stretched the current bar is relative to its own fit. Two caveats keep it honest. The channel is only as good as its window: change the lookback and the slope, width, and apparent extremes all change with it. And because the whole segment is refit as new bars arrive, boundary touches that look precise in hindsight were drawn somewhere else when they printed.

## How to construct a linear-regression channel

The construction is fully mechanical, which is why most platforms automate it:

1. Choose a lookback of N bars and fit an ordinary least-squares line to the closes in that window; this is the channel midline.
2. Measure dispersion around the fit: compute the standard deviation of the residuals (close minus line value), or take the largest distance from the line to any high or low if the channel should contain every bar.
3. Draw parallels offset above and below the midline by the chosen multiple, commonly 1 to 2 standard deviations.
4. Refit on each new bar for the rolling version, or anchor the start to a fixed swing point; only a window with both ends fixed yields a drawing that stops changing.

## How it's calculated

A least-squares trendline fitted to the last N prices, with parallel bands offset a fixed number of standard deviations above and below it.

```
b = (N × Σ(i × P_i) - Σi × ΣP_i) / (N × Σ(i^2) - (Σi)^2)
a = (ΣP_i - b × Σi) / N
L_i = a + b × i
σ = sqrt(Σ(P_i - L_i)^2 / N)
Upper_i = L_i + k × σ
Lower_i = L_i - k × σ

  P_i: source price at window position i (typically close)
  i: position inside the window, i = 1 at the oldest bar to i = N at the current bar
  N: channel length in bars (commonly 100)
  Σ: sum over i = 1..N
  b: slope of the fitted line, in price units per bar
  a: intercept of the fitted line
  L_i: regression centerline value at position i
  σ: standard deviation of price around the centerline
  k: band width in standard deviations (commonly 2)
  Upper_i, Lower_i: upper and lower channel values at position i
```

The fit is recomputed on every new bar, so the whole channel redraws over its lookback window.

Variants offset the bands by the maximum absolute deviation instead of k × σ (the Raff Regression Channel), or divide by N - 2 when estimating σ.

A Pearson's R readout often accompanies the channel to grade how linear the window is.

## How traders use it

- As a trend qualifier: a steep, tight channel describes an efficient trend, a flat one a range; many traders only take pullback entries toward the midline when the slope agrees with their direction.
- As a stretch gauge: tagging the outer band marks price at an unusual distance from its own fit, the regression cousin of a high [z-score](https://www.luxalgo.com/library/concept/z-score/), and a common trigger for fade-back-to-midline trades in flat channels.
- As breakout context: a decisive close outside the channel says the current fit no longer contains price, either acceleration in-trend or the start of a [breakout](https://www.luxalgo.com/library/concept/breakout/) against it.
- As a comparison frame across lookbacks: nesting a short channel inside a longer one shows whether the near-term fit is rotating away from the higher-timeframe trend.

## Linear-regression Channel vs other channel tools

- **Standard-error Channel** (https://www.luxalgo.com/library/concept/standard-error-channel/): Same least-squares midline, but the offsets use the regression's standard error rather than a residual standard-deviation multiple. The two are close cousins and platforms mix the names; both narrow when the fit is tight.
- **Parallel Channel** (https://www.luxalgo.com/library/concept/parallel-channel/): Drawn by hand through selected swing pivots, so the boundaries encode a structure read and must touch the extremes. The regression channel is computed from every close and cares about the average miss, not the touches.
- **Bollinger Bands** (https://www.luxalgo.com/library/concept/bollinger-bands/): Bands around a moving average that bends with price, with width from rolling standard deviation. A regression channel is built around one straight line per window, so it states a trend hypothesis rather than following price.

## FAQ

### What deviation setting should a linear-regression channel use?

There is no canonical multiplier. One and two residual standard deviations are the common presets; two contains most closes when residuals are well behaved, which market data frequently is not. Raff's variant instead offsets by the largest deviation in the window, measured to the furthest high or low, so every bar is enclosed. Treat the setting as a description of the window, not a boundary price must respect.

### Do linear-regression channels repaint?

The live version does: the whole segment is refit on every bar, so past boundaries shift as new data arrives, and backtests that read the final drawing are using information that did not exist at the time. Anchoring the start stops the window from sliding, but the fit still updates as new bars extend it; only a channel with both ends fixed stops moving. The distinction matters for testing; see repaint-safe engineering.

### What is the midline of a linear-regression channel?

It is the least-squares line itself, the window's best straight-line fit to the closes. Its value at the current bar is what the [LSMA](https://www.luxalgo.com/library/concept/lsma/) plots as a moving average, so the channel can be read as an LSMA with dispersion bands drawn back across the whole window.

## Implementations in the Library

- Linear Regression Histogram (LuxAlgo): https://www.luxalgo.com/library/indicator/linear-regression-histogram/
- Periodic Linear Regressions (LuxAlgo): https://www.luxalgo.com/library/indicator/periodic-linear-regressions/
- Volume Profile Regression Channel (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-profile-regression-channel/
- Volumetric Regression Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/volumetric-regression-heatmap/
- Machine Learning Regression Trend (LuxAlgo): https://www.luxalgo.com/library/indicator/machine-learning-regression-trend/
- Linear Regression (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/linear-regression/

## Related concepts

- Trendline: https://www.luxalgo.com/library/concept/trendline/
- Parallel Channel: https://www.luxalgo.com/library/concept/parallel-channel/
- Gann Method: https://www.luxalgo.com/library/concept/gann-method/
- Fan Principle: https://www.luxalgo.com/library/concept/fan-principle/
- Standard-error Channel: https://www.luxalgo.com/library/concept/standard-error-channel/
- Polynomial Regression Band: https://www.luxalgo.com/library/concept/polynomial-regression-band/
- Andrews' Pitchfork: https://www.luxalgo.com/library/concept/andrews-pitchfork/
- Gann Fan & Angles: https://www.luxalgo.com/library/concept/gann-fan-and-angles/
- Gann Box: https://www.luxalgo.com/library/concept/gann-box/
- Gann Square of 9: https://www.luxalgo.com/library/concept/gann-square-of-9/

---

Source: https://www.luxalgo.com/library/concept/linear-regression-channel/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/