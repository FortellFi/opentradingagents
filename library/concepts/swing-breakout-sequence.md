# Swing Breakout Sequence

Also known as: SBS.
A Market Structure concept (Structure events) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Swing Breakout Sequence (SBS)?

The Swing Breakout Sequence (SBS) is a five-point setup built around a swing zone, the range between a swing high and the swing low after it. Price breaks out of the zone twice and falls back inside both times, the second pullback reaching deeper into the liquidity left by the first, and a reversal structure there anticipates a third, decisive break in the original direction.

The logic is trapped positioning. In the bullish case, buyers of the first two breakouts are under water by point 4, and the pullback beneath point 2 runs their stops, a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) inside the zone. Once that liquidity is taken and a [double bottom](https://www.luxalgo.com/library/concept/double-top-bottom/) holds, a [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) beyond point 3 confirms the third attempt.

SBS is a niche retail model from Smart Money Concepts-adjacent communities with no canonical source, and community scripts define it with five or six points that differ in detail. Clean sequences are far easier to spot in hindsight than live, and the third break is a scenario, not an obligation.

## How to identify a Swing Breakout Sequence

The bullish sequence is described; mirror it for a bearish SBS.

1. Define the swing zone from a confirmed swing high and the swing low after it.
2. Point 1 breaks above the zone; point 2 pulls back inside it.
3. Point 3 makes a higher high beyond point 1 and also fails, pulling back into the zone.
4. Point 4 reaches deeper, ideally below point 2, sweeping the stops of the breakout buyers.
5. Point 5, an equal low or similar reversal at point 4, completes the setup; invalidation sits below point 4.

## How traders use it

- As a scalping entry: positions are taken at point 5 with the stop beyond point 4, targeting the zone high and then a break through point 3.
- In tooling: LuxAlgo's Swing Breakout Sequence detects the zone and all five points from swing and internal pivots, boxes and labels them, and can require point 4 beyond point 2 and an equal high or low at point 5 within an ATR-scaled threshold.

## Swing Breakout Sequence vs related structure

- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): A false breakout is a single failed break. SBS strings two of them together inside one zone and trades the third attempt rather than the failure.
- **Liquidity Sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): The sweep is one step of the sequence, point 4 running the liquidity under point 2. SBS is the whole campaign around it.
- **Breakout-pullback-continuation** (https://www.luxalgo.com/library/concept/breakout-pullback-continuation/): Break, retest, continue in one pass. SBS expects the first two breaks to fail back into the zone before the continuation comes.

## FAQ

### What does SBS mean in trading?

In price-action communities it usually means Swing Breakout Sequence. Some scripts use the same initials for six-step variants, so the exact point definitions depend on the source.

### Is the Swing Breakout Sequence a reversal or a continuation pattern?

Continuation in intent: it expects the third breakout in the same direction as the first two. The entry itself reverses the point 4 pullback, which is why the stop sits beyond point 4.

### How reliable is the Swing Breakout Sequence?

There is no published study of it. It is a strict multi-step pattern, so samples are small, and the third break can fail like the first two; backtest it on your own market.

## Implementations in the Library

- Swing Breakout Sequence (LuxAlgo): https://www.luxalgo.com/library/indicator/swing-breakout-sequence/

## Related concepts

- Break of Structure: https://www.luxalgo.com/library/concept/break-of-structure/
- Change of Character: https://www.luxalgo.com/library/concept/change-of-character/
- Swing Failure Pattern: https://www.luxalgo.com/library/concept/swing-failure-pattern/
- Internal vs External Structure: https://www.luxalgo.com/library/concept/internal-vs-external-structure/
- Strong vs Weak Swings: https://www.luxalgo.com/library/concept/strong-vs-weak-swings/
- Structure Invalidation: https://www.luxalgo.com/library/concept/structure-invalidation/
- Impulse Leg: https://www.luxalgo.com/library/concept/impulse-leg/
- Corrective Leg: https://www.luxalgo.com/library/concept/corrective-leg/
- Expansion → Retracement → Consolidation Cycle: https://www.luxalgo.com/library/concept/expansion-retracement-consolidation-cycle/
- Measured Move: https://www.luxalgo.com/library/concept/measured-move/

---

Source: https://www.luxalgo.com/library/concept/swing-breakout-sequence/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/