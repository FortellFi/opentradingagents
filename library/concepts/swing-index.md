# Swing Index

A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Swing Index?

The Swing Index is J. Welles Wilder's attempt to distill the 'real' price change between two consecutive bars into a single number, using the current bar's open, high, low, and close together with the previous bar's open and close rather than just the closes. Published in New Concepts in Technical Trading Systems (1978) alongside RSI, ATR, and Parabolic SAR, it weighs the close-to-close change, the close-to-open positions of both bars, and the dominant excursion of the current bar against the prior close, then scales the result to a range of roughly -100 to +100 per bar.

Wilder built it for commodity futures of his era, which is visible in the formula: the scaling factor T is the value of a limit move, the maximum amount an exchange allowed a contract to move in one session. A bar that used its entire permitted move registered near the extremes. On modern markets without limit moves, T becomes an arbitrary scaling constant that implementations set in different ways, which is the single largest practical caveat when comparing readings across platforms.

On its own, a one-bar reading is noisy and rarely traded directly. The Swing Index's enduring role is as the raw material for the [Accumulative Swing Index](https://www.luxalgo.com/library/concept/accumulative-swing-index/), the running total Wilder used to draw a cleaner version of the price chart itself, one whose trendline breaks and swing points he considered more trustworthy than the same features on raw price.

## How it's calculated

Wilder's formula compares the current bar with the previous one, normalizes by a range term R, and scales by the limit-move factor.

```
SI = 50 * ((C - Cy) + 0.5*(C - O) + 0.25*(Cy - Oy)) / R * (K / T)
K = max(abs(H - Cy), abs(L - Cy))
if abs(H - Cy) is largest: R = abs(H - Cy) - 0.5*abs(L - Cy) + 0.25*abs(Cy - Oy)
if abs(L - Cy) is largest: R = abs(L - Cy) - 0.5*abs(H - Cy) + 0.25*abs(Cy - Oy)
otherwise: R = abs(H - L) + 0.25*abs(Cy - Oy)

  C, O, H, L: current bar close, open, high, low
  Cy, Oy: previous bar close and open
  K: larger of the two excursions from the prior close
  T: limit move value (on markets without limits, a chosen scaling constant)
  R: range term selected by whichever excursion condition applies
```

Because T has no natural value on non-limit markets, absolute SI levels are not comparable across platforms; the sign and relative magnitude carry the information.

## How traders use it

- Primarily as the input to the Accumulative Swing Index, where the running total of daily SI values forms a derived line that traders analyze with trendlines and [swing highs and lows](https://www.luxalgo.com/library/concept/swing-high-low/) in place of raw price.
- As a gap-aware strength reading: because it uses opens and the prior close, the SI credits gaps that close-only momentum misses, useful on daily bars of gap-prone instruments.
- As a confirmation check on individual bars: a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/) with a modest SI reading suggests the bar's travel was mostly intrabar churn rather than net progress from the prior close.
- In breakout validation, Wilder's own use: a new price high accompanied by a strong positive SI (and a new ASI high) argued the breakout was genuine rather than a spike.
- With realistic limits: it is a two-bar statistic, so it says nothing about larger structure, and on markets without limit moves its scale is a convention rather than a measurement.

## Swing Index vs related measures

- **Accumulative Swing Index** (https://www.luxalgo.com/library/concept/accumulative-swing-index/): The ASI is simply the running sum of Swing Index values. The SI is the per-bar reading; almost all charting and signal work happens on the accumulated line, not the raw one.
- **Williams A/D** (https://www.luxalgo.com/library/concept/williams-a-d/): Williams' accumulation/distribution also builds a cumulative line from bar-versus-prior-bar relationships, but from simpler true-range-style terms. Wilder's SI weighs opens explicitly and scales to a bounded per-bar reading first.
- **Momentum** (https://www.luxalgo.com/library/concept/momentum/): Plain momentum is the close-to-close difference over a lookback. The Swing Index confines itself to two adjacent bars but uses six of their prices (both opens and closes plus the current high and low), trading breadth of window for depth of bar detail.

## FAQ

### What does the T (limit move) value mean today?

On Wilder's 1970s futures it was the exchange's maximum permitted daily move, giving the index a natural full-scale. Most modern markets have no such limit, so platforms substitute a constant; that makes the sign and shape meaningful but absolute levels platform-dependent.

### Should I trade the Swing Index or the Accumulative Swing Index?

Almost always the accumulative version. Wilder's published techniques (trendline breaks, index highs confirming price highs) all operate on the ASI; the single-bar SI is too noisy to act on directly.

### What was the Swing Index designed to detect?

The real inter-bar change once gaps and open-versus-close positioning are accounted for. Wilder wanted a number that a close-only comparison would misstate whenever bars gapped or closed far from their opens, common conditions in the futures he traded.

### Does the Swing Index work on intraday charts?

It computes fine, but its distinct value comes from opens and gaps, which mostly matter between sessions. On intraday bars of continuous markets, consecutive bars rarely gap, and the SI converges toward a dressed-up close-to-close change.

## Implementations in the Library

- Swing Index (LuxAlgo): https://www.luxalgo.com/library/indicator/swing-index/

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

Source: https://www.luxalgo.com/library/concept/swing-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/