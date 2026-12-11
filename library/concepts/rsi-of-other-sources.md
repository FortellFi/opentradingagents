# RSI of Other Sources

A Momentum & Oscillators concept (RSI family) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is RSI of Other Sources?

Wilder's [RSI](https://www.luxalgo.com/library/concept/rsi/) is usually described as a price indicator, but the formula is really a general-purpose transform: it takes a series, splits its bar-to-bar changes into gains and losses, smooths each side, and maps their ratio onto a bounded 0 to 100 scale. RSI of other sources is the practice of feeding that formula something other than the close: OBV, raw volume, a moving average of price, distance from VWAP, even another oscillator. The arithmetic never changes; only the question being asked does.

Wilder published RSI in 1978 as a close-based indicator, but nothing in the arithmetic ties it to closes, and later designers exploited that freedom. Gene Quong and Avrum Soudack folded volume into the gain and loss sums to create the Money Flow Index, and Larry Connors applied a short RSI to the length of up and down streaks inside ConnorsRSI. Once charting platforms exposed the source field as a free input, the practice became a one-click experiment, which is why public libraries now hold RSIs of OBV, VWAP distance, and market-breadth series.

Each input answers a different question. RSI of OBV asks whether cumulative volume flow is accelerating or stalling, which matters precisely when price and participation disagree. RSI of a smoothed input, such as a moving average of close, trades speed for fewer whipsaws. RSI of [momentum](https://www.luxalgo.com/library/concept/momentum/) or [ROC](https://www.luxalgo.com/library/concept/roc/) reads acceleration rather than direction. The common thread is normalization: unbounded series like OBV or volume become comparable 0 to 100 lines with workable thresholds.

The honest caveat is that the familiar 70/30 levels were calibrated on price, and a derived series can spend far more or far less time at extremes, so [overbought and oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) thresholds need rechecking per source. The signal vocabulary needs the same care: a 50-cross on an RSI of volume says participation is expanding, not that price is rising. Derived lines are direction-agnostic lenses on their own series, which is why most workflows pair them with a price-based read instead of trading them alone.

## How to build and read an RSI of another source

Most charting platforms expose this through the RSI source input; the steps below keep the result honest.

1. Add a standard RSI and switch its source from close to the target series: another indicator's output such as OBV or a moving average, or a raw series such as volume.
2. Scan the derived line across long history and note where it actually tops and bottoms, and how long it pins at extremes.
3. Set thresholds from that observed range rather than keeping 70/30; a line that lives between 45 and 80 needs its own bands.
4. Plot price RSI alongside and read agreement or disagreement; the derived line earns its place by confirming or contradicting the price-based view.

## How it's calculated

This is the standard RSI computed on an arbitrary input series (volume, OBV, a spread, another indicator) instead of close, measuring the momentum of that series on a 0 to 100 scale.

```
U_t = max(x_t - x_(t-1), 0)
D_t = max(x_(t-1) - x_t, 0)
AvgU_t = (AvgU_(t-1) × (n - 1) + U_t) / n
AvgD_t = (AvgD_(t-1) × (n - 1) + D_t) / n
RS_t = AvgU_t / AvgD_t
RSI_t = 100 - 100 / (1 + RS_t) = 100 × AvgU_t / (AvgU_t + AvgD_t)

  x_t: chosen source series at bar t (any series, e.g. volume, OBV, a spread, or another indicator's output)
  U_t: upward change of the source
  D_t: downward change of the source
  n: RSI length (default 14)
  AvgU_t: Wilder-smoothed average gain, seeded with an n-bar simple average
  AvgD_t: Wilder-smoothed average loss, seeded with an n-bar simple average
  RS_t: relative strength ratio
  RSI_t: output, 0 to 100
  t: bar index; t-1 is the prior bar
```

The math is identical to standard RSI with close replaced by the chosen source; lines 3 and 4 are Wilder's smoothing (RMA), and some platforms offer SMA or EMA smoothing variants.

When AvgD_t = 0 the RSI is set to 100, and to 0 when AvgU_t = 0.

Non-price sources can shift the indicator's typical range, so the usual 70/30 thresholds may need recalibration.

## How traders use it

- As participation confirmation: an RSI computed on OBV or cumulative volume delta gives a bounded read of buying and selling pressure, and its agreement or disagreement with price RSI flags moves that lack volume support.
- As a quieter signal line: running RSI on a moving average of price filters one-bar noise, so 50-crosses and threshold exits fire less often but later; the added lag is the price of the filter.
- As a divergence source: [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) between price and an RSI of a volume series is read as effort failing to confirm result, flagged on a bounded scale.
- As the normalization step inside composite oscillators: once every input lives on the same 0 to 100 scale, components can be averaged or voted without one series dominating by sheer magnitude.
- As raw material for further transforms: a derived RSI can be post-processed with the [Inverse Fisher Transform](https://www.luxalgo.com/library/concept/inverse-fisher-transform/) to sharpen its extremes, or rescaled against its own range the way [Stochastic RSI](https://www.luxalgo.com/library/concept/stochastic-rsi/) treats price RSI.

## RSI of Other Sources vs related constructions

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): The baseline: the same gain/loss arithmetic applied to closing price. Everything in this family swaps the input series while keeping Wilder's math intact.
- **Stochastic RSI** (https://www.luxalgo.com/library/concept/stochastic-rsi/): The mirror-image construction: instead of RSI applied to another series, it is another transform (the stochastic) applied to RSI, rescaling RSI to its own recent range.
- **Volume-weighted MACD** (https://www.luxalgo.com/library/concept/volume-weighted-macd/): The same instinct, volume-aware momentum, engineered differently: it rebuilds MACD's moving averages with volume weighting instead of running RSI over a volume series. Comparing the two shows how much construction choices shape a signal.

## FAQ

### Do 70/30 levels work on RSI of OBV or volume?

Not automatically. The 70/30 convention was calibrated on price closes. A cumulative series like OBV is a running sum that can drift one way for long stretches, so its RSI can sit at extremes far longer than price RSI does, while a choppier input may rarely reach them. Check the derived line's own history and set thresholds from its distribution rather than assuming the price defaults transfer.

### Is RSI of a moving average the same as smoothing RSI?

No. RSI of an EMA and an EMA of RSI both look smoother than raw RSI, but the order of operations matters: the first smooths the input before measuring gain/loss balance, the second measures it on raw price and then filters the output. The two lines differ in shape and timing, so signals built on one do not transfer to the other.

### Which alternative sources are most common?

OBV and other volume-flow series, raw or smoothed volume, moving averages of price, momentum, and VWAP-relative measures appear most often. The pattern generalizes: any series with meaningful bar-to-bar changes can be run through the formula. The useful question is what the derived line actually measures, because an RSI of volume says nothing about price direction on its own.

### Is the Money Flow Index the same as RSI of volume?

No. MFI is often called volume-weighted RSI, but it folds volume into the gain and loss sums through money flow, typical price times volume, rather than running the RSI formula on a volume series. RSI of raw volume tracks whether trading activity is rising or falling and ignores price direction entirely.

### Can you run RSI on another oscillator such as MACD?

Mechanically yes: anything with bar-to-bar changes works, and RSIs of [MACD](https://www.luxalgo.com/library/concept/macd/) or [CCI](https://www.luxalgo.com/library/concept/cci/) exist in public libraries. Since an oscillator input is already mean-reverting, its RSI mostly measures the speed of its swings; study how it behaves around turns you care about before trusting it.

## Implementations in the Library

- RSI of Other Sources (LuxAlgo): https://www.luxalgo.com/library/indicator/rsi-of-other-sources/

## Related concepts

- RSI: https://www.luxalgo.com/library/concept/rsi/
- Adaptive/dynamic RSI: https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/
- Stochastic RSI: https://www.luxalgo.com/library/concept/stochastic-rsi/
- Connors RSI: https://www.luxalgo.com/library/concept/connors-rsi/
- RSI-2: https://www.luxalgo.com/library/concept/rsi-2/
- Laguerre RSI: https://www.luxalgo.com/library/concept/laguerre-rsi/
- RSI Bands: https://www.luxalgo.com/library/concept/rsi-bands/
- RSI Range Rules: https://www.luxalgo.com/library/concept/rsi-range-rules/
- RSI Failure Swing: https://www.luxalgo.com/library/concept/rsi-failure-swing/
- Cardwell Positive/negative Reversals: https://www.luxalgo.com/library/concept/cardwell-positive-negative-reversals/

---

Source: https://www.luxalgo.com/library/concept/rsi-of-other-sources/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/