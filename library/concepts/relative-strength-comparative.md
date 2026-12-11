# Relative Strength Comparative

Also known as: RS line vs benchmark, Mansfield RS, IBD-style rank, leadership analysis.
A Breadth, Sentiment & External Data concept (Relative strength & rotation) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Relative Strength Comparative?

Relative strength comparative measures how an instrument performs against a benchmark or another instrument, most simply as the RS line: the stock's price divided by an index, plotted bar by bar. A rising line means outperformance in every kind of tape, including down markets where the stock merely falls less. It is unrelated to [RSI](https://www.luxalgo.com/library/concept/rsi/), which compares a market to its own past. Standard variants include Mansfield relative strength, popularized by Stan Weinstein, which normalizes the RS line by its own 52-week average so it oscillates around zero, and rank-style ratings, which percentile-rank trailing performance across a whole universe, typically over twelve months with extra weight on recent months.

Leadership analysis is the point. Cross-sectional momentum, the tendency of recent relative winners to keep outperforming over intermediate horizons, is one of the most extensively documented effects in the academic literature, though like any effect it goes through long droughts. Practically, RS comparative directs attention: it identifies which sectors lead the market and which names lead their sector, and it flags trouble when price makes a new high that the RS line refuses to confirm, a warning that the move is losing relative sponsorship.

## How to calculate Relative Strength Comparative

The base calculation is a single division; the variants are normalizations layered on top.

1. Divide the instrument's price by the benchmark's price on each bar (stock over S&P 500, altcoin over BTC, sector over market) and plot the result as a line: this is the RS line, a ratio chart.
2. Read slope and structure, not level: the absolute value depends on the two price scales and means nothing by itself. Apply the usual tools (moving averages, trendlines, prior highs and lows) to the line itself.
3. For Mansfield RS, divide the RS line by its own 52-week simple moving average, subtract one, and scale the result; readings above zero mean the stock is outperforming its own relative-strength trend.
4. For rank-style RS, compute trailing returns for every name in a universe and percentile-rank them (1 to 99), re-ranking periodically to track rotation.

## How traders use it

- As a leadership screen inside [top-down analysis](https://www.luxalgo.com/library/concept/top-down-analysis/): first find the sectors with rising RS against the market, then the names with rising RS against the sector, concentrating attention where sponsorship already is.
- As confirmation and divergence: a price breakout accompanied by an RS line breaking to new highs carries more conviction, and growth-stock methodologies explicitly look for the RS line reaching new highs ahead of price.
- As rotation timing: paired with a [sector rotation model](https://www.luxalgo.com/library/concept/sector-rotation-model/) or [relative rotation graphs](https://www.luxalgo.com/library/concept/relative-rotation-graphs/), RS trends show leadership passing from one group to another before it is obvious in absolute prices.
- As the basis of pairs work: a persistent RS trend or a stretched RS extreme is the raw material for long/short spreads, where the ratio itself becomes the traded chart.

## Relative Strength Comparative vs related concepts

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): The name collision is the classic trap: RSI is an oscillator comparing a market's recent gains to its recent losses, an internal measure. Relative strength comparative always involves a second instrument as the yardstick.
- **Ratio Charts** (https://www.luxalgo.com/library/concept/ratio-charts/): The RS line is a ratio chart, so the terms overlap. Ratio charts is the general charting technique for any two instruments; RS comparative is the leadership methodology built on it, with conventions like benchmark choice and Mansfield normalization.
- **Relative Rotation Graphs** (https://www.luxalgo.com/library/concept/relative-rotation-graphs/): RRGs plot many instruments' relative strength and its momentum on one rotating quadrant display. An RS line studies one relationship in depth; an RRG surveys a whole universe's rotation at a glance.

## FAQ

### Is relative strength the same as RSI?

No. RSI, the relative strength index, measures a single market's internal momentum by comparing its average gains to average losses over a lookback, oscillating between 0 and 100. Relative strength comparative divides one instrument's price by another's to measure outperformance. The shared name is a historical accident; the calculations answer different questions.

### What benchmark should the RS line use?

The one that matches your question. Stocks are usually measured against a broad index such as the S&P 500, or against their sector index to isolate stock-specific strength. Altcoins are commonly measured against Bitcoin. Changing the denominator changes the story, so state the benchmark whenever you cite an RS reading.

### What is Mansfield relative strength?

A normalized version of the RS line associated with Stan Weinstein's stage analysis. The stock-to-index ratio is divided by its own 52-week moving average and centered on zero, so readings above zero mean the stock is outperforming its usual relationship with the market. Weinstein treated improving relative strength as a requirement for breakout candidates.

## Implementations in the Library

- Relative Strength Scatter Plot (LuxAlgo): https://www.luxalgo.com/library/indicator/relative-strength-scatter-plot/
- Relative Performance Areas (LuxAlgo): https://www.luxalgo.com/library/indicator/relative-performance-areas/
- Relative Crypto Dominance Polar Chart (LuxAlgo): https://www.luxalgo.com/library/indicator/relative-crypto-dominance-polar-chart/

## Related concepts

- Ratio Charts: https://www.luxalgo.com/library/concept/ratio-charts/
- Relative Rotation Graphs: https://www.luxalgo.com/library/concept/relative-rotation-graphs/
- Currency Strength Meter: https://www.luxalgo.com/library/concept/currency-strength-meter/
- Sector Rotation Model: https://www.luxalgo.com/library/concept/sector-rotation-model/

---

Source: https://www.luxalgo.com/library/concept/relative-strength-comparative/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/