# Ulcer Index

A Volatility concept (Volatility estimators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Ulcer Index?

The Ulcer Index is a downside-risk measure developed in the late 1980s by Peter Martin and Byron McCann, published in their 1989 book The Investor's Guide to Fidelity Funds. Instead of treating all variability as risk, it measures only drawdown: at each bar it records the percentage decline from the highest price in the lookback, squares those declines, averages them, and takes the square root. The name is deliberate; it quantifies the stress of watching a position sit underwater.

Two design choices give it character. Squaring the drawdowns penalizes depth disproportionately, so one 20 percent decline hurts the index far more than four separate 5 percent dips. And because the drawdown persists at every bar until price reclaims its high, duration is penalized too: a market that falls and recovers quickly scores better than one that falls the same amount and grinds sideways below the high for months.

Traders and fund analysts care because [standard deviation](https://www.luxalgo.com/library/concept/standard-deviation/) treats upside surges as risk, which contradicts how most investors experience risk. The Ulcer Index only rises when equity is below a prior peak, making it a natural denominator for risk-adjusted return: the Martin ratio, also called the Ulcer Performance Index, is excess return divided by the Ulcer Index.

## How it's calculated

The root mean square of percentage drawdowns from the running maximum over the lookback.

```
MaxP_i = highest price from the start of the window through bar i
D_i = 100 * (P_i - MaxP_i) / MaxP_i
UI = sqrt(sum(D_i^2) / n)

  P_i: price (or equity value) at bar i, usually the close
  MaxP_i: running maximum price up to and including bar i
  D_i: percentage drawdown at bar i (zero at new highs, negative below them)
  n: number of bars in the lookback (14 is a common charting default; fund analysis often uses much longer windows)
  UI: Ulcer Index over the window
```

Squaring makes the sign of D_i irrelevant; some write D_i as a positive drawdown percentage with identical results.

Applied to an equity curve rather than a price series, the same formula measures strategy pain and feeds the Martin ratio.

## How traders use it

- Comparing funds and strategies: at similar returns, the investment with the lower Ulcer Index delivered them with shallower or shorter drawdowns, which is usually what an investor actually wants ranked, and the Martin ratio formalizes that comparison.
- Evaluating trading systems: computed on the equity curve, the Ulcer Index summarizes the depth-times-duration pain that a simple maximum-drawdown number, which sees only the single worst dip, understates; it pairs naturally with fuller drawdown statistics.
- As a chart study: a rising Ulcer Index on an instrument flags persistent trading below highs, a regime where trend-following longs have been suffering, though as a trailing measure it says little about what comes next.
- Its limitations: it is long-biased as usually computed (drawdown from highs is the pain of a long holder, not a short), it is entirely backward-looking, and short lookbacks make it jumpy around every local high.

## Ulcer Index vs other risk measures

- **Standard Deviation** (https://www.luxalgo.com/library/concept/standard-deviation/): Standard deviation of returns is symmetric: a sharp rally raises it exactly like a sharp selloff. The Ulcer Index registers nothing while price makes new highs and only accumulates below them.

## FAQ

### What is a good Ulcer Index value?

There is no universal threshold; it scales with the instrument's volatility and the window length. It is best used comparatively: between funds over the same period, or against the instrument's own history via something like a percentile rank.

### How is the Ulcer Index different from maximum drawdown?

Maximum drawdown reports the single worst peak-to-trough decline and ignores everything else. The Ulcer Index averages squared drawdowns across every bar, so it also captures how often and how long the series sat below its highs.

### Why square the drawdowns instead of averaging them?

Squaring makes deep drawdowns count disproportionately, matching the reality that a 30 percent decline is far more damaging than three 10 percent declines, both financially and behaviorally.

### Can the Ulcer Index be used on short positions?

Not directly in its standard form, which measures decline from highs, the long holder's pain. For shorts or long-short strategies, apply it to the strategy's own equity curve rather than the underlying price.

## Implementations in the Library

- Ulcer Index (LuxAlgo): https://www.luxalgo.com/library/indicator/ulcer-index/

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

Source: https://www.luxalgo.com/library/concept/ulcer-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/