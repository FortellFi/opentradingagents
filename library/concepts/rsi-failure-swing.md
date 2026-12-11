# RSI Failure Swing

A Momentum & Oscillators concept (RSI family) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an RSI Failure Swing?

An RSI failure swing is the reversal pattern Wilder defined on the [RSI](https://www.luxalgo.com/library/concept/rsi/) line itself, without reference to price. In the common bullish reading, RSI drops below 30 into [oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) territory, rebounds to an interim peak (Wilder's fail point), pulls back without taking out its prior low or re-entering oversold, then breaks above that interim peak; the break is the signal. The bearish version mirrors every step above 70: a lower high on RSI after an overbought reading, then a break of the interim trough.

The pattern dates to J. Welles Wilder's 1978 book New Concepts in Technical Trading Systems, the same monograph that introduced RSI itself alongside the Average True Range and the Parabolic SAR. Wilder rated failure swings above 70 or below 30 as very strong indications of a market reversal, and he demonstrated them on the 14-period daily RSI he recommended throughout the book. Later literature kept his two variants: the failure swing bottom for the bullish case and the failure swing top for the bearish one.

The logic is a structure break on [momentum](https://www.luxalgo.com/library/concept/momentum/): the oscillator prints a higher low and then confirms it, often before price structure does the same. The pattern is also self-contained on RSI, which separates it from [divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/), a comparison that needs both series; a failure swing can complete without price and the indicator ever disagreeing. Like any reversal pattern they fail regularly in strong trends, where oversold simply stays oversold and the fail point never breaks.

Two details in the definition do real work. The excursion beyond 30 or 70 certifies that momentum reached a genuine extreme before turning; a higher low formed entirely mid-range is ordinary chop, not a failure swing. The fail-point break is the confirmation step: plenty of oscillator higher lows dissolve into fresh weakness, and waiting for the break filters some of them at the cost of a later entry. Nothing in the pattern measures how far the resulting move should carry, so targets and stops are keyed to price structure rather than to the oscillator that produced the signal.

## How to identify an RSI failure swing

Steps for the bullish (bottom) version using Wilder's 70/30 bands on a 14-period RSI; the bearish version mirrors each step above 70.

1. RSI falls below 30, registering an oversold reading.
2. RSI rebounds back above 30 to an interim peak, the fail point, then rolls over again.
3. The pullback bottoms above the prior RSI low, and in the common reading stays above 30: the oscillator has printed a higher low.
4. RSI breaks above the fail point. That break completes the failure swing and is the traditional trigger, usually paired with a stop beneath the corresponding price swing low.

## How it's calculated

A reversal signal defined on RSI alone: the oscillator fails to extend past its prior extreme and then breaks its own interim swing point.

```
1. Compute RSI_t over n bars with Wilder smoothing (RSI_t = 100 - 100 / (1 + AvgU_t / AvgD_t)).
2. Bullish failure swing: RSI_t falls below 30, then rebounds above 30 to an interim peak F.
3. RSI_t pulls back but holds above its prior low, staying above 30; that pullback low completes the setup.
4. Buy signal: RSI_t crosses above the fail point F.
5. Bearish failure swing: RSI_t rises above 70, drops to an interim trough F, then bounces to a lower high while staying below 70.
6. Sell signal: RSI_t crosses below the fail point F.

  RSI_t: Relative Strength Index at bar t, on a 0 to 100 scale
  AvgU_t: Wilder-smoothed average gain over the last n bars
  AvgD_t: Wilder-smoothed average loss over the last n bars, as a positive number
  n: RSI length (default 14)
  F: the fail point, the interim RSI peak (bullish case) or trough (bearish case)
  30: oversold threshold (default 30)
  70: overbought threshold (default 70)
  t: bar index
```

Wilder defined failure swings on RSI alone, without requiring price divergence, though many traders look for both together.

Thresholds 30 and 70 are the standard defaults; tightening them to 20 and 80 yields fewer, later swings.

Platforms that smooth RSI with a plain EMA instead of Wilder's RMA place the swing points slightly differently.

## How traders use it

- As a standalone momentum-structure trigger: the fail-point break is traded directly on the timeframe's RSI, with risk keyed to the price swing rather than to the oscillator.
- As confirmation alongside divergence: a failure swing that completes while price and RSI diverge is the classic two-part reversal case, each read covering the other's blind spot.
- As an exit or tightening cue: a bearish failure swing forming after an extended advance is treated as a warning to protect profits even while price structure remains intact.
- As a cross-oscillator template: traders apply the same swing logic to the [stochastic oscillator](https://www.luxalgo.com/library/concept/stochastic-oscillator/) or [CCI](https://www.luxalgo.com/library/concept/cci/), though each oscillator needs its own extreme levels rather than Wilder's 30/70.
- On derived inputs: because the pattern needs no price reference, it transfers unchanged to [RSI of other sources](https://www.luxalgo.com/library/concept/rsi-of-other-sources/) and to [adaptive RSI variants](https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/), where the same higher-low-plus-break structure is read on the derived line.

## RSI Failure Swing vs similar concepts

- **Regular Bullish/bearish Divergence** (https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/): Divergence is a disagreement between price extremes and RSI extremes across two swings, so it needs both series. A failure swing is self-contained on RSI: higher low plus fail-point break. They frequently coincide at turns, and many playbooks want both before acting.
- **Hidden Divergence** (https://www.luxalgo.com/library/concept/hidden-divergence/): Hidden divergence is a continuation read: price holds a higher low while RSI prints a lower low, arguing the trend resumes. A failure swing is a reversal read built from RSI's own swings, and in a pullback the two can appear near the same bars with opposite messages.
- **Overbought/oversold** (https://www.luxalgo.com/library/concept/overbought-oversold/): A raw overbought or oversold tag treats the 70/30 touch itself as the event. A failure swing demands more: the extreme, a bounce, a held higher low, and a confirming break. It upgrades the threshold signal into a structural one, trading frequency for evidence.

## FAQ

### What is the difference between an RSI failure swing and RSI divergence?

Divergence compares RSI swings with price swings and needs the two series to disagree. A failure swing is defined entirely on RSI: an oversold or overbought excursion, a fail point, a higher low or lower high, and a break of the fail point. The two often appear together at turns, but neither requires the other.

### Do RSI failure swings work on all timeframes?

The pattern is defined identically on any timeframe, though Wilder developed it on daily charts with a 14-period RSI. Faster charts print more failure swings with more noise, so intraday users typically demand extra context, such as a level or a structure break in price. No timeframe makes the signal reliable on its own.

### Is an RSI failure swing the same as a swing failure pattern (SFP)?

No, despite the nearly identical names. A swing failure pattern is a price event: a sweep of a prior swing high or low that closes back inside the range. An RSI failure swing is drawn purely on the oscillator and can complete without any sweep in price, so the two describe different objects and can occur independently.

### Where should the stop go when trading an RSI failure swing?

Risk is keyed to price, not to the oscillator. The usual choice is beneath the price swing low that produced RSI's higher low for bullish swings, and above the corresponding swing high for bearish ones. The fail point itself is not a stop level, since RSI can revisit it while price holds firm.

### How reliable are RSI failure swings?

No audited public statistics establish a hit rate, and outcomes vary with market, timeframe, and how strictly the pattern is defined. Wilder considered failure swings at the extremes among RSI's strongest signals, yet they misfire routinely in persistent trends, so most traders demand confirming price structure rather than acting on the swing alone.

## Implementations in the Library

- RSI Failure Swing (LuxAlgo): https://www.luxalgo.com/library/indicator/rsi-failure-swing/

## Related concepts

- RSI: https://www.luxalgo.com/library/concept/rsi/
- Adaptive/dynamic RSI: https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/
- Stochastic RSI: https://www.luxalgo.com/library/concept/stochastic-rsi/
- Connors RSI: https://www.luxalgo.com/library/concept/connors-rsi/
- RSI-2: https://www.luxalgo.com/library/concept/rsi-2/
- Laguerre RSI: https://www.luxalgo.com/library/concept/laguerre-rsi/
- RSI Bands: https://www.luxalgo.com/library/concept/rsi-bands/
- RSI of Other Sources: https://www.luxalgo.com/library/concept/rsi-of-other-sources/
- RSI Range Rules: https://www.luxalgo.com/library/concept/rsi-range-rules/
- Cardwell Positive/negative Reversals: https://www.luxalgo.com/library/concept/cardwell-positive-negative-reversals/

---

Source: https://www.luxalgo.com/library/concept/rsi-failure-swing/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/