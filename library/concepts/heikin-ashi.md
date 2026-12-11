# Heikin Ashi

A Meta & Composition reference entry (Chart transforms) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is Heikin Ashi?

Heikin Ashi (from Japanese, roughly "average bar") is a chart transform that replaces each candle's actual values with averaged, partly recursive ones. The Heikin Ashi close is the mean of the bar's open, high, low, and close; the Heikin Ashi open is the midpoint of the previous Heikin Ashi bar's open and close; the plotted high and low are the most extreme of the real high or low and the two synthetic values. Because each open is anchored to the midpoint of the previous synthetic bar, the series smooths itself: trends print as long runs of same-colored candles and much of the bar-to-bar noise drops out.

What the transform buys is composure: clean one-colored runs, ideally with no wick against the trend, make it easier to hold a position through an ordinary [pullback](https://www.luxalgo.com/library/concept/pullback/) instead of reacting to every counter-tick. What it costs is truth in prices. Heikin Ashi values are synthetic, the printed close is not a price anyone traded, and the recursion delays color flips until after the raw market has turned. Signals read from a Heikin Ashi chart therefore have to be executed, and honestly backtested, at real market prices rather than at the averaged ones.

## How to read a Heikin Ashi chart

Construction is mechanical; the reading skill lies in body size, color runs, and wick asymmetry.

1. Compute each bar: Heikin Ashi close = (open + high + low + close) / 4 of the current real bar; Heikin Ashi open = (previous Heikin Ashi open + previous Heikin Ashi close) / 2; plotted high = the maximum of the real high and both synthetic values; plotted low = the minimum of the real low and both synthetic values.
2. Read runs: consecutive same-colored bodies with wicks only on the trend side signal persistent directional pressure. In an uptrend the absence of lower wicks is the strength tell; the mirror applies in downtrends.
3. Watch bodies shrink: small bodies with wicks on both sides, the Heikin Ashi analog of a [doji](https://www.luxalgo.com/library/concept/doji/), mark indecision and often precede a color flip.
4. Treat the flip as a lagging event: a color change confirms that averaged momentum turned one or more bars after the raw candles did, so it is confirmation, not early warning.

## How it's calculated

Each Heikin Ashi candle is rebuilt from averaged current and prior values, producing smoother bars that emphasize the prevailing direction.

```
1. Compute the Heikin Ashi close as the average of the regular bar: haC_t = (O_t + H_t + L_t + C_t) / 4
2. Compute the Heikin Ashi open as the midpoint of the prior Heikin Ashi bar: haO_t = (haO_(t-1) + haC_(t-1)) / 2
3. Seed the very first bar with haO_1 = (O_1 + C_1) / 2
4. Compute the Heikin Ashi high: haH_t = max(H_t, haO_t, haC_t)
5. Compute the Heikin Ashi low: haL_t = min(L_t, haO_t, haC_t)
6. Plot haO_t, haH_t, haL_t, haC_t as the candle and repeat for every bar

  O_t: regular open of bar t
  H_t: regular high of bar t
  L_t: regular low of bar t
  C_t: regular close of bar t
  haO_t: Heikin Ashi open of bar t
  haH_t: Heikin Ashi high of bar t
  haL_t: Heikin Ashi low of bar t
  haC_t: Heikin Ashi close of bar t
  t: bar index; t-1 is the prior bar and subscript 1 marks the first bar of the series
```

The open is recursive, so every Heikin Ashi bar depends on the seed and on all bars before it; charts with different history depth can show slightly different values.

Heikin Ashi prices are synthetic, not traded prices; orders, stops, and backtest fills should reference the regular OHLC.

## How traders use it

- As a trend-holding overlay: stay with the position while candles keep one color without opposing wicks, exiting on the flip or handing the exit to an [ATR trailing stop](https://www.luxalgo.com/library/concept/atr-trailing-regime/) computed on real prices.
- As an input transform: oscillators recomputed on Heikin Ashi values (an [RSI on an alternate source](https://www.luxalgo.com/library/concept/rsi-of-other-sources/) is the usual example) inherit the smoothing and flip less often, but later; the trade-off is the same as adding any other lag.
- As a bias pane beside a standard chart: raw candles handle execution at true prices while the Heikin Ashi pane answers one question, whether the trend is still intact.
- As an aging read: shrinking bodies and growing opposing wicks warn that a run is maturing, prompting partial profit-taking before a full [reversal](https://www.luxalgo.com/library/concept/reversal/) confirms.

## Heikin Ashi vs other chart transforms

- **Renko** (https://www.luxalgo.com/library/concept/renko/): Renko discards time and prints a new brick only after a fixed price move; Heikin Ashi keeps one bar per period and averages the values inside it. Both suppress noise, but Renko quantizes price while Heikin Ashi smooths it, and each redraws the market in a way that hides different details.
- **Alternative Bar Types** (https://www.luxalgo.com/library/concept/alternative-bar-types/): The umbrella family of nonstandard charts: range, tick, volume bars, and others. Heikin Ashi is the odd member; most alternatives change when a bar forms, while Heikin Ashi keeps standard clock timing and changes what the bar's values are.
- **EMA** (https://www.luxalgo.com/library/concept/ema/): An EMA smooths a single derived line and leaves the candles untouched; Heikin Ashi smooths the candles themselves. If the goal is only a calmer trend read, a moving average achieves it without printing synthetic open-high-low-close values that cannot be traded.

## FAQ

### Can you trade directly at Heikin Ashi prices?

No. The plotted open and close are averaged values that no counterparty traded, so real fills happen at market prices that can sit noticeably away from the synthetic bar, especially in fast moves. This also matters for backtesting: simulating entries at Heikin Ashi closes typically overstates results. Signals can come from the transformed chart, but orders, stops, and tested fills must use true prices.

### Why do Heikin Ashi candles lag standard candles?

The open of every Heikin Ashi bar is the midpoint of the previous bar's synthetic open and close, so each candle carries memory of the ones before it. That recursion is exactly what smooths the chart, and it necessarily delays color flips until after the raw market has already turned. The lag is the price of the noise reduction, not a defect to tune away.

### What do wicks mean on a Heikin Ashi chart?

Wick asymmetry is the main strength read. In a healthy uptrend, bars tend to show upper wicks but little or no lower wick, because the averaged open sits near or below the real low and leaves scant room for a wick beneath the body. Lower wicks appearing during an up run mean sellers are making progress within bars. Small bodies with wicks on both sides signal indecision and often precede a color flip, though not every flip follows through.

## Related concepts

- Renko: https://www.luxalgo.com/library/concept/renko/
- Kagi: https://www.luxalgo.com/library/concept/kagi/
- Point & Figure: https://www.luxalgo.com/library/concept/point-and-figure/
- Line Break: https://www.luxalgo.com/library/concept/line-break/
- Alternative Bar Types: https://www.luxalgo.com/library/concept/alternative-bar-types/
- Custom Indices/baskets: https://www.luxalgo.com/library/concept/custom-indices-baskets/
- Chart Scales: https://www.luxalgo.com/library/concept/chart-scales/
- Volume-adjusted Time: https://www.luxalgo.com/library/concept/volume-adjusted-time/
- EquiVolume: https://www.luxalgo.com/library/concept/equivolume/
- Ratio/spread Charts: https://www.luxalgo.com/library/concept/ratio-spread-charts/

---

Source: https://www.luxalgo.com/library/concept/heikin-ashi/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/