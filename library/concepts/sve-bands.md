# SVE Bands

Also known as: smoothed Heikin-Ashi bands.
A Volatility concept (Volatility estimators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are SVE Bands?

SVE bands are volatility bands from Sylvain Vervoort, the technical analyst and author of Capturing Profit with Technical Analysis whose studies appeared under the SVE prefix in Technical Analysis of Stocks & Commodities magazine. The design idea is to denoise the input before drawing bands: rather than centering on a moving average of raw closes, the construction first smooths price, commonly through Heikin-Ashi-style averaged candles or exponential pre-smoothing, plus additional low-lag filtering, then offsets bands by a volatility measure around that smoothed center. Published variants differ in the exact smoothing chain and deviation measure.

The smoothing chain is the signature. Vervoort's studies lean on two recurring ingredients: candles recomputed Heikin-Ashi style, so each bar already averages in its neighbors, and zero-lag exponential techniques that add back an estimate of the delay smoothing introduces. His 2013 band study, Within The Volatility Band, centers the bands on an average of exponentially smoothed typical price and derives the offsets from typical-to-low price differences across adjacent bars, a range-flavored measure that still widens and narrows with [realized volatility](https://www.luxalgo.com/library/concept/realized-volatility/); an adjustment factor on the lower band answers Vervoort's observation that price reaches the upper band more often. The best-known charting implementation is the Vervoort Volatility Bands port published by LazyBear.

The intended effect is fewer noise-driven touches than raw [Bollinger Bands](https://www.luxalgo.com/library/concept/bollinger-bands/) produce: a single erratic bar barely moves a smoothed center, so an excursion to a band is more likely to reflect a genuine stretch. The cost is the usual one for smoothing: added lag, so band signals arrive later than their raw-price counterparts.

Within the band family the design occupies a distinct niche. Most alternatives vary the offset: standard deviation for Bollinger Bands, [ATR](https://www.luxalgo.com/library/concept/atr/) for [Keltner Channels](https://www.luxalgo.com/library/concept/keltner-channels/) and [ATR Bands](https://www.luxalgo.com/library/concept/atr-bands/), fixed percentages for a simple envelope. SVE bands instead vary the input, leaving the envelope logic conventional but feeding it a cleaner series. That makes them less a new signal than a noise-management layer: familiar band readings carry over, arriving later and flickering less.

## How to identify SVE Bands on a chart

SVE bands look like conventional volatility bands; the tell is how calmly they behave.

1. Plot an SVE implementation (the Vervoort Volatility Bands port is the usual one) and study the center line: it rounds through turns without the bar-by-bar jitter of an equal-length average of closes.
2. Overlay standard Bollinger Bands at a similar length: the SVE pair typically shows fewer band touches, and its width changes more gradually.
3. Check a spike bar: a lone wide-range candle deflects raw bands immediately, while the smoothed pair barely reacts. That difference is the whole design.
4. Then read them as usual: center slope for bias, price position between the bands for stretch, width for the volatility state.

## How it's calculated

Volatility bands drawn around a doubly smoothed typical-price midline, offset by a smoothed, scaled average of a directional one-bar range measure.

```
TP_t = (H_t + L_t + C_t) / 3
R_t = TP_t - L_{t-1} if TP_t >= TP_{t-1}, else R_t = TP_{t-1} - L_t
dev_t = f × EMA_n(SMA_v(R))_t
mid_t = SMA_n(EMA_n(TP))_t
Upper_t = mid_t + dev_t
Lower_t = mid_t - a × dev_t

  H_t: high of bar t
  L_t: low of bar t (L_{t-1} is the prior low)
  C_t: close of bar t
  t: bar index
  TP_t: typical price of bar t
  R_t: directional one-bar range, measured off the prior low on up bars and off the current low on down bars
  SMA_v, SMA_n: simple moving averages over v and n bars
  EMA_n: exponential moving average over n bars
  v: volatility length (default 13)
  n: average length (default 8)
  f: deviation factor (default 3.55)
  a: lower band adjustment (default 0.9)
  dev_t: band offset at bar t
  mid_t, Upper_t, Lower_t: midline, upper band, and lower band at bar t
```

This is Sylvain Vervoort's volatility band construction (Within The Volatility Band, TASC, August 2013); with a below 1 the lower band sits deliberately closer to the midline, matching his observation that price tags the upper band more often.

Midline and offset are each smoothed twice, the midline as an SMA of an EMA of typical price and the offset as an EMA of an SMA of R, so the bands react later but flicker less than raw-price bands.

A related Vervoort design, the source of the smoothed Heikin-Ashi alias, applies Bollinger-style banding to a zero-lag TEMA of modified Heikin-Ashi closes instead; published variants differ in the exact smoothing chain and deviation measure.

## How traders use it

- As a calmer mean-reversion framework: excursions beyond the bands on the smoothed series filter one-bar spikes, at the price of later entries and exits.
- As trend context: the smoothed centerline's slope and price's position between the bands read like standard band analysis with less flicker.
- As a comparison layer: running SVE bands beside conventional bands shows which raw-price touches were noise, a quick form of signal hygiene.
- As a compression read: sustained narrowing marks the same coiling that a [Bollinger Squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/) or [volatility contraction pattern](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) targets, with fewer head-fake pinches; checking width against a [volatility percentile](https://www.luxalgo.com/library/concept/volatility-percentile-rank/) shows whether the quiet is historically extreme.
- As a trailing reference: the opposite band can serve as a slow exit line in trends, steadier than tight ATR trails but slower to protect gains when a move reverses sharply.

## SVE Bands vs other volatility bands

- **Bollinger Bands** (https://www.luxalgo.com/library/concept/bollinger-bands/): Bollinger Bands center on an average of raw closes and offset by their standard deviation, reacting to every bar. SVE bands run the same envelope idea on a heavily smoothed series, trading immediacy for fewer false touches. Each side of that trade costs something.
- **Keltner Channels** (https://www.luxalgo.com/library/concept/keltner-channels/): Keltner Channels smooth the offset, using ATR around an EMA, but still center on lightly processed price. SVE bands push smoothing into the input itself, so they run calmer still. Keltner sits between raw Bollinger reactivity and the fully denoised SVE approach.
- **ATR Bands** (https://www.luxalgo.com/library/concept/atr-bands/): ATR bands wrap a volatility offset around price or a basic average and shine as stop-placement rails. SVE bands aim at cleaner mean-reversion and trend reads instead; their heavier lag makes them a poor fit for tight stop logic, where prompt tracking matters.

## FAQ

### What does SVE stand for in SVE bands?

It is the prefix Sylvain Vervoort attached to the indicators and studies he published in Technical Analysis of Stocks & Commodities magazine, taken from his name. The bands are one member of that family, which also includes several smoothed oscillator variants, all built around the same theme: heavy but low-lag smoothing of the input series before the classic calculation runs.

### How are SVE bands different from Bollinger Bands?

Bollinger Bands average raw closes and offset by the standard deviation of those closes. SVE bands smooth the price series first, through Heikin-Ashi-style averaging or exponential pre-smoothing plus further low-lag filters, before computing the center and the volatility offset. The result reacts less to individual bars, which means fewer false band touches but signals that lag their Bollinger equivalents.

### Why are SVE bands also called smoothed Heikin-Ashi bands?

Because rebuilt Heikin-Ashi-style candles are the best-known ingredient in Sylvain Vervoort's smoothing chains: they fold each bar together with its neighbors before any further filtering, and several of his SVE studies start exactly there. Band variants differ in the precise input, with the published 2013 band study smoothing typical price instead. Either way the nickname describes the preprocessing rather than the envelope, which stays conventional.

### Do SVE bands lag more than other bands?

Yes, by design. Every smoothing stage defers the center line's response, so turns register later than on Bollinger or Keltner equivalents. The zero-lag techniques in the chain claw back part of the delay, not all of it. Whether that trade pays depends on how much single-bar noise your market produces.

### Can I use %B or BandWidth with SVE bands?

Conceptually yes: [%B](https://www.luxalgo.com/library/concept/percent-b/) measures position within any band pair and [BandWidth](https://www.luxalgo.com/library/concept/bandwidth/) measures relative width. Platform built-ins compute both from Bollinger Bands specifically, so applying them to SVE bands usually takes a small custom script. The interpretations carry over unchanged.

### Are SVE bands better than Bollinger Bands?

Neither dominates. SVE bands filter noise and cut false touches; Bollinger Bands respond immediately and anchor a large ecosystem of squeeze and breakout tools. Choppy instruments reward the smoothing, cleaner ones barely need it, so run both and count which signals you would actually have wanted to take.

## Implementations in the Library

- SVE Bands (LuxAlgo): https://www.luxalgo.com/library/indicator/sve-bands/

## Related concepts

- Volatility Estimators: https://www.luxalgo.com/library/concept/volatility-estimators/
- Close-to-close Historical Volatility: https://www.luxalgo.com/library/concept/close-to-close-historical-volatility/
- EWMA Volatility: https://www.luxalgo.com/library/concept/ewma-volatility/
- Parkinson Estimator: https://www.luxalgo.com/library/concept/parkinson-estimator/
- Garman-Klass Estimator: https://www.luxalgo.com/library/concept/garman-klass-estimator/
- Rogers-Satchell Estimator: https://www.luxalgo.com/library/concept/rogers-satchell-estimator/
- Yang-Zhang Estimator: https://www.luxalgo.com/library/concept/yang-zhang-estimator/
- Garman-Klass–Yang-Zhang Hybrid: https://www.luxalgo.com/library/concept/garman-klass-yang-zhang-hybrid/
- Jump Detection: https://www.luxalgo.com/library/concept/jump-detection/
- Volatility Signature Plot: https://www.luxalgo.com/library/concept/volatility-signature-plot/

---

Source: https://www.luxalgo.com/library/concept/sve-bands/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/