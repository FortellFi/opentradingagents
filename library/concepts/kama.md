# KAMA

Also known as: Kaufman adaptive moving average.
A Trend concept (Moving-average lineage) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is KAMA?

KAMA, Perry Kaufman's adaptive moving average, is an exponential average whose smoothing constant changes bar by bar with how efficiently price is moving. The sensor is the Kaufman Efficiency Ratio: net change over the lookback divided by the sum of absolute bar-to-bar changes. A straight-line move scores near 1; a path that backtracked all the way scores near 0. KAMA maps that score between a fast and a slow [EMA](https://www.luxalgo.com/library/concept/ema/) constant (commonly 2-period and 30-period equivalents), squares it, and uses the result as the weight on new price.

Kaufman introduced the average in his 1995 book Smarter Trading; he came to markets from aerospace work and also wrote Trading Systems and Methods, a standard reference on mechanical trading. His motivation was practical: a fixed-length average is tuned to one kind of market, so it turns too slow in trends or too jumpy in congestion the moment conditions change. Rather than asking the trader to keep re-optimizing the length, KAMA reads the market's own noisiness and retunes itself every bar.

The squaring matters: middling efficiency gets pushed toward the slow end, so KAMA spends choppy periods nearly flat, ignoring noise, and only accelerates when direction is genuinely persistent. That makes flatness informative in its own right, a built-in no-trend flag. The cost is adaptation lag: the efficiency ratio is computed over a window, so KAMA needs several bars of clean movement before it believes a new trend, and fresh [breakouts](https://www.luxalgo.com/library/concept/breakout/) from quiet ranges are exactly where it starts slow.

KAMA was among the first widely adopted adaptive averages, and it helped establish the idea that a smoothing parameter can be driven by a measurement instead of fixed by hand, a design echoed across the adaptive family. The practical shift is where the risk lives: with an [SMA](https://www.luxalgo.com/library/concept/sma/) or EMA the risk is choosing the wrong length; with KAMA the length matters less and the sensor's behavior matters more, including its blind spot of arriving late to sudden moves.

## How to calculate KAMA

Kaufman's published recipe has three moving parts:

1. Efficiency Ratio: ER = absolute net price change over the last N bars divided by the sum of absolute one-bar changes over the same window (N = 10 is the common default), giving a value between 0 and 1.
2. Smoothing constant: SC = [ER × (fast − slow) + slow]², where fast and slow are the EMA constants 2/(2+1) and 2/(30+1) in the common parameterization.
3. Recursion: KAMA today = KAMA yesterday + SC × (price − KAMA yesterday), the standard EMA update with the adaptive weight.
4. Read the output together with its own slope: a sloping KAMA tracks the trend, a flat KAMA declares the window inefficient.

## How it's calculated

KAMA is a moving average whose smoothing speed adapts to the efficiency ratio, tracking price closely in directional markets and flattening in choppy ones.

```
Change_t = abs(C_t - C_(t-n))
Volatility_t = Σ abs(C_(t-i) - C_(t-i-1)) for i = 0 to n-1
ER_t = Change_t / Volatility_t
fastSC = 2 / (fast + 1)
slowSC = 2 / (slow + 1)
SC_t = (ER_t × (fastSC - slowSC) + slowSC)^2
KAMA_t = KAMA_(t-1) + SC_t × (C_t - KAMA_(t-1))

  C_t: source price at bar t (default close)
  n: efficiency ratio lookback (default 10)
  i: bar offset inside the lookback window
  Change_t: absolute net move over the window
  Volatility_t: sum of absolute one-bar moves over the window
  ER_t: efficiency ratio, 0 to 1
  fast: fast EMA length setting the upper smoothing bound (default 2)
  slow: slow EMA length setting the lower smoothing bound (default 30)
  fastSC: EMA smoothing constant of the fast length
  slowSC: EMA smoothing constant of the slow length
  SC_t: squared adaptive smoothing constant
  KAMA_t: adaptive average at bar t, seeded with the source price (or a short SMA) on the first bar
  t: bar index; t-1 is the prior bar
```

Kaufman's defaults are 10, 2, 30; because the blend is squared, SC_t runs between slowSC^2 and fastSC^2, damping the average most when ER_t is low.

When Volatility_t is 0 the ratio is undefined; implementations treat ER_t as 0, which applies the slowest smoothing on that bar.

## How traders use it

- As a self-filtering trend line: price relative to KAMA plus the line's own [slope](https://www.luxalgo.com/library/concept/ma-slope-filter/), with the flat-line state acting as a stand-aside signal that fixed-length averages cannot provide; it doubles as a crude [trend regime label](https://www.luxalgo.com/library/concept/trend-regime-label/).
- In [crossover](https://www.luxalgo.com/library/concept/moving-average-crossovers/) and trailing logic: Kaufman himself suggested acting only when the average turns by more than a small filter (a fraction of the standard deviation of its own recent changes) rather than on every wiggle.
- As a smoothing engine elsewhere: applying KAMA to an oscillator or another indicator's output quiets rangebound noise while keeping trend response, the same adaptivity transplanted.
- As a regime dial via its input: the efficiency ratio itself is worth plotting, and many traders treat low-efficiency stretches as no-trade zones regardless of what the average does.
- As [dynamic support or resistance](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/): in trends, pullbacks are watched against the rising or falling line, with the flat state warning that the average has stopped describing a trend at all.

## KAMA vs other adaptive and smoothed averages

- **EMA** (https://www.luxalgo.com/library/concept/ema/): Fixed smoothing constant whatever the conditions. The comparison is the whole pitch for KAMA: an EMA treats a whipsaw range and a clean trend identically, KAMA does not.
- **Adaptive-lookback MA** (https://www.luxalgo.com/library/concept/adaptive-lookback-ma/): Same goal, different lever. An adaptive-lookback average shortens or lengthens its window as conditions change, while KAMA keeps the window fixed and modulates the weight on new price. Both trade parameter tuning for sensor design.
- **Ehlers SuperSmoother** (https://www.luxalgo.com/library/concept/ehlers-supersmoother/): Not adaptive at all: a fixed filter from signal processing that removes short-cycle noise with modest lag on every bar. It represents the other answer to chop, filter better rather than adapt, and it will not flatline in ranges the way KAMA deliberately does.

## FAQ

### What do KAMA's 10, 2, 30 settings mean?

10 is the efficiency-ratio lookback: how many bars are scored for directness of movement. 2 and 30 are the fast and slow EMA lengths whose smoothing constants bound the scaled ratio before it is squared. Perfectly efficient movement pushes KAMA toward the 2-period end; pure chop pushes it toward the 30-period end and, after squaring, effectively slower still. These are Kaufman's common defaults, not requirements.

### Why does KAMA go flat in sideways markets?

By design. When price backtracks, the efficiency ratio falls toward zero, the squared smoothing constant collapses toward the slow bound, and the average nearly stops updating. The flat line is the feature: it suppresses whipsaw crossovers that would fire against a fixed-length average, and it visibly labels the environment as inefficient.

### Is KAMA better than a regular EMA?

It is a different trade-off, not a strict upgrade. KAMA whipsaws less in ranges and tracks established trends closely, but it reacts late to sudden breakouts from quiet conditions because the efficiency ratio needs bars of evidence first. Whether that exchange helps depends on the market and strategy; adaptivity by itself does not ensure better results.

### Who created KAMA?

Perry J. Kaufman, the systematic trader and author of Trading Systems and Methods, presented it in Smarter Trading (1995); the efficiency ratio he built for it has become a standalone measure of trendiness.

### How is KAMA different from VIDYA or FRAMA?

All three modulate an EMA-style weight with a market sensor; the sensor is the difference. KAMA scores path efficiency, net progress against total travel. Chande's VIDYA uses relative volatility or momentum, typically via the CMO or a standard-deviation ratio. Ehlers' FRAMA maps the fractal dimension of the price path, slowing on jagged paths and speeding on smooth ones. In chop KAMA tends to go flattest, since squaring the efficiency ratio pushes middling readings toward the slow bound.

### Does KAMA work on intraday charts?

The construction is timeframe-agnostic: the efficiency ratio works identically on any bar size. What changes is the noise profile, since intraday data adds session opens, lunch lulls, and news bursts, so the 10/2/30 defaults deserve retesting rather than assumption. The flat-in-chop property is often most visible intraday, where ranges dominate much of the session.

## Implementations in the Library

- Anchored Powered KAMA (LuxAlgo): https://www.luxalgo.com/library/indicator/anchored-powered-kama/

## Related concepts

- SMA: https://www.luxalgo.com/library/concept/sma/
- EMA: https://www.luxalgo.com/library/concept/ema/
- Adaptive-lookback MA: https://www.luxalgo.com/library/concept/adaptive-lookback-ma/
- MA Envelope: https://www.luxalgo.com/library/concept/ma-envelope/
- SWMA: https://www.luxalgo.com/library/concept/swma/
- RMA: https://www.luxalgo.com/library/concept/rma/
- HMA: https://www.luxalgo.com/library/concept/hma/
- JMA: https://www.luxalgo.com/library/concept/jma/
- ZLEMA: https://www.luxalgo.com/library/concept/zlema/
- T3: https://www.luxalgo.com/library/concept/t3/

---

Source: https://www.luxalgo.com/library/concept/kama/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/