# Random Walk Index

A Trend concept (Trend strength & direction) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Random Walk Index?

The Random Walk Index (RWI) asks a blunt statistical question of every price move: did price travel further than a random walk would have? In a pure random walk, expected displacement grows with the square root of elapsed time, not linearly. The RWI therefore compares the actual range price has covered over a lookback with the displacement a random walk of the same volatility would produce, using [ATR](https://www.luxalgo.com/library/concept/atr/) as the volatility yardstick. Readings above 1 mean price has moved further than randomness alone explains, which is the working definition of a trend.

The indicator was introduced by Michael Poulos in the early 1990s and is plotted as two lines: RWI of highs, measuring how far the current high sits above a past low, and RWI of lows, measuring how far the current low sits below a past high. Each line is typically computed across a span of lookback lengths and the maximum reading kept, so the indicator finds the horizon over which the move looks least random.

Traders care because most trend tools assume a trend exists and then measure it; the RWI instead tests the trend hypothesis against a noise benchmark. That framing makes it a natural regime filter, alongside other [trend/range classifiers](https://www.luxalgo.com/library/concept/trend-range-classifiers/), for deciding whether trend-following or mean-reversion logic should be active.

## How it's calculated

Two lines are computed over a span of lookbacks and the maximum of each is kept.

```
RWI_high(n) = (H_t - L_(t-n)) / (ATR(n) * sqrt(n))
RWI_low(n) = (H_(t-n) - L_t) / (ATR(n) * sqrt(n))
RWI_high = max of RWI_high(n) for n = n_min .. n_max
RWI_low = max of RWI_low(n) for n = n_min .. n_max

  t: current bar index
  n: candidate lookback in bars, scanned from n_min to n_max
  H_t: high at bar t; H_(t-n): high n bars earlier
  L_t: low at bar t; L_(t-n): low n bars earlier
  ATR(n): average true range over n bars
  sqrt(n): square root of n, the expected random walk scaling
  n_min, n_max: bounds of the scanned span (a common choice is 8 to 64)
```

Readings above 1 indicate displacement beyond random walk expectation; below 1 is consistent with noise.

Some implementations fix a single n instead of scanning a span; results differ mainly at trend turns.

## How traders use it

- As a trend filter: when RWI of highs exceeds 1, treat the market as trending up and allow long trend-following entries; when RWI of lows exceeds 1, the downtrend case holds. Readings below 1 on both lines argue for range tactics or standing aside.
- As a crossover signal: some systems go long when RWI of highs crosses above RWI of lows and short on the reverse, usually with an added threshold so weak, sub-1 crossings are ignored.
- As an exhaustion check: an extended trend whose RWI peaks decline while price makes new extremes suggests the move is losing its non-random character, similar in spirit to momentum divergence.
- Its main limitations are lag and parameter sensitivity: the multi-lookback maximum reacts slowly at turns, short spans flag noise as trend, and long spans miss young trends. It says nothing about targets or timing, so it is best paired with an entry method rather than traded alone.

## Random Walk Index vs related trend gauges

- **ADX / DMI system** (https://www.luxalgo.com/library/concept/adx-dmi-system/): ADX smooths directional movement to score trend strength but has no explicit statistical benchmark. The RWI is built around one: it normalizes displacement by what a random walk would achieve, so its threshold of 1 has a direct interpretation.
- **Choppiness Index** (https://www.luxalgo.com/library/concept/choppiness-index/): The Choppiness Index compares summed true range with total range to score congestion, and is direction-blind. The RWI produces separate up and down readings, so it identifies both that a trend exists and which way it points.
- **Vertical Horizontal Filter** (https://www.luxalgo.com/library/concept/vertical-horizontal-filter/): The VHF divides net range by the sum of bar-to-bar changes, a path-efficiency ratio with no volatility scaling. The RWI instead benchmarks displacement against ATR times the square root of time, making it the more explicitly statistical of the two.

## FAQ

### What does a Random Walk Index reading above 1 mean?

Price has displaced further over the lookback than a random walk with the same average true range would be expected to, so the move is more likely a genuine trend than noise. It is evidence, not proof; strong readings still fail.

### What settings are common for the RWI?

A frequent choice is scanning lookbacks from about 8 to 64 bars, or a shorter 2 to 7 bar span for a fast version, keeping the maximum reading. There is no single standard, so settings should match the holding period being traded.

### Is the RWI a momentum oscillator?

No. It is unbounded above and measures trend quality relative to a randomness benchmark rather than the speed of price change, so overbought and oversold logic does not apply to it.

### Can the RWI be used on any timeframe?

Yes, the square-root scaling logic is timeframe-agnostic. Very illiquid charts are the exception, since erratic true ranges distort the volatility denominator.

## Implementations in the Library

- Random Walk Index (LuxAlgo): https://www.luxalgo.com/library/indicator/random-walk-index/

## Related concepts

- Trend Regime Label: https://www.luxalgo.com/library/concept/trend-regime-label/
- ADX / DMI System: https://www.luxalgo.com/library/concept/adx-dmi-system/
- Aroon: https://www.luxalgo.com/library/concept/aroon/
- Vortex: https://www.luxalgo.com/library/concept/vortex/
- Vertical Horizontal Filter: https://www.luxalgo.com/library/concept/vertical-horizontal-filter/
- Trend Intensity Index: https://www.luxalgo.com/library/concept/trend-intensity-index/
- R-squared Trend Fit: https://www.luxalgo.com/library/concept/r-squared-trend-fit/
- Kaufman Efficiency Ratio: https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/
- Correlation Trend Indicator: https://www.luxalgo.com/library/concept/correlation-trend-indicator/
- Trend-quality Composites: https://www.luxalgo.com/library/concept/trend-quality-composites/

---

Source: https://www.luxalgo.com/library/concept/random-walk-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/