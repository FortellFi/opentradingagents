# CCI

Also known as: Commodity Channel Index.
A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is CCI?

CCI, the Commodity Channel Index, was introduced by Donald Lambert in 1980 to measure how far price has strayed from its own average. It starts from typical price, the average of high, low, and close. CCI equals typical price minus its n-period simple moving average, divided by 0.015 times the mean absolute deviation of typical price over the same window. The 0.015 constant is Lambert's scaling choice: it places roughly 70 to 80 percent of readings between -100 and +100, so those levels mark statistically unusual territory. Unlike [RSI](https://www.luxalgo.com/library/concept/rsi/), CCI is unbounded, and strong trends can push it well beyond plus or minus 200.

Despite the name, nothing in the formula is commodity-specific; it runs on any series with highs, lows, and closes. What is genuinely contested is the reading. Lambert designed CCI as a trend tool: a cross above +100 signaled a strong move worth joining, and the drop back below +100 the exit. Later practice often inverts this, fading readings beyond +100 or -100 as [overbought or oversold](https://www.luxalgo.com/library/concept/overbought-oversold/). Both readings describe the same line; which one pays depends on whether the market is trending or ranging, and the indicator itself does not tell you which regime you are in.

## How to calculate CCI

The calculation runs on typical price and needs only a lookback length; 20 periods is a common default.

1. Compute typical price for each bar: the average of the high, low, and close.
2. Take the n-period simple moving average of typical price and subtract it from the current typical price to get the deviation.
3. Compute the mean absolute deviation: the average of the absolute differences between each of the last n typical prices and that same moving average.
4. Divide the deviation by 0.015 times the mean absolute deviation. Readings beyond +100 or -100 mark unusually stretched conditions, and the sign shows whether price sits above or below its average.

## How it's calculated

Measures how far the typical price has strayed from its own average, scaled so most readings fall between -100 and +100.

```
TP_t = (H_t + L_t + C_t) / 3
SMA_n(TP)_t = ( Σ_(i=0..n-1) TP_(t-i) ) / n
MD_t = ( Σ_(i=0..n-1) abs(TP_(t-i) - SMA_n(TP)_t) ) / n
CCI_t = (TP_t - SMA_n(TP)_t) / (0.015 × MD_t)

  H_t: high of bar t
  L_t: low of bar t
  C_t: close of bar t
  t: bar index
  i: bar offset
  TP_t: typical price of bar t
  n: lookback length (commonly 20, sometimes 14)
  SMA_n(TP)_t: simple moving average of TP over the last n bars
  MD_t: mean absolute deviation of TP from that SMA over the same n bars
  0.015: Lambert's scaling constant
  CCI_t: commodity channel index at bar t
```

MD is a mean absolute deviation about the current SMA, not a standard deviation.

Lambert chose 0.015 so roughly 70 to 80 percent of readings land inside -100 to +100.

Lambert's guidance was a length near one third of the dominant cycle; 20 is the usual platform default.

## How traders use it

- As Lambert's original breakout rule: enter long when CCI crosses above +100 and exit when it falls back below, with the mirror image for shorts. Extremes are treated as strength, not exhaustion.
- As mean reversion inside a [trading range](https://www.luxalgo.com/library/concept/trading-range/): fade excursions beyond +100/-100 (or a stricter +200/-200) back toward zero, typically only when a separate filter says the market is not trending.
- As a zero-line bias filter: above zero means typical price is above its average, below zero the opposite, so the zero cross serves as a simple [centerline regime](https://www.luxalgo.com/library/concept/centerline-regime/) read for other signals.
- As a divergence tool: price making a new extreme while CCI makes a lesser one is read as fading pressure, the standard [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) logic applied to an unbounded oscillator.

## CCI vs neighboring oscillators

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): Both are momentum oscillators, but RSI is bounded 0 to 100 and measures the balance of gains versus losses, while CCI is unbounded and measures deviation from a moving average in scaled mean-absolute-deviation units.
- **Z-score** (https://www.luxalgo.com/library/concept/z-score/): CCI is nearly a z-score of typical price, except it divides by mean absolute deviation rather than standard deviation and applies the 0.015 scale factor, which is why plus or minus 100 rather than plus or minus 2 marks the unusual zone.
- **Williams %R** (https://www.luxalgo.com/library/concept/williams-percent-r/): Williams %R locates the close within the recent high-low range, a bounded position measure; CCI measures distance from the mean, so the two can disagree when the range itself drifts.

## FAQ

### What does the 0.015 constant in CCI do?

It is a scale factor Lambert chose so that roughly 70 to 80 percent of CCI values land between -100 and +100. Without it, the raw deviation-over-MAD ratio would produce numbers too small to read against round thresholds. It is a presentation constant rather than a tunable parameter, and changing it simply rescales the line without changing its shape.

### Is CCI only for commodities?

No. The name is historical: Lambert published the indicator in Commodities magazine and developed it on commodity data, but the formula only needs high, low, and close. It is applied to stocks, forex, indices, and crypto the same way. Length matters more than asset class; 20 periods is a common default, and Lambert suggested tying it to about one third of the market's cycle.

### Is a CCI reading above +100 a buy signal or overbought?

Both readings exist, and they conflict on purpose. Lambert's original rules treat the cross above +100 as the start of a tradable move; mean-reversion practice treats the same reading as stretched and fades it. Neither is guaranteed. The trend reading tends to pay in trending regimes and the fade in ranges, so most systems add a regime filter before choosing.

## Implementations in the Library

- Commodity Channel Index (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/commodity-channel-index/

## Related concepts

- Bill Williams Profitunity: https://www.luxalgo.com/library/concept/bill-williams-profitunity/
- Balance of Power: https://www.luxalgo.com/library/concept/balance-of-power/
- Williams %R: https://www.luxalgo.com/library/concept/williams-percent-r/
- Ultimate Oscillator: https://www.luxalgo.com/library/concept/ultimate-oscillator/
- True Strength Index: https://www.luxalgo.com/library/concept/true-strength-index/
- Relative Vigor Index: https://www.luxalgo.com/library/concept/relative-vigor-index/
- Awesome Oscillator: https://www.luxalgo.com/library/concept/awesome-oscillator/
- Accelerator Oscillator: https://www.luxalgo.com/library/concept/accelerator-oscillator/
- Gator Oscillator: https://www.luxalgo.com/library/concept/gator-oscillator/
- Elder Ray: https://www.luxalgo.com/library/concept/elder-ray/

---

Source: https://www.luxalgo.com/library/concept/cci/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/