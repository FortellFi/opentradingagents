# Price Volume Trend

Also known as: PVT, volume price trend.
A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Price Volume Trend?

Price Volume Trend (PVT), also written as volume price trend, is a cumulative volume line that adds or subtracts a slice of each bar's volume in proportion to the bar's percentage price change. Where [On-Balance Volume](https://www.luxalgo.com/library/concept/obv/) moves by the full bar volume whenever the close ticks up or down at all, PVT scales the contribution: a 2% up day adds twice as much of the day's volume as a 1% up day, and a flat close adds almost nothing. The result is a running total meant to track how much money is committed in the direction of the trend, weighted by how forcefully price actually moved.

The indicator exists to soften OBV's harshest simplification. Treating a one-tick up close and a limit-up close as identical events discards information; PVT keeps the sign logic but lets the magnitude of the move modulate the volume credited to it. Traders care because the line's slope and its agreement or disagreement with price form the read: a rising PVT alongside rising price suggests volume is confirming the advance, while price making new highs against a flat or falling PVT is a classic warning of thin participation.

Like all cumulative volume studies, the absolute level of PVT is meaningless; only its direction, slope, and divergences against price carry information. It is an expression of the older idea of [effort versus result](https://www.luxalgo.com/library/concept/effort-vs-result/): volume is the effort, and PVT asks whether that effort is being spent on the side the trend claims to be moving.

## How it's calculated

PVT is a running cumulative sum, seeded at zero or at an arbitrary starting value.

```
PVT = PVT_prev + volume * (close - close_prev) / close_prev

  PVT_prev: the prior bar's PVT value
  volume: the current bar's volume
  close: the current bar's closing price
  close_prev: the prior bar's closing price
```

Some platforms plot a signal line, commonly an EMA of PVT, for crossover reads. The starting value is arbitrary, so only changes and shape are comparable, never absolute levels.

## How traders use it

- Trend confirmation: a PVT making higher highs together with price is read as volume backing the move, while a lagging PVT questions it. The line is usually judged by slope and swing structure, not level.
- Divergence spotting: price at a new extreme while PVT fails to follow is treated as a [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) warning, the same way traders use [OBV divergence](https://www.luxalgo.com/library/concept/obv-divergence/). Divergences can persist for a long time before price responds, so they are context rather than triggers.
- Some traders smooth PVT with a moving average and trade crossovers of the line against its average, treating them like a slow momentum signal.
- Limitations are real: PVT still assigns all of a bar's volume to one direction based solely on the close-to-close change, so it inherits the same attribution error as OBV, just in scaled form. Gaps and low-liquidity sessions can distort the percentage term.

## Price Volume Trend vs adjacent cumulative volume lines

- **On-Balance Volume** (https://www.luxalgo.com/library/concept/obv/): OBV adds or subtracts the entire bar volume on any up or down close, regardless of size. PVT scales the contribution by the percentage change, so small closes barely move it while large moves dominate.
- **Accumulation/Distribution Line** (https://www.luxalgo.com/library/concept/accumulation-distribution-line/): The A/D Line weights volume by where the close sits within the bar's high-low range, ignoring the prior close entirely. PVT weights by close-to-close change and ignores the intrabar range, so the two can disagree on gap-heavy instruments.
- **Chaikin Money Flow** (https://www.luxalgo.com/library/concept/chaikin-money-flow/): CMF is a bounded oscillator averaged over a window rather than a cumulative line, so it mean-reverts around zero while PVT trends indefinitely.

## FAQ

### Is Price Volume Trend better than OBV?

Neither dominates. PVT's percentage weighting is arguably more informative, but both share the core flaw of assigning all volume to one side based on the close. Many traders pick one and learn its behavior rather than switching between them.

### What does the absolute value of PVT mean?

Nothing. The line starts from an arbitrary seed, so only its direction, slope, and divergences against price are interpretable.

### Does PVT work on intraday charts?

It can be computed on any timeframe with volume data, but overnight gaps and session-open volume bursts can dominate the percentage term on intraday charts, so many practitioners prefer it on daily bars.

### Is PVT the same as Volume Price Trend?

Yes, the names are used interchangeably for the same cumulative formula; some platforms label it VPT.

## Implementations in the Library

- Price Volume Trend (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/price-volume-trend/

## Related concepts

- Money Flow Index: https://www.luxalgo.com/library/concept/money-flow-index/
- Weis Wave Volume: https://www.luxalgo.com/library/concept/weis-wave-volume/
- OBV: https://www.luxalgo.com/library/concept/obv/
- OBV Divergence: https://www.luxalgo.com/library/concept/obv-divergence/
- Accumulation/Distribution Line: https://www.luxalgo.com/library/concept/accumulation-distribution-line/
- Chaikin Oscillator: https://www.luxalgo.com/library/concept/chaikin-oscillator/
- Chaikin Money Flow: https://www.luxalgo.com/library/concept/chaikin-money-flow/
- Twiggs Money Flow: https://www.luxalgo.com/library/concept/twiggs-money-flow/
- Williams A/D: https://www.luxalgo.com/library/concept/williams-a-d/
- Volume Price Trend: https://www.luxalgo.com/library/concept/volume-price-trend/

---

Source: https://www.luxalgo.com/library/concept/price-volume-trend/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/