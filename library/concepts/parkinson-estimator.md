# Parkinson Estimator

A Volatility concept (Volatility estimators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Parkinson Estimator?

The Parkinson estimator computes historical volatility from the high-low range: the per-bar variance estimate is the squared natural log of high over low, divided by four times the natural log of two, then averaged over a window and annualized. Physicist Michael Parkinson published it in 1980. The intuition is that a bar's extremes sample the whole path traveled rather than one endpoint, so under idealized assumptions (zero drift, continuous trading) it is roughly five times more efficient than close-to-close historical volatility: a much shorter window achieves the same precision.

The method's roots are in physics rather than finance: Parkinson had worked on estimating a random walk's diffusion constant from its extreme values, and the 1980 Journal of Business paper carries that machinery over to prices through the known distribution of the range of Brownian motion. It opened a small lineage of range-based estimators: Garman and Klass added the open and close the same year, Rogers and Satchell (1991) built a version that tolerates drift, and Yang and Zhang (2000) combined overnight and intraday terms to handle gaps as well. The family's shared premise is that the day's high and low contain information about the path that a close-only series throws away.

Its blind spots are its inputs. Overnight gaps never appear inside a bar's span, so gap-prone assets are understated; there is no mean adjustment, so strong drift widens ranges and bleeds trend into the estimate; and discretely traded highs and lows sit inside the true continuous extremes, a mild downward bias in thin markets. The Garman-Klass estimator adds open/close information, and the Yang-Zhang estimator handles gaps and drift together.

On a chart the estimator lives in the same tool space as more familiar range measures. [ATR](https://www.luxalgo.com/library/concept/atr/) also reads bar ranges but includes gaps through the true-range definition and outputs a price distance rather than an annualized volatility; [realized volatility](https://www.luxalgo.com/library/concept/realized-volatility/) built from intraday returns is the higher-resolution alternative when tick or minute data exists. Parkinson's niche is extracting a statistically respectable volatility number from nothing but OHLC bars, which is why it appears inside volatility bands, position-sizing rules, and regime studies where a fast, low-lag estimate matters more than a perfect one.

## How to compute and read Parkinson volatility

The estimator is a few lines on any platform with OHLC data:

1. For each bar, take the natural log of high divided by low, square it, and divide by 4 ln 2 (about 2.773); that is the bar's variance estimate.
2. Average the per-bar values over the chosen window, take the square root, and annualize by multiplying by the square root of bars per year (roughly the square root of 252 for daily bars).
3. Plot it in a sub-pane beside close-to-close volatility over the same window; the level says how volatile, the gap between the two says where movement happens.
4. Read persistent divergences as structure: Parkinson below close-to-close points to overnight gaps doing the moving, Parkinson above it points to wide intraday travel the closes keep hiding.
5. Rank the current reading against its own history with a [volatility percentile](https://www.luxalgo.com/library/concept/volatility-percentile-rank/) so band widths and sizing respond to regime rather than raw level.

## How it's calculated

An estimate of return volatility built from each bar's high-to-low range instead of close-to-close changes.

```
sigma_P = sqrt( (1 / (4 × n × ln(2))) × Σ_{i=1..n} (ln(H_i / L_i))^2 )
sigma_ann = sigma_P × sqrt(A)

  H_i: high of bar i
  L_i: low of bar i
  i: bar index inside the window
  n: window length in bars (commonly 20 or 30)
  ln: natural logarithm (ln(2) is about 0.693)
  Σ_{i=1..n}: sum over bars 1 through n of the window
  sigma_P: per-bar volatility estimate (daily volatility on daily bars)
  sigma_ann: annualized volatility
  A: periods per year (commonly 252 trading days; 365 for always-open markets)
```

Parkinson (1980) derived it for a driftless geometric Brownian motion with continuous trading.

It ignores overnight gaps and drift, so it understates volatility on gapping or strongly trending markets.

Roughly 5 times more statistically efficient than the close-to-close estimator; Garman-Klass, Rogers-Satchell and Yang-Zhang refine it with open and close data.

## How traders use it

- As a fast-settling volatility input for bands, stop distances, and sizing when the lookback must stay short: the range is informative enough that modest windows give usable readings.
- As a gap diagnostic next to close-to-close volatility: Parkinson well below it says movement arrives between sessions; well above it says sessions are churny and wide-ranged even when closes land quietly.
- As one leg of estimator composites: OHLC volatility studies often report Parkinson beside Garman-Klass and Rogers-Satchell so the spreads between them can be inspected.
- As band raw material: range-based volatility can set channel width where close-based standard deviation lags, an alternative footing to [Bollinger Bands](https://www.luxalgo.com/library/concept/bollinger-bands/) or the ATR distance inside [Keltner Channels](https://www.luxalgo.com/library/concept/keltner-channels/); high/low historical volatility bands are built this way.
- As a compression gauge: because it stabilizes on short windows, it flags [range expansion or contraction](https://www.luxalgo.com/library/concept/range-expansion-contraction/) promptly, complementing squeeze tools such as the [TTM Squeeze](https://www.luxalgo.com/library/concept/ttm-squeeze/) that infer the same shift from band geometry.

## Parkinson Estimator vs other volatility measures

- **ATR** (https://www.luxalgo.com/library/concept/atr/): Both read bar ranges, but ATR's true range spans gaps from the prior close and outputs an average price distance for stops and targets. Parkinson excludes gaps, works in log space, and estimates annualized volatility; one is a trading distance, the other a statistic.
- **Realized Volatility** (https://www.luxalgo.com/library/concept/realized-volatility/): Realized volatility sums squared intraday returns and sharpens as sampling gets finer, at the cost of needing intraday data. Parkinson approximates much of that path information from just the high and low, the practical choice when only OHLC bars exist.
- **Bollinger Bands** (https://www.luxalgo.com/library/concept/bollinger-bands/): Bollinger Bands measure the standard deviation of price around a moving average, a close-based dispersion in price units. Feeding a band study with Parkinson volatility instead changes what the width responds to: intraday travel rather than closing scatter.

## FAQ

### Why is the Parkinson estimator divided by 4 ln 2?

For a driftless geometric Brownian motion, the expected squared log range over a bar equals four times the natural log of two, times the true variance. Dividing the observed squared range by that constant makes the estimator unbiased under those assumptions. The constant comes from the known distribution of the range of Brownian motion, which Parkinson's 1980 paper applies to price data.

### Is the Parkinson estimator better than close-to-close volatility?

It is more efficient per bar under its assumptions, so it stabilizes with fewer observations. It is not automatically better on real data: it misses overnight gaps entirely, counts strong drift as volatility, and inherits any errors in recorded highs and lows, which bad ticks hit hard. Many practitioners read it alongside close-to-close volatility rather than instead of it.

### Can the Parkinson estimator replace ATR for stop placement?

It can size stops, but it answers a different question. ATR includes gap risk through the true range and is already in price units, which is what a stop needs; Parkinson ignores gaps, so stops sized from it understate overnight risk on gappy instruments. Some traders use it for intraday stops and keep ATR for positions held overnight.

### Does the Parkinson estimator work on 24-hour markets?

Better than on exchange-hours markets, since its main blind spot, the overnight gap, mostly disappears when trading is continuous. Crypto suits it well; FX still closes over the weekend, and any halt reintroduces gap risk. Bad high or low prints remain the practical hazard on thin around-the-clock books.

### Why is my Parkinson reading lower than close-to-close volatility?

The usual cause is gap-heavy movement: earnings jumps, overnight news, and weekend moves land between bars, where the high-low span never sees them, while close-to-close volatility catches them fully. A persistently lower Parkinson reading is itself information about where the asset's risk arrives.

## Implementations in the Library

- Parkinson Estimator (LuxAlgo): https://www.luxalgo.com/library/indicator/parkinson-estimator/

## Related concepts

- Volatility Estimators: https://www.luxalgo.com/library/concept/volatility-estimators/
- Close-to-close Historical Volatility: https://www.luxalgo.com/library/concept/close-to-close-historical-volatility/
- EWMA Volatility: https://www.luxalgo.com/library/concept/ewma-volatility/
- Garman-Klass Estimator: https://www.luxalgo.com/library/concept/garman-klass-estimator/
- Rogers-Satchell Estimator: https://www.luxalgo.com/library/concept/rogers-satchell-estimator/
- Yang-Zhang Estimator: https://www.luxalgo.com/library/concept/yang-zhang-estimator/
- Garman-Klass–Yang-Zhang Hybrid: https://www.luxalgo.com/library/concept/garman-klass-yang-zhang-hybrid/
- Jump Detection: https://www.luxalgo.com/library/concept/jump-detection/
- Volatility Signature Plot: https://www.luxalgo.com/library/concept/volatility-signature-plot/
- Volatility of Volatility: https://www.luxalgo.com/library/concept/volatility-of-volatility/

---

Source: https://www.luxalgo.com/library/concept/parkinson-estimator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/