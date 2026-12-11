# Weinstein Stage Analysis

Also known as: stage analysis, Weinstein stages, Stage 2 breakout, four-stage cycle.
A Trend concept (Trend strength & direction) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Weinstein Stage Analysis?

Weinstein stage analysis classifies a chart into one of four stages (Stage 1 basing, Stage 2 advancing, Stage 3 topping, Stage 4 declining) using weekly bars, the slope of the 30-week moving average, price's position against it, and relative strength versus the market. Stan Weinstein, longtime editor of The Professional Tape Reader newsletter, set the method out in his 1988 book Secrets for Profiting in Bull and Bear Markets, with a blunt core rule: buy in Stage 2, sell or short in Stage 4, stand aside in between.

Each stage has a signature. In Stage 1 the 30-week average flattens after a decline and price chops across it inside a base. Stage 2 begins when price breaks above the base on strong volume and holds above an average that has turned up. Stage 3 mirrors Stage 1 at the top: the average flattens and price whips around it. Stage 4 starts with the break below the top's support, price beneath a declining average. It is the [Wyckoff](https://www.luxalgo.com/library/concept/wyckoff-method/) cycle of accumulation, [markup](https://www.luxalgo.com/library/concept/markup-and-markdown/), distribution and markdown, stated in moving-average terms.

[Relative strength](https://www.luxalgo.com/library/concept/relative-strength-comparative/) is the second filter. Weinstein used the Mansfield form, the stock-to-index ratio normalized by its own 52-week average so it oscillates around zero: buy candidates should read positive or be turning positive, short candidates negative. He also worked top-down, from the market's stage to sector and industry groups to stocks, his forest-to-the-trees approach.

The framework is descriptive and lags by design. A Stage 2 breakout can fail back into its base, a Stage 3 top can resolve into a fresh advance, and a 30-week average needs weeks to change slope; buying confirmation always costs some price. Its value is discipline, keeping capital out of declining charts, rather than precision at turns. Later growth-stock methods kept the vocabulary: Mark Minervini's trend template is a checklist for confirming a Stage 2 uptrend.

## How to identify the four stages

Read weekly bars with a 30-week simple moving average (a 150-day average is the usual daily-chart translation) and Mansfield relative strength against the benchmark index.

1. Stage 1: after a decline the average flattens and price oscillates around it in a range; mark the range's resistance.
2. Stage 2: price closes above that resistance on strong volume, the average turns up, relative strength moves above zero, and the advance makes higher lows.
3. Stage 3: after an advance the average flattens and price crosses it repeatedly; mark the range's support.
4. Stage 4: price closes below that support as the average rolls over; rallies that fail at the declining average confirm it.

## How traders use it

- As a buy filter: long entries only on Stage 2 breakouts or pullbacks toward the breakout level, which removes basing and declining charts by construction.
- As a sell and short framework: Stage 3 is the cue to take profits or tighten, and the Stage 4 breakdown is Weinstein's short-sale entry.
- As a top-down screen: market stage first, from the indices and breadth such as the [percentage of stocks above their moving averages](https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/), then group stages through [sector rotation](https://www.luxalgo.com/library/concept/sector-rotation-model/), then stocks.
- As a rule set: the stages map onto a [trend regime label](https://www.luxalgo.com/library/concept/trend-regime-label/) (range, up, range, down), so screens implement them as conditions on average slope, price position and the sign of relative strength.

## Stage analysis vs related frameworks

- **Dow Theory** (https://www.luxalgo.com/library/concept/dow-theory/): Dow Theory's phases describe the primary trend of the whole market, confirmed across the averages. Weinstein applies a four-stage cycle to every individual chart, keyed to one moving average.
- **Wyckoff Method** (https://www.luxalgo.com/library/concept/wyckoff-method/): Wyckoff reads the same cycle through volume and the tests of a range, such as springs and upthrusts. Stage analysis trades that detail for a mechanical read of one average and relative strength.
- **O'Neil Base Analysis** (https://www.luxalgo.com/library/concept/oneil-base-analysis/): O'Neil's base count tracks an advance's life by counting successive bases within one uptrend. Weinstein's stages cover the whole cycle, including the top and the decline that supply the short side.

## FAQ

### What are the four stages in Stan Weinstein's method?

Stage 1 is the basing area, Stage 2 the advancing phase, Stage 3 the top area, and Stage 4 the declining phase. Weinstein's rule is to buy in Stage 2, exit or short in Stage 4, and avoid new positions in between.

### Why does Weinstein use the 30-week moving average?

It was his trend line for weekly charts: long enough to ride through ordinary corrections, short enough to turn within months of a major top or bottom. A 150-day average on daily charts reproduces it closely.

### What is Mansfield relative strength?

The stock divided by a benchmark index, rescaled against its own 52-week moving average so that zero means average relative performance; a common construction is (ratio ÷ its 52-week average − 1) × 100. Above zero and rising marks outperformance.

### Does stage analysis work on crypto or forex?

The moving-average rules are price-only and port to any market. The relative-strength and group layers need a benchmark and a universe, so traders substitute one, such as bitcoin as the benchmark for other coins.

## Implementations in the Library

- Weinstein Stage Analysis (LuxAlgo): https://www.luxalgo.com/library/indicator/weinstein-stage-analysis/

## Related concepts

- Trend Regime Label: https://www.luxalgo.com/library/concept/trend-regime-label/
- ADX / DMI System: https://www.luxalgo.com/library/concept/adx-dmi-system/
- Aroon: https://www.luxalgo.com/library/concept/aroon/
- Vortex: https://www.luxalgo.com/library/concept/vortex/
- Vertical Horizontal Filter: https://www.luxalgo.com/library/concept/vertical-horizontal-filter/
- Trend Intensity Index: https://www.luxalgo.com/library/concept/trend-intensity-index/
- R-squared Trend Fit: https://www.luxalgo.com/library/concept/r-squared-trend-fit/
- Kaufman Efficiency Ratio: https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/
- Correlation Trend Indicator: https://www.luxalgo.com/library/concept/correlation-trend-indicator/
- Random Walk Index: https://www.luxalgo.com/library/concept/random-walk-index/

---

Source: https://www.luxalgo.com/library/concept/weinstein-stage-analysis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/