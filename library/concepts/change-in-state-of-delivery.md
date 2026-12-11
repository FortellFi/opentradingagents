# Change in State of Delivery

Also known as: CISD.
A Smart Money Concepts / ICT concept (Displacement & delivery) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Change in State of Delivery?

A change in the state of delivery (CISD) is ICT's body-close test for the moment price flips from being delivered in one direction to the other. While a leg sells off, down-closing candles are doing the delivering; when (typically after a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of a low) a candle body closes back above the opening price of the final consecutive series of those down-closing candles, the state of delivery is said to have changed from sell-side to buy-side. The mirror applies at highs. The defining detail is bodies and opens: a wick through the level does not count, only a close through it.

The term belongs to the ICT (Inner Circle Trader) lexicon and rose to prominence in the community's later teaching cycles, where it increasingly serves as the entry trigger inside sweep-and-reverse models. In that role it sits at a specific point in the sequence: engineered liquidity is taken first, often at a [session extreme](https://www.luxalgo.com/library/concept/session-liquidity/) inside a favored time window, and the CISD close is the first objective evidence that the taking is finished and delivery has turned.

Usage is not perfectly standardized across the community. The common operational reading marks the CISD level at the opening price of the first candle in the last unbroken run of down-closing (or up-closing) candles into the extreme, with confirmation on a full body close through that level. Because the trigger lives in candle anatomy rather than at a prior swing point, a CISD usually confirms earlier than a structure break: earlier, but less filtered, which is why most models also demand convincing [displacement](https://www.luxalgo.com/library/concept/displacement/) and higher-timeframe context rather than trading every flip.

What makes the concept useful beyond its speed is that it timestamps the reversal leg itself. The candles that deliver the CISD close often leave a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) behind, giving the model a defined retracement entry, and the leg's origin gives an anchor for projections. Within the broader [accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) frame, the CISD is the hinge between the manipulation phase and the distribution phase: the moment the engineered move gives way to the intended one.

## How to identify a Change in State of Delivery

The bullish case after a swept low is described; mirror every step for the bearish case at highs.

1. Start with context: an engineered move into liquidity, such as a sweep of an obvious low or a [liquidity pool](https://www.luxalgo.com/library/concept/liquidity-pool/), ideally during a favored window like the London or New York [killzones](https://www.luxalgo.com/library/concept/killzones/).
2. Find the last unbroken series of down-closing candles running into the extreme; ignore any up-closing candles earlier in the leg.
3. Mark the opening price of the first candle in that series; that open is the CISD level.
4. Wait for a candle body to close fully above the level. Wicks through it do not qualify, and a body close is what separates the signal from a stop-run.
5. Grade the quality: a close delivered with [displacement](https://www.luxalgo.com/library/concept/displacement/) that leaves a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) carries more weight than a drift through the level.
6. Plan the entry on the retracement, commonly at the CISD level itself, the gap left behind, or an [optimal trade entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) pullback of the reversal leg.

## How traders use it

- As the confirmation step in sweep-and-reverse models: liquidity is run first, the CISD close prints second, and the entry is usually taken on the retracement back to the CISD level or into a gap left by the reversal leg.
- As an anchor for targets: the leg that produced the CISD can be projected in [standard-deviation](https://www.luxalgo.com/library/concept/standard-deviation-projections/) multiples to frame how far the new delivery direction might carry.
- As a wick filter: because the rule demands body closes, CISD-based triggers ignore the sweep wicks and momentary pokes through the level that would trip a simple level-break alert.
- As a time-gated trigger: many models only honor CISDs that print inside specific windows, using [ICT time anchors](https://www.luxalgo.com/library/concept/ict-time-anchors/) and killzones to separate engineered turns from random noise.
- As a phase marker: within an accumulation-manipulation-distribution read of a session, the CISD is taken as the transition out of manipulation, telling the trader which side of the day's [session ranges](https://www.luxalgo.com/library/concept/ict-session-ranges/) to trade from.

## CISD vs. structure breaks

- **Change of Character** (https://www.luxalgo.com/library/concept/change-of-character/): A change of character keys off a prior swing point breaking against the prevailing structure; whether a wick through the swing counts or a body close is required is itself contested. A CISD needs no swing break: it closes through the opening price of the final delivery candles, so it typically fires earlier and closer to the extreme, at the cost of less confirmation.
- **Break of Structure** (https://www.luxalgo.com/library/concept/break-of-structure/): A break of structure is a with-trend event: the previous swing taken out in the direction already travelling. A CISD is counter-trend evidence that the current delivery has failed, and it is measured on candle bodies and opens rather than swing extremes.
- **Breaker Block** (https://www.luxalgo.com/library/concept/breaker-block/): A breaker is a location: the failed order block that price reclaims after a sweep, later traded as support or resistance. The CISD is an event, the body close that confirms the reclaim, so the two often describe the same turn from different angles.

## FAQ

### What is the difference between a CISD and a market structure shift?

A market structure shift, or change of character, requires price to break a prior swing point. A CISD only requires a body close through the opening price of the final consecutive up- or down-closing candles into the extreme, so it typically fires earlier and closer to the turn. It is also the less standardized signal, which is why many traders treat the CISD as the alert and the structure break as the confirmation.

### Where exactly is the CISD level drawn?

The common reading: find the last unbroken series of down-closing candles running into the low (up-closing into a high) and mark the opening price of the first candle in that series. A body close beyond that level confirms the change. Variants exist (some write-ups use the nearest candle's open instead), so applying one definition consistently matters more than which one you pick.

### Why do bodies matter and wicks not count?

Because the concept is about delivery, not excursion. A wick through the level records orders that were immediately rejected; a body close records acceptance, candles now opening and closing on the far side. Requiring the close filters out precisely the stop-runs and sweep wicks that the model expects to see just before a genuine turn.

### Does a CISD need displacement and a fair value gap?

Strictly, no: the definition is satisfied by any qualifying body close. In practice most teaching adds quality filters, and a close delivered with visible displacement that leaves a fair value gap is treated as far more trustworthy than a slow drift through the level. The gap also supplies the model's preferred entry, the retracement into it.

### What timeframes do CISDs work on?

The definition is fractal and applies anywhere candles have opens and closes. Community practice concentrates on intraday charts, commonly 1- to 15-minute for execution with a higher timeframe for bias, because the surrounding model (sweeps of session liquidity inside killzones) is intraday by construction. Higher-timeframe CISDs exist but are less discussed.

### How do traders enter after a CISD confirms?

The usual sequence is to let the confirming leg finish, then work an entry on the retracement: at the CISD level itself, inside the fair value gap the leg left, or at a deeper pullback of the reversal leg. Stops go beyond the swept extreme, and targets are often framed by projecting the confirming leg in standard-deviation multiples or aiming at opposing liquidity.

## Implementations in the Library

- CISD Projections (LuxAlgo): https://www.luxalgo.com/library/indicator/cisd-projections/
- HTF CISD Projections (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-cisd-projections/
- FVG + Liquidity Sweep + CISD (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-liquidity-sweep-cisd/

## Related concepts

- Accumulation-manipulation-distribution: https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/
- IPDA & Price Delivery Theory: https://www.luxalgo.com/library/concept/ipda-and-price-delivery-theory/
- Displacement: https://www.luxalgo.com/library/concept/displacement/
- Institutional Order Flow: https://www.luxalgo.com/library/concept/institutional-order-flow/
- Market Maker Models: https://www.luxalgo.com/library/concept/market-maker-models/
- Smart Money Technique Divergence: https://www.luxalgo.com/library/concept/smart-money-technique-divergence/
- Smart Money Reversal: https://www.luxalgo.com/library/concept/smart-money-reversal/

---

Source: https://www.luxalgo.com/library/concept/change-in-state-of-delivery/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/