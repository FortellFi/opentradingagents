# Herrick Payoff Index

A Volume & Order Flow reference entry (Cumulative flow lines) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the Herrick Payoff Index?

The Herrick Payoff Index (HPI) is a futures-specific indicator, attributed to John Herrick, that combines price change, volume, and [open interest](https://www.luxalgo.com/library/concept/open-interest/) into a single smoothed measure of money flowing into or out of a contract. It is one of the few classical indicators to use open interest at all, which is what distinguishes it from the equity-oriented volume tools: in futures, rising open interest on a move means new positions are being opened in that direction, while falling open interest means positions are being closed, and the two situations have very different implications even when price and volume look identical.

The index exists because volume alone is ambiguous in derivatives. Heavy volume can be fresh commitment or mass liquidation, and only the change in open interest separates them. HPI scales each bar's signed price change by volume and then adjusts the result up or down according to whether open interest expanded or contracted, before applying exponential-style smoothing. The output oscillates around zero: positive values are read as money flowing into the long side, negative values as money flowing out or into shorts.

Practitioners care about HPI mainly on daily futures charts, where open interest data is published reliably. Divergences between HPI and price, and zero-line crossings, are the standard reads. Its constraints are equally clear: it is meaningless on spot instruments without open interest, sensitive to contract rolls, and dependent on the value-per-point and smoothing parameters chosen.

## How it's calculated

Published implementations vary in detail; the standard form scales volume-weighted mean-price change by the relative change in open interest, then smooths cumulatively.

```
M = (high + low) / 2
K = cf * volume * (M - M_prev)
K' = K * (1 + sign(M - M_prev) * 2 * |OI - OI_prev| / max(OI, OI_prev))
HPI = HPI_prev + s * (K' - HPI_prev)

  M: the bar's mean price; M_prev: the prior bar's mean price
  cf: the contract's value of a one-point move (value per point)
  OI, OI_prev: current and prior open interest; some sources use the smaller of the two in the denominator
  s: smoothing factor derived from a user-chosen smoothing length
  HPI_prev: the prior bar's index value
```

This is a described standard form rather than a single canonical formula; platforms differ in the open interest adjustment, scaling constants, and smoothing. Compare readings only within one implementation.

## How traders use it

- Divergence at extremes: price making a new high while HPI makes a lower high suggests the advance is running on position liquidation rather than fresh money, a caution flag for trend continuation.
- Zero-line crossings: crosses above zero are read as net money inflow and used as trend confirmation; in choppy conditions these crossings repeat and need a price-structure filter.
- Distinguishing short-covering rallies: a rally with positive price change but contracting open interest scores weaker on HPI than one with expanding open interest, helping separate covering bounces from genuine accumulation, a distinction also central to [COT analysis](https://www.luxalgo.com/library/concept/cot-analysis/).
- Limitations: open interest is reported with a lag on many exchanges, contract rollovers distort the series unless data is stitched carefully, and the indicator is inapplicable to cash equities and spot forex.

## Herrick Payoff Index vs other money flow tools

- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Raw open interest is one of HPI's inputs, read directly as a level or trend. HPI fuses it with price change and volume into a single signed flow measure.
- **Force Index** (https://www.luxalgo.com/library/concept/force-index/): Force Index is the equity-market analogue: price change times volume, with no open interest term. On futures, HPI adds the commitment dimension that Force Index cannot see.
- **Money Flow Index** (https://www.luxalgo.com/library/concept/money-flow-index/): MFI is a bounded volume-weighted oscillator usable on any instrument with volume. HPI is unbounded, futures-only, and driven as much by open interest changes as by volume.

## FAQ

### Can the Herrick Payoff Index be used on stocks or crypto spot markets?

Not meaningfully, since it requires open interest. Some traders adapt it to perpetual futures where open interest is published, but classical parameter guidance comes from daily commodity futures.

### Why does my HPI differ between platforms?

There is no single canonical implementation. Differences in the open interest adjustment, the value-per-point constant, and smoothing all change the output scale and sometimes the shape.

### What does a divergence between HPI and price mean?

It suggests price is moving without corresponding money flow, often because open interest is contracting. It is a warning about trend quality, not a standalone reversal signal.

### How do contract rolls affect HPI?

Volume and open interest migrate between contracts around roll dates, which can produce artificial swings. Continuous, back-adjusted series with combined open interest reduce but do not eliminate the distortion.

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

Source: https://www.luxalgo.com/library/concept/herrick-payoff-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/