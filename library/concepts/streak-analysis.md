# Streak Analysis

Also known as: Run analysis, Consecutive up/down days, Consecutive candles.
A Statistics concept (Normalization & distribution) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is streak analysis?

Streak analysis counts consecutive bars or sessions that close in the same direction and compares the live streak with the historical distribution of streak lengths and what followed them. A bullish streak is a run of closes above the prior close, or of sessions closing above their open, depending on the definition. The analysis asks how often runs of the current length went on to extend, how far they traveled, and how unusual the current run is.

The natural benchmark is a coin. If bars were independent and each moved in the streak's direction with probability p, every run would continue with probability p however long it already was, and the share of runs reaching length k would be p^(k - 1): with p = 0.5, one run in sixteen reaches five bars. Continuation rates that hold up as streaks lengthen point to persistence, rates that fall away point to mean reversion, and the classic formal test of randomness in a sequence of ups and downs is the Wald-Wolfowitz runs test.

Definitions change the answer: close-to-close and open-to-close streaks are different series, unchanged closes must be handled (most implementations end the run), and a five-day streak carries different information from a five-minute one. Sample size binds hardest, since long streaks are rare by construction and the statistics at the longest lengths rest on few runs.

## How it's calculated

A streak counter plus a continuation rate, with the independence benchmark for comparison:

```
d_t = sign(C_t - C_(t-1))
If d_t ≠ 0 and d_t = d_(t-1): S_t = S_(t-1) + 1
If d_t ≠ 0 and d_t ≠ d_(t-1): S_t = 1
If d_t = 0: S_t = 0
q_k = N(L ≥ k + 1) / N(L ≥ k)
Benchmark under independence: q_k = p, so the share of runs with L ≥ k is p^(k - 1)

  C_t: close at bar t
  d_t: direction of bar t (+1 up, -1 down, 0 unchanged)
  S_t: length of the live streak at bar t
  L: length of a completed historical run in the same direction as the live streak
  k: streak length being evaluated
  N(condition): number of completed runs meeting the condition
  q_k: continuation rate, the share of runs that reached length k and went on to at least k + 1
  p: share of all bars that moved in the streak's direction
```

Session-based versions compare each session's close with its own open instead of the prior close.

Report N(L ≥ k) next to q_k: at long lengths the rate may rest on a handful of runs.

## How traders use it

- Overextension context: LuxAlgo's Consecutive Candle Streak Analysis stores every completed close-to-close run and reports, for the live streak, the share of comparable runs that continued or reversed, the average and maximum move at the same stage, and an alert when the run exceeds every one on record.
- Session rhythm: LuxAlgo's Session Streaks labels each session bullish (close at or above the open) or bearish and reports the count, median and mode of historical streak lengths, a base rate for how long runs usually last on that symbol.
- Mean-reversion inputs: short-term systems use streak length as a measure of stretch, most visibly the streak component of [Connors RSI](https://www.luxalgo.com/library/concept/connors-rsi/).
- Testing for structure: comparing continuation rates with the coin benchmark, or with shuffled returns ([resampling tests](https://www.luxalgo.com/library/concept/resampling-tests/)), shows whether streak behavior differs from chance.
- With honest limits: base rates describe the past sample and shift with regime; a streak's length is context for risk, not a signal.

## Streak analysis vs related statistics

- **Connors RSI** (https://www.luxalgo.com/library/concept/connors-rsi/): Feeds a signed streak count through a 2-period RSI as one of three components. Streak analysis studies the run lengths themselves and their historical outcomes.
- **Distribution-of-returns Profiling** (https://www.luxalgo.com/library/concept/distribution-of-returns-profiling/): Profiles the size of moves; streak analysis studies their sequence. Two markets with identical return distributions can show very different streak behavior.
- **Autocorrelation** (https://www.luxalgo.com/library/concept/autocorrelation/): Measures linear dependence between returns at a given lag. Streak analysis is a sign-only, run-length view of dependence: cruder, but directly readable as how often runs continue.

## FAQ

### How rare is a five-day losing streak?

Under a coin-flip benchmark, one down run in sixteen lasts five bars or more, so such streaks appear regularly on long daily charts. Real markets depart from the benchmark (more up closes than down closes means longer up runs and shorter down runs), so the honest answer comes from the instrument's own history.

### Does a long streak mean a reversal is due?

Not by itself. Under independence the chance of the next bar continuing does not depend on how long the run already is; assuming otherwise is the gambler's fallacy. A reversal tendency exists only if the instrument's own continuation rates fall as streaks lengthen, measured over enough runs to trust.

### Which timeframes suit streak analysis?

Daily and above are the usual choice, since each close carries weight and long histories supply enough runs. Intraday streaks are shaped by time-of-day effects and need far more bars before the statistics mean anything.

## Implementations in the Library

- Consecutive Candle Streak Analysis (LuxAlgo): https://www.luxalgo.com/library/indicator/consecutive-candle-streak-analysis/

## Related concepts

- Distribution-of-returns Profiling: https://www.luxalgo.com/library/concept/distribution-of-returns-profiling/
- Percentile Rank: https://www.luxalgo.com/library/concept/percentile-rank/
- Min-max Scaling: https://www.luxalgo.com/library/concept/min-max-scaling/
- Sigmoid/softmax Transforms: https://www.luxalgo.com/library/concept/sigmoid-softmax-transforms/
- Standard Deviation: https://www.luxalgo.com/library/concept/standard-deviation/
- Z-score: https://www.luxalgo.com/library/concept/z-score/
- Distribution Moments: https://www.luxalgo.com/library/concept/distribution-moments/
- Outlier Detection: https://www.luxalgo.com/library/concept/outlier-detection/

---

Source: https://www.luxalgo.com/library/concept/streak-analysis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/