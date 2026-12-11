# Chaikin Money Flow

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Chaikin Money Flow?

Chaikin Money Flow (CMF) is a volume-weighted oscillator developed by Marc Chaikin that measures buying and selling pressure over a rolling window, typically 20 or 21 bars. It builds on the same core idea as the [Accumulation/Distribution Line](https://www.luxalgo.com/library/concept/accumulation-distribution-line/): a close near the high of the bar's range suggests accumulation, a close near the low suggests distribution, and volume scales the conviction. CMF sums this signed money flow volume over the window and divides by total volume, producing a value that oscillates between -1 and +1, in practice usually inside roughly +-0.25.

The indicator exists to give the accumulation and distribution logic a bounded, comparable form. A cumulative line trends forever and can only be read by shape; CMF resets its context every window, so readings are comparable across time and, loosely, across instruments. Sustained positive values are read as persistent buying pressure, sustained negative values as persistent selling pressure, and the zero line as the balance point.

Traders care because CMF condenses a noisy question, whether volume is flowing in or out, into a single bounded number that can confirm trends, flag divergences, and filter breakouts. Its main structural weakness is inherited from its money flow multiplier: it uses the close's position within the bar range, not the change from the prior close, so gaps are invisible to it. A stock can gap up strongly and still print negative money flow if it closes in the lower half of its intraday range.

## How it's calculated

CMF over an n-bar window is the ratio of summed money flow volume to summed volume.

```
MFM = ((close - low) - (high - close)) / (high - low)
MFV = MFM * volume
CMF = sum(MFV, n) / sum(volume, n)

  MFM: money flow multiplier, ranging from -1 (close at the low) to +1 (close at the high)
  MFV: money flow volume for the bar
  n: lookback window (default 20 or 21 bars)
  high, low, close, volume: the current bar's values
```

When high equals low the multiplier is undefined; implementations typically set MFM to zero for that bar.

## How traders use it

- Trend confirmation: CMF holding above zero during an advance, or below zero during a decline, is read as volume agreeing with the trend. Crosses of the zero line are watched but are noisy on their own.
- Threshold reads: many practitioners require CMF above roughly +0.05 to +0.10 before trusting a bullish signal, and the mirror below zero for bearish ones, to filter out marginal readings that flip constantly.
- Divergences: price making new highs while CMF weakens toward or below zero is treated as a warning of fading accumulation, similar in spirit to [volume divergence](https://www.luxalgo.com/library/concept/volume-divergence/) reads.
- Breakout filtering: a breakout accompanied by strongly positive CMF is generally trusted more than one where CMF stays flat or negative.
- Limitations: the indicator ignores gaps entirely, lags by construction because it averages over a window, and short windows whipsaw badly. No CMF reading removes the need for a price-based trigger.

## Chaikin Money Flow vs related flow measures

- **Accumulation/Distribution Line** (https://www.luxalgo.com/library/concept/accumulation-distribution-line/): The A/D Line is the cumulative, unbounded version of the same money flow volume; CMF is its windowed, bounded ratio. The A/D Line shows long-term shape, CMF shows current pressure.
- **Chaikin Oscillator** (https://www.luxalgo.com/library/concept/chaikin-oscillator/): The Chaikin Oscillator is a MACD-style difference of two EMAs of the A/D Line, measuring the momentum of accumulation. CMF instead measures its level over a window.
- **Money Flow Index** (https://www.luxalgo.com/library/concept/money-flow-index/): MFI is a volume-weighted RSI built from typical price changes between bars, scaled 0 to 100. CMF is built from the close's position inside each bar's range, so the two often disagree around gaps.
- **Twiggs Money Flow** (https://www.luxalgo.com/library/concept/twiggs-money-flow/): Twiggs Money Flow is a later variant that uses true range and exponential smoothing specifically to address CMF's gap blindness and window-drop effects.

## FAQ

### What is a good CMF setting?

The common default is 20 or 21 bars. Shorter windows react faster but whipsaw around zero; longer windows are steadier but slower to register a genuine shift in pressure.

### What does a CMF reading above zero mean?

Over the lookback window, closes weighted by volume have on balance been in the upper parts of their bar ranges, which is read as net buying pressure. It says nothing about any single bar.

### Why did CMF stay negative while price gapped higher?

CMF only sees where each close sits within its own bar's range. A gap up that closes mid-range or lower prints weak or negative money flow even though price rose overnight.

### Is CMF a standalone signal?

Most practitioners treat it as a filter or confirmation layer, not an entry signal. Zero-line crosses alone tend to produce many false starts in ranging markets.

## Implementations in the Library

- Chaikin Money Flow (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/chaikin-money-flow/

## Related concepts

- Money Flow Index: https://www.luxalgo.com/library/concept/money-flow-index/
- Weis Wave Volume: https://www.luxalgo.com/library/concept/weis-wave-volume/
- OBV: https://www.luxalgo.com/library/concept/obv/
- OBV Divergence: https://www.luxalgo.com/library/concept/obv-divergence/
- Accumulation/Distribution Line: https://www.luxalgo.com/library/concept/accumulation-distribution-line/
- Chaikin Oscillator: https://www.luxalgo.com/library/concept/chaikin-oscillator/
- Twiggs Money Flow: https://www.luxalgo.com/library/concept/twiggs-money-flow/
- Williams A/D: https://www.luxalgo.com/library/concept/williams-a-d/
- Volume Price Trend: https://www.luxalgo.com/library/concept/volume-price-trend/
- Price Volume Trend: https://www.luxalgo.com/library/concept/price-volume-trend/

---

Source: https://www.luxalgo.com/library/concept/chaikin-money-flow/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/