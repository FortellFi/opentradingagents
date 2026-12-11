# Volatility Cones

A Volatility concept (Volatility estimators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are volatility cones?

Volatility cones are a display of how [realized volatility](https://www.luxalgo.com/library/concept/realized-volatility/) has historically been distributed across measurement horizons. For each horizon, say 20, 40, 60, 90, and 120 trading days, you compute rolling realized volatility over several years of history and record percentiles: the minimum, lower quartile, median, upper quartile, and maximum. Plotting those percentiles against horizon produces a cone shape, wide at short horizons and narrowing as the horizon lengthens, because short-window volatility estimates swing far more than long-window ones.

The technique was introduced by Galen Burghardt and Morton Lane in their 1990 paper How to Tell if Options Are Cheap. Its purpose is context: a single volatility number means little until you know where it sits in the range of what that market has actually done over comparable windows.

The classic application overlays current [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) for options of matching maturities onto the cone. Implied vol near the top of the cone for its horizon is expensive relative to what realized vol has historically delivered over that span; near the bottom, cheap. Directional traders use the same chart without options, simply to judge whether current realized volatility is stretched or depressed for its window length.

## How to read a volatility cone chart

The chart plots volatility on the vertical axis against measurement horizon on the horizontal, with one line per percentile.

1. Confirm the cone shape: percentile lines should fan out at short horizons and converge at long ones, reflecting the noisier estimates of short windows.
2. Locate the current readings: today's realized volatility for each window, and, for options work, implied volatility at each maturity, plotted as points at their horizons.
3. Judge each point by its vertical position inside the cone: above the upper quartile is historically rich for that horizon, below the lower quartile historically depressed.
4. Compare across horizons: implied vol sitting high in the cone at short maturities but mid-cone further out describes an event premium rather than a broad repricing, related to the shape of the [volatility term structure](https://www.luxalgo.com/library/concept/volatility-term-structure/).
5. Check the sample: a cone built over a placid three years will make any turbulence look extreme, so know what regimes the history contains.

## How it's calculated

Rolling realized volatility at several window lengths, summarized by percentiles per window.

```
r_t = ln(P_t / P_(t-1))
RV(h, t) = sqrt(252 / h * sum(r_i^2)), summed over the h returns ending at t
Cone(h, q) = q-th percentile of RV(h, t) across all t in the sample
plot Cone(h, q) against h for q in {min, 25, 50, 75, max}

  P_t: price at day t
  r_t: daily log return
  h: measurement horizon in trading days (e.g. 20, 40, 60, 90, 120)
  RV(h, t): annualized realized volatility over the h days ending at t
  252: annualization factor for daily data
  q: percentile level
  Cone(h, q): the cone line for percentile q at horizon h
```

Rolling windows overlap, which makes extreme percentiles less statistically reliable than they look; Burghardt and Lane discuss this overlap problem explicitly.

Some builders subtract the mean return inside each window or use range-based estimators from the [volatility estimator](https://www.luxalgo.com/library/concept/volatility-estimators/) family instead of close-to-close returns.

## How traders use it

- Options valuation context: comparing implied volatility at each maturity to the cone percentiles for the matching horizon frames whether premium is historically rich or cheap, a starting point for buying or selling volatility rather than a complete trade case.
- Volatility mean-reversion setups: readings hugging the cone's extremes have tended to drift back toward the median over time, though they can stay extreme through an entire regime, so the cone times nothing by itself.
- Regime awareness for directional traders: knowing that current 20-day volatility sits in its bottom decile warns that stops and targets calibrated to recent movement may be too tight if conditions normalize.
- The honest caveats: cones are built from overlapping samples, they encode only the history you feed them, and implied vol can sit above the entire cone for good reason when the market prices an event the past sample never contained.

## Volatility cones vs neighboring constructions

- **Probability Cones** (https://www.luxalgo.com/library/concept/probability-cones/): Probability cones project a range of future prices forward from today using an assumed volatility. Volatility cones look backward, summarizing the historical distribution of volatility itself across horizons. One is a price forecast envelope, the other a valuation context chart.
- **Volatility Term Structure** (https://www.luxalgo.com/library/concept/volatility-term-structure/): The term structure is a single curve of current implied volatility across maturities. A cone supplies the historical distribution behind each point on that curve, which is what lets you call a point rich or cheap.
- **Volatility Percentile Rank** (https://www.luxalgo.com/library/concept/volatility-percentile-rank/): Percentile rank scores today's volatility against its own history at one fixed window. A cone is effectively that idea computed at many windows simultaneously and drawn as a curve family.

## FAQ

### Why do the cones narrow at longer horizons?

Long-window volatility estimates average over more data, so they vary less from sample to sample, and volatility itself tends to revert toward a long-run level over time. Both effects pull the percentile lines together as the horizon grows.

### How much history should a volatility cone use?

Common practice is two to five years of daily data. Less, and the percentiles are dominated by a single regime; much more, and structurally outdated market behavior shapes the extremes.

### Does implied volatility above the cone mean options are a sell?

Not by itself. It means the market is pricing more movement than any comparable historical window delivered in your sample, which is sometimes wrong and sometimes exactly right, such as ahead of earnings or a scheduled macro decision.

### Can I build cones on intraday data?

Yes, the construction generalizes to any bar size, but the annualization factor, session effects, and overnight gaps need careful handling, and overlapping-window distortions become more pronounced at fine resolutions.

## Implementations in the Library

- Volatility Cones (LuxAlgo): https://www.luxalgo.com/library/indicator/volatility-cones/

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

Source: https://www.luxalgo.com/library/concept/volatility-cones/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/