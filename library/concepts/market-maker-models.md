# Market Maker Models

Also known as: MMBM, MMSM, original consolidation.
A Smart Money Concepts / ICT concept (Displacement & delivery) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Market Maker Models?

Market maker models are the ICT schematic for a complete delivery cycle. In the buy model (MMBM), price leaves an original consolidation, works lower in stages (often stepping down through smaller consolidations) until it reaches a sell-side objective, then reverses and retraces the entire path, with the same consolidations it fell through becoming targets on the way back up. The sell model (MMSM) is the mirror image around a high. The two halves are described as the sell side and buy side of a curve, joined by a smart money reversal at its extreme.

The schematic comes from Michael J. Huddleston, who teaches as the Inner Circle Trader (ICT) and whose price-delivery lectures circulated widely online through the 2010s and early 2020s. In his framing, the original consolidation is where large positions are assembled, the staged leg away exists to engineer liquidity, and the return leg is the intended delivery; the abbreviation MMXM covers both variants. Because the material spread through recorded lectures rather than a single text, restatements by other educators differ on the details.

On the chart, the sell side of a buy model typically steps down through two or three smaller consolidations, each leg taking out a [liquidity pool](https://www.luxalgo.com/library/concept/liquidity-pool/) under prior lows, until price reaches an old low or an untouched [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) level. The turn is expected as a final [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) followed by displacement the other way, frequently during one of the [killzones](https://www.luxalgo.com/library/concept/killzones/) and often leaving a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) behind. Each half of the curve follows [accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) logic; the model is essentially that template chained into a round trip.

It is a map, not a signal. The model's appeal is that it strings together ideas usually taught separately (consolidation, the run toward a draw on liquidity, reversal, re-delivery) into one arc with pre-defined objectives. Take the name loosely: there is no way to verify that actual market-making desks trade this way, published definitions vary between educators, and real charts rarely deliver the textbook symmetry. Many practitioners use it as higher-timeframe framing rather than a pattern to execute mechanically.

## How to identify a market maker model on a chart

The model is mapped left to right on a higher timeframe first, then refined on lower timeframes near the expected turn.

1. Mark the original consolidation: a clear sideways range, typically on the hourly to daily chart, that price left with a displacement leg.
2. Trace the staged move away: label each smaller consolidation and short-term high or low formed as price steps toward an obvious objective such as equal lows or a prior session extreme.
3. Watch the terminus for a sweep-and-reverse: the objective trades through, then price displaces back the other way, ideally during a scheduled window tied to [ICT time anchors](https://www.luxalgo.com/library/concept/ict-time-anchors/).
4. Require lower-timeframe confirmation of the turn, such as a structure shift or a change in the state of delivery, rather than acting on a wick through the level alone.
5. Project the return: the consolidations mapped earlier become the target sequence, nearest first; the read is void if price closes back through the sweep extreme.

## How traders use it

- As a target ladder: once a reversal is suspected at the extreme of the curve, the consolidations and short-term highs or lows formed on the way in become sequenced objectives on the way out, taken level by level rather than as one distant target.
- As context for entries, not the entry itself: the reversal end of the curve is traded with lower-timeframe confirmation such as a change in the state of delivery or a structure shift; the model says where to pay attention, the confirmation says when.
- As a bias frame: deciding which half of the curve price is on (still being delivered away from the original consolidation, or already returning) keeps a trader from fading a move the model expects to extend.
- As an entry-refinement frame: within the reversal leg, entries are commonly taken at a [bullish or bearish order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) or an [optimal trade entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) retracement of the displacement leg, with risk behind the swept extreme.
- As a target-extension tool: once the interior consolidations are consumed, [standard-deviation projections](https://www.luxalgo.com/library/concept/standard-deviation-projections/) of the manipulation leg commonly frame objectives beyond the original consolidation.

## Market maker models vs related ICT concepts

- **Accumulation-manipulation-distribution** (https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/): AMD, or the power of three, is the single-cycle template: build positions, run the false move, deliver. A market maker model chains that logic into a full round trip with a defined midpoint reversal.
- **Liquidity Sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): A liquidity sweep is a single event: stops taken beyond a level and price reversing. The market maker model is an itinerary of sweeps that uses each one as a stage marker; a sweep trades on its own, the model needs the whole sequence.
- **Bullish/bearish Order Block** (https://www.luxalgo.com/library/concept/bullish-bearish-order-block/): Order blocks are candle-level zones used to time entries inside the curve. The model supplies direction and targets; order blocks supply the price at which to act. One is the map, the other is a waypoint on it.

## FAQ

### What is the difference between MMBM and MMSM?

They are mirror images. A market maker buy model steps price down through consolidations into a sell-side objective, reverses at the low, and re-delivers higher through the same zones; a market maker sell model does the opposite around a high. The buy/sell in the name refers to the side of the curve traded after the reversal, not the first move.

### Do market maker models describe what market makers actually do?

That claim is not verifiable from a chart, and the framework does not depend on it. The observable content is a sequence (consolidation, an extended run into liquidity, a reversal, a symmetrical return) that can be evaluated on its own terms regardless of who is supposedly driving it. Definitions also differ between educators, so expect variation in the details.

### Who created the market maker buy and sell models?

The schematics as traded today come from Michael J. Huddleston's Inner Circle Trader teachings, spread through his video mentorship series. The vocabulary around them, such as original consolidation and smart money reversal, is his. Other educators have republished variants, which is why labeled diagrams differ in detail.

### What timeframes are market maker models used on?

Most teaching frames the curve on hourly to daily charts and executes on five- to fifteen-minute charts near the expected turn, while intraday variants anchor the whole cycle to a single session. There is no published evidence favoring one timeframe; the structure is described as fractal.

### What invalidates a market maker model?

Common lines are price closing back through the swept extreme after the supposed smart money reversal, the return leg failing to displace through the first interior consolidation, or price reclaiming the original consolidation from the wrong side. A read that keeps needing redrawing is treated as no model at all.

### How many consolidations should the leg away contain?

Textbook diagrams usually show two or three re-accumulation or re-distribution steps, but the count is not the point. What matters is that price reached a credible liquidity objective and reversed with displacement; the interior consolidations become the return trip's target sequence.

## Implementations in the Library

- Market Maker Models (LuxAlgo): https://www.luxalgo.com/library/indicator/market-maker-models/

## Related concepts

- Accumulation-manipulation-distribution: https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/
- Change in State of Delivery: https://www.luxalgo.com/library/concept/change-in-state-of-delivery/
- IPDA & Price Delivery Theory: https://www.luxalgo.com/library/concept/ipda-and-price-delivery-theory/
- Displacement: https://www.luxalgo.com/library/concept/displacement/
- Institutional Order Flow: https://www.luxalgo.com/library/concept/institutional-order-flow/
- Smart Money Technique Divergence: https://www.luxalgo.com/library/concept/smart-money-technique-divergence/
- Smart Money Reversal: https://www.luxalgo.com/library/concept/smart-money-reversal/

---

Source: https://www.luxalgo.com/library/concept/market-maker-models/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/