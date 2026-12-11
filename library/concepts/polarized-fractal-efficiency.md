# Polarized Fractal Efficiency

A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Polarized Fractal Efficiency?

Polarized Fractal Efficiency (PFE) measures how efficiently price traveled from one point to another over a lookback window, with the sign of the reading set by the direction of the net move. The idea borrows from fractal geometry: compare the straight-line distance between the first and last close with the actual bar-by-bar path length price traced between them. A smooth, one-way trend covers its distance with little wasted motion and scores near +100 or -100; a choppy market that zigzags to nowhere scores near zero. The concept was introduced by Hans Hannula in the 1990s.

The 'polarized' part is what separates PFE from plain efficiency measures: the ratio is multiplied by -1 when the net change over the window is down, so the indicator is both a trendiness gauge and a direction gauge in one bounded line. Most implementations then smooth the raw ratio with a short exponential average, commonly 5 periods, to keep single bars from whipping the reading around.

Traders care because most tools assume a regime: trend-following logic bleeds in chop, mean-reversion logic bleeds in trends. PFE offers one number for that regime call. Its limits are equally plain: it is computed from past closes, so it confirms efficiency after the fact rather than predicting it, and the mix of price units and bar counts inside the square roots means readings are sensitive to timeframe and to the instrument's scale in ways that pure ratios are not.

## How it's calculated

PFE compares the direct distance across the window with the summed bar-to-bar path length, signs the result, and smooths it.

```
direct = sqrt((close - close[n])^2 + n^2)
path = sum over i from 0 to n-1 of sqrt((close[i] - close[i+1])^2 + 1)
raw = 100 * direct / path
raw = -raw when close < close[n]
PFE = EMA(raw, m)

  n: lookback period (commonly 9 or 10)
  close[i]: the close i bars ago
  m: smoothing length (commonly 5)
  EMA: exponential moving average
```

Some implementations divide the price change by close[n] before squaring, to reduce scale sensitivity; readings then differ from the plain form.

The +n^2 and +1 terms treat time as a distance dimension, which is why the reading depends on bar count as well as price movement.

## How traders use it

- As a regime filter: readings persistently above roughly +50 or below -50 are treated as trending conditions where pullback entries in the trend direction are preferred, while readings oscillating around zero argue for range tactics or standing aside.
- As a zero-line direction cue: crosses of zero mark the point where the net move over the window flips sign, though in chop those crosses arrive constantly and are best ignored without a strength reading behind them.
- As an exhaustion watch: a PFE that has pinned near an extreme and then starts bending back toward zero suggests the trend's efficiency is decaying, often before price itself breaks structure.
- In systematic work as a switch between trend and mean-reversion modules, a role it shares with the [Kaufman efficiency ratio](https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/) and the [Choppiness Index](https://www.luxalgo.com/library/concept/choppiness-index/).
- With the honest caveat that smoothing delays the regime call: by the time PFE confirms an efficient trend, a meaningful part of the move has usually already printed.

## PFE vs other trendiness measures

- **Kaufman efficiency ratio** (https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/): Kaufman's ratio divides net change by the sum of absolute changes and is unsigned, bounded 0 to 1, and unit-free. PFE adds time into the distance math, carries the direction sign, and is scaled to plus or minus 100.
- **Fractal dimension** (https://www.luxalgo.com/library/concept/fractal-dimension/): Fractal dimension estimates the roughness of the price path itself, rising as price gets choppier. PFE inverts the framing: high absolute readings mean smooth, and it adds a direction sign that dimension estimates lack.
- **Vertical Horizontal Filter** (https://www.luxalgo.com/library/concept/vertical-horizontal-filter/): The VHF divides the window's range by summed close-to-close movement, another unsigned trendiness score. PFE's polarization makes it usable as a direction indicator too, at the cost of noisier zero crossings.

## FAQ

### What do PFE values near +100 or -100 mean?

That price covered its net distance over the window with very little backtracking: an efficient uptrend near +100, an efficient downtrend near -100. Readings near zero mean most of the bar-to-bar movement canceled out.

### Is PFE a buy or sell signal generator?

Not by itself. It grades the regime; most users let it enable or veto signals from other tools rather than trade its own crosses, because zero crossings in a range are frequent and low-quality.

### How does PFE relate to fractals in the Bill Williams sense?

It doesn't. Williams' [fractals](https://www.luxalgo.com/library/concept/williams-fractal/) are five-bar swing points; PFE's 'fractal' refers to measuring path efficiency in the spirit of fractal geometry. The shared word is a common source of confusion.

### What settings are standard for PFE?

A 9 or 10 bar lookback with 5-period exponential smoothing is the most common configuration. Longer lookbacks make the regime call steadier but later; there is no setting that removes the tradeoff.

## Implementations in the Library

- Polarized Fractal Efficiency (LuxAlgo): https://www.luxalgo.com/library/indicator/polarized-fractal-efficiency/

## Related concepts

- Bill Williams Profitunity: https://www.luxalgo.com/library/concept/bill-williams-profitunity/
- Balance of Power: https://www.luxalgo.com/library/concept/balance-of-power/
- CCI: https://www.luxalgo.com/library/concept/cci/
- Williams %R: https://www.luxalgo.com/library/concept/williams-percent-r/
- Ultimate Oscillator: https://www.luxalgo.com/library/concept/ultimate-oscillator/
- True Strength Index: https://www.luxalgo.com/library/concept/true-strength-index/
- Relative Vigor Index: https://www.luxalgo.com/library/concept/relative-vigor-index/
- Awesome Oscillator: https://www.luxalgo.com/library/concept/awesome-oscillator/
- Accelerator Oscillator: https://www.luxalgo.com/library/concept/accelerator-oscillator/
- Gator Oscillator: https://www.luxalgo.com/library/concept/gator-oscillator/

---

Source: https://www.luxalgo.com/library/concept/polarized-fractal-efficiency/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/