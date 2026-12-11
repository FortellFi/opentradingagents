# Connors RSI

A Momentum & Oscillators concept (RSI family) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Connors RSI?

Connors RSI is a composite oscillator published by Larry Connors' research group for short-term mean reversion. It averages three 0-100 components: a fast [RSI](https://www.luxalgo.com/library/concept/rsi/) of closing price (3 periods in the standard form), an RSI of the streak (the signed count of consecutive up or down closes, typically 2 periods), and the [percentile rank](https://www.luxalgo.com/library/concept/percentile-rank/) of the latest one-bar return against the prior 100 returns. The blend scores how far price has pushed, how persistent the push has been, and how unusual the latest bar is.

The indicator arrived through Connors Research publications in the early 2010s as the packaged successor to a decade of the group's short-lookback studies, quantified equity mean-reversion rules built on fast RSIs, streaks, and rank statistics. ConnorsRSI folded those three research threads into one number, which is why each component reads like a citation of an earlier Connors finding.

It extends the same philosophy as Connors' earlier short-lookback work such as [RSI-2](https://www.luxalgo.com/library/concept/rsi-2/): fast, extreme readings that flag stretched conditions expected, though never guaranteed, to snap back within a few bars. With three short inputs the indicator swings to its extremes frequently and is designed for tactical entries, not trend measurement.

The published usage carries its own guardrails. Extremes are conventionally deeper than standard RSI practice (90/10 or 95/5 rather than 70/30), trades are taken with a long-term trend filter rather than against it (the research convention gates longs to instruments above their 200-day average), and exits are quick, on the reading crossing back through mid-scale within a few bars. The design's known limits are the mirror of its strengths: it says stretched, never how long a strong trend can stay stretched, and its equity-centric research base transfers unevenly to other asset classes.

## How to read Connors RSI

The reading is a fast stretch score; the discipline is the filter and the exit.

1. Add the indicator with its standard parameters (3-period price RSI, 2-period streak RSI, 100-bar return rank), equally weighted.
2. Mark deep extreme bands: 90/10 as the common working thresholds, 95/5 for stricter versions; the indicator visits ordinary levels constantly.
3. Gate by regime: the published convention takes oversold readings long only above a long-term trend filter such as the 200-day average, and the mirror for shorts.
4. Enter at extremes, not on crosses: the design expects snap-back within a few bars of a qualified extreme.
5. Exit mechanically at mid-scale: readings crossing back through the 50 area define the reversion the trade was for.
6. Stand down around gaps and scheduled events, where the one-bar arithmetic all three components rely on is dominated by news.

## How it's calculated

A composite mean reversion oscillator averaging three 0 to 100 components: a short price RSI, an RSI of the up/down streak, and the percent rank of the one bar return.

```
CRSI_t = ( RSI_3(C)_t + RSI_2(Streak)_t + PctRank_100(ROC)_t ) / 3
If C_t > C_{t-1}: Streak_t = max(Streak_{t-1}, 0) + 1
If C_t < C_{t-1}: Streak_t = min(Streak_{t-1}, 0) - 1
If C_t = C_{t-1}: Streak_t = 0
ROC_t = 100 × (C_t - C_{t-1}) / C_{t-1}
PctRank_100(ROC)_t = 100 × (number of the previous 100 ROC values below ROC_t) / 100
RSI_n(x) = 100 - 100 / (1 + AvgGain_n(x) / AvgLoss_n(x))

  C_t: close at bar t
  t: bar index
  Streak_t: signed count of consecutive up or down closes
  ROC_t: one bar rate of change of close, in percent
  PctRank_100(x)_t: percent of the previous 100 values of x that are below the current value
  RSI_n(x): Wilder relative strength index of series x over n periods
  n: RSI length placeholder (3 for the price RSI, 2 for the streak RSI)
  x: RSI input placeholder (the close, or the streak)
  AvgGain_n(x), AvgLoss_n(x): Wilder smoothed averages of the up moves and down moves of x over n periods
  CRSI_t: Connors RSI reading, 0 to 100
```

Default parameters are (3, 2, 100); all three components are bounded 0 to 100, so the composite is too.

Connors' rules treat readings below about 10 as oversold and above about 90 as overbought.

Percent rank conventions differ slightly across platforms (strictly below versus below or equal).

## How traders use it

- Mean-reversion entries at extremes: readings near the top of the scale (often above 90) mark short-term overbought and readings near the bottom (often below 10) short-term oversold, usually traded in the direction of a longer-term trend filter rather than blindly against strength.
- Exit timing for those trades: positions opened at one extreme are commonly closed when the reading crosses back through a neutral level, keeping holding periods to a handful of bars.
- As one stretch score among several inputs: an extreme value alone says nothing about how long a strong trend can stay extreme, so systems typically pair it with regime and structure context.
- In laddered entries: the research tradition documents scale-in versions that add as the reading deepens (first tranche below 10, second below 5), sizing the ladder in advance in the planned-averaging manner.
- As a comparative screen: ranking a universe by ConnorsRSI surfaces the day's most stretched candidates, with the trend filter then deciding which extremes are tradable pullbacks rather than breakdowns in progress.

## Connors RSI vs related oscillators

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): Standard 14-period RSI gauges medium-term momentum and visits its extremes rarely; ConnorsRSI compounds three fast measurements so extremes print constantly by design. One is a trend-strength dial, the other a tactical stretch score with a few-bar horizon.
- **Stochastic RSI** (https://www.luxalgo.com/library/concept/stochastic-rsi/): Stochastic RSI manufactures sensitivity by rescaling one RSI within its own range; ConnorsRSI gets there by averaging three different fast measurements (price, streak, return rank). Both chase quick extremes, with the composite spreading its bets across construction styles.
- **Adaptive/dynamic RSI** (https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/): Adaptive RSIs change their own lookback with regime, trying to stay calibrated everywhere. ConnorsRSI keeps fixed fast parameters and delegates regime awareness to an external trend filter, a philosophical split about where the adaptation belongs.

## FAQ

### What are the three components of Connors RSI?

A short RSI of price (3 periods by default), an RSI of the streak, meaning the signed count of consecutive higher or lower closes (2 periods by default), and the percentile rank of the most recent one-bar return against the previous 100 returns. Each component is scaled 0-100, and the final value is the equal-weighted average of the three.

### Is Connors RSI better than the standard RSI?

Different, not strictly better. A standard 14-period RSI gauges medium-term momentum; Connors RSI compresses three fast measurements into a score built specifically for short-horizon mean reversion, so it hits extremes far more often. That suits tactical fading and quick exits but makes it noisy as a trend gauge. Which one fits depends on holding period and strategy, and neither carries a guaranteed edge.

### What thresholds define ConnorsRSI extremes?

The research convention uses deeper bands than classic RSI practice: above 90 for short-term overbought and below 10 for oversold, with 95/5 in stricter variants and laddered versions adding at each deeper band. Because the three fast components swing hard, ordinary 70/30 bands would flag half the chart; the depth of the band is doing the selectivity work.

### Why include an RSI of the streak?

Because persistence stretches differently than magnitude. Five small down closes in a row can leave a 3-period price RSI unremarkable while the streak component registers the run's improbability, and the reverse holds for one violent bar. The streak RSI prices consecutive pressure, the return rank prices the latest bar's rarity, and the blend catches stretch in whichever dimension it arrives.

### Can Connors RSI be used for trend following?

It is built to do the opposite: flag short-term stretch for reversion within a few bars. Its components saturate almost immediately in a strong leg, so as a trend gauge it reads permanently extreme and whipsaws any threshold logic. Trend systems that touch it at all use it inversely, timing pullback entries within an established trend, with the trend itself measured by something slower.

### Does Connors RSI work outside US equities?

The published research base is overwhelmingly US stocks and ETFs at daily resolution, where short-horizon reversion has historically been strong. The arithmetic runs anywhere, but the edge does not transfer automatically: strongly trending instruments (crypto in expansion phases, momentum-driven futures) punish naive fading, which makes out-of-sample testing per market a requirement rather than a formality.

## Implementations in the Library

- Connors RSI (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/connors-rsi/

## Related concepts

- RSI: https://www.luxalgo.com/library/concept/rsi/
- Adaptive/dynamic RSI: https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/
- Stochastic RSI: https://www.luxalgo.com/library/concept/stochastic-rsi/
- RSI-2: https://www.luxalgo.com/library/concept/rsi-2/
- Laguerre RSI: https://www.luxalgo.com/library/concept/laguerre-rsi/
- RSI Bands: https://www.luxalgo.com/library/concept/rsi-bands/
- RSI of Other Sources: https://www.luxalgo.com/library/concept/rsi-of-other-sources/
- RSI Range Rules: https://www.luxalgo.com/library/concept/rsi-range-rules/
- RSI Failure Swing: https://www.luxalgo.com/library/concept/rsi-failure-swing/
- Cardwell Positive/negative Reversals: https://www.luxalgo.com/library/concept/cardwell-positive-negative-reversals/

---

Source: https://www.luxalgo.com/library/concept/connors-rsi/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/