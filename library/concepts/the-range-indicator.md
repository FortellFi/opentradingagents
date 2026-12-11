# The Range Indicator

A Volatility concept (Volatility estimators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is The Range Indicator?

The Range Indicator, often abbreviated TRI, is Jack Weinberg's study comparing each bar's intraday range with the interday change, published in Technical Analysis of Stocks and Commodities in 1995. The premise: in a healthy trend, price makes progress from close to close that is large relative to the churn inside each bar. When the intraday range starts dwarfing the close-to-close movement, effort is rising while progress stalls, which Weinberg read as a sign the current trend may be ending.

Mechanically, TRI builds a ratio of true range to the close-to-close change on up-closing bars, falls back to the raw true range otherwise, normalizes that series through a stochastic-style calculation over a lookback, and smooths the result with a short EMA. The output is bounded between 0 and 100, which makes threshold rules practical.

Traders care because TRI packages a genuinely different question than most volatility tools. [ATR](https://www.luxalgo.com/library/concept/atr/) asks how big the bars are; TRI asks how big they are relative to the ground actually gained, which is closer to a trend-efficiency reading expressed through volatility. High readings flag inefficient churn, low readings flag efficient travel.

## How it's calculated

A stochastic-normalized, smoothed ratio of intraday true range to interday price change, as published by Weinberg.

```
if C_t > C_(t-1): val_t = TR_t / (C_t - C_(t-1))
else: val_t = TR_t
StochVal_t = 100 * (val_t - min(val, n)) / (max(val, n) - min(val, n))
TRI_t = EMA(StochVal, k)

  C_t: close of bar t
  C_(t-1): close of the prior bar
  TR_t: true range of bar t
  val_t: raw range ratio for bar t
  n: normalization lookback (commonly 10)
  min(val, n): lowest val over the last n bars
  max(val, n): highest val over the last n bars
  k: EMA smoothing length (commonly 3)
  TRI_t: The Range Indicator value, bounded 0 to 100
```

The ratio is only formed on up-closing bars: a flat close would put zero in the denominator, and a down close would flip the ratio's sign; implementations vary in how they handle flat closes.

If max and min coincide over the window, the normalization is degenerate and platforms typically output zero or hold the prior value.

## How traders use it

- As a trend-exhaustion alert: readings pushing toward the top of the scale, often read above 70 or 80, show intraday churn overwhelming close-to-close progress, a condition that in Weinberg's work tended to accompany the late stage of a move.
- As a trend-onset filter: low readings, often below 20 or 30, indicate bars are traveling efficiently, an environment where trend-following entries have historically fared better than in high-TRI churn.
- Combined with direction tools: TRI says nothing about which way price will resolve, so traders pair its extremes with structure, momentum, or a [stochastic oscillator](https://www.luxalgo.com/library/concept/stochastic-oscillator/) style trigger for timing.
- Its limitations: the up-close-only ratio makes the raw series asymmetric, the stochastic normalization makes readings lookback-relative rather than absolute, and on gappy or thin instruments single bars can pin the normalization window and mute the signal for days.

## The Range Indicator vs adjacent readings

- **ATR** (https://www.luxalgo.com/library/concept/atr/): ATR measures the size of bars in price units with no reference to progress made. TRI measures range relative to close-to-close change and normalizes to a bounded scale, so it reads efficiency rather than raw magnitude.
- **Kaufman Efficiency Ratio** (https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/): Both target trend efficiency, but the efficiency ratio divides net displacement by the sum of absolute close-to-close moves over a window, ignoring intrabar range entirely. TRI works bar by bar from true range versus interday change.
- **Choppiness Index** (https://www.luxalgo.com/library/concept/choppiness-index/): The Choppiness Index compares summed true range to the window's total high-low span to classify trending versus congested conditions. TRI makes a similar diagnosis but anchors to close-to-close progress and updates faster through its short smoothing.

## FAQ

### What do high and low TRI readings mean?

High readings mean the intraday range is large relative to close-to-close progress: lots of movement, little travel, which Weinberg associated with trend endings. Low readings mean bars are covering ground efficiently, consistent with trending conditions.

### What are the standard settings for The Range Indicator?

The commonly cited defaults are a 10-bar stochastic normalization and a 3-period EMA smoothing. Longer normalization windows make extremes rarer and steadier; shorter smoothing makes the line jumpier.

### Is TRI a buy or sell signal by itself?

No. It is direction-blind: a high reading warns the prevailing move is churning, whether that move is up or down. Direction and timing have to come from price structure or a separate trigger.

### Why does my platform's TRI differ from another's?

Implementations diverge on the details: how flat closes are handled in the ratio, whether true range or plain high minus low is used, and the exact smoothing type. Small definitional choices shift the bounded output noticeably.

## Implementations in the Library

- The Range Indicator (LuxAlgo): https://www.luxalgo.com/library/indicator/the-range-indicator/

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

Source: https://www.luxalgo.com/library/concept/the-range-indicator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/