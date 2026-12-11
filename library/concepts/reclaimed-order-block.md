# Reclaimed Order Block

A Smart Money Concepts / ICT concept (Order blocks) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a reclaimed order block?

A reclaimed order block is an [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) that has already served once and is later revisited and used again in its original direction. In the common bullish reading from Inner Circle Trader (ICT) vocabulary, a down-closing candle that previously acted as a buying zone is returned to after the market has moved away, and buyers defend it a second time: the zone is reclaimed. Some traders extend the term to zones that were briefly violated, with price trading through the block before returning to respect it again, which shades the concept toward reclaim-and-reverse logic.

The idea exists because order-block frameworks need a policy for old zones. A strict view holds that a block is consumed on first touch and should be deleted afterward. The reclaimed order block is the counterargument: institutional interest at a price region does not necessarily exhaust in one visit, and a zone that produced a strong reaction once may see renewed interest when conditions align again. Usage varies between communities, so it is worth knowing which definition a given author intends, first reuse of a respected zone versus recovery of a violated one.

Traders care because old, previously effective levels are abundant on any chart, and the concept offers criteria for which ones still matter: alignment with current structure and [draw on liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/), evidence of a fresh reaction on return, and the absence of decisive acceptance through the zone in the meantime. Without such filters, every historical candle becomes an excuse for a trade.

## How to identify a reclaimed order block on a chart

You are looking for a zone with a history: formation, prior use, and a credible return.

1. Locate the original block: the last opposing candle before a displacement move, marked with your usual [anatomy and refinement rules](https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/).
2. Verify prior use: price returned to the zone at least once and reacted in the block's direction, establishing it as respected rather than merely untested.
3. Assess the interim: brief wicks through the zone are tolerable under looser definitions, but sustained closes and acceptance beyond it argue the block is spent.
4. Check present context: the return should occur with structure and the current directional bias compatible with the block's direction, not against a fresh opposing trend.
5. Demand a reaction: a rejection wick, a lower-timeframe [structural shift](https://www.luxalgo.com/library/concept/change-of-character/) at the zone, or displacement away from it separates a reclaim from a pause on the way through.

## How traders use it

- As a second-chance entry: traders who missed the original block's first test use the reclaim as a later opportunity in the same direction, typically with reduced size to reflect the zone's age.
- As a zone-management policy: rather than deleting every touched block, traders keep respected zones on the chart and downgrade them by [freshness](https://www.luxalgo.com/library/concept/level-freshness-and-decay/), treating reclaims as lower-probability than first tests.
- As a reversal tell: under the looser definition, a violated bullish block that price reclaims and holds above can mark failed downside continuation, similar in spirit to a reclaimed support level in [role reversal](https://www.luxalgo.com/library/concept/role-reversal/) terms.
- With explicit limits: each additional test consumes resting interest in most order-flow readings, so repeated reclaims of the same zone deserve increasing skepticism, and acceptance through the block at any point retires it.

## Reclaimed order block vs related order-block concepts

- **Breaker block** (https://www.luxalgo.com/library/concept/breaker-block/): A breaker is a failed order block traded in the opposite direction after structure breaks through it. A reclaimed order block is reused in its original direction; the two are opposite conclusions about what a violated or aging zone now means.
- **Mitigation block** (https://www.luxalgo.com/library/concept/mitigation-block/): A mitigation block is defined at formation by a failed swing followed by a structural break. A reclaimed order block is defined by its later history, namely prior use or violation followed by renewed respect.
- **Bullish and bearish order blocks** (https://www.luxalgo.com/library/concept/bullish-bearish-order-block/): The standard order block is strongest fresh and untested. The reclaimed variant explicitly trades an older zone, accepting lower expected reliability in exchange for a second opportunity at a proven level.

## FAQ

### Is a reclaimed order block as strong as a fresh one?

Most practitioners treat it as weaker. First tests are generally weighted highest in order-block frameworks, and each reuse argues for smaller size and stricter confirmation.

### How much violation can a block survive and still be reclaimed?

There is no fixed rule. Wicks through the zone are commonly tolerated; sustained closes beyond it, especially with acceptance on the timeframe that defined the block, lead most traders to retire the zone or reconsider it as a potential breaker.

### Is the reclaimed order block an official ICT concept?

The term circulates in Inner Circle Trader (ICT) and Smart Money Concepts material, but definitions differ between educators, ranging from reuse of a previously respected zone to recovery of a violated one. Check which meaning a given source intends.

### How is this different from ordinary support becoming support again?

Mechanically it is close. The order-block framing adds specific zone construction from the originating candle and an order-flow narrative about unfilled institutional interest, but the trade expression, buying a previously defended area, is similar.

## Implementations in the Library

- Reclaimed Order Block (LuxAlgo): https://www.luxalgo.com/library/indicator/reclaimed-order-block/

## Related concepts

- Bullish/bearish Order Block: https://www.luxalgo.com/library/concept/bullish-bearish-order-block/
- Breaker Block: https://www.luxalgo.com/library/concept/breaker-block/
- Order Block Anatomy & Refinement: https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/
- Propulsion Block: https://www.luxalgo.com/library/concept/propulsion-block/
- Rejection Block: https://www.luxalgo.com/library/concept/rejection-block/
- Mitigation Block: https://www.luxalgo.com/library/concept/mitigation-block/

---

Source: https://www.luxalgo.com/library/concept/reclaimed-order-block/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/