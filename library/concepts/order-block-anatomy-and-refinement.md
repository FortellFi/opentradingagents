# Order Block Anatomy & Refinement

Also known as: wick vs body, mitigation/invalidation rules, stacking, last opposing candle, institutional candle.
A Smart Money Concepts / ICT concept (Order blocks) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Order Block Anatomy & Refinement?

An order block is the last opposing candle before a displacing move (the final down candle before an impulsive rally, or the final up candle before a markdown), read as the footprint of the orders that launched the move (hence the older nickname "institutional candle"). Anatomy and refinement is the rules layer on top of the base [bullish or bearish order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) definition: exactly which prices bound the zone (the full range including wicks, or bodies only), which candle qualifies when several opposing candles stack together, and what must happen next ([displacement](https://www.luxalgo.com/library/concept/displacement/) away, ideally breaking structure or leaving a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/)) for the zone to be worth keeping.

The refinement half is lifecycle management, and conventions genuinely differ here. A block is commonly called mitigated once price has returned and traded into it (used once, and downgraded on later visits), and invalidated once price closes through its far side, at which point many traders re-label it a [breaker block](https://www.luxalgo.com/library/concept/breaker-block/) rather than deleting it. Popular filters: mark the block's 50% line (its mean threshold) and prefer entries in the deeper half; favor blocks whose formation followed a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of a prior high or low; merge stacked opposing candles into one zone; and rank fresh, untested blocks above mitigated ones. None of this is standardized: treat the rules as filters to test, not laws.

## How to mark an order block precisely

The base pattern is quick to spot; the refinement is in the bounds you choose and the disqualifiers you enforce.

1. Work backward from the move: find a displacement leg first (an impulsive run that breaks a swing point or leaves an imbalance), and only then look for the candle that launched it.
2. Select the last opposing candle before that leg. When several opposing candles sit together, either take the one nearest the move's origin or merge the cluster into a single zone; pick one convention and keep it.
3. Set the bounds: wick-to-wick is the widest honest zone; bodies-only is tighter but misses more touches. A common hybrid plans entries off the body while keeping the wick extreme as invalidation, with the 50% line marked as the mean threshold.
4. Enforce the lifecycle: skip candles with no real displacement away, downgrade a block after its first mitigation, and retire it (or re-read it as a breaker) once price closes through the far side.

## How traders use it

- As zone-construction rules: wick-to-wick bounds for the conservative zone, body bounds for precision, and the 50% mean threshold as the line separating a shallow test from a deep one.
- As a qualification filter: requiring genuine displacement away from the candle, and in stricter models a sweep of nearby liquidity just before the block formed, so ordinary pullback candles don't get promoted into zones.
- As entry refinement: dropping to a lower timeframe inside a higher-timeframe block to locate a smaller block or imbalance, tightening the stop while keeping the higher-timeframe context intact.
- As lifecycle bookkeeping: fresh, unmitigated blocks ranked above tested ones, mitigated blocks traded with reduced confidence, and invalidated blocks re-read as breaker candidates instead of support.

## Order block refinement vs neighboring zone concepts

- **Bullish/Bearish Order Block** (https://www.luxalgo.com/library/concept/bullish-bearish-order-block/): The base concept: what an order block is and which way it points. This page is the layer on top: how to bound the zone, qualify it, and retire it.
- **Breaker Block** (https://www.luxalgo.com/library/concept/breaker-block/): Not a different drawing but a different state: an order block price has closed through, re-read in the opposite role. Refinement rules decide exactly when that re-label happens.
- **Supply & Demand Zones** (https://www.luxalgo.com/library/concept/supply-and-demand-zones/): The same chart real estate under a different grammar: zones drawn from basing-and-departure behavior, without the last-opposing-candle rule or the mitigation vocabulary.

## FAQ

### Should order blocks be drawn with wicks or bodies?

Both conventions are in active use. The full wick-to-wick range captures every price the candle traded and suits invalidation; bodies give a tighter zone that is missed more often but entered more precisely. A common hybrid uses body-based entries with the wick extreme as the stop reference. There is no authoritative rule: pick one convention and judge it on your own market and timeframe.

### What is the difference between a mitigated and an invalidated order block?

Mitigated means price has returned and traded into the zone: the block has been used at least once, and many models downgrade it afterward. Invalidated means price has closed through the far side, so the zone failed outright. Invalidated blocks are not always deleted: many traders re-read them as breaker candidates, expecting the old demand zone to act as resistance, or the reverse.

### Which candle is the order block when several opposing candles appear in a row?

The common reading takes the last opposing candle before the displacement, the one the move actually launched from. Stricter refinements prefer the candle that ran a prior high or low, or the one with the largest range. When candles overlap heavily, many practitioners merge them into a single zone rather than drawing several. Consistency matters more than the specific choice.

## Implementations in the Library

- Order Block Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/order-block-detector/
- Dynamic Order Blocks (LuxAlgo): https://www.luxalgo.com/library/indicator/dynamic-order-blocks/

## Related concepts

- Bullish/bearish Order Block: https://www.luxalgo.com/library/concept/bullish-bearish-order-block/
- Breaker Block: https://www.luxalgo.com/library/concept/breaker-block/
- Propulsion Block: https://www.luxalgo.com/library/concept/propulsion-block/
- Rejection Block: https://www.luxalgo.com/library/concept/rejection-block/
- Reclaimed Order Block: https://www.luxalgo.com/library/concept/reclaimed-order-block/
- Mitigation Block: https://www.luxalgo.com/library/concept/mitigation-block/

---

Source: https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/