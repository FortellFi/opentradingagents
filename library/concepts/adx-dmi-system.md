# ADX / DMI System

Also known as: +DI/−DI, ADXR, Commodity Selection Index.
A Trend concept (Trend strength & direction) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the ADX / DMI System?

The ADX / DMI System is J. Welles Wilder's directional movement framework, published in his 1978 book New Concepts in Technical Trading Systems. Each bar contributes an up-move (its high minus the prior high) and a down-move (the prior low minus its low); only the larger of the two counts, and only when positive, becoming +DM or −DM. Both series are smoothed (Wilder's recursive average, today's [RMA](https://www.luxalgo.com/library/concept/rma/), over 14 periods by default) and divided by the [smoothed true range](https://www.luxalgo.com/library/concept/atr/), giving +DI and −DI: the share of range that is directional, expressed as percentages.

Direction and strength are then separated. The DI lines carry direction: +DI above −DI means up-moves dominate. Strength comes from DX, the absolute difference between the DI lines divided by their sum, times 100; the ADX is a smoothed DX. ADX is therefore direction-blind. It rises whenever one side dominates persistently, in downtrends as readily as uptrends, and falls when neither side keeps the upper hand.

The system matters because the question of whether a market is trending at all gates almost everything else in technical analysis, and ADX remains the default answer. It feeds [trend/range classifiers](https://www.luxalgo.com/library/concept/trend-range-classifiers/) and regime filters that switch playbooks between trend-following and mean reversion. Its known cost is lag: two rounds of smoothing mean ADX confirms trends after they are underway and flags their death after the range has already begun.

## How to calculate the ADX / DMI System

The calculation runs in three stages: directional movement, DI normalization, then strength.

1. For each bar, compute the up-move (high minus prior high) and down-move (prior low minus current low). If the up-move is larger and positive, +DM equals it and −DM is zero; if the down-move is larger and positive, the reverse. If neither is positive, both are zero.
2. Smooth +DM, −DM, and true range over the lookback (Wilder's default is 14 with his recursive smoothing). +DI is 100 times smoothed +DM divided by smoothed true range; −DI is the same for −DM.
3. Compute DX as 100 times the absolute value of +DI minus −DI, divided by their sum. Smooth DX the same way to get ADX. ADXR, where used, averages the current ADX with the ADX from 14 bars earlier.
4. Read it in two parts: the DI lines for direction, the ADX level and slope for strength. Common conventions treat a rising ADX above roughly 20 to 25 as trending conditions and readings below 20 as weak or absent trend.

## How it's calculated

ADX measures trend strength from the smoothed balance of upward (+DI) and downward (-DI) directional movement, independent of trend direction.

```
+DM_t = H_t - H_(t-1) if H_t - H_(t-1) > L_(t-1) - L_t and H_t - H_(t-1) > 0, else 0
-DM_t = L_(t-1) - L_t if L_(t-1) - L_t > H_t - H_(t-1) and L_(t-1) - L_t > 0, else 0
TR_t = max(H_t - L_t, abs(H_t - C_(t-1)), abs(L_t - C_(t-1)))
+DI_t = 100 × RMA_n(+DM) / RMA_n(TR)
-DI_t = 100 × RMA_n(-DM) / RMA_n(TR)
DX_t = 100 × abs(+DI_t - -DI_t) / (+DI_t + -DI_t)
ADX_t = RMA_n(DX)
ADXR_t = (ADX_t + ADX_(t-n)) / 2

  H_t: high of bar t
  L_t: low of bar t
  C_t: close of bar t
  t: bar index
  n: smoothing length (commonly 14)
  +DM_t: plus directional movement
  -DM_t: minus directional movement
  TR_t: true range
  RMA_n(x): Wilder's smoothing of series x, RMA_t = (RMA_(t-1) × (n - 1) + x_t) / n, seeded with an n bar average
  +DI_t: plus directional indicator
  -DI_t: minus directional indicator
  DX_t: directional index
  ADX_t: average directional index
  ADXR_t: ADX rating, the average of the current ADX and the ADX n bars back
```

All smoothing is Wilder's RMA, equivalent to an EMA with alpha = 1/n; substituting a plain EMA or SMA changes the values.

ADX carries no direction; the trend side is read from whether +DI or -DI is on top, and 25 is a common strength threshold.

Wilder's Commodity Selection Index ranks markets by combining ADXR with ATR and contract cost terms.

## How traders use it

- As a regime gate: trend entries such as [breakouts](https://www.luxalgo.com/library/concept/breakout/) are enabled only while ADX is above a threshold and rising, while a low, falling ADX shifts the playbook toward range tactics and mean reversion.
- As Wilder's original signal system: long when +DI crosses above −DI, short on the reverse, with his extreme point rule (enter only when price passes the crossover bar's high or low) filtering some of the whipsaw.
- As an exhaustion tell: an ADX peaking at a high level and rolling over is commonly read as [trend exhaustion](https://www.luxalgo.com/library/concept/trend-exhaustion/) risk, prompting tightened stops or profit-taking rather than fresh entries in the trend's direction.
- As a screening tool: ranking instruments by ADX or ADXR surfaces markets worth trend-trading; Wilder's Commodity Selection Index formalized this by combining ADXR with volatility to allocate attention across markets.

## ADX / DMI vs other trend-strength measures

- **Aroon** (https://www.luxalgo.com/library/concept/aroon/): Both ask whether a trend exists. Aroon measures how recently the highest high and lowest low printed, a purely time-based read, while ADX measures how much of the smoothed range is directional.
- **Vortex** (https://www.luxalgo.com/library/concept/vortex/): The Vortex lines resemble DI lines: range-normalized directional movement that crosses to signal direction. Vortex measures the distance from each high to the prior bar's low and from each low to the prior bar's high, and omits the separate smoothed strength line that makes ADX distinctive.
- **Kaufman Efficiency Ratio** (https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/): The ER divides net price change by the sum of absolute bar-to-bar changes, a fast-reacting path-efficiency measure bounded between 0 and 1. ADX instead measures persistent one-sided dominance and reacts slowly because of its double smoothing.
- **Choppiness Index** (https://www.luxalgo.com/library/concept/choppiness-index/): Choppiness measures how much price folded back on itself inside its range, with high readings meaning congestion, the opposite polarity of ADX. Both are direction-blind, but one reads range structure and the other directional dominance.

## FAQ

### Does a falling ADX mean the trend is reversing?

No. A falling ADX means directional dominance is fading, which often resolves into a range rather than a reversal. Direction is never ADX's job; check the DI lines or price structure for that. Trends also routinely pause, let ADX bleed lower, and then resume.

### What ADX value indicates a strong trend?

Convention treats readings above 25 (some use 20) as trending and above 40 as strong, with below 20 weak or rangebound. These are conventions, not laws: typical ADX levels vary by market, timeframe, and lookback, so thresholds should be calibrated on the instrument you actually trade.

### Why does ADX lag so much?

It is smoothed twice: directional movement and true range are smoothed to build the DI lines, then DX is smoothed again into ADX. With 14-period Wilder smoothing at both stages, the effective memory is long. Shorter lookbacks respond faster but cross thresholds far more often on noise.

### Can ADX tell me trend direction?

No. ADX is built from the absolute difference of the DI lines, so a powerful downtrend and a powerful uptrend look identical to it. Direction comes from which DI line is on top, or simply from price. A high ADX with −DI dominant is a strong downtrend, not a buy signal.

### What are ADXR and the Commodity Selection Index?

ADXR averages the current ADX with the ADX from 14 bars earlier, damping spikes to show whether trendiness is sustained. The Commodity Selection Index is Wilder's ranking metric combining ADXR with volatility, built so a trader can concentrate on the markets most worth trend-following.

## Implementations in the Library

- Average Directional Index (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/average-directional-index/

## Related concepts

- Trend Regime Label: https://www.luxalgo.com/library/concept/trend-regime-label/
- Aroon: https://www.luxalgo.com/library/concept/aroon/
- Vortex: https://www.luxalgo.com/library/concept/vortex/
- Vertical Horizontal Filter: https://www.luxalgo.com/library/concept/vertical-horizontal-filter/
- Trend Intensity Index: https://www.luxalgo.com/library/concept/trend-intensity-index/
- R-squared Trend Fit: https://www.luxalgo.com/library/concept/r-squared-trend-fit/
- Kaufman Efficiency Ratio: https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/
- Correlation Trend Indicator: https://www.luxalgo.com/library/concept/correlation-trend-indicator/
- Random Walk Index: https://www.luxalgo.com/library/concept/random-walk-index/
- Trend-quality Composites: https://www.luxalgo.com/library/concept/trend-quality-composites/

---

Source: https://www.luxalgo.com/library/concept/adx-dmi-system/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/