# FRAMA

Also known as: fractal adaptive MA.
A Trend concept (Moving-average lineage) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is FRAMA?

FRAMA, the fractal adaptive moving average, is John Ehlers' adaptive smoother: an [EMA](https://www.luxalgo.com/library/concept/ema/) whose smoothing factor is recomputed every bar from the estimated fractal dimension of recent price. The dimension is estimated with a box-counting shortcut that compares the high-low range of the full window against the ranges of its two halves. A dimension near 1 says price traced something close to a straight line; near 2 says it filled space like noise.

Ehlers, an engineer who spent a career applying digital signal processing to markets, introduced FRAMA in the mid-2000s within a filter family that includes the MESA adaptive averages and the [Ehlers SuperSmoother](https://www.luxalgo.com/library/concept/ehlers-supersmoother/). The premise borrows from Mandelbrot: price paths are roughly self-similar, so if roughness can be measured, it can drive the filter.

The mechanics map the dimension through an exponential so the smoothing factor runs from about 0.01 (nearly flat) in the choppiest conditions to 1 (hugging price) in the cleanest trends, with 16 bars as the published window. The design goal is the standard adaptive-MA bargain: track trends with little lag and flatten through congestion. Kaufman's KAMA chases the same goal from an efficiency ratio, and Chande's VIDYA from momentum; FRAMA keys it to fractal geometry instead.

Why it matters: a fixed-length average commits to one point on the lag-versus-smoothness dial, while an adaptive average turns the dial automatically. In regime terms, FRAMA tries to act like a fast average whenever a [trend regime](https://www.luxalgo.com/library/concept/trend-regime-label/) is in force and like a nearly flat long one when it is not. The bargain is imperfect: the dimension estimate is backward-looking, so FRAMA is late precisely when regimes change, which is when it matters most.

## How to calculate FRAMA

The published construction uses an even-length window and produces one dimension estimate, and one smoothing factor, per bar.

1. Choose an even window N (Ehlers used 16) and split it into two halves of N/2 bars each.
2. Compute three normalized ranges: each half's highest high minus lowest low, divided by N/2 (call them N1 and N2), and the full window's range divided by N (N3).
3. Estimate the fractal dimension: D = (log(N1 + N2) - log(N3)) / log(2).
4. Convert to a smoothing factor alpha = exp(-4.6 x (D - 1)), clamp it between 0.01 and 1, then update FRAMA = alpha x price + (1 - alpha) x prior FRAMA.

## How it's calculated

A moving average whose smoothing speed adapts to the estimated fractal dimension of price, fast in trends and slow in congestion.

```
N1_t = (max(H over the most recent N/2 bars) - min(L over the most recent N/2 bars)) / (N/2)
N2_t = (max(H over the N/2 bars before those) - min(L over the same N/2 bars)) / (N/2)
N3_t = (max(H over all N bars) - min(L over all N bars)) / N
D_t = (log(N1_t + N2_t) - log(N3_t)) / log(2)
alpha_t = exp(-4.6 × (D_t - 1)), clamped so 0.01 <= alpha_t <= 1
FRAMA_t = alpha_t × P_t + (1 - alpha_t) × FRAMA_(t-1)

  H: bar high price
  L: bar low price
  P_t: source price (Ehlers uses the bar midpoint (H + L) / 2; close is also common)
  t: bar index
  N: window length in bars, must be even (default 16)
  N1_t: normalized range of the most recent N/2 bars
  N2_t: normalized range of the N/2 bars before those
  N3_t: normalized range of the full N bar window
  D_t: estimated fractal dimension of the price path, between 1 and 2
  alpha_t: adaptive smoothing factor
  FRAMA_t: filter output on bar t, seeded with P_t at the start (FRAMA_(t-1) is its prior value)
  log: natural logarithm (any base gives the same D_t since the ratio cancels it)
  exp: exponential function, e raised to the given power
```

Introduced by John Ehlers (2005); the constant 4.6 makes alpha_t run from about 0.01 when D_t = 2 (choppy) up to 1 when D_t = 1 (trending).

At alpha_t = 1 the filter equals price, and at the 0.01 floor it behaves like a roughly 200 period EMA.

Modified variants map D_t to an EMA period between user chosen fast and slow limits instead of the fixed 0.01 floor.

## How traders use it

- As a regime-aware trend line: swapped in for a fixed [SMA](https://www.luxalgo.com/library/concept/sma/) or EMA in [slope](https://www.luxalgo.com/library/concept/ma-slope-filter/) and crossover systems so the line accelerates in clean trends and stalls in chop, trimming some whipsaws, though not all, since the dimension estimate itself lags regime changes.
- As a congestion gauge: the effective alpha, or the fractal dimension behind it, is monitored directly; a flat FRAMA with price oscillating across it is read as ongoing congestion rather than signal.
- As [dynamic support and resistance](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/) in trends, like other adaptive averages, with the usual caveat that such lines are references, not certainties.
- In [crossover systems](https://www.luxalgo.com/library/concept/moving-average-crossovers/): paired with a slower fixed average or a second longer-window FRAMA, the adaptive line supplying the fast leg and the fixed line the baseline trend.
- As a band centerline: implementations like DonovanWall's Fractal Adaptive Moving Average Bands widen the line into an [MA envelope](https://www.luxalgo.com/library/concept/ma-envelope/)-style channel, so congestion shows up as price oscillating in a flat band.

## FRAMA vs other moving averages

- **EMA** (https://www.luxalgo.com/library/concept/ema/): A fixed EMA applies a constant alpha chosen once, so its lag is the same in trend and chop. FRAMA is an EMA whose alpha is recomputed every bar from the fractal dimension, behaving like a fast EMA in clean trends and a very slow one in congestion.
- **Adaptive-lookback MA** (https://www.luxalgo.com/library/concept/adaptive-lookback-ma/): Adaptive-lookback averages change their effective length from some regime statistic: volatility, efficiency, or dominant cycle. FRAMA belongs to this family; its distinguishing statistic is estimated fractal dimension, with Kaufman's KAMA and Chande's VIDYA the best-known siblings.
- **Ehlers SuperSmoother** (https://www.luxalgo.com/library/concept/ehlers-supersmoother/): Also by Ehlers, the SuperSmoother is a fixed two-pole filter designed to strip high-frequency noise with minimal lag; it does not adapt to regime. FRAMA filters less surgically but re-tunes itself bar by bar; the two solve different problems and are sometimes combined.
- **Supertrend** (https://www.luxalgo.com/library/concept/supertrend/): Supertrend is a volatility-offset trailing line that flips sides mechanically, designed as a stop-and-signal system. FRAMA is a smoother, not a system: it outputs a line whose responsiveness varies, leaving entries, exits, and stops to the surrounding strategy.

## FAQ

### What are the default FRAMA settings?

Ehlers' published version uses a 16-bar window (the method needs an even length so the window splits into equal halves) and maps the dimension through exp(-4.6 x (D - 1)), clamping the result between 0.01 and 1. Longer windows steady the dimension estimate but make it slower to notice that a regime has changed.

### Is FRAMA better than KAMA or VIDYA?

No adaptive average dominates the others. KAMA derives its smoothing constant from the efficiency ratio (net price change divided by the sum of absolute bar-to-bar changes), interpolated between user-set fast and slow limits and squared; VIDYA most commonly scales an EMA's alpha by the absolute Chande Momentum Oscillator. All three solve the same problem with different regime statistics, differing mainly in how quickly each recognizes chop versus trend, and all can be late at turns. The family reduces some whipsaw relative to fixed averages but does not eliminate it; test on your own market and timeframe.

### How is FRAMA related to MAMA and FAMA?

Both are Ehlers designs. MAMA, the MESA adaptive moving average, adapts from the rate of change of a Hilbert-transform phase estimate rather than fractal dimension, and ships as a fast/slow pair, MAMA with follower FAMA, whose crossovers are the intended signal. FRAMA is a single line keyed to the geometry of the price path.

### Who invented FRAMA?

John Ehlers, an engineer known for bringing digital signal processing to trading, introduced the fractal adaptive moving average in the mid-2000s. The constants used by most charting platforms come straight from his published description.

### What does the fractal dimension actually measure in FRAMA?

It scores how completely the price path fills its vertical range over the window. A value near 1 means price moved cleanly from one side of the range to the other, like a line; a value near 2 means it wandered back and forth, filling the range like noise. Ehlers estimates it from the full-window and half-window ranges.

### Does FRAMA repaint?

No. Each completed bar's value is computed from data already in the window and does not change afterward. Like any moving average, the current bar updates while still forming, but historical values stay fixed, so FRAMA is safe to backtest on closed bars.

## Implementations in the Library

- FRAMA (LuxAlgo): https://www.luxalgo.com/library/indicator/frama/

## Related concepts

- SMA: https://www.luxalgo.com/library/concept/sma/
- EMA: https://www.luxalgo.com/library/concept/ema/
- Adaptive-lookback MA: https://www.luxalgo.com/library/concept/adaptive-lookback-ma/
- MA Envelope: https://www.luxalgo.com/library/concept/ma-envelope/
- SWMA: https://www.luxalgo.com/library/concept/swma/
- RMA: https://www.luxalgo.com/library/concept/rma/
- HMA: https://www.luxalgo.com/library/concept/hma/
- KAMA: https://www.luxalgo.com/library/concept/kama/
- JMA: https://www.luxalgo.com/library/concept/jma/
- ZLEMA: https://www.luxalgo.com/library/concept/zlema/

---

Source: https://www.luxalgo.com/library/concept/frama/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/