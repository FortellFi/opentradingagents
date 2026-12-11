# Demand Index

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Demand Index?

The Demand Index is a composite indicator developed by James Sibbet that combines price change and volume into a single measure of buying pressure relative to selling pressure. Rather than assigning each bar's whole volume to one side the way [On-Balance Volume](https://www.luxalgo.com/library/concept/obv/) does, it maintains two separate quantities, buying pressure and selling pressure, and expresses the indicator as a ratio between them, so both forces are always represented and the output reflects their balance.

Sibbet's premise was that volume tends to lead price: shifts in the balance of demand and supply show up in participation before they fully resolve into trend. The indicator's construction reflects that intent, with the size of the price move scaling how volume is split between the two pressure components, and volatility normalization keeping instruments and eras comparable. Readings oscillate around a zero line (some platforms center it on one instead), with positive territory indicating dominant buying pressure and negative territory dominant selling pressure.

Traders care about the Demand Index mostly for its divergence behavior and leading tendencies rather than as a mechanical signal generator. Sibbet published a set of interpretive rules for it, including that [divergences](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) between the index and price warn of weakness, that extreme peaks tend to be followed by new price highs after some delay, and that a persistent hover near the zero line signals a weakening trend. Like all such rules these are tendencies observed by the author, not laws.

## How it's calculated

There is no single universally published closed form; implementations follow Sibbet's original construction with platform-specific details. The standard shape is:

```
BP = buying pressure derived from volume, scaled by the size of the weighted price change
SP = selling pressure derived from volume, scaled the same way
DI = BP / SP when price pressure is net positive, or -(SP / BP) when net negative
Demand Index = smoothed DI, oscillating around zero

  BP: buying pressure component for the bar
  SP: selling pressure component for the bar
  volume: bar volume, usually normalized by an average of recent volume
  weighted price change: percentage price change scaled by a recent volatility term
```

Implementations differ in smoothing lengths, the volatility normalization window, and whether the output is centered on zero or on one. Compare values only within one platform's implementation.

## How traders use it

- Divergence analysis: price making new highs while the Demand Index makes lower highs is the classic warning of fading demand, and the mirror applies at lows. This is the most cited use of the tool.
- Zero-line context: sustained readings above zero support treating rallies as demand-driven; a long hover near zero during a trend is read as the trend losing sponsorship.
- Leading extreme reads: following Sibbet's rules, an extreme spike in the index is often expected to precede a retest or new extreme in price rather than mark the final top or bottom itself.
- Limitations: the formula is complex and implementations vary, so behavior differs across platforms; signals are tendencies rather than triggers, and the index can stay divergent from price for long stretches. Most users pair it with price structure before acting.

## Demand Index vs other price-volume composites

- **Force Index** (https://www.luxalgo.com/library/concept/force-index/): Elder's Force Index multiplies the close-to-close change by volume into one signed number per bar. The Demand Index instead keeps buying and selling pressure as separate components and reports their ratio.
- **Money Flow Index** (https://www.luxalgo.com/library/concept/money-flow-index/): MFI is a bounded 0-100 oscillator built from typical price and volume with a fixed RSI-style construction. The Demand Index is unbounded around its centerline and uses volatility-scaled price change, making it less standardized but more sensitive to move size.

## FAQ

### Who created the Demand Index?

It was developed by James Sibbet, who also published a set of interpretive rules covering divergences, extreme readings, and zero-line behavior.

### Why do Demand Index values differ between platforms?

The original construction involves volume normalization, volatility scaling, and smoothing choices that platforms implement differently. The shape is usually similar, but exact values and centerlines vary.

### Is the Demand Index a leading indicator?

It is often described that way because volume shifts can precede price resolution, and Sibbet's rules treat extremes as preceding new price extremes. In practice its leads are irregular, so it works better as context than as a timing tool.

### What timeframe suits the Demand Index?

It was designed around daily data and is most commonly applied there. Intraday use is possible where volume data is clean, but session volume patterns add noise to the normalization.

## Implementations in the Library

- Demand Index (LuxAlgo): https://www.luxalgo.com/library/indicator/demand-index/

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

Source: https://www.luxalgo.com/library/concept/demand-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/