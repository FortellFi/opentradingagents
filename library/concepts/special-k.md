# Special K

A Momentum & Oscillators concept (Rate-of-change cluster) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Special K?

The Special K is a momentum indicator developed by Martin Pring that combines short-term, intermediate, and long-term smoothed rate-of-change measurements into a single unbounded line. It extends Pring's [Know Sure Thing](https://www.luxalgo.com/library/concept/know-sure-thing/), which blends four smoothed [ROC](https://www.luxalgo.com/library/concept/roc/) inputs; the Special K stacks twelve of them, spanning lookbacks from days to roughly two years of daily data, each smoothed and weighted so that longer horizons contribute more.

Pring's rationale is that a market's price action is the sum of many cycles operating at once. Any single-lookback momentum tool captures one slice; summing weighted, smoothed ROCs across the spectrum approximates the whole. The design goal, as Pring describes it, is a line whose peaks and troughs tend to coincide with, rather than lead or lag, the primary trend turns of the price series itself. That intent is distinctive: many long-horizon momentum tools, such as the [Coppock Curve](https://www.luxalgo.com/library/concept/coppock-curve/), are built to confirm turns after the fact rather than to track them as they happen.

Traders care because the Special K reframes momentum as a trend-identification device. Instead of hunting overbought and oversold extremes (the line is unbounded and has none), analysis focuses on the direction of the line, its position relative to a smoothing of itself, and divergences at major turns. It is a slow, big-picture instrument intended for position traders and asset allocators, not a timing tool for short swings.

## How it's calculated

The Special K is a weighted sum of twelve smoothed rate-of-change terms. The commonly published daily formulation is:

```
SpecialK = SMA(ROC(10), 10) * 1 + SMA(ROC(15), 10) * 2 + SMA(ROC(20), 10) * 3 + SMA(ROC(30), 15) * 4
         + SMA(ROC(40), 50) * 1 + SMA(ROC(65), 65) * 2 + SMA(ROC(75), 75) * 3 + SMA(ROC(100), 100) * 4
         + SMA(ROC(195), 130) * 1 + SMA(ROC(265), 130) * 2 + SMA(ROC(390), 130) * 3 + SMA(ROC(530), 195) * 4

  ROC(n): percent rate of change of the close over n periods
  SMA(x, m): simple moving average of series x over m periods
  weights 1 to 4: fixed multipliers giving longer-horizon terms progressively more influence within each group
```

The first four terms are the components of Pring's short-term KST; the middle four and last four approximate his intermediate and long-term KSTs on daily data, so the Special K is effectively the three KST horizons summed.

The very long lookbacks mean the indicator needs several years of data before it is fully formed, and early values are unreliable.

Weekly and monthly adaptations exist that rescale the lookbacks; parameter details vary by platform.

## How traders use it

- To locate primary trend turns: because the line is designed to peak and trough near the price series' own major turning points, a decisive reversal in the Special K is read as evidence the primary trend has turned.
- With a signal smoothing: Pring suggests comparing the Special K to a moving average of itself and watching for crossovers plus a break of the line's own trendline as a combined confirmation.
- For divergence at major tops and bottoms: a new price extreme against a flatter Special K warns that the multi-horizon momentum backdrop is deteriorating.
- As an allocation input rather than a trade trigger: the tool suits monthly and weekly decision cycles; its signals are far too slow for short-term trading.
- With honest limits: the coincident-turn property is a design intention that holds often but not always, whipsaws occur in extended sideways markets, and the long lookbacks make early-history readings meaningless.

## Special K vs. related long-horizon momentum tools

- **Know Sure Thing** (https://www.luxalgo.com/library/concept/know-sure-thing/): KST blends four smoothed ROCs for one horizon (short, intermediate, or long, depending on settings). The Special K sums all three KST horizons into one line, trading responsiveness for a fuller composite.
- **Coppock Curve** (https://www.luxalgo.com/library/concept/coppock-curve/): The Coppock Curve weights two long ROCs and was designed specifically to flag major bottoms in monthly index data. The Special K covers the full horizon spectrum and is meant to track both tops and bottoms of the primary trend.
- **ROC** (https://www.luxalgo.com/library/concept/roc/): A single ROC reflects one lookback and jumps with every bar entering and leaving its window. The Special K averages that effect across twelve smoothed windows, producing a far smoother but far slower line.

## FAQ

### Who created the Special K indicator?

Martin Pring, who built it as an extension of his KST framework by summing the short-term, intermediate, and long-term KST component sets into one series.

### Is the Special K a leading or lagging indicator?

Pring's design goal is for it to be roughly coincident with primary trend peaks and troughs in the underlying price series. In practice it achieves that often but not reliably, and confirmation rules are still recommended.

### Does the Special K have overbought and oversold levels?

No. It is unbounded and its scale depends on the instrument's volatility, so analysis rests on direction, crossovers of its own smoothing, trendline breaks, and divergence rather than fixed thresholds.

### What timeframes suit the Special K?

Daily charts with several years of history, or weekly and monthly adaptations. Its longest input looks back over 500 daily bars, so it is structurally unsuited to intraday work.

## Implementations in the Library

- Special K (LuxAlgo): https://www.luxalgo.com/library/indicator/special-k/

## Related concepts

- Momentum: https://www.luxalgo.com/library/concept/momentum/
- Disparity Index: https://www.luxalgo.com/library/concept/disparity-index/
- ROC: https://www.luxalgo.com/library/concept/roc/
- ROC-of-ROC: https://www.luxalgo.com/library/concept/roc-of-roc/
- Chande Momentum Oscillator: https://www.luxalgo.com/library/concept/chande-momentum-oscillator/
- Know Sure Thing: https://www.luxalgo.com/library/concept/know-sure-thing/
- Coppock Curve: https://www.luxalgo.com/library/concept/coppock-curve/
- Detrended Price Oscillator: https://www.luxalgo.com/library/concept/detrended-price-oscillator/
- TRIX: https://www.luxalgo.com/library/concept/trix/
- Psychological Line: https://www.luxalgo.com/library/concept/psychological-line/

---

Source: https://www.luxalgo.com/library/concept/special-k/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/