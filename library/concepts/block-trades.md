# Block Trades

A Volume & Order Flow reference entry (Order-flow & microstructure) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are Block Trades?

A block trade is a single transaction of institutional size, large enough that exchanges and regulators treat it as its own category. In US equities the working convention is at least 10,000 shares or roughly $200,000 in value; in futures, each exchange publishes minimum block thresholds per product. Blocks are typically negotiated privately, away from the public order book, and then reported to the tape, precisely so a large order can change hands without sweeping through the visible book.

Block trading grew up in the upstairs market of the 1960s and 1970s, as institutional ownership of US equities expanded and exchanges formalized ways to negotiate size away from the floor; the 10,000-share convention dates to that era's exchange rules. Today many equity blocks are arranged by brokers or crossed in dark pools and reported through FINRA trade reporting facilities to the consolidated tape, while futures venues such as CME permit privately negotiated blocks above product-specific minimums, with reporting required within minutes.

For chart analysis, block prints serve as footprints of institutional order flow: repeated outsized prints at an area suggest a large participant transacted there. The limitations are real. Block prints can be reported with a delay, a print may be one leg of a spread or hedge, and a block by definition has both a buyer and a seller, so the print alone does not say who initiated.

On charts, block activity is usually rendered as markers sized by print value, or aggregated by price into a large-trade map in the spirit of a [volume profile](https://www.luxalgo.com/library/concept/volume-profile/). The working assumption is that institutions transact where they have conviction and often return to defend or add near those prices, which is why block levels get watched. Blocks are context around levels, not directional signals in themselves.

## How to identify block trades on a chart

Blocks are found by filtering prints, not by candle shapes:

1. Turn on a large-trade filter in time and sales, or apply a block-detection indicator, and set a threshold that fits the instrument: the 10,000-share or $200,000 convention for US equities, exchange minimums for futures, or a multiple of typical print size elsewhere.
2. Mark the prices where blocks print, weighting prices where several land across days or weeks.
3. Note each print against the quote when available: at or above the ask leans buyer-initiated, at or below the bid leans seller-initiated, though negotiated prints often cross mid and stay ambiguous.
4. Distinguish venue where the data allows: an on-exchange sweep that cleared the book reads differently from an off-exchange cross that never touched it.
5. Watch the reaction when price returns to a heavy-block price; defense, acceleration, or indifference there is the tradable information.

## How traders use it

- To mark levels of interest: prices where multiple blocks print are tracked as areas where size changed hands, and the market's reaction on a later retest of those prices is the actual information.
- To gauge participation: blocks appearing as a move develops suggest institutional involvement, while a rally with no large prints reads as thinner sponsorship; both are inferences, not certainties.
- Where formal block reporting does not exist, such as most crypto venues, tools approximate the idea by flagging prints far above the running average trade size, effectively a [volume spike](https://www.luxalgo.com/library/concept/volume-spike/) filter applied to individual trades.
- To track a large participant's basis: anchoring a VWAP at a heavy block print, an [anchored VWAP](https://www.luxalgo.com/library/concept/anchored-vwap/), estimates that buyer's or seller's average price and gives a live line where they sit in profit or under water.
- To read size against structure: a block at a [high-volume node](https://www.luxalgo.com/library/concept/high-low-volume-nodes/) reads as business done at accepted value, while one printed in a thin area often precedes a fight to defend it; the [point of control](https://www.luxalgo.com/library/concept/point-of-control/) and [value area](https://www.luxalgo.com/library/concept/value-area/) frame that context.

## Block trades vs. related volume concepts

- **Volume Spike** (https://www.luxalgo.com/library/concept/volume-spike/): A volume spike is a bar-level anomaly, total activity far above average from any mix of trade sizes. A block is a single print of institutional size; a spike can occur with no blocks at all, and a quietly crossed block may barely move the bar's total.
- **Volume Profile** (https://www.luxalgo.com/library/concept/volume-profile/): A volume profile aggregates all volume by price regardless of trade size, mapping acceptance. Block analysis filters for the largest individual prints, so the profile shows where everyone traded and blocks show where size specifically did.
- **Volume Delta** (https://www.luxalgo.com/library/concept/volume-delta/): Volume delta classifies every trade by aggressor and nets the result; block analysis ignores small trades and keys on outliers. Delta reads the crowd's direction, blocks flag an elephant's presence, and neither identifies intent on its own.

## FAQ

### How large does a trade have to be to count as a block trade?

In US equities the conventional threshold is 10,000 shares or roughly $200,000 in value, a definition dating to exchange rules for upstairs trading. Futures exchanges set per-contract minimums for privately negotiated blocks. Outside regulated block regimes, in crypto for example, there is no formal definition, and detection tools simply flag trades far larger than that market's typical print.

### Are block trades bullish or bearish?

Neither by default. Every block has a buyer and a seller, and the print rarely reveals which side initiated or whether it hedges another position. The useful read is behavioral: where blocks print, how price reacts when it returns to that area, and whether blocks keep appearing on one side of a trend. Direction comes from that context, not from the print itself.

### Do block trades show up in the order book?

Usually not. Most blocks are negotiated off-book or crossed in dark pools precisely to avoid displaying size, then reported to the tape after execution. You see them in time and sales, not in the visible depth, which is why block analysis is a tape exercise rather than an order-book one.

### Why do block prints sometimes appear delayed?

Reporting rules allow a gap between execution and the tape. US equity off-exchange prints must be reported within seconds under current rules, but futures exchanges give negotiated blocks a window of several minutes depending on the product. Even a short delay means a block can hit the tape after the move it relates to has already started.

### Can retail traders see block trades?

Yes. Equity blocks print to the consolidated tape and appear in any time and sales feed, filterable by size, and futures block trades are published by the exchange. Charting platforms and dedicated indicators automate the filtering; in crypto, large-print detection tools serve the same role using each exchange's public trade feed.

### How do traders tell whether a block was a buy or a sell?

By comparing the print to the prevailing quote: at or above the ask leans buyer-initiated, at or below the bid leans seller-initiated. Negotiated blocks often cross at mid or at a stale reference price, leaving the aggressor genuinely unknown, which is why the reaction on a retest of the block's price is usually the better tell.

## Related concepts

- Volume Delta: https://www.luxalgo.com/library/concept/volume-delta/
- Resting Liquidity / Liquidity Heatmap: https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/
- Cumulative Volume Delta: https://www.luxalgo.com/library/concept/cumulative-volume-delta/
- DOM: https://www.luxalgo.com/library/concept/dom/
- Delta Divergence: https://www.luxalgo.com/library/concept/delta-divergence/
- Footprint Concepts: https://www.luxalgo.com/library/concept/footprint-concepts/
- Bid/ask Imbalance: https://www.luxalgo.com/library/concept/bid-ask-imbalance/
- Absorption & Exhaustion: https://www.luxalgo.com/library/concept/absorption-and-exhaustion/
- Sweep Detection: https://www.luxalgo.com/library/concept/sweep-detection/
- Unfinished Business: https://www.luxalgo.com/library/concept/unfinished-business/

---

Source: https://www.luxalgo.com/library/concept/block-trades/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/