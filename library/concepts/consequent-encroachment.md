# Consequent Encroachment

Also known as: CE, FVG midpoint.
A Smart Money Concepts / ICT concept (Imbalance taxonomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Consequent Encroachment?

Consequent encroachment (usually just CE) is the midpoint of a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/): the 50% line between the gap's boundaries. ICT vocabulary applies the same term to the midpoint of a candle wick, which the methodology reads as a small single-candle inefficiency of its own. In both cases CE turns a zone into something more precise: an exact middle against which reactions can be judged.

The midpoint matters because it splits the imbalance into its own [premium and discount](https://www.luxalgo.com/library/concept/premium-and-discount/) halves; a return that reaches CE has rebalanced half the inefficiency. Many FVG playbooks anchor rules to that line: entries at it, invalidation through it, respected-versus-disrespected reads around it. Reaction at CE is a tendency the methodology claims and builds on, not a guarantee: plenty of gaps trade straight through their midpoint without pausing.

The midpoint discipline runs through the whole ICT inventory, not just three-candle gaps. [Opening gaps](https://www.luxalgo.com/library/concept/opening-gap/), daily and weekly, are marked with high, low, and CE, and the midpoint read decides whether the halt's repricing is being defended or unwound; prominent wicks get the same treatment on the argument that a wick is a one-candle auction the market may only half-revisit; and the [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) has its own analogous line, the mean threshold, the 50% level of the block's range. Across all of them the logic is identical: the middle is where a probe becomes a violation.

In practice CE converts vague zone-touch trading into gradeable events. A return that rejects at or before the midpoint leaves the gap respected and its bias intact; closes through CE downgrade the gap and shift expectation toward a full fill, the reading collected under [FVG behavior rules](https://www.luxalgo.com/library/concept/fvg-behavior-rules/). Alert tooling like twingall's FVGs & CEs study automates the marking so the levels exist before price arrives. The honest footing: the 50% convention is internal to the methodology, with no independent statistics behind it, so its value is the precision it adds to planning, entries, stops and invalidation defined to the tick rather than to a feeling.

## How to identify consequent encroachment

CE is one measurement applied consistently across gaps, wicks, and halts.

1. Mark the imbalance's boundaries: the two edges of the fair value gap, the wick's extremes, or the opening gap's close and open prints.
2. Compute the exact midpoint; that line is the CE, and precision matters because rules key off it to the tick.
3. Judge reactions against it: rejection at or before CE reads as the imbalance respected, closes through it as weakened.
4. Apply the same line to wicks worth trading: the wick's half-way point serves as reaction level or partial-fill target.
5. Carry the discipline to session and weekly opening gaps, where the midpoint decides whether the halt's repricing is holding or being unwound.

## How it's calculated

The 50% midpoint of a fair value gap, the reference level ICT methodology uses to judge partial fills of the imbalance.

```
1. Scan three consecutive candles for a fair value gap: bullish when L_3 > H_1, bearish when H_3 < L_1.
2. Mark the gap boundaries: a bullish gap spans lower = H_1 up to upper = L_3; a bearish gap spans lower = H_3 up to upper = L_1.
3. Compute the midpoint: CE = (upper + lower) / 2.
4. Plot CE as a horizontal level across the gap's lifespan: a touch of CE is a partial fill, and trading through the far boundary is a full fill.

  H_1, L_1: high and low of the first candle of the three candle window
  H_3, L_3: high and low of the third candle
  upper, lower: top and bottom boundaries of the fair value gap
  CE: consequent encroachment, the gap's 50% level
```

The middle candle is the displacement candle; the gap exists because its move left the first and third candle ranges non-overlapping.

ICT applies the same 50% rule to wicks and other single price voids, calling that midpoint consequent encroachment as well.

In practice, a reaction at CE without a full fill is read as the gap holding, while acceptance beyond the far edge completes the fill.

## How traders use it

- As an entry refinement inside a gap, rather than bidding the near edge, wait for price to reach CE and reject there. The trade-off is explicit: tighter entries and smaller stops on the fills you get, in exchange for missing the gaps that turn before the midpoint.
- As a validity line: a common rule-set treats a gap as respected while closes hold on the near side of CE, and as weakened once price closes through it, shifting expectation toward a full fill; [FVG behavior rules](https://www.luxalgo.com/library/concept/fvg-behavior-rules/) collects these conventions.
- As a wick-based level: the midpoint of a prominent wick is watched the same way, as a reaction level or partial-fill target, on the reading that a long wick is an inefficiency the market may only half-revisit.
- On opening gaps: the CE of a daily or weekly halt gap serves as its decision line, with acceptance through the midpoint arguing the weekend or overnight repricing is being fully unwound.
- With session timing: CE tests that occur inside active [killzones](https://www.luxalgo.com/library/concept/killzones/) are trusted more than drifts through the level in dead hours, since the respect-or-violate verdict needs real participation behind it.

## Consequent encroachment vs related precision tools

- **Fair Value Gap** (https://www.luxalgo.com/library/concept/fair-value-gap/): The gap is the zone; CE is the line that gives the zone a verdict point. Without the midpoint, a gap touch is one ambiguous event; with it, the same touch splits into respected, half-filled, or violated, each carrying its own follow-on rule.
- **Optimal Trade Entry** (https://www.luxalgo.com/library/concept/optimal-trade-entry/): OTE refines entries with a fib zone measured on a whole displacement leg; CE refines them with the exact middle of a single imbalance. Both answer where inside the pullback, from different anchors, and they frequently overlap at the same handful of prices.
- **Standard-deviation Projections** (https://www.luxalgo.com/library/concept/standard-deviation-projections/): Projections extend a measured swing outward to estimate where a move is headed; CE divides an existing imbalance inward to judge how a retracement behaves. One extrapolates targets, the other grades reactions.

## FAQ

### Is consequent encroachment just the 50% level of a fair value gap?

Yes. Consequent encroachment is ICT's name for the exact midpoint of a fair value gap, and the same term is applied to the midpoint of a candle wick, which the methodology treats as a small imbalance in its own right. Using "CE" rather than "the fifty" keeps the vocabulary consistent across gaps, wicks, and the rules built on them.

### Does a fair value gap have to fill to consequent encroachment?

No. Some gaps reject at their edge without reaching the midpoint, some trade to CE and hold there, and others fill completely, or are never revisited at all. Many models treat a touch of CE as sufficient rebalance for the gap to stay usable, but that is a convention inside the methodology. Plan around fills as scenarios, not certainties.

### Why the midpoint rather than some other fraction?

The 50% line is where the imbalance is half-rebalanced, which gives it a natural reading: beyond it, more of the gap has traded than remains, so the near side's claim on those prices weakens. It also splits the gap into premium and discount halves, mirroring the way the methodology divides larger ranges. The convention is internally consistent rather than statistically derived, which is exactly how it should be treated.

### What is the mean threshold of an order block?

The order-block counterpart of CE: the 50% level of the block's range. The same grammar applies, entries refined to the midpoint, blocks read as respected while price rejects at or before it, weakened once closes push through. The two names persist because the structures differ, a gap is defined by absence of trade and a block by the candles before displacement, but the midpoint logic is one idea.

### Should stops go at CE or at the gap's far edge?

It defines two different trades. Stops just past CE express the strict-respect model, half the gap is all the probing the thesis tolerates, and produce smaller losses with more stop-outs. Stops beyond the far edge express the full-gap model, tolerating a complete fill before invalidation, with the opposite profile. What matters is matching the stop to the read: entering at CE while stopping past the far edge mixes two models into neither.

### Do wick midpoints really act as levels?

Within the methodology, a long wick is read as a fast single-candle auction whose midpoint the market may revisit only partially, so the wick CE is marked as a reaction candidate. Honest framing: this is a convention with anecdotal support and no published statistics, its practical value being that it nominates precise, pre-defined prices in territory where a trader would otherwise improvise. Grade it by live reactions, like any level.

## Implementations in the Library

- Consequent Encroachment (LuxAlgo): https://www.luxalgo.com/library/indicator/consequent-encroachment/

## Related concepts

- Fair Value Gap: https://www.luxalgo.com/library/concept/fair-value-gap/
- FVG Behavior Rules: https://www.luxalgo.com/library/concept/fvg-behavior-rules/
- Inversion FVG: https://www.luxalgo.com/library/concept/inversion-fvg/
- Immediate Rebalance: https://www.luxalgo.com/library/concept/immediate-rebalance/
- Balanced Price Range: https://www.luxalgo.com/library/concept/balanced-price-range/
- Implied FVG: https://www.luxalgo.com/library/concept/implied-fvg/
- Volume Imbalance: https://www.luxalgo.com/library/concept/volume-imbalance/
- Opening Gap: https://www.luxalgo.com/library/concept/opening-gap/
- New Day Opening Gap: https://www.luxalgo.com/library/concept/new-day-opening-gap/
- New Week Opening Gap: https://www.luxalgo.com/library/concept/new-week-opening-gap/

---

Source: https://www.luxalgo.com/library/concept/consequent-encroachment/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/