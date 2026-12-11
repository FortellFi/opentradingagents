# Awesome Oscillator

A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Awesome Oscillator?

The Awesome Oscillator (AO) is Bill Williams' momentum histogram: a 5-period simple moving average of the bar midpoint (high plus low, halved) minus a 34-period [SMA](https://www.luxalgo.com/library/concept/sma/) of the same midpoint. The parameters are fixed by design; Williams specified 5/34 on median price within his Chaos framework, where AO runs alongside the [Alligator](https://www.luxalgo.com/library/concept/alligator/) and fractal signals. Each histogram bar is colored by whether it rose or fell versus the prior bar, and that bar-to-bar change carries much of the signal meaning.

Reading it is a two-layer exercise: the zero line splits the [momentum](https://www.luxalgo.com/library/concept/momentum/) regime (short average above long is bullish, below is bearish), while color changes track acceleration within the regime. Williams defined three named entries on this base: the zero-line cross, the saucer, and twin peaks. The same construction, give or take a period, underlies the [5/35 Oscillator](https://www.luxalgo.com/library/concept/5-35-oscillator/) used in Elliott wave counting, so AO also serves as a rough wave-strength gauge. Being unbounded, it has no fixed overbought level; extremes are judged relative to recent history.

## How to read the Awesome Oscillator

AO's named signals all come from the histogram's position relative to zero and its bar-to-bar direction.

1. Zero-line cross: the histogram moving from negative to positive shifts the momentum regime bullish (and vice versa); it is the simplest and slowest of the named signals.
2. Saucer (bullish case): with the histogram above zero, two consecutive falling bars followed by a rising bar form the saucer, a dip-and-resume pattern within an uptrend. The bearish mirror forms below zero.
3. Twin peaks (bullish case): entirely below zero, a trough, a bounce that stays below zero, then a shallower trough followed by a rising bar; if the histogram crosses zero between the troughs, the count resets.
4. Divergence: price making a new extreme while AO makes a lesser one reads like any [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/), a warning that thrust is fading rather than a standalone reversal signal.

## How it's calculated

Momentum histogram equal to the difference between a fast and a slow simple moving average of the bar's median price.

```
MP_t = (H_t + L_t) / 2
AO_t = SMA_5(MP)_t - SMA_34(MP)_t
SMA_n(MP)_t = (1 / n) × Σ over i = 0..n-1 of MP_(t-i)

  MP_t: median price of bar t
  H_t: high of bar t
  L_t: low of bar t
  SMA_n(MP)_t: n-bar simple moving average of median price at bar t
  SMA_5(MP)_t: the fast average (5 bars)
  SMA_34(MP)_t: the slow average (34 bars)
  MP_(t-i): median price i bars before t
  n: averaging length (5 fast, 34 slow, fixed in the standard definition)
  i: bar offset within the averaging window
  AO_t: Awesome Oscillator value at bar t
  t: bar index
```

Defined by Bill Williams with fixed 5/34 lengths; platforms rarely expose them as inputs.

Plotted as a histogram around zero, colored by bar-to-bar change; zero-line crosses, saucers, and twin peaks are the classic readings.

The related Accelerator Oscillator is AO_t - SMA_5(AO)_t.

## How traders use it

- As the momentum leg of Williams' Chaos system, where AO signals are taken in agreement with the Alligator's trend read and fractal breakouts rather than in isolation.
- As a wave-strength gauge in Elliott-style analysis: in that tradition the strongest AO extreme accompanies the third wave, and a weaker peak on a fifth-wave price high is the classic exhaustion tell.
- As a blunt regime filter: longs only while the histogram is above zero, shorts only below, keeping faster signals pointed with medium-term momentum.
- As a divergence scanner on swing highs and lows, where the fixed 5/34 parameters make readings comparable across symbols and timeframes.

## Awesome Oscillator vs. similar oscillators

- **MACD** (https://www.luxalgo.com/library/concept/macd/): MACD subtracts EMAs of the close and adds a signal line; AO subtracts SMAs of the bar midpoint and reads bar-to-bar color changes instead. AO's histogram is a momentum reading, while the MACD histogram measures the MACD line against its own average.
- **5/35 Oscillator** (https://www.luxalgo.com/library/concept/5-35-oscillator/): Nearly the same arithmetic (5 versus 34 or 35 period averages), different tradition: AO belongs to Williams' Chaos framework with named saucer and twin-peaks signals, while the 5/35 is read through Elliott wave counts.
- **Accelerator Oscillator** (https://www.luxalgo.com/library/concept/accelerator-oscillator/): The Accelerator Oscillator is AO minus a 5-period SMA of AO, so it measures the change in AO rather than momentum itself, typically turning earlier and whipsawing more.

## FAQ

### Is the Awesome Oscillator the same as the MACD histogram?

No, though they look alike. AO is the difference between two SMAs of median price (5 and 34 periods), plotted directly. The MACD histogram is one step removed: it plots the gap between the MACD line and its signal line, both built from EMAs of the close. AO shows momentum; the MACD histogram shows momentum relative to its own average.

### What are the best settings for the Awesome Oscillator?

There is nothing to optimize by design: Williams fixed the construction at 5-period and 34-period simple averages of the bar midpoint, and most platforms ship exactly that. Traders wanting a faster or slower read usually change timeframe instead of periods; modified-period versions are effectively different indicators and stop matching published AO signal definitions.

### What is the twin peaks signal on the Awesome Oscillator?

A momentum double-bottom or double-top on one side of zero. Bullish: two troughs below zero where the second is shallower than the first, followed by a rising histogram bar, with no zero cross between them. Bearish is the mirror above zero. The logic is that pressure failed to deepen on the second push; like all AO signals it fails regularly without trend context.

## Implementations in the Library

- Awesome Oscillator (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/awesome-oscillator/

## Related concepts

- Bill Williams Profitunity: https://www.luxalgo.com/library/concept/bill-williams-profitunity/
- Balance of Power: https://www.luxalgo.com/library/concept/balance-of-power/
- CCI: https://www.luxalgo.com/library/concept/cci/
- Williams %R: https://www.luxalgo.com/library/concept/williams-percent-r/
- Ultimate Oscillator: https://www.luxalgo.com/library/concept/ultimate-oscillator/
- True Strength Index: https://www.luxalgo.com/library/concept/true-strength-index/
- Relative Vigor Index: https://www.luxalgo.com/library/concept/relative-vigor-index/
- Accelerator Oscillator: https://www.luxalgo.com/library/concept/accelerator-oscillator/
- Gator Oscillator: https://www.luxalgo.com/library/concept/gator-oscillator/
- Elder Ray: https://www.luxalgo.com/library/concept/elder-ray/

---

Source: https://www.luxalgo.com/library/concept/awesome-oscillator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/