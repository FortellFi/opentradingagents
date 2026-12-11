# Volatility Term Structure

A Volatility reference entry (Volatility estimators) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the Volatility Term Structure?

The volatility term structure is the curve produced by plotting a volatility measure against its horizon. In options markets that means implied volatility across expirations; on a price chart it means the same [realized volatility](https://www.luxalgo.com/library/concept/realized-volatility/) estimator computed over several lookback windows (for example 5, 20, 60, and 250 bars) and read side by side. The object of interest is the slope. An upward slope, short-horizon volatility below long-horizon, is the calm-market norm, because volatility mean-reverts upward from quiet spells toward its long-run level. An inverted structure, short above long, appears when a recent shock has lifted near-term volatility above what the market carries on average.

The slope is a regime read, not a timing signal. Inversion flags stress in progress: the VIX futures curve flipping into backwardation is the classic options-market example, and a short realized-vol window running above the one-year window is the chart-based analogue. Steep upward slopes usually accompany settled, complacent conditions. Curves can stay inverted through long drawdowns and stay flat for months, so the structure tells you which volatility regime you are operating in, not when it ends.

The vocabulary is imported from fixed income, where curves across maturities have long been standard reading. Volatility gained a widely watched index when Cboe launched the VIX in 1993 and a tradable curve when VIX futures listed in 2004; the curve's two postures, contango in calm markets and backwardation under stress, are now fixtures of stress monitoring. The chart-based version needs none of that infrastructure: any instrument with enough history yields a realized curve.

Reading the curve is about ordering and spacing. Short windows react within days but run noisy; a 250-bar window, roughly a trading year, moves slowly and anchors the long end. A fully ascending stack is an established calm, a short end spiking through the middle windows is a fresh shock, and a descending stack beginning to un-invert is an aftermath settling. Because every line is the same estimator at a different horizon, the comparison is self-normalizing in a way a single [ATR](https://www.luxalgo.com/library/concept/atr/) line is not, complementing width gauges such as [BandWidth](https://www.luxalgo.com/library/concept/bandwidth/) that compress volatility into one number.

## How to identify the volatility term structure on a chart

A realized term structure can be assembled on any platform from standard indicators.

1. Plot one estimator, realized volatility or ATR as a percent of price, at several lookbacks in one pane, for example 5, 20, 60, and 250 bars.
2. Read the ordering on the latest bar: short below long is the upward-sloping norm; short above long is inversion.
3. Mark the dates the short window crosses above the long ones; these shock points usually coincide with visible wide-range bars on price.
4. Track how inversions resolve: the short end sinking back under the long end while price stabilizes marks the aftermath; persistent inversion means stress is still live.
5. Cross-check the quiet extreme against narrowing [Donchian Channels](https://www.luxalgo.com/library/concept/donchian-channels/) or a [Bollinger Squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/); a low, tightly stacked curve is the multi-horizon form of the compression they flag.

## How it's calculated

The volatility term structure is the curve of volatility against horizon, showing how much volatility is priced or realized at each maturity.

```
TS(T_i) = IV_ATM(T_i), plotted for expiries T_1 < T_2 < ... < T_m
Slope = IV_ATM(T_far) - IV_ATM(T_near)
Ratio = IV_ATM(T_near) / IV_ATM(T_far)
Forward volatility between two expiries: FV = sqrt( (IV_2^2 × T_2 - IV_1^2 × T_1) / (T_2 - T_1) )

  T_i: time to expiry of the i-th listed expiration, in years
  i: expiry index, 1..m
  m: number of expiries on the curve
  IV_ATM(T_i): at-the-money implied volatility for expiry T_i, annualized
  TS(T_i): term structure value plotted at maturity T_i
  T_near, T_far: the nearer and farther expiries being compared (commonly about 1 month and 3 months)
  Slope: far minus near spread, positive on an upward-sloping curve
  Ratio: near over far ratio, above 1 on an inverted curve
  T_1, T_2: two expiries with T_1 < T_2, in years
  IV_1, IV_2: IV_ATM(T_1) and IV_ATM(T_2)
  FV: implied forward volatility covering the period from T_1 to T_2
```

An upward slope (contango, Ratio below 1) is the normal state; an inverted curve, with near-dated volatility above far-dated, typically appears around stress or a scheduled event.

The forward-volatility line assumes IV_2^2 × T_2 >= IV_1^2 × T_1 (no calendar arbitrage); otherwise the square root is undefined.

Variants: a realized version plots annualized realized volatility over increasing lookbacks (for example 10, 20, 60, 120 bars), and volatility-index futures curves such as VIX against VIX3M carry the same reading.

## How traders use it

- As a regime dashboard: stacking short and long lookback volatility on one panel shows whether current conditions are a fresh spike, a settling aftermath, or an established calm, which feeds stop widths, target distances, and position sizing.
- As a stress marker: the short end crossing above the long end is a mechanical inversion flag that some traders use to stand down breakout systems or cut size until the curve normalizes.
- As mean-reversion context for volatility itself: because realized volatility tends to revert toward its long-horizon level, a steeply inverted curve argues the short end is stretched, though it sets no schedule for when it falls back.
- As a settings guide: a short end far below the long end means exits sized from long-window measures such as [ATR bands](https://www.luxalgo.com/library/concept/atr-bands/) are generous for current conditions and can be tightened; a flattening or inverting curve is the cue to widen them again.
- As compression context: a low, tightly stacked curve is the multi-window analogue of a squeeze, and traders acting on the [TTM Squeeze](https://www.luxalgo.com/library/concept/ttm-squeeze/) or a [volatility contraction pattern](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) sometimes use it to judge how deep the compression runs.

## Volatility term structure vs. related volatility reads

- **Realized Volatility** (https://www.luxalgo.com/library/concept/realized-volatility/): Realized volatility is the ingredient: one estimator, one window, one number. The term structure is the arrangement, the same estimator at several horizons read as a curve, adding slope and ordering information no single window carries.
- **Volatility Percentile/rank** (https://www.luxalgo.com/library/concept/volatility-percentile-rank/): A percentile rank compares today's volatility against its own past, a time-relative read. The term structure compares horizons against each other right now, a horizon-relative read. They answer different questions and are often used together.
- **TTM Squeeze** (https://www.luxalgo.com/library/concept/ttm-squeeze/): The TTM Squeeze is a binary compression flag on one window pair, tuned to anticipate breakouts. The term structure is a continuous multi-horizon description of the regime, better suited to context, sizing, and stress detection than to entry timing.

## FAQ

### What does an inverted volatility term structure mean?

Short-horizon volatility sitting above long-horizon volatility. Recent price action is more volatile than the market's longer-run average, which is characteristic of a shock or ongoing stress. Inversion describes the present regime rather than predicting its end: term structures can normalize within days or stay inverted through an extended drawdown.

### Is the volatility term structure the same as the VIX futures curve?

The VIX futures curve is one widely watched instance: it plots the market's pricing of 30-day S&P 500 implied volatility at successive future dates. The general concept covers any volatility measure plotted across horizons, including realized volatility computed over multiple lookback windows on a single chart, which requires no options data and works on any instrument.

### What do contango and backwardation mean for volatility?

Contango is the upward slope, longer horizons above shorter ones, the resting state of volatility curves; backwardation is the inversion that appears under stress. The terms come from futures pricing but are borrowed for realized curves too, where they describe the ordering of the lookback windows.

### Why is the volatility term structure usually upward-sloping?

Because volatility spends most of its time below its long-run average. A long window nearly always contains some turbulent stretch, while a short window in calm conditions contains none, so the short end sits lower most of the time. That asymmetry is what makes inversion informative.

### Can the volatility term structure predict market direction?

No. It describes movement size across horizons. In equity indexes inversion has historically coincided with selloffs, since falling prices and rising volatility tend to travel together there, but that is a regime property rather than a forecast, and in other assets sharp rallies can invert the curve too.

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

Source: https://www.luxalgo.com/library/concept/volatility-term-structure/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/