# Resampling Tests

Also known as: bootstrap, permutation.
A Statistics concept (Simulation) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Resampling Tests?

Resampling tests estimate uncertainty by redrawing from the data you already have instead of assuming a theoretical distribution. The two workhorses are the bootstrap (Efron, 1979), which samples observations with replacement to approximate the sampling distribution of a statistic, and the permutation test, which reshuffles the order or labels of the data to build a null distribution in which any structure carried by ordering or labels has been destroyed. If the statistic computed on the real, ordered data sits far in the tail of the shuffled distribution, the structure is unlikely to be luck alone.

On charts the idea usually appears as shuffled-return projections: draw returns from a lookback window, chain them into many forward paths, and plot percentile bands of the outcomes, the same machinery behind [Monte Carlo price paths](https://www.luxalgo.com/library/concept/monte-carlo-price-paths/) and one common way of building [probability cones](https://www.luxalgo.com/library/concept/probability-cones/). One caveat is structural: independent redraws erase autocorrelation and volatility clustering, so plain shuffles understate how losses and turbulence bunch together. Block bootstrapping (resampling contiguous chunks) preserves some of that memory, and no resampling scheme can represent regimes absent from the sampled window.

The refinements matter in markets precisely because returns have memory. Block bootstraps resample contiguous chunks so that [autocorrelation](https://www.luxalgo.com/library/concept/autocorrelation/) and volatility clumping survive inside each block, with the stationary bootstrap randomizing block lengths to soften edge artifacts. Permutation logic extends beyond single strategies: reality-check style tests in the tradition of Halbert White's work resample the best result of many tried configurations, answering the question a lone backtest cannot, whether the best of dozens of variants beats what pure selection luck would produce.

The Library's implementations make the machinery visible: LuxAlgo's Monte Carlo Shuffled Projection resamples a window of past returns and fans the compounded paths forward as [percentile](https://www.luxalgo.com/library/concept/percentile-rank/) envelopes, and the Anchored variant pins the simulation start to a chosen bar. Read them exactly as their construction implies: envelopes describing where price plausibly lands if the future keeps drawing from the sampled window's return distribution with no memory, useful for sizing and expectation-setting, silent about direction, and blind to any regime the window never contained.

## How to run a resampling test

Every scheme follows the same loop: recompute the statistic on redrawn data many times, then see where reality sits in that distribution.

1. Define the statistic first: terminal price, maximum drawdown, win rate, Sharpe ratio, whatever decision the test should inform.
2. Choose the scheme to match the question: bootstrap with replacement for confidence intervals, permutation for significance against a no-structure null, block variants when serial memory matters.
3. Redraw and recompute at high volume, typically thousands of iterations, recording the statistic each time.
4. Locate reality in the redrawn distribution: the percentile of the actual result is the finding, whether read as an interval or a p-value analogue.
5. Stress the scheme itself: vary the window, block length, and iteration count; conclusions that flip with the settings were artifacts of the settings.

## How traders use it

- Projection envelopes: resample a window of past returns and compound them forward to draw percentile cones around price, read as scenario ranges consistent with recent behavior rather than forecasts.
- Backtest significance: permute entry signals (or shuffle returns) and re-run the strategy many times; an edge that random orderings reproduce easily is statistically indistinguishable from luck, a check that pairs naturally with an [in-sample / out-of-sample split](https://www.luxalgo.com/library/concept/in-sample-out-of-sample-split/).
- Confidence intervals: bootstrap trade-level results to put empirical error bars on win rate, expectancy, or Sharpe ratio instead of quoting a single point estimate.
- Drawdown stress-testing: bootstrapping the order of a strategy's trades produces a distribution of maximum drawdowns, and sizing to survive a deep percentile of that distribution is more honest than sizing to the single historical worst case.
- Selection-bias control: when many parameter sets were tried, resampling the best-of-many under the null quantifies how good the winner should look by luck alone, deflating the data-snooping premium before any capital trusts it.

## Resampling tests vs related uncertainty tools

- **Monte Carlo Price Paths** (https://www.luxalgo.com/library/concept/monte-carlo-price-paths/): Monte Carlo simulation draws from an assumed model, often lognormal with estimated drift and volatility; resampling redraws the empirical returns themselves, keeping fat tails and skew the model would smooth away. One inherits its assumptions, the other inherits its window.
- **Probability Cones** (https://www.luxalgo.com/library/concept/probability-cones/): Cones are the display: percentile envelopes widening with horizon. Resampling is one engine for building them empirically, the alternative being analytic volatility scaling. Same picture, different provenance, and the empirical version bends with the sampled distribution's asymmetry.
- **In-sample / Out-of-sample Split** (https://www.luxalgo.com/library/concept/in-sample-out-of-sample-split/): The holdout split asks whether an edge generalizes across time; resampling asks whether the in-sample result exceeds luck at all. A strategy can pass either check and fail the other, so the two validations stack rather than substitute.

## FAQ

### What is the difference between a bootstrap and a permutation test?

The bootstrap resamples the data with replacement to estimate how variable a statistic is, giving confidence intervals around it. A permutation test resamples without replacement, reshuffling order or labels, to ask whether the observed statistic could plausibly arise when ordering or labels carry no information. Roughly: bootstrap quantifies uncertainty, permutation tests significance. In trading, both are applied to returns or trade sequences.

### Do shuffled-return projections predict future prices?

No. They redraw past returns, so the cones describe outcomes consistent with the sampled window's distribution under the assumption that ordering carries no information. Shuffling erases trends, autocorrelation, and volatility clustering, and the window may not contain the next regime at all. Treat the bands as scenario envelopes for stress-testing position size and expectations, not as forecasts.

### What is a block bootstrap?

A variant that resamples contiguous chunks of the series instead of individual observations, so the memory inside each block, autocorrelation and volatility clumping, survives the resampling. Block length is the trade-off: short blocks destroy memory like a plain shuffle, long blocks reduce the diversity of resampled paths. The stationary bootstrap draws random block lengths to blur that choice.

### How many resamples are enough?

Enough that the answer stops moving. A few hundred iterations roughly locate central estimates; tail percentiles, the ones drawdown and significance work cares about, stabilize in the low thousands and benefit from ten thousand when compute allows. Fix the random seed for reproducibility, and rerun with a different seed once; if conclusions shift, iterate more.

### What is data snooping and how do resampling tests address it?

Data snooping is the inflation that comes from trying many things and reporting the best: among dozens of tested variants, the winner looks impressive by selection alone. Reality-check style resampling builds the null distribution of the best result across all tried configurations, so the winner is judged against what winning should look like by luck. Best-of-many results that fail this comparison are noise wearing a crown.

### Can resampling validate a strategy by itself?

No. It answers specific questions, is this result distinguishable from luck, how uncertain are these statistics, brilliantly, and says nothing about regime dependence, costs, capacity, or whether the edge survives outside the sampled window. The honest stack combines resampling with holdout testing across time, realistic cost modeling, and skepticism proportional to how many variants were tried before this one.

## Implementations in the Library

- Monte Carlo Shuffled Projection (LuxAlgo): https://www.luxalgo.com/library/indicator/monte-carlo-shuffled-projection/
- Anchored Monte Carlo Shuffled Projection (LuxAlgo): https://www.luxalgo.com/library/indicator/anchored-monte-carlo-shuffled-projection/

## Related concepts

- Monte Carlo Price Paths: https://www.luxalgo.com/library/concept/monte-carlo-price-paths/
- Probability Cones: https://www.luxalgo.com/library/concept/probability-cones/

---

Source: https://www.luxalgo.com/library/concept/resampling-tests/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/