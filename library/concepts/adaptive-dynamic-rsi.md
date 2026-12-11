# Adaptive/dynamic RSI

A Momentum & Oscillators concept (RSI family) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Adaptive/dynamic RSI?

Wilder's [RSI](https://www.luxalgo.com/library/concept/rsi/) runs on three fixed choices: the conventional 14-bar lookback, his own smoothing, and static 70/30 thresholds. Adaptive/dynamic RSI is the umbrella term for modifications that let market data set one or more of those instead. The lookback can be tied to a measured dominant cycle or scaled by an efficiency or volatility reading such as Kaufman's efficiency ratio; the smoothing can be swapped for faster or adaptive averages; and the fixed thresholds can be replaced with bands drawn from the RSI line's own recent distribution.

The approach has roots in the adaptive-indicator wave of the 1990s. Tushar Chande and Stanley Kroll published the dynamic momentum index, an RSI whose lookback contracts as volatility rises; Perry Kaufman's efficiency ratio gave designers a standard trendiness input; and John Ehlers derived lengths from measured cycle periods with signal-processing methods. Applied to Wilder's 1978 oscillator, those threads produced today's adaptive and dynamic RSI family, alongside simpler variants that float only the trigger levels.

The motivation is that no fixed setting suits every regime: a 14-period RSI is sluggish in fast markets and jumpy in quiet ones, and its 70/30 levels are rarely touched in weak trends yet pinned in strong ones. Adaptation attacks that directly, but it is not free. The rules that set the length or the thresholds carry parameters of their own, so tuning moves up a level rather than disappearing, and two charts labeled adaptive RSI can disagree because no single standard construction exists.

Whatever adapts, the output keeps RSI grammar: a bounded scale, extreme zones, centerline behavior, and divergence. [Regular divergences](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) and [hidden divergences](https://www.luxalgo.com/library/concept/hidden-divergence/) are marked exactly as on the fixed version, with one practical difference: as the effective lookback shifts, the swings that register as comparable extremes shift with it, so adaptive and fixed plots of the same market rarely share a divergence map.

## How to read an adaptive RSI on a chart

Before interpreting a single value, establish what the implementation actually adapts.

1. Check the description and inputs to see which element is dynamic: the lookback, the smoothing, the thresholds, or several at once.
2. Plot a standard 14-period RSI in a second pane; wherever the two diverge, the adaptation is active, and the comparison shows whether the variant runs faster or slower.
3. If the thresholds float, read extremes as touches of the bands rather than of 70/30; a band touch means the oscillator is unusually stretched for the current regime.
4. In strong trends, note how long readings stay pinned near an extreme; adaptation changes the duration of that saturation but does not eliminate it.

## How it's calculated

An RSI whose lookback length varies bar by bar, shortening when volatility rises so the oscillator reacts faster in fast markets.

```
sd_t = SD_5(C)
VI_t = sd_t / SMA_10(sd)
TD_t = int(14 / VI_t), clipped to the range 5 to 30
U_t = max(C_t - C_{t-1}, 0)
D_t = max(C_{t-1} - C_t, 0)
RS_t = SMA_TD(U) / SMA_TD(D)
DynamicRSI_t = 100 - 100 / (1 + RS_t)

  C: close price
  t: current bar index
  SD_5(x): standard deviation of x over 5 bars
  SMA_10(x): simple moving average of x over 10 bars
  SMA_TD(x): simple moving average of x over the current TD_t bars
  int(): truncation to an integer
  14: baseline RSI length that VI_t rescales (default 14)
```

These lines are Chande and Kroll's Dynamic Momentum Index, the standard published dynamic RSI; the gain and loss averages may use simple or Wilder smoothing over TD_t bars.

Other adaptive variants derive the length from a dominant-cycle measurement (Ehlers' adaptive RSI) or use the RSI's distance from 50 as the alpha of an adaptive moving average (ARSI).

Defaults 5, 10, 14 and bounds 5 to 30 follow the original publication.

## How traders use it

- As a cycle-tuned oscillator: measure the dominant cycle and set the RSI length to a fraction of it, so the oscillator stays in phase as the market's rhythm shifts instead of drifting out of sync.
- As an efficiency-scaled RSI: shorten the effective lookback when price is moving directionally and lengthen it in chop, keeping responsiveness when it matters and stability when it does not.
- As dynamic [overbought/oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) levels: replace 70/30 with rolling bands around the RSI line so an extreme means unusually stretched for the current regime, which keeps signals firing in weak-trend conditions.
- As a drop-in replacement in existing RSI systems, with the honest caveat that changed timing changes the system: signals arrive earlier or later than the fixed version, so backtested behavior does not carry over untested.
- Beyond price: the same adaptations apply when the oscillator runs on volume or another indicator, the practice covered under [RSI of other sources](https://www.luxalgo.com/library/concept/rsi-of-other-sources/), where shifting input character strengthens the case for adaptation.
- As the fast leg of a two-speed pair: an adaptive RSI times entries while a slower gauge such as [MACD](https://www.luxalgo.com/library/concept/macd/) or [momentum](https://www.luxalgo.com/library/concept/momentum/) arbitrates direction.

## Adaptive/dynamic RSI vs fixed alternatives

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): The fixed baseline: one lookback, one smoothing, static thresholds. Every adaptive variant is a claim that some of those constants should be variables.
- **Stochastic RSI** (https://www.luxalgo.com/library/concept/stochastic-rsi/): Solves the pinned-thresholds problem differently: instead of adapting RSI itself, it rescales RSI to its own recent range, which makes extremes frequent but also noisier.
- **Inverse Fisher Transform** (https://www.luxalgo.com/library/concept/inverse-fisher-transform/): Attacks indecisive mid-range readings from the output side: it reshapes oscillator values so they crowd toward the extremes, making signals more binary. Parameters stay fixed; only the response curve changes, and it is often applied to RSI itself.

## FAQ

### What actually adapts in an adaptive RSI?

It depends on the implementation, and the label covers all of them: some vary the lookback length with a cycle or efficiency measure, some swap Wilder's smoothing for an adaptive average, and some keep standard RSI but float the overbought and oversold lines. Before using one, identify which piece is adaptive, because the resulting signals mean different things.

### Is adaptive RSI better than standard RSI?

Not reliably, and no version is guaranteed to be. Adaptation reduces the mismatch between a fixed lookback and a changing market, but it introduces parameters of its own and can chase noise if the adaptation input is itself noisy. Whether the trade-off pays is regime- and instrument-specific, which makes it a testing question rather than a settled fact.

### Why do adaptive RSIs look different across platforms?

Because there is no canonical formula. Adaptive/dynamic RSI names a family, not a single indicator: one implementation may tune length from a dominant-cycle estimate, another from volatility, and another may only float the thresholds. Identical names can hide different math, so when results diverge, compare the stated construction rather than the title.

### Who invented adaptive RSI?

No single person. The best-known early variable-length version is the dynamic momentum index Tushar Chande and Stanley Kroll published in the mid-1990s; cycle-driven lengths trace to John Ehlers; and threshold-floating versions have appeared independently across platforms.

### Do divergences still work on an adaptive RSI?

They are read the same way. Because the effective lookback moves, swing highs and lows form in different places than on a fixed RSI, so a divergence visible on one plot may be absent on the other. Divergence rules should be tested on the exact variant traded.

### What are dynamic overbought and oversold bands?

Bands computed from the RSI line's own recent values, typically rolling percentiles or a moving average of RSI plus and minus a multiple of its standard deviation. A touch means unusually stretched for the current regime, which keeps the levels reachable in quiet markets.

### Is Laguerre RSI a type of adaptive RSI?

Not strictly. Ehlers' Laguerre RSI gets fast turns from very short data through a Laguerre filter, but its gamma setting is a fixed user choice, not a market-driven value. It solves the same responsiveness problem by filter design rather than adaptation.

## Implementations in the Library

- Ultimate RSI (LuxAlgo): https://www.luxalgo.com/library/indicator/ultimate-rsi/
- Rainbow Adaptive RSI (LuxAlgo): https://www.luxalgo.com/library/indicator/rainbow-adaptive-rsi/
- Adaptive Bounds RSI (LuxAlgo): https://www.luxalgo.com/library/indicator/adaptive-bounds-rsi/

## Related concepts

- RSI: https://www.luxalgo.com/library/concept/rsi/
- Stochastic RSI: https://www.luxalgo.com/library/concept/stochastic-rsi/
- Connors RSI: https://www.luxalgo.com/library/concept/connors-rsi/
- RSI-2: https://www.luxalgo.com/library/concept/rsi-2/
- Laguerre RSI: https://www.luxalgo.com/library/concept/laguerre-rsi/
- RSI Bands: https://www.luxalgo.com/library/concept/rsi-bands/
- RSI of Other Sources: https://www.luxalgo.com/library/concept/rsi-of-other-sources/
- RSI Range Rules: https://www.luxalgo.com/library/concept/rsi-range-rules/
- RSI Failure Swing: https://www.luxalgo.com/library/concept/rsi-failure-swing/
- Cardwell Positive/negative Reversals: https://www.luxalgo.com/library/concept/cardwell-positive-negative-reversals/

---

Source: https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/