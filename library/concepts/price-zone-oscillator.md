# Price Zone Oscillator

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Price Zone Oscillator?

The Price Zone Oscillator (PZO) is a momentum oscillator introduced by Walid Khalil and David Steckler as the price-based companion to their [Volume Zone Oscillator](https://www.luxalgo.com/library/concept/volume-zone-oscillator/). It assigns each bar's closing price a sign, positive if the close is higher than the prior close, negative if lower, then compares an EMA of that signed close series to an EMA of the raw close series. The result, expressed as a percentage, oscillates around zero and tells you how consistently recent closes have been up versus down, weighted by price level and recency.

The idea behind the construction is that a simple up-or-down vote per bar, smoothed exponentially, captures directional persistence better than raw price change does, because a string of small up closes counts as strongly as a few large ones. The authors defined interpretive zones on the resulting scale, with levels around +60 and -60 marking overbought and oversold extremes, +40 and -40 as significant trend thresholds, and the +15 to -5 area around zero as neutral territory whose meaning depends on the prevailing trend.

Traders care about PZO mostly as one half of a pair: the authors' published methodology reads PZO and VZO together, alongside a trend filter such as the [ADX](https://www.luxalgo.com/library/concept/adx-dmi-system/) and a moving average, so that price persistence and volume persistence confirm each other. On its own it behaves like a smoothed momentum gauge, with the usual oscillator strengths and the usual oscillator failure mode of pinning at extremes during strong trends.

## How it's calculated

PZO is the ratio of a smoothed signed close series to a smoothed close series, in percent.

```
signed close = +close if close > close_prev, otherwise -close
CP = EMA(signed close, n)
TC = EMA(close, n)
PZO = 100 * CP / TC

  close: the current bar's closing price; close_prev: the prior bar's close
  CP: EMA of the signed close series
  TC: EMA of the raw close series
  n: EMA length (default 14)
```

An unchanged close is signed negative in most implementations, following the original description. Values are theoretically bounded near +-100 and in practice rarely exceed +-60 to +-80.

## How traders use it

- Zone-based entries: in an established uptrend, pullbacks that carry PZO down toward the zero or -40 area and turn back up are read as buying opportunities; the mirror applies in downtrends. Trend direction is established first with a separate filter.
- Overbought and oversold fades: readings beyond roughly +60 or -60 flag stretched conditions, used for profit-taking or countertrend setups mainly in range-bound markets, since strong trends can hold extreme readings for long stretches.
- Pairing with VZO: the published approach requires PZO and the Volume Zone Oscillator to agree before acting, on the logic that price persistence unconfirmed by volume persistence is less trustworthy.
- Limitations: PZO uses only closes, so intrabar behavior and gaps within the bar are invisible; the fixed zone levels were calibrated on the authors' test markets and deserve verification on the instrument at hand.

## Price Zone Oscillator vs adjacent oscillators

- **Volume Zone Oscillator** (https://www.luxalgo.com/library/concept/volume-zone-oscillator/): VZO applies the identical signed-EMA construction to volume instead of close price. The two were designed to be read together, with agreement between them treated as confirmation.
- **RSI** (https://www.luxalgo.com/library/concept/rsi/): RSI averages the magnitudes of up and down moves, so large bars dominate. PZO signs the whole close and averages that, so persistence of direction matters more than move size.

## FAQ

### What are the standard Price Zone Oscillator levels?

The authors described +60/-60 as overbought and oversold extremes, +40/-40 as thresholds of significant directional pressure, and the area roughly between +15 and -5 as neutral. Many users tune these per instrument.

### Should PZO be used without the Volume Zone Oscillator?

It can be, as a general momentum oscillator, but the published methodology pairs them deliberately. Using PZO alone drops the volume confirmation that motivated the design.

### Why is PZO grouped with volume indicators if it only uses price?

Because it exists as the price-side complement to the Volume Zone Oscillator and is documented and traded as part of that pair.

### What length works best for PZO?

The default is 14 periods. Shorter lengths make the zones trip more often with more noise; longer lengths suit position trading but delay zone crossings.

## Implementations in the Library

- Price Zone Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/price-zone-oscillator/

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

Source: https://www.luxalgo.com/library/concept/price-zone-oscillator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/