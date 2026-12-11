# Smart Money Concepts

Also known as: SMC, Inner Circle Trader methodology, ICT concepts.
A Smart Money Concepts / ICT concept (The methodology) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Smart Money Concepts?

Smart Money Concepts (SMC) is a price-action trading methodology built on one central claim: large institutional participants, the so-called smart money, move markets in ways that leave repeatable footprints on a chart. Instead of reading price through classic support and resistance or lagging indicators, SMC traders map where clusters of resting orders are likely to sit and expect price to be drawn toward them before any sustained move. The methodology was popularized through the 2010s and early 2020s by Michael J. Huddleston, who teaches under the name Inner Circle Trader (ICT); the Smart Money Concepts label itself is generally credited to the wider online community that adapted and renamed his vocabulary across YouTube, TradingView, and Discord.

Liquidity is the core premise. Stop-losses and pending orders tend to cluster in obvious places: above old highs, below old lows, and beyond session extremes. SMC treats each cluster as a [liquidity pool](https://www.luxalgo.com/library/concept/liquidity-pool/), with [buy-side liquidity](https://www.luxalgo.com/library/concept/buy-side-liquidity/) resting above highs and [sell-side liquidity](https://www.luxalgo.com/library/concept/sell-side-liquidity/) below lows. Price, in this reading, is delivered from one pool to the next: a move first runs the stops on one side of the market, then reverses toward the other. What a classical chartist calls a failed breakout, an SMC trader calls a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) and treats as a signal rather than a nuisance.

From that premise the methodology decomposes into a family of named tools. Market structure defines bias through swing highs and lows and the way they break. Entry zones come from [order blocks](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/), the last opposing candles before strong moves, and [fair value gaps](https://www.luxalgo.com/library/concept/fair-value-gap/), the imbalances a fast move leaves behind. [Premium and discount](https://www.luxalgo.com/library/concept/premium-and-discount/) split a range so that longs are sought cheap and shorts expensive. Time is treated as seriously as price: [killzones](https://www.luxalgo.com/library/concept/killzones/) confine trading to specific session windows, and the [accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) template frames how a typical session is expected to unfold.

The ideas are older than the branding. Richard Wyckoff was describing a composite operator engineering accumulation and distribution in the early decades of the twentieth century, and traders were drawing supply-and-demand zones long before the order block label caught on. Critics argue that much of SMC is that older material renamed, wrapped in a story about market makers hunting retail stops that is difficult to falsify. Academic order-flow research does document stop orders clustering at predictable levels such as round numbers, but there is no rigorous public evidence that the full SMC framework carries an edge by itself. It is best treated as a structured vocabulary for reading price, whose results depend on the discretion, risk control, and testing of the person applying it.

## How to identify a Smart Money Concepts setup

Most SMC trade models follow the same top-down sequence regardless of market. A representative workflow looks like this:

1. Set directional bias on a higher timeframe by mapping swing highs and lows, breaks of structure, and the prevailing [institutional order flow](https://www.luxalgo.com/library/concept/institutional-order-flow/).
2. Mark resting liquidity: [equal highs and lows](https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/), previous daily and weekly extremes, and untouched session ranges.
3. Wait for a sweep: price runs one of those levels, often during the London or New York session, then rejects instead of following through.
4. Look for [displacement](https://www.luxalgo.com/library/concept/displacement/) in the opposite direction, a fast structure-breaking move that leaves a fresh imbalance behind.
5. Define the entry zone at the origin of that move, typically an order block or gap sitting inside the [optimal trade entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) retracement window.
6. Place invalidation just beyond the sweep's extreme and target the opposite pool, the current [draw on liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/).

## How traders use it

- Intraday trading of forex majors, index futures, and large-cap crypto, where session timing and liquidity runs are most visible; killzone-based models such as the [silver bullet](https://www.luxalgo.com/library/concept/silver-bullet/) were designed around these markets.
- Top-down analysis: bias comes from the daily and 4-hour chart, while execution is refined on 15-minute to 1-minute charts once price reaches a higher-timeframe zone.
- Entry refinement: waiting for a sweep of a minor level (an [inducement](https://www.luxalgo.com/library/concept/inducement/)) inside a larger zone before committing, rather than buying the zone blind.
- Target selection: exits are set at opposing liquidity rather than fixed reward ratios, on the logic that price seeks the other side's resting stops.
- Automated charting: open-source indicators, including LuxAlgo's widely used Smart Money Concepts script, label structure breaks, order blocks, and gaps automatically, though auto-marked zones still need discretionary filtering.
- Journaling and replay practice: because the patterns are discretionary, most educators stress backtesting one model repeatedly before trading it live.

## Smart Money Concepts vs related frameworks

- **Market Maker Models** (https://www.luxalgo.com/library/concept/market-maker-models/): A market maker model is a complete ICT trade template running from consolidation through manipulation to the reversal leg. SMC is the umbrella methodology; market maker models are one way its components get assembled into a full roadmap.
- **PD Arrays** (https://www.luxalgo.com/library/concept/pd-arrays/): PD arrays are ICT's ranked catalog of premium and discount tools (order blocks, gaps, and related levels) used for entries and targets. They are the parts list; Smart Money Concepts is the wider methodology that decides when and where to deploy them.
- **Accumulation-Manipulation-Distribution** (https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/): AMD, often called the power of three, is the session-level narrative of range, false move, then true trend leg. It is a recurring template inside SMC rather than a competing methodology.

## FAQ

### Are Smart Money Concepts and ICT the same thing?

They overlap almost completely. ICT is Michael J. Huddleston's own body of teaching, while SMC is the community's label for the same core ideas, often with renamed or simplified terms. Most SMC educators trace their material back to ICT directly or indirectly, which is why the two names are used interchangeably in practice.

### Do institutions really hunt retail stop losses?

Partly fact, partly narrative. Order-flow research in foreign exchange has documented that stop orders cluster at predictable levels, round numbers especially, and that price tends to behave unusually once those clusters are hit. That is not the same as proving a market maker targets your individual stop. The defensible claim is that obvious levels attract stop-driven volatility; the dramatized stop-hunt story is contested.

### Is Smart Money Concepts trading profitable?

No rigorous public study shows the methodology is profitable on its own, and its patterns are defined loosely enough that two traders can mark the same chart differently. As with any discretionary approach, results depend on the specific rules, risk management, and consistency of the person using it. Treat claimed win rates on social media with skepticism and test one model yourself before risking capital.

### What markets and timeframes suit SMC best?

Anything liquid. Forex majors, index futures, and large-cap crypto are the most common because session timing and liquidity runs are clearest there. Killzone logic points most content at intraday charts, with bias from the hourly to daily and entries from the 1-minute to 15-minute, but structure, order blocks, and gaps are marked on every timeframe.

### How is SMC different from supply and demand trading?

The raw material is similar: an order block is close to a supply or demand zone, and a fair value gap is a form of imbalance. SMC adds an explicit liquidity narrative (sweeps, inducement, draws on liquidity), time-of-day filters, and a sequencing vocabulary for stringing those pieces into setups. Whether that adds edge or mostly terminology is an open debate.

### Where should a beginner start with SMC?

Learn market structure first, then liquidity, then a single entry model built around an order block or gap. Mark historical sessions by hand, forward-test on a demo account, and keep risk per trade small while doing it. The concepts stack quickly, and trying to trade every tool at once is the most common failure mode.

## Implementations in the Library

- Smart Money Concepts (SMC) (LuxAlgo): https://www.luxalgo.com/library/indicator/smart-money-concepts-smc/
- Short-Term Order Block Rejections (LuxAlgo): https://www.luxalgo.com/library/indicator/short-term-order-block-rejections/

---

Source: https://www.luxalgo.com/library/concept/smart-money-concepts/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/