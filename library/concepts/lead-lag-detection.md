# Lead-lag Detection

Also known as: cross-correlation with lag.
A Statistics concept (Relationships) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is lead-lag detection?

Lead-lag detection asks whether one instrument's moves systematically precede another's. The workhorse tool is cross-correlation with lag: compute the [correlation](https://www.luxalgo.com/library/concept/correlation/) between series A's returns and series B's returns shifted by k bars, sweep k across a range of positive and negative values, and look at where the correlation peaks. A clear peak at a nonzero lag suggests one series carries information about the other's near future; traders call the front-runner the leader and the trailer the lagger.

The economic motivation is that information does not hit all markets simultaneously. Index futures tend to move before the constituent basket, large liquid names before small illiquid ones, and macro-sensitive instruments before the assets they discount. This is the quantitative backbone of [intermarket analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/): rather than asserting that bonds lead equities, the cross-correlation function measures whether, by how many bars, and how strongly in the sample at hand.

The honest caveats are substantial. In liquid modern markets, exploitable lead-lag at daily resolution is largely arbitraged away; what survives tends to live at intraday horizons and decays quickly once discovered. Apparent lags can also be artifacts: nonsynchronous closing times across exchanges, stale prices in illiquid instruments, or a shared response to a third factor. And a peak correlation at lag k is a statement about averages, not a mechanism, which is why practitioners often supplement cross-correlation with Granger-causality style tests before trusting a relationship.

## How it's calculated

The sample cross-correlation function between return series x and y at lag k:

```
CCF(k) = sum_t ((x_t - mean_x) * (y_(t+k) - mean_y)) / (n * sd_x * sd_y)

  x_t, y_t: returns of the two instruments at bar t (returns, not raw prices, to avoid spurious correlation from shared trends)
  k: lag in bars; the sweep covers negative and positive values (e.g. -20 to +20)
  mean_x, mean_y: sample means of each series
  sd_x, sd_y: sample standard deviations
  n: number of overlapping observations at that lag
```

A peak at positive k under this convention means x leads y by k bars; check your library's sign convention, as they differ.

Approximate significance bounds of +/- 2 / sqrt(n) are common, but serial dependence in returns makes these bounds optimistic.

## How traders use it

- Signal construction: a detected leader becomes a conditioning input for trading the lagger, the systematic version of the discretionary practice covered under [lead-lag instrument triggers](https://www.luxalgo.com/library/concept/lead-lag-instrument-triggers/).
- Pairs and spread work: before building a spread, checking the cross-correlation function alongside [cointegration](https://www.luxalgo.com/library/concept/cointegration/) tests clarifies whether the pair moves together contemporaneously or with a usable delay.
- Rolling monitoring: lead-lag structure is unstable, so practitioners recompute it on rolling windows and treat a relationship as live only while the peak lag and sign persist; a leader in one regime is often a laggard or noise in the next.
- Data hygiene first: aligning timestamps, using returns rather than prices, and accounting for market-hours mismatches removes the most common spurious lags, which otherwise dominate cross-market studies.
- For relationships that stretch and compress in time rather than holding a fixed delay, [dynamic time warping similarity](https://www.luxalgo.com/library/concept/dynamic-time-warping-similarity/) offers a complementary, more flexible alignment.

## Lead-lag detection vs related concepts

- **Correlation** (https://www.luxalgo.com/library/concept/correlation/): Plain correlation measures the contemporaneous relationship at lag zero; lead-lag detection sweeps the lag axis to find whether the relationship is stronger with one series shifted in time.
- **Cointegration** (https://www.luxalgo.com/library/concept/cointegration/): Cointegration is about a long-run equilibrium between price levels that deviations revert to; lead-lag is about short-run timing of moves. A pair can exhibit either, both, or neither.
- **Autocorrelation** (https://www.luxalgo.com/library/concept/autocorrelation/): Autocorrelation is the same lag-sweep idea applied to a single series against itself, measuring memory within one instrument rather than timing between two.

## FAQ

### How many bars of lead do real markets show?

In liquid markets, usually very few, and often only at intraday resolution. Well-known daily-frequency leads have mostly been arbitraged to insignificance, so treat any large, stable daily lag with suspicion.

### Does a cross-correlation peak at lag 3 mean I can trade the lagger with 3 bars of warning?

Not by itself. The peak is an average over the sample and may be weak, unstable, or an artifact of data alignment. It justifies a hypothesis to test with proper out-of-sample validation, not a strategy.

### What causes spurious lead-lag readings?

The usual suspects are nonsynchronous closing times across markets, stale prices in illiquid instruments, using price levels instead of returns, and both series responding to a common driver with different speeds.

### Is Granger causality better than cross-correlation?

It is stricter: it asks whether the leader improves forecasts of the lagger beyond the lagger's own history. Many practitioners use cross-correlation to scan for candidates and Granger-style tests to vet them.

## Implementations in the Library

- Lead-lag Detection (LuxAlgo): https://www.luxalgo.com/library/indicator/lead-lag-detection/

## Related concepts

- Correlation: https://www.luxalgo.com/library/concept/correlation/
- Autocorrelation: https://www.luxalgo.com/library/concept/autocorrelation/
- Cointegration: https://www.luxalgo.com/library/concept/cointegration/
- Beta: https://www.luxalgo.com/library/concept/beta/
- Pairs Trading Stack: https://www.luxalgo.com/library/concept/pairs-trading-stack/
- Stationarity & Efficiency Tests: https://www.luxalgo.com/library/concept/stationarity-and-efficiency-tests/

---

Source: https://www.luxalgo.com/library/concept/lead-lag-detection/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/