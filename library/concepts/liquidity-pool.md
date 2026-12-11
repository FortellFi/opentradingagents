# Liquidity Pool

A Smart Money Concepts / ICT concept (Liquidity concepts) in the LuxAlgo Library, with 13 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Liquidity Pool?

A liquidity pool is a price region where resting orders are assumed to cluster: stop-losses and pending breakout entries stacked just beyond an obvious reference point. Swing highs and lows, [equal highs and lows](https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/), prior session extremes, round numbers: any level enough traders lean against accumulates stops behind it. Smart Money Concepts / ICT vocabulary splits the map in two: pools above highs are [buy-side liquidity](https://www.luxalgo.com/library/concept/buy-side-liquidity/) (buy stops from shorts, plus breakout buys), and pools below lows are [sell-side liquidity](https://www.luxalgo.com/library/concept/sell-side-liquidity/) (sell stops from longs, plus breakdown sells).

The mechanism is counterparty demand. Size cannot enter or exit a market without opposing orders, and a triggered stop is exactly that: a market order firing at a known location. A dense pool is therefore a source of fills, which is why the framework treats untouched pools as magnets price gets drawn toward (the [draw on liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/)). One caveat is structural: stop orders aren't visible on a price chart, so every pool is an inference from where traders plausibly positioned, never an observation.

The concept matters because it inverts classical support and resistance. Where the classical reading expects an obvious level to hold on approach, the liquidity reading expects it to be run first (a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) collecting the stops behind it) before direction resolves. That one reframe gives failed breakouts a function, explains stop runs through obvious levels, and turns every untouched extreme on the chart into a candidate target.

## How to identify a liquidity pool on a chart

Pools are inferred, not displayed; the workflow is to mark the levels traders visibly lean on and rank the stops likely resting behind them.

1. Mark the obvious extremes: recent swing highs and lows, equal highs/lows, prior day/week/session extremes, and well-tested trendlines. Visibility is the whole game: the more traders can see a level, the more stops are likely to accumulate behind it.
2. Rank the pools by expected size. Equal or multi-touch levels outrank single swings, higher-timeframe extremes outrank intraday ones, and levels that coincide with round numbers carry extra weight.
3. Separate untouched pools from spent ones. A level that has already been traded through has largely surrendered its stops; the untapped pools on either side of price are the live candidates for a draw.
4. Watch the behavior at contact. A fast rejection that closes back inside the range reads as a sweep of the pool; acceptance and continuation beyond it reads as a genuine breakout with initiative interest behind it.

## How traders use it

- As targets: bearish ideas commonly aim at untapped sell-side below old lows and bullish ideas at buy-side above old highs, with exits set just in front of the pool so the target doesn't depend on the level breaking.
- As a reversal filter: instead of trading a level's first touch, many models wait for the pool to be run and rejected (a sweep followed by a shift in structure such as a [change of character](https://www.luxalgo.com/library/concept/change-of-character/)) before entering the other way.
- As a stop-placement audit: a stop parked just behind the most obvious level sits inside the pool most likely to be collected; placing it beyond the full pool, or sizing for the run, are the usual mitigations ([stop placement vs liquidity pools](https://www.luxalgo.com/library/concept/stop-placement-vs-liquidity-pools/)).
- As a bias frame: once one side's pool is taken, attention rotates to the untouched pool on the other side; [internal vs external range liquidity](https://www.luxalgo.com/library/concept/internal-vs-external-range-liquidity/) formalizes this alternation between objectives inside the range and beyond it.

## Liquidity pool vs related concepts

- **Liquidity sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): The pool is the location; the sweep is the event. A pool sits untouched until price runs through it and triggers the resting orders. That run, especially when price closes back inside the prior range, is the sweep.
- **Equal highs/lows as liquidity** (https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/): Equal highs or lows are one specific, high-salience pool: two or more extremes at nearly the same price stack stops at the same spot, which is why they're treated as prime sweep candidates rather than strong walls.
- **S/R zone** (https://www.luxalgo.com/library/concept/s-r-zone/): Same locations, opposite default expectation. Classical support/resistance expects the obvious level to hold on approach; the liquidity lens expects it to be run for stops first. Which reading wins on a given touch is only clear from the reaction.
- **Resting liquidity / liquidity heatmap** (https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/): Heatmaps plot visible resting limit orders from exchange order-book data. A liquidity pool is an inference about invisible stop orders. The two often mark similar levels, but one is measured and the other is deduced from structure.

## FAQ

### Are liquidity pools in trading the same as DeFi liquidity pools?

No. In DeFi, a liquidity pool is a smart contract holding token reserves so an automated market maker can quote prices. In technical analysis, it's a chart concept: a region where stop-loss and breakout orders are assumed to cluster beyond obvious highs and lows. The two share a name because both describe concentrations of orders, but they're otherwise unrelated.

### Does price always run the nearest liquidity pool?

No. Price tends to move toward liquidity, but nearest isn't the only variable: higher-timeframe pools, session extremes, and the prevailing trend all compete for the next objective. Pools can sit untouched for weeks, and some are never revisited. Treat an untapped pool as a candidate destination to plan around, not a promise.

### Where are the largest liquidity pools on a chart?

Wherever the most traders can see the same level: equal highs or lows, prior day, week, and month extremes, session highs and lows, round numbers, and well-tested trendlines. Visibility drives stop placement, so the more obvious the level, and the higher the timeframe it's drawn from, the larger the assumed pool behind it.

### How do you know when a liquidity pool has been taken?

Price trades through the level, often on a wick, triggering the stops behind it. What happens next is the tell: a swift close back inside the prior range reads as a sweep (stops taken, no follow-through), while sustained acceptance beyond the level reads as a genuine breakout. Until the level actually trades, the pool is intact.

### Can you actually see liquidity pools?

Not on a standard price chart: stop orders rest with brokers or exist only as traders' intentions, so pools are inferred from structure. Order-book heatmaps on some exchanges show resting limit orders, which is related but different evidence: they display passive bids and offers, not the stop orders that define a pool.

## Implementations in the Library

- Liquidity Swings (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-swings/
- Liquidity Levels (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-levels/
- Liquidation Levels (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidation-levels/
- Liquidity Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-sweeps/
- Liquidity Heatmap LTF (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-heatmap-ltf/
- Buyside & Sellside Liquidity (LuxAlgo): https://www.luxalgo.com/library/indicator/buyside-sellside-liquidity/
- Liquidity Delta Profiler (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-delta-profiler/
- Liquidity Structure & Order Flow (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-structure-order-flow/
- Liquidity Levels/Voids (VP) (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-levels-voids-vp/
- EQH/EQL Liquidity Zones (LuxAlgo): https://www.luxalgo.com/library/indicator/eqh-eql-liquidity-zones/
- Historical Liquidity Proximity Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/historical-liquidity-proximity-heatmap/
- Rolling Liquidity Clusters Channel (LuxAlgo): https://www.luxalgo.com/library/indicator/rolling-liquidity-clusters-channel/
- EQH/EQL FVG Breakouts (LuxAlgo): https://www.luxalgo.com/library/indicator/eqh-eql-fvg-breakouts/

## Related concepts

- Liquidity Sweep: https://www.luxalgo.com/library/concept/liquidity-sweep/
- Session Liquidity: https://www.luxalgo.com/library/concept/session-liquidity/
- Buy-side Liquidity: https://www.luxalgo.com/library/concept/buy-side-liquidity/
- Sell-side Liquidity: https://www.luxalgo.com/library/concept/sell-side-liquidity/
- Inducement: https://www.luxalgo.com/library/concept/inducement/
- Equal Highs/lows As Liquidity: https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/
- Trendline Liquidity: https://www.luxalgo.com/library/concept/trendline-liquidity/
- Judas Swing: https://www.luxalgo.com/library/concept/judas-swing/
- Low-resistance vs High-resistance Liquidity Runs: https://www.luxalgo.com/library/concept/low-resistance-vs-high-resistance-liquidity-runs/
- Draw on Liquidity: https://www.luxalgo.com/library/concept/draw-on-liquidity/

---

Source: https://www.luxalgo.com/library/concept/liquidity-pool/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/