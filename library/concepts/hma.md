# HMA

Also known as: Hull moving average.
A Trend concept (Moving-average lineage) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the HMA?

The HMA (Hull Moving Average) is a low-lag moving average published by Alan Hull in 2005. It is built entirely from weighted moving averages: take a [WMA](https://www.luxalgo.com/library/concept/wma/) of half the chosen period, double it, subtract the full-period WMA, then smooth that raw series with a final WMA whose length is the square root of the period. The doubling-and-subtracting step extrapolates the average toward current price, cancelling most of the lag; the short final WMA tames the noise that extrapolation creates.

The result hugs price and turns quickly, which is why HMA slope, rather than price crossing the line, is the standard read: rising for bullish pressure, falling for bearish. The cost is overshoot. Because the formula is partly a projection, the HMA can hook beyond price at sharp V-turns and flip slope repeatedly in chop, where a slower [EMA](https://www.luxalgo.com/library/concept/ema/) would simply flatten.

The HMA matters because it is one of the cleanest published answers to the central moving-average trade-off, smoothness versus lag. It serves as a baseline in trend systems, as the fast leg in [moving average crossovers](https://www.luxalgo.com/library/concept/moving-average-crossovers/), and as a smoothing component inside other indicators, sitting alongside [ZLEMA](https://www.luxalgo.com/library/concept/zlema/) and [JMA](https://www.luxalgo.com/library/concept/jma/) in the low-lag branch of the moving-average family.

## How to calculate the HMA

The HMA takes one input, the period n, and is assembled from three weighted moving averages.

1. Compute two WMAs of price: one over the full period n and one over the half period n/2, rounded to an integer.
2. Form the raw de-lagged series: two times the half-period WMA minus the full-period WMA. This projects the average toward current price but leaves it noisy.
3. Smooth the raw series with a WMA whose length is the square root of n, rounded. The output is the HMA.
4. Read it by slope: charts commonly color the line by whether it rose or fell versus the prior bar, treating slope flips, not price crosses, as the event of interest.

## How it's calculated

A weighted moving average that removes most lag by extrapolating a half-length average past the full-length one, then smoothing the result over sqrt(n) bars.

```
raw_t = 2 × WMA(P, n/2)_t - WMA(P, n)_t
HMA_t = WMA(raw, sqrt(n))_t
WMA(X, m)_t = (Σ over i = 0..m-1 of (m - i) × X_(t-i)) / (m × (m + 1) / 2)

  HMA_t: Hull Moving Average at bar t
  P: source price series (typically close)
  raw_t: intermediate de-lagged series at bar t
  WMA(X, m)_t: m-period linearly weighted moving average of series X at bar t
  X: the series being averaged (P in step 1, raw in step 2); X_(t-i) is its value i bars back
  m: WMA length; takes the values n, n/2, and sqrt(n)
  n: HMA length (commonly 9; Alan Hull's own example used 16)
  i: lag offset inside the WMA window
  Σ: sum over i = 0..m-1
  t: current bar index
```

n/2 and sqrt(n) are rounded to whole numbers; platforms differ between rounding and truncating, which shifts values slightly.

The 2 × half-length minus full-length step is what cancels lag; the final sqrt(n) WMA restores smoothness.

The extrapolation makes the HMA overshoot around sharp turning points.

## How traders use it

- As a slope-based trend filter: take longs only while the HMA rises and shorts only while it falls. This is the most common deployment, usually drawn as a color-flip line, and is a faster, noisier cousin of the [MA slope filter](https://www.luxalgo.com/library/concept/ma-slope-filter/).
- As the fast leg of a crossover pair: an HMA crossing a slower average fires earlier than an EMA of the same length, at the price of more false crosses in ranges.
- As a baseline bias line: price closing above or below a mid-length HMA sets directional bias while entries come from other triggers; it reacts faster than the equivalent [dynamic S/R moving average](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/) but holds pullbacks less reliably.
- As a smoothing block inside other tools: HMA smoothing is regularly applied to oscillators, volume series, or volatility measures where a plain [SMA](https://www.luxalgo.com/library/concept/sma/) would add too much delay.

## HMA vs similar moving averages

- **EMA** (https://www.luxalgo.com/library/concept/ema/): The EMA reduces lag with exponential weighting but still trails price by construction. The HMA goes further by extrapolating, so it turns sooner and can overshoot; the EMA never overshoots but is always late.
- **ZLEMA** (https://www.luxalgo.com/library/concept/zlema/): Both are de-lagging constructions. ZLEMA removes lag by error-correcting the input to an EMA, while the HMA subtracts a full-period WMA from a doubled half-period WMA and re-smooths the result.
- **WMA** (https://www.luxalgo.com/library/concept/wma/): The WMA is the HMA's building block: a single linearly weighted average that still lags. The HMA combines three WMAs specifically to cancel that lag out.
- **JMA** (https://www.luxalgo.com/library/concept/jma/): Both target minimal lag with maximal smoothness. The JMA is an adaptive, proprietary filter that adjusts to market conditions, while the HMA is a fixed, fully public formula anyone can reproduce.

## FAQ

### What is a good HMA length?

There is no universal setting. Shorter lengths (roughly 9 to 21) are common when the HMA acts as a signal line, longer ones (55 and up) when it acts as a trend filter. Because the HMA already reduces lag, a long period behaves like a much shorter conventional average, so test lengths on your market rather than importing defaults.

### Does the Hull Moving Average repaint?

No. On closed bars the HMA is fixed. Its value on the live bar updates as that bar forms, like any moving average, so a slope flip seen mid-bar can vanish by the close. Evaluating signals only on closed bars is the standard repaint-safe practice.

### Is the HMA better than the EMA?

It is faster to turn, not better outright. The HMA's extrapolation buys earlier slope flips at the cost of overshoot and extra flips in choppy conditions. If a method needs a stable pullback anchor, the EMA's steady lag is often the more useful property. Which trade-off wins depends on the system, not the average.

### Why does the HMA use the square root of the period?

The final smoothing pass has to be long enough to tame the noise created by the two-WMA extrapolation but short enough not to reintroduce the lag that was just removed. Hull chose the square root of the period as that compromise, keeping the final window small relative to the full lookback.

### Can I use the HMA as support and resistance?

It is a weak choice for that job. Because it hugs price and overshoots at turns, price interacts with it constantly, so individual touches carry little information. Slower averages that price reaches only on pullbacks tend to serve better as dynamic levels; the HMA is better used for slope and bias.

## Implementations in the Library

- Hull Butterfly Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/hull-butterfly-oscillator/

## Related concepts

- SMA: https://www.luxalgo.com/library/concept/sma/
- EMA: https://www.luxalgo.com/library/concept/ema/
- Adaptive-lookback MA: https://www.luxalgo.com/library/concept/adaptive-lookback-ma/
- MA Envelope: https://www.luxalgo.com/library/concept/ma-envelope/
- SWMA: https://www.luxalgo.com/library/concept/swma/
- RMA: https://www.luxalgo.com/library/concept/rma/
- KAMA: https://www.luxalgo.com/library/concept/kama/
- JMA: https://www.luxalgo.com/library/concept/jma/
- ZLEMA: https://www.luxalgo.com/library/concept/zlema/
- T3: https://www.luxalgo.com/library/concept/t3/

---

Source: https://www.luxalgo.com/library/concept/hma/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/