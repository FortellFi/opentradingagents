# Break of Structure

A Market Structure concept (Structure events) in the LuxAlgo Library, with 20 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Break of Structure?

A break of structure (BOS) is a with-trend structural break. In an uptrend it is price trading through the most recent significant [swing high](https://www.luxalgo.com/library/concept/swing-high-low/); in a downtrend, through the most recent swing low. In Smart Money Concepts vocabulary the direction is the point: a BOS continues the prevailing trend, while the counter-trend equivalent is a [change of character](https://www.luxalgo.com/library/concept/change-of-character/). Some sources use BOS loosely for any structural break; the with-trend reading is the common one.

Confirmation conventions vary and are worth pinning down before trading them. Many traders require a candle body to close beyond the swing, because a wick-only poke frequently turns out to be a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) that reverses. Quality matters too: a break delivered with [displacement](https://www.luxalgo.com/library/concept/displacement/), an energetic candle sequence that leaves imbalances behind, carries more weight than a grinding, overlapping push through the level.

The BOS matters because it is the structural heartbeat of a trend. Each one confirms the impulse leg, re-anchors the active range, and hands the trader fresh reference zones: the leg that produced the break leaves behind [order blocks](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) and [fair value gaps](https://www.luxalgo.com/library/concept/fair-value-gap/) that continuation traders wait to see revisited, with the broken swing itself as the natural invalidation.

## How to identify a Break of Structure

A BOS only exists relative to a mapped trend, so the map comes first and the event second.

1. Map the swings and establish the prevailing trend from the label sequence: higher highs and higher lows for an uptrend, the reverse for a downtrend.
2. Watch the most recent confirmed swing in the trend direction: the last swing high in an uptrend, the last swing low in a downtrend.
3. Mark the BOS when price breaks that swing under your confirmation rule. A body close beyond the level is the common filter against wick-only sweeps; stricter rules also demand displacement through it.
4. Re-anchor afterward: the pullback that follows defines the new protected swing, and the zones left by the breaking leg become the entry map for continuation.

## How traders use it

- As trend confirmation: each fresh BOS extends the trend's structural case, and an unbroken sequence of them is about the cleanest definition of one-sided delivery a chart offers.
- As an entry framework: rather than chasing the break itself, continuation traders wait for the retracement into the order block or imbalance left by the breaking leg, where risk can be defined against the structure.
- As trade management: the swing that produced the BOS becomes the invalidation, so a [structure stop](https://www.luxalgo.com/library/concept/structure-stop/) trails from broken swing to broken swing as the trend advances.
- As a multi-timeframe filter: a higher-timeframe BOS sets directional bias while [internal structure](https://www.luxalgo.com/library/concept/internal-vs-external-structure/) on lower timeframes supplies entries in that direction.

## Break of structure vs related concepts

- **Change of Character** (https://www.luxalgo.com/library/concept/change-of-character/): The directional twin: a BOS breaks structure with the trend and suggests continuation; a CHoCH breaks against it and warns the trend may be turning. Same mechanics, opposite message.
- **Breakout** (https://www.luxalgo.com/library/concept/breakout/): Breakout is the generic term for any decisive level break: ranges, pattern boundaries, round numbers. A BOS is the structure-specific case where the level is the latest with-trend swing and the meaning comes from trend context.
- **Liquidity Sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): A sweep pokes through the swing and closes back inside, reading as stop collection; a BOS trades through and holds. The close is what separates them, and it only resolves after the fact.
- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): A false breakout is what a failed BOS becomes in hindsight: the break printed, continuation never came, and price re-entered the prior range, often trapping entries taken on the break.

## FAQ

### Does a break of structure need a candle close?

Conventions differ. Wick-based BOS reacts earliest but mislabels many liquidity sweeps as breaks; close-based BOS filters those at the cost of later entries. Many traders compromise by marking the break on the close and then judging its quality by whether displacement accompanied it. Whichever rule you choose, apply it consistently, especially in backtests.

### What is the difference between BOS and MSS or CHoCH?

Direction relative to trend. A BOS breaks structure in the trend's direction and reads as continuation. A change of character, which many traders also call a market structure shift, breaks the counter-trend swing and warns of reversal. Usage varies by author, so check definitions, but this split is the most widely shared one.

### Do all breaks of structure lead to continuation?

No. Some breaks fail immediately, trapping breakout entries, and some are engineered pokes above a swing that reverse as false breakouts. That failure rate is why most BOS-based models do not buy the break itself: they demand displacement as evidence and then wait for the retracement, accepting that some valid moves leave without them.

### Is a BOS just a breakout?

They overlap but are not synonyms. A breakout is any decisive move through a defined level. A BOS is specifically a break of the most recent swing in the prevailing trend's direction, defined inside a structure map. Every BOS is a breakout of something; very few breakouts qualify as a BOS.

### What is an internal break of structure?

A break of a minor swing that formed inside the current major leg. Internal breaks describe the small-scale trend running between external swings and flip much earlier than external structure. A common division of labor uses external structure for bias and internal breaks for timing, keeping the two layers explicitly separate.

## Implementations in the Library

- Market Structure (Breakers) (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-breakers/
- DTFX Algo Zones (LuxAlgo): https://www.luxalgo.com/library/indicator/dtfx-algo-zones/
- Market Structure (Intrabar) (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-intrabar/
- Market Structure Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-oscillator/
- Structure & Trend Dashboard (LuxAlgo): https://www.luxalgo.com/library/indicator/structure-trend-dashboard/
- Smart Money Concepts (SMC) (LuxAlgo): https://www.luxalgo.com/library/indicator/smart-money-concepts-smc/
- Market Structure Targets Model (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-targets-model/
- Market Structure Trailing Stop (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-trailing-stop/
- Liquidity Structure & Order Flow (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-structure-order-flow/
- Market Structure & Scatter Dashboard (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-scatter-dashboard/
- Market Structure Volume Distribution (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-volume-distribution/
- Multi Timeframe Market Formation (LuxAlgo): https://www.luxalgo.com/library/indicator/multi-timeframe-market-formation/
- Pure Price Action Structures (LuxAlgo): https://www.luxalgo.com/library/indicator/pure-price-action-structures/
- Volumetric Order Flow Structure (LuxAlgo): https://www.luxalgo.com/library/indicator/volumetric-order-flow-structure/
- Market Structure CHoCH/BOS (Fractal) (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-choch-bos-fractal/
- Market Structure with Inducements & Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-with-inducements-sweeps/
- ICT Anchored Market Structures with Validation (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-anchored-market-structures-with-validation/
- Market Structure Break & OB Probability Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-break-ob-probability-toolkit/
- 9:29 ET Fair Price Reversal (LuxAlgo): https://www.luxalgo.com/library/indicator/9-29-et-fair-price-reversal/
- Valid BOS Pullback (LuxAlgo): https://www.luxalgo.com/library/indicator/valid-bos-pullback/

## Related concepts

- Change of Character: https://www.luxalgo.com/library/concept/change-of-character/
- Swing Failure Pattern: https://www.luxalgo.com/library/concept/swing-failure-pattern/
- Internal vs External Structure: https://www.luxalgo.com/library/concept/internal-vs-external-structure/
- Strong vs Weak Swings: https://www.luxalgo.com/library/concept/strong-vs-weak-swings/
- Structure Invalidation: https://www.luxalgo.com/library/concept/structure-invalidation/
- Impulse Leg: https://www.luxalgo.com/library/concept/impulse-leg/
- Corrective Leg: https://www.luxalgo.com/library/concept/corrective-leg/
- Expansion → Retracement → Consolidation Cycle: https://www.luxalgo.com/library/concept/expansion-retracement-consolidation-cycle/
- Measured Move: https://www.luxalgo.com/library/concept/measured-move/
- Compression Into Level: https://www.luxalgo.com/library/concept/compression-into-level/

---

Source: https://www.luxalgo.com/library/concept/break-of-structure/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/