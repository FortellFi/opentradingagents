# MACD

Also known as: line/signal/histogram, signal cross, zero-line cross, histogram inflection.
A Momentum & Oscillators concept (MACD lineage) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is MACD?

MACD (Moving Average Convergence Divergence) is a momentum indicator built from the spread between two exponential moving averages, developed by Gerald Appel in the late 1970s. The MACD line is the 12-period [EMA](https://www.luxalgo.com/library/concept/ema/) of price minus the 26-period EMA; the signal line is a 9-period EMA of the MACD line itself; and the histogram, added by Thomas Aspray in 1986, plots the gap between the two. The result is unbounded and scaled in price units.

The three components give three readings at different speeds. The zero-line cross is the slowest: MACD above zero simply means the 12 EMA is above the 26 EMA, a trend statement equivalent to a [moving average crossover](https://www.luxalgo.com/library/concept/moving-average-crossovers/). The signal cross is faster and marks momentum turning relative to its own recent path. The histogram inflection is the earliest: shrinking bars show the spread narrowing before any cross prints.

MACD matters because it packages trend and momentum in one pane, and its line/signal/histogram grammar became the template for a whole lineage of oscillators. Its main structural limit is the price scaling: a MACD value of 2 means nothing across instruments, or across one instrument's history at different price levels, which is what percentage and volatility-normalized variants like the [PPO](https://www.luxalgo.com/library/concept/ppo/) were built to fix.

## How to calculate MACD

Three EMAs and two subtractions specify the whole study; 12, 26, and 9 are the conventional defaults.

1. Compute two EMAs of the source (usually the close): a fast one, default 12 periods, and a slow one, default 26.
2. Subtract: the MACD line equals the fast EMA minus the slow EMA. Positive means the fast average is above the slow, and distance from zero measures the width of the spread.
3. Smooth the result: the signal line is an EMA of the MACD line, default 9 periods.
4. Take the difference again: the histogram equals the MACD line minus the signal line. Bars shrinking toward zero show convergence ahead of a signal cross; growing bars show the move accelerating.

## How it's calculated

MACD measures the gap between a fast and a slow EMA of price, with a signal line and histogram derived from that gap.

```
MACD_t = EMA(C, n_fast)_t - EMA(C, n_slow)_t
Signal_t = EMA(MACD, n_sig)_t
Hist_t = MACD_t - Signal_t
EMA recursion: EMA(x, n)_t = alpha × x_t + (1 - alpha) × EMA(x, n)_{t-1}
alpha = 2 / (n + 1)

  C: close price series
  t: bar index
  n_fast: fast EMA length (default 12)
  n_slow: slow EMA length (default 26)
  n_sig: signal EMA length (default 9)
  MACD_t: MACD line at bar t
  Signal_t: signal line at bar t
  Hist_t: histogram value at bar t
  EMA(x, n)_t: exponential moving average of series x with length n, at bar t
  x: input series being averaged (price for the MACD line, the MACD line for the signal)
  alpha: EMA smoothing factor
  n: length of whichever EMA is being computed
```

Defaults are 12, 26, 9 on closing prices.

Signal crosses, zero-line crosses, and histogram inflections are readings taken from these three series, not separate calculations.

## How traders use it

- Signal-line crosses as momentum triggers: buying the MACD line crossing above the signal and selling the cross down. Raw crosses whipsaw badly in a [trading range](https://www.luxalgo.com/library/concept/trading-range/), so most rules add a trend or regime filter on top.
- Zero-line crosses as trend confirmation: above zero as bullish regime, below as bearish, often applied as a [higher-timeframe filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/) that gates faster signals taken on lower timeframes.
- Histogram inflections as early warnings: the first shrinking bar after a run of expansion flags fading thrust before either cross, useful for tightening stops or scaling out rather than reversing outright.
- Divergence: price making a new extreme while the MACD line or histogram makes a lesser one is a classic [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) read, generally traded only with further confirmation.

## MACD vs related oscillators

- **PPO** (https://www.luxalgo.com/library/concept/ppo/): Structurally identical, but PPO divides the EMA spread by the slow EMA and quotes it as a percentage. That makes readings comparable across instruments and across history, which raw MACD's price scaling cannot do. Signals have the same shape; only the units change.
- **OsMA** (https://www.luxalgo.com/library/concept/osma/): OsMA is MACD's histogram extracted as its own indicator: the MACD line minus the signal line. Platform labels for it vary, so check the formula rather than the name. If you trade histogram inflections, you are trading OsMA by another name.
- **MACD-V** (https://www.luxalgo.com/library/concept/macd-v/): A volatility-normalized MACD that scales the EMA spread by average true range, so a given reading means roughly the same thing in any instrument or regime. The normalization restores meaningful overbought and oversold zones, which raw MACD lacks.
- **RSI** (https://www.luxalgo.com/library/concept/rsi/): RSI is bounded 0-100 and measures stretch by comparing average gains to losses; MACD is unbounded and measures the spread between trend-following averages. RSI saturates in strong trends while MACD keeps extending with them, which is where the two disagree most usefully.

## FAQ

### What do the 12, 26, and 9 in MACD mean?

They are EMA lengths: 12 periods for the fast average, 26 for the slow, and 9 for the signal-line smoothing applied to the MACD line. They are conventional defaults inherited from daily charts, not optimized constants. Shortening them speeds every reading up at the cost of more whipsaw, and no setting is reliably better across markets and regimes.

### Is MACD a leading or lagging indicator?

Lagging by construction: every component is built from EMAs of past prices. The histogram inflection is the earliest of its readings because it differentiates the spread, but it is still a transformation of lagged averages. MACD confirms momentum shifts rather than anticipating them, which is why it is usually paired with structure or level context.

### Why can't I compare MACD values across different instruments?

Because MACD is a difference of price-scaled averages: a 500-dollar stock prints far larger MACD values than a 5-dollar stock showing identical percentage momentum. The PPO expresses the same spread as a percentage of the slow EMA, and volatility-normalized variants divide it by average true range, making levels comparable across instruments and time.

### What is the difference between the MACD line and the histogram?

The MACD line is the spread between the two price EMAs; the histogram is the spread between the MACD line and its signal line. The histogram is one derivative further out: it measures how fast the MACD line is converging on or pulling away from its own average, and it crosses zero exactly when the two lines cross.

### Does a MACD crossover mean buy?

Not by itself. Signal crosses fire constantly in sideways markets, and zero-line crosses arrive late in fast ones. A cross states that momentum turned relative to its recent path, nothing more. Most workable approaches take crosses only in the direction of a separately measured trend, or at levels where a reaction was already expected.

## Implementations in the Library

- MACD Based Price Forecasting (LuxAlgo): https://www.luxalgo.com/library/indicator/macd-based-price-forecasting/
- Adaptive MACD (LuxAlgo): https://www.luxalgo.com/library/indicator/adaptive-macd/
- MACD (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/macd/

## Related concepts

- PPO: https://www.luxalgo.com/library/concept/ppo/
- APO: https://www.luxalgo.com/library/concept/apo/
- OsMA: https://www.luxalgo.com/library/concept/osma/
- Zero-lag MACD: https://www.luxalgo.com/library/concept/zero-lag-macd/
- MACD-V: https://www.luxalgo.com/library/concept/macd-v/
- Impulse MACD: https://www.luxalgo.com/library/concept/impulse-macd/
- Volume-weighted MACD: https://www.luxalgo.com/library/concept/volume-weighted-macd/
- Schaff Trend Cycle: https://www.luxalgo.com/library/concept/schaff-trend-cycle/

---

Source: https://www.luxalgo.com/library/concept/macd/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/