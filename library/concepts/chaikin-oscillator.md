# Chaikin Oscillator

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Chaikin Oscillator?

The Chaikin Oscillator, developed by Marc Chaikin, measures the momentum of the [Accumulation/Distribution Line](https://www.luxalgo.com/library/concept/accumulation-distribution-line/) by subtracting a slower EMA of that line from a faster one, conventionally the 10-period EMA from the 3-period EMA. It is an indicator of an indicator: the A/D Line tracks cumulative money flow, and the oscillator tracks how quickly that flow is accelerating or decelerating, crossing zero when the short average of accumulation overtakes or falls behind the long one.

The construction mirrors [MACD](https://www.luxalgo.com/library/concept/macd/), but applied to a volume-derived series instead of price. That is the point of the tool: price momentum and money flow momentum usually agree, and the interesting moments are when they do not. A rally whose Chaikin Oscillator is sinking suggests the advance is happening on weakening accumulation; a decline whose oscillator is climbing hints that selling pressure is drying up underneath the price move.

Traders care because the oscillator turns the slow, cumulative shape of the A/D Line into something with a zero line, momentum swings, and divergence structure. The cost is that it sits two derivations away from raw price and volume, so it is noisy, prone to whipsaws around zero, and inherits the A/D Line's known blind spot: money flow is computed from the close's position within each bar's range, so gaps never enter the calculation.

## How it's calculated

The oscillator is the difference between two EMAs of the Accumulation/Distribution Line.

```
MFM = ((close - low) - (high - close)) / (high - low)
ADL = ADL_prev + MFM * volume
Chaikin Oscillator = EMA(ADL, 3) - EMA(ADL, 10)

  MFM: money flow multiplier for the bar, between -1 and +1
  ADL: the cumulative Accumulation/Distribution Line
  ADL_prev: the prior bar's ADL value
  EMA(x, n): exponential moving average of series x over n periods
  3, 10: the conventional fast and slow lengths; both are adjustable
```

## How traders use it

- Zero-line crosses: a cross above zero indicates accumulation momentum has turned positive and is often read as bullish confirmation, with the mirror read below zero. In choppy markets these crosses repeat rapidly and are unreliable alone.
- Divergences: price printing a new high while the oscillator sets a lower high is the classic warning that the move lacks money flow support; bullish divergences at lows are read the same way in reverse.
- Confirmation layering: many traders use the oscillator to grade signals generated elsewhere, for example trusting a breakout more when the oscillator is rising through zero at the time.
- Limitations: being a double-smoothed derivative of a cumulative line, it lags at turns, produces frequent small whipsaws, and can diverge from price for extended periods before anything happens. Position in the trend matters more than the raw value.

## Chaikin Oscillator vs neighboring tools

- **Chaikin Money Flow** (https://www.luxalgo.com/library/concept/chaikin-money-flow/): CMF measures the level of money flow over a fixed window, bounded between -1 and +1. The Chaikin Oscillator measures the momentum of cumulative money flow and is unbounded.
- **MACD** (https://www.luxalgo.com/library/concept/macd/): MACD applies the same fast-minus-slow EMA construction directly to price. The Chaikin Oscillator applies it to the A/D Line, so it can disagree with MACD precisely when volume and price tell different stories.
- **Volume Oscillator** (https://www.luxalgo.com/library/concept/volume-oscillator/): The volume oscillator differences two moving averages of raw volume, with no directional component at all. The Chaikin Oscillator works on signed money flow, so it carries direction.

## FAQ

### Is the Chaikin Oscillator the same as Chaikin Money Flow?

No. Both are Marc Chaikin tools built on the same money flow volume, but CMF is a windowed ratio of flow to volume while the oscillator is the difference of two EMAs of the cumulative A/D Line.

### What do the 3 and 10 settings mean?

They are the fast and slow EMA lengths applied to the A/D Line. Lengthening them smooths the oscillator and reduces whipsaws at the cost of later signals.

### Why does the oscillator ignore gaps?

Its input, the A/D Line, computes money flow from where the close sits inside each bar's high-low range. An overnight gap changes no bar's internal range position, so it never registers.

### Can the Chaikin Oscillator be used as a standalone system?

Zero-line crosses alone tend to underperform in ranging conditions. It is more commonly used for divergence spotting and as a confirmation layer over price-based setups.

## Implementations in the Library

- Chaikin Oscillator (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/chaikin-oscillator/

## Related concepts

- Money Flow Index: https://www.luxalgo.com/library/concept/money-flow-index/
- Weis Wave Volume: https://www.luxalgo.com/library/concept/weis-wave-volume/
- OBV: https://www.luxalgo.com/library/concept/obv/
- OBV Divergence: https://www.luxalgo.com/library/concept/obv-divergence/
- Accumulation/Distribution Line: https://www.luxalgo.com/library/concept/accumulation-distribution-line/
- Chaikin Money Flow: https://www.luxalgo.com/library/concept/chaikin-money-flow/
- Twiggs Money Flow: https://www.luxalgo.com/library/concept/twiggs-money-flow/
- Williams A/D: https://www.luxalgo.com/library/concept/williams-a-d/
- Volume Price Trend: https://www.luxalgo.com/library/concept/volume-price-trend/
- Price Volume Trend: https://www.luxalgo.com/library/concept/price-volume-trend/

---

Source: https://www.luxalgo.com/library/concept/chaikin-oscillator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/