# Churn

A Volume & Order Flow concept (Volume behavior) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is churn?

Churn is heavy trading volume that produces little or no price progress: the market works hard and goes nowhere. On a chart it appears as one or more bars with volume well above the recent norm but narrow range, or as a sequence of sessions with elevated turnover trapped inside a tight band. The word captures the image of water being churned, lots of agitation, no displacement.

Churn exists because two-sided conviction can be as heavy as one-sided conviction. When a large seller distributes into eager buying, or a large buyer accumulates into willing selling, enormous volume can transact with the two sides nearly balanced, so price barely moves. This is the bar-level expression of the [effort vs result](https://www.luxalgo.com/library/concept/effort-vs-result/) principle: effort (volume) without result (range) tells you something opposed the move. Whether that opposition is bullish accumulation or bearish distribution depends on where the churn happens, after an extended rally, high-volume stagnation is classically read as distribution, while the same print after a long decline leans toward accumulation.

Traders care because churn frequently precedes transitions. A trend that begins churning is meeting supply or demand it cannot digest, which is often the first warning before momentum fades, and churn at fresh highs is a well-known caution flag in momentum-stock methodologies. The limits deserve equal weight: churn also occurs at routine events like index rebalances, options expirations, and earnings, where the volume is mechanical rather than informative, and consolidation on high volume sometimes resolves in the trend direction anyway.

## How to identify churn on a chart

The read has two ingredients, unusual effort and missing result, and both need a baseline to be judged honestly.

1. Confirm the volume is genuinely elevated using [relative volume](https://www.luxalgo.com/library/concept/relative-volume/) or a comparison to the recent average, not eyeballing, since raw volume varies by session and instrument.
2. Confirm the range is genuinely small for that volume: the bar or sequence should show noticeably less price travel than similar-volume bars usually produce.
3. Locate it: churn after an extended advance, near prior highs, or into a known supply zone carries the classic distribution warning; churn after a decline leans accumulative.
4. Check the close: churned bars closing off their highs after an up-move add weight to the supply interpretation.
5. Rule out mechanical causes such as rebalance days, expiration, and post-earnings sessions before assigning meaning to the volume.

## How traders use it

- Trend-health monitoring: position traders treat the appearance of churn after a long advance as a cue to tighten stops or take partial profits, since heavy volume without progress suggests supply is being met.
- Breakout skepticism: a breakout attempt that immediately churns, printing big volume while hovering at the level, is read as absorbed and becomes a candidate for failure rather than continuation.
- Accumulation spotting: repeated high-volume, narrow-range sessions inside a base after a decline suggest a patient buyer, one of the constructive signatures traders look for before a markup phase.
- Distinguishing rest from distribution: comparing churn against ordinary low-volume consolidation helps separate a trend that is pausing from one that is being sold into.
- Respecting ambiguity: churn identifies opposition but not the winner, so most practitioners wait for the resolution, a directional break with expanding range, before committing.

## Churn vs related volume reads

- **Absorption & exhaustion** (https://www.luxalgo.com/library/concept/absorption-and-exhaustion/): Absorption is churn examined through order flow, with a defender at a specific level soaking aggression. Churn is the broader chart-level observation of effort without result, with or without order-flow detail.
- **Volume dry-up** (https://www.luxalgo.com/library/concept/volume-dry-up/): Volume dry-up is the opposite print: participation disappearing, often constructively inside a base. Churn is participation surging while price stalls.
- **Stopping volume** (https://www.luxalgo.com/library/concept/stopping-volume/): Stopping volume is a single climactic high-volume bar halting a decline. Churn is usually a more prolonged, less dramatic grind of heavy volume with no progress in either direction.

## FAQ

### Is churn bullish or bearish?

Neither by itself. It signals that heavy two-sided business is being done. Context assigns the bias: after a long rally it is commonly read as distribution, after a decline as accumulation, and the eventual break provides the verdict.

### How much volume counts as churn?

There is no fixed threshold. The practical test is volume meaningfully above the recent average, often 1.5x to 2x or more, combined with a range clearly smaller than such volume normally produces.

### How is churn different from ordinary consolidation?

Ordinary consolidation happens on quiet, shrinking volume as participants wait. Churn is loud consolidation: turnover stays heavy, meaning size is actively changing hands inside the range.

### Does churn work as a timing signal?

Poorly. It can persist for many bars before resolving, and it says nothing about direction. It is best used as a warning and preparation tool, with entries triggered by the actual resolution.

## Implementations in the Library

- Churn (LuxAlgo): https://www.luxalgo.com/library/indicator/churn/

## Related concepts

- Relative Volume: https://www.luxalgo.com/library/concept/relative-volume/
- Volume Spike: https://www.luxalgo.com/library/concept/volume-spike/
- Volume at Breakout: https://www.luxalgo.com/library/concept/volume-at-breakout/
- Volume Dry-up: https://www.luxalgo.com/library/concept/volume-dry-up/
- Volume Oscillator: https://www.luxalgo.com/library/concept/volume-oscillator/
- PVO: https://www.luxalgo.com/library/concept/pvo/
- Up/down Volume Ratio: https://www.luxalgo.com/library/concept/up-down-volume-ratio/
- Pocket Pivot: https://www.luxalgo.com/library/concept/pocket-pivot/
- Volume Divergence: https://www.luxalgo.com/library/concept/volume-divergence/
- Bill Williams Market Facilitation Index: https://www.luxalgo.com/library/concept/bill-williams-market-facilitation-index/

---

Source: https://www.luxalgo.com/library/concept/churn/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/