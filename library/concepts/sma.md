# SMA

Also known as: simple moving average.
A Trend concept (Moving-average lineage) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an SMA?

A simple moving average (SMA) is the arithmetic mean of the last N values of a series, usually closing prices, recomputed on every bar. Each of the N bars carries identical weight, one part in N, so the line smooths bar-to-bar noise into a single trend estimate. The cost of that smoothing is lag: on a steadily trending series the SMA runs roughly half its window length behind price.

Equal weighting gives the SMA one quirk worth knowing: the drop-off effect. The oldest bar exits the window on every new bar, so a single extreme value from N bars ago can move today's average even while current price sits still. Equal weighting is also what the rest of the moving-average lineage exists to change: the [EMA](https://www.luxalgo.com/library/concept/ema/) shifts weight toward recent bars, and faster designs such as the [HMA](https://www.luxalgo.com/library/concept/hma/) push further, each trading noise suppression against lag differently.

The SMA matters because it is the reference smoother of technical analysis. The 200-day SMA is among the most watched trend benchmarks in any market, the [golden cross](https://www.luxalgo.com/library/concept/golden-cross/) and death cross are defined on SMA pairs, and [Bollinger Bands](https://www.luxalgo.com/library/concept/bollinger-bands/) build on a 20-period SMA basis. Because so many participants watch the same lines, widely used SMAs can behave like self-reinforcing reference levels, though nothing obliges price to respect them.

## How to calculate an SMA

The calculation is a rolling arithmetic mean. Every charting platform automates it, but the mechanics matter for reading the line correctly.

1. Choose a source and a length. Close is the standard source; common lengths are 20 for short-term work, 50 for intermediate, and 200 for long-term context.
2. Sum the last N source values and divide by N. That quotient is the SMA value plotted on the current bar.
3. Advance one bar: the newest value enters the window, the oldest drops out, and the mean is recomputed. The plotted line connects these rolling means.
4. Read it through slope and position: price holding above a rising SMA is trend-following evidence for longs, price below a falling SMA is the mirror case, and a flat SMA with price whipping across it marks a range where the average carries little information.

## How it's calculated

The equal-weighted arithmetic mean of the last n prices, recomputed each bar.

```
SMA_t = (P_t + P_(t-1) + ... + P_(t-n+1)) / n
Equivalently: SMA_t = (1/n) × Σ P_(t-i), summed over i = 0 to n-1
Rolling update: SMA_t = SMA_(t-1) + (P_t - P_(t-n)) / n

  t: index of the current bar
  P_t: input price at bar t (close by default)
  n: lookback length in bars (commonly 20, 50, or 200)
  i: summation index, from 0 (current bar) back to n-1
  SMA_t: simple moving average value at bar t
```

Every bar carries the same weight 1/n, so on a steady trend the SMA lags price by about (n - 1) / 2 bars.

It is defined only once n bars exist; platforms leave earlier bars empty or average the shorter window.

Close is the standard input, but any series can be averaged (open, median price, even another indicator).

## How traders use it

- As a trend filter: price above or below a long SMA (the 200-day is the classic) gates which direction a system is allowed to trade, the same role a [higher-timeframe trend filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/) plays across timeframes.
- As a crossover engine: a fast SMA crossing a slow one defines [moving average crossovers](https://www.luxalgo.com/library/concept/moving-average-crossovers/), including the 50/200 golden and death crosses used as slow regime signals.
- As dynamic support and resistance: widely watched SMAs often see reactions on a first touch ([dynamic S/R via MA](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/)), though a touched average holds only as often as the trend behind it does.
- As a building block: the 20-period SMA is the default basis of Bollinger Bands, and SMAs at stepped lengths form [MA ribbons](https://www.luxalgo.com/library/concept/ma-ribbon/) and envelopes that read trend alignment at a glance.

## SMA vs neighboring averages

- **EMA** (https://www.luxalgo.com/library/concept/ema/): Both smooth price, but the EMA applies exponentially decaying weights, so it hugs recent price and turns earlier. The SMA weights all bars equally, which makes it smoother, slower, and subject to old bars dropping out of the window.
- **WMA** (https://www.luxalgo.com/library/concept/wma/): The WMA weights bars linearly, newest heaviest and oldest lightest, so recent action dominates and the line turns sooner than an equal-length SMA. The SMA is the flat-weight special case and the slowest of the family to reflect the newest bar.
- **VWMA** (https://www.luxalgo.com/library/concept/vwma/): The VWMA weights each bar by its volume rather than its recency, so heavy-volume bars pull the average toward their price. The SMA treats a quiet bar and a climactic bar identically.
- **LSMA** (https://www.luxalgo.com/library/concept/lsma/): The LSMA fits a linear regression through the window and plots its endpoint, an estimate of where the trend says price should be now. The SMA plots the window's mean, which sits near the middle of a trending window rather than its leading edge.

## FAQ

### What is the best SMA length?

There is no single best length. Convention uses 20 for short-term, 50 for intermediate, and 200 for long-term context, and those defaults matter mainly because many traders watch them. Longer windows give smoother, slower lines with fewer but later signals; shorter windows track price closely and whipsaw more. Match the length to your holding period rather than searching for a magic number.

### Why is the 200-day SMA so widely watched?

It condenses roughly ten months of daily sessions into one line of long-term trend context, and decades of use have made it an institutional convention. Because so many participants track it, reactions near it can be partly self-fulfilling. That attention makes it a useful reference, not a barrier: price crosses the 200-day routinely in choppy markets.

### Is an SMA or EMA better?

Neither is better universally. The EMA reacts faster, which helps in fast markets but produces more false turns; the SMA filters more noise but signals later. Which one wins flips depending on the market and period tested. Applying one type consistently, and knowing its lag, matters more than the choice itself.

### Does the SMA lag price?

Yes, by construction. Averaging the last N bars anchors the line to the past, and on a steady trend it trails price by about half the window length. Lag is the price paid for smoothing, not a defect, but it means SMA signals confirm moves already underway rather than anticipate them.

### Do moving averages act as support and resistance?

Sometimes, mostly the widely watched ones (50, 100, 200) in trending markets. The average itself has no mechanical power; reactions happen because trend participants buy pullbacks near it and because many traders place orders around the same reference. Treat a touch as a location to evaluate, not a level guaranteed to hold.

## Implementations in the Library

- SMA Directional Matrix (LuxAlgo): https://www.luxalgo.com/library/indicator/sma-directional-matrix/
- Donchian MA Bands (LuxAlgo): https://www.luxalgo.com/library/indicator/donchian-ma-bands/
- Moving Average (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/moving-average/

## Related concepts

- EMA: https://www.luxalgo.com/library/concept/ema/
- Adaptive-lookback MA: https://www.luxalgo.com/library/concept/adaptive-lookback-ma/
- MA Envelope: https://www.luxalgo.com/library/concept/ma-envelope/
- SWMA: https://www.luxalgo.com/library/concept/swma/
- RMA: https://www.luxalgo.com/library/concept/rma/
- HMA: https://www.luxalgo.com/library/concept/hma/
- KAMA: https://www.luxalgo.com/library/concept/kama/
- JMA: https://www.luxalgo.com/library/concept/jma/
- ZLEMA: https://www.luxalgo.com/library/concept/zlema/
- T3: https://www.luxalgo.com/library/concept/t3/

---

Source: https://www.luxalgo.com/library/concept/sma/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/