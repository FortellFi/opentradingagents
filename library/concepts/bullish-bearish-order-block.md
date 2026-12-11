# Bullish/bearish Order Block

A Smart Money Concepts / ICT concept (Order blocks) in the LuxAlgo Library, with 12 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an Order Block?

An order block is the last candle that closed against a move before the move took off. The final down-closing candle (or consecutive group of them) before an impulsive rally is a bullish order block; the final up-closing candle before an impulsive decline is a bearish one. Smart Money Concepts / ICT traders read that candle as the footprint of position-building: the place where large orders were absorbed just before price was driven away, leaving a zone that may be defended if price returns.

The candle alone is not the concept. What follows it is. A candidate only earns the label when the move away shows [displacement](https://www.luxalgo.com/library/concept/displacement/): speed and range that produce a [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) or trade through a prior swing, ideally leaving a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) behind. Many traders grade a block higher when its candle first ran a nearby low or high, a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) into the zone before the reversal out of it.

Order blocks matter because they turn support and resistance into something testable: a precise origin for the move, a defined invalidation beyond the far edge of the zone, and a repeatable entry logic on the return. They also fail routinely (price trades straight through plenty of them), so the block is the start of a checklist, not the end of one.

## How to identify a bullish or bearish order block

Work backward from the move that validates the block, not forward from a promising-looking candle.

1. Find the displacement first. Look for an impulsive, one-directional leg that breaks a structural level or trades through a prior swing high or low. No displacement means no order block, whatever the candle looks like.
2. Step back to the last opposite candle. The final down-closing candle before a bullish leg (or up-closing candle before a bearish leg) is the block; a run of consecutive opposite candles can be boxed as a single zone.
3. Grade the context. Stronger blocks sweep a nearby high or low just before the move, leave a fair value gap in the leg away, and sit on the sensible side of the current range (bullish blocks in [discount](https://www.luxalgo.com/library/concept/premium-and-discount/), bearish in premium), in agreement with higher-timeframe structure.
4. Mark the zone and define failure in advance. Draw the candle's full high-to-low range (or refine to the body or its 50% mean threshold), and treat a decisive close through the entire zone as invalidation.

## How traders use it

- As an entry on the return: once displacement confirms the block, price trading back into the zone (often called mitigation) is the cue to look for a reaction, with the stop beyond the far edge. Because many blocks get run straight through, models commonly also demand a lower-timeframe [change of character](https://www.luxalgo.com/library/concept/change-of-character/) inside the zone before committing.
- As a zone to refine: a higher-timeframe block can span an unusable range, so traders isolate the body, the 50% mean threshold, or a nested gap within it; the conventions and trade-offs are covered under [order block anatomy & refinement](https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/).
- As a bias filter: candidate blocks are everywhere, so most get discarded. Keep the ones aligned with the structure you are trading and positioned on the right side of the range, and leave counter-trend blocks alone unless structure shifts first.
- As failure information: a block that breaks cleanly is not noise. The same zone approached from the other side is then read as a candidate [breaker block](https://www.luxalgo.com/library/concept/breaker-block/) in the new direction, and a string of failed blocks on one side is an early tell that the displacement behind them is no longer being defended.

## Order block vs neighboring concepts

- **Breaker Block** (https://www.luxalgo.com/library/concept/breaker-block/): A breaker is an order block after it fails: price traded through the zone and the retest arrives from the opposite side. Order blocks are traded with the original displacement; breakers are traded with the break that destroyed them.
- **Supply & Demand Zones** (https://www.luxalgo.com/library/concept/supply-and-demand-zones/): The same core observation (price left a base impulsively) without the SMC rulebook. Supply and demand marks broader zones by looser conventions; an order block is the stricter candle-level version, usually required to come with displacement, a structure break, or a sweep.
- **Fair Value Gap** (https://www.luxalgo.com/library/concept/fair-value-gap/): The gap is the imbalance inside the move; the order block is the candle the move launched from. The two often stack into one setup, but an FVG is the span price crossed in a single fast pass (left open between the first and third candles' ranges), while a block is a fully traded candle range.
- **Rejection Block** (https://www.luxalgo.com/library/concept/rejection-block/): Built from the wick at a swing extreme rather than the body of the last opposite candle. A rejection block marks a rejected high or low after a liquidity run; an order block marks the origin of the displacement itself.

## FAQ

### What is a bullish order block?

The last down-closing candle, or consecutive group of them, before an impulsive move up. The zone it covers is marked as potential support: the idea is that the buying which launched the move was positioned there and may defend the area on a return. Many traders require the move away to break structure or take liquidity before trusting the label.

### How do you draw an order block?

Conventions vary, and none is official. The most common is the candle's full high-to-low range; others use only the body, or the open of the candle to its extreme. Many refine large blocks with the 50% mean threshold of the range. Pick one convention, keep the invalidation beyond the far edge, and apply it consistently; mixing conventions mid-trade is how zones get redrawn to fit hindsight.

### Do order blocks actually work?

Sometimes, which is the honest answer for any single tool. Order blocks locate real, repeatable structure (the origins of impulsive moves), but plenty get traded straight through, and no reliable universal hit rate exists. Treat each block as a candidate scenario that needs context (trend, location in the range, a liquidity story) and confirmation, rather than as an automatic entry.

### What is the difference between an order block and a supply or demand zone?

They describe the same underlying behavior (price basing, then leaving impulsively) from two schools. Supply and demand zones are the older, looser framing, drawn around the whole base. Order blocks are SMC's tighter definition: the specific last opposite candle before displacement, usually with added requirements such as a structure break, a sweep, or an accompanying fair value gap.

### What happens when an order block fails?

A decisive close through the entire zone invalidates it, and the failure is usable. The broken zone, approached from the other side, is then watched as a potential breaker block in the new direction. A string of failed blocks on one side of the market is itself a signal that the displacement behind them is no longer being defended.

## Implementations in the Library

- Order Block Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/order-block-detector/
- Order Blocks & Breaker Blocks (LuxAlgo): https://www.luxalgo.com/library/indicator/order-blocks-breaker-blocks/
- Dynamic Order Blocks (LuxAlgo): https://www.luxalgo.com/library/indicator/dynamic-order-blocks/
- ICT Concepts (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-concepts/
- Price Action Concepts (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-price-action-concepts/
- LuxAlgo - Screener (PAC) (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-screener-pac/
- ICT Propulsion Block (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-propulsion-block/
- Smart Money Concepts (SMC) (LuxAlgo): https://www.luxalgo.com/library/indicator/smart-money-concepts-smc/
- Breaker Blocks with Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/breaker-blocks-with-signals/
- Pure Price Action Order & Breaker Blocks (LuxAlgo): https://www.luxalgo.com/library/indicator/pure-price-action-order-breaker-blocks/
- Market Structure Break & OB Probability Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/market-structure-break-ob-probability-toolkit/
- Short-Term Order Block Rejections (LuxAlgo): https://www.luxalgo.com/library/indicator/short-term-order-block-rejections/

## Related concepts

- Breaker Block: https://www.luxalgo.com/library/concept/breaker-block/
- Order Block Anatomy & Refinement: https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/
- Propulsion Block: https://www.luxalgo.com/library/concept/propulsion-block/
- Rejection Block: https://www.luxalgo.com/library/concept/rejection-block/
- Reclaimed Order Block: https://www.luxalgo.com/library/concept/reclaimed-order-block/
- Mitigation Block: https://www.luxalgo.com/library/concept/mitigation-block/

---

Source: https://www.luxalgo.com/library/concept/bullish-bearish-order-block/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/