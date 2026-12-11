# Accumulation vs Distribution Ranges

A Market Structure concept (Range anatomy) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Accumulation vs Distribution Ranges?

In Wyckoff-derived analysis, a sideways range is not neutral ground: it is where large participants build or unload positions while price is contained. An accumulation range forms after a decline and absorbs selling ahead of a markup; a distribution range forms after a rally and feeds inventory to late buyers ahead of a markdown. The labels describe what the [trading range](https://www.luxalgo.com/library/concept/trading-range/) ultimately resolves into, and the analytical task is inferring which process is underway from behavior inside the range, before the resolution makes it obvious.

The framework descends from Richard D. Wyckoff, the early twentieth-century trader and educator who systematized how large operators campaign into and out of positions. In his market cycle, accumulation precedes markup and distribution precedes markdown; the sideways phases do the inventory work between trends. The idea rhymes with the accumulation and distribution phases of [Dow Theory](https://www.luxalgo.com/library/concept/dow-theory/), and much of today's structure vocabulary restates Wyckoff in newer terms.

The classical cues: where the range sits in the larger trend, how price behaves at the edges, and whether effort matches result. A spring, a brief shakeout below support that recovers, argues for accumulation; an upthrust, a failed push above resistance, argues for distribution. Shrinking volume on declines within the range favors the accumulation read, and shrinking volume on rallies favors the distribution read. The honest caveat: both range types look nearly identical for most of their life, and the label is only confirmed by the breakout and its follow-through.

Modern structure traders translate the same evidence into swing terms. Inside a candidate accumulation, breaks below prior [swing lows](https://www.luxalgo.com/library/concept/swing-high-low/) stop following through, a [change of character](https://www.luxalgo.com/library/concept/change-of-character/) prints when a rally finally takes out a meaningful lower high, and the eventual [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) beyond the range boundary marks the shift to markup. Reading a range through both lenses keeps the label anchored to observable events rather than narrative.

## How to identify accumulation and distribution ranges on a chart

The label is a hypothesis assembled from context, edge behavior, and volume, then confirmed or denied by the resolution.

1. Establish context first: a sideways container after a sustained decline is a candidate for accumulation, and one after a sustained rally a candidate for distribution.
2. Draw the boundaries from the first major reaction high and low, expecting later tests to overshoot them rather than respect them to the tick.
3. Grade the edge events: quick recoveries from dips below support (springs) count toward accumulation, failed probes above resistance (upthrusts) toward distribution; both are forms of [deviation above or below the range](https://www.luxalgo.com/library/concept/deviation-above-below-range/).
4. Compare volume on rallies against volume on declines inside the range to see which side works harder for less result.
5. Treat the breakout as the verdict: expansion with follow-through validates the hypothesis, while a [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) that collapses back inside argues the range needs relabeling.

## How traders use it

- To set directional expectations for a range: evidence (position in the prior trend, springs versus upthrusts, volume on tests) is tallied toward an accumulation or distribution hypothesis, which then determines whether upside or downside breakouts are trusted.
- To trade range events rather than the middle: springs, upthrusts, and secondary tests near the edges offer defined-risk entries in the direction the range is presumed to resolve; these events overlap heavily with the [swing failure pattern](https://www.luxalgo.com/library/concept/swing-failure-pattern/).
- To stay falsifiable: if a presumed accumulation range breaks down with expansion and holds below support, the hypothesis was wrong; classification remains provisional until markup or markdown is clearly underway.
- To keep timeframes honest: [fractal nesting](https://www.luxalgo.com/library/concept/fractal-nesting/) means a range on one timeframe is a pause inside a trend on the next one up, so [multi-timeframe structure alignment](https://www.luxalgo.com/library/concept/multi-timeframe-structure-alignment/) decides whether the base case is accumulation, distribution, or continuation.
- To classify mid-trend pauses: ranges that form within an established trend and resolve with it are labeled re-accumulation or re-distribution, framing them as continuation structures rather than reversal attempts.

## Accumulation/distribution ranges vs related concepts

- **Trading Range** (https://www.luxalgo.com/library/concept/trading-range/): The neutral container: sideways price between support and resistance, with no claim about intent. Accumulation versus distribution adds the directional hypothesis about who is absorbing inventory inside that container and which way it should resolve.
- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): Any break of a boundary that fails and returns inside. Springs and upthrusts are false breakouts read for intent: their location, recovery speed, and volume become evidence about which side is absorbing.
- **Change of Character** (https://www.luxalgo.com/library/concept/change-of-character/): A swing-level signal that the prevailing rhythm has flipped, such as the first strong break of a lower high after a decline. Inside a suspected range, it often supplies the earliest structural evidence for one label over the other.

## FAQ

### Can you tell accumulation from distribution before the breakout?

Not reliably. The classical cues shift the odds: springs, drying volume on declines, and strong secondary tests favor accumulation, while upthrusts and weak rallies favor distribution. But ranges regularly mimic one schematic and resolve the other way, so Wyckoff-style analysts treat the read as a working hypothesis with a defined invalidation, not a prediction the range must honor.

### Is an accumulation range the same as a Wyckoff accumulation schematic?

The schematic is the detailed map of the range: named events (preliminary support, selling climax, secondary tests, spring, sign of strength) laid out phase by phase. 'Accumulation range' is the umbrella judgment that a range is being bought. A range can earn the accumulation label while matching the textbook schematic only loosely.

### What are springs and upthrusts?

A spring is a brief push below range support that quickly reverses back inside, trapping breakout sellers; an upthrust is the mirror above resistance, trapping breakout buyers. Wyckoff-style readers treat them as tests of supply and demand in which the failure of the break is the information.

### What are re-accumulation and re-distribution?

Ranges that form inside an established trend rather than at its ends: re-accumulation pauses an uptrend and resolves higher, while re-distribution does the same within a downtrend. The distinction matters because a mid-trend range is not automatically a reversal attempt.

### Is this the same as the Accumulation/Distribution Line indicator?

No. The Accumulation/Distribution Line is a volume indicator that grades each bar by where it closes within its range; it exists on any chart and implies no range at all. Accumulation and distribution ranges are market regimes, judgments about what a sideways structure is accomplishing. The shared vocabulary is the only overlap.

### How does this relate to the ICT power-of-three idea?

The accumulation-manipulation-distribution template compresses similar logic into a single session or leg: build positions, run a manipulation against the true direction, then deliver the move. Wyckoff-style accumulation and distribution are longer-lived range regimes, mapped event by event rather than a one-cycle delivery pattern.

## Implementations in the Library

- Accumulation vs Distribution Ranges (LuxAlgo): https://www.luxalgo.com/library/indicator/accumulation-vs-distribution-ranges/
- Higher Timeframe Stochastic Buckets (LuxAlgo): https://www.luxalgo.com/library/indicator/higher-timeframe-stochastic-buckets/

## Related concepts

- Trading Range: https://www.luxalgo.com/library/concept/trading-range/
- False Breakout: https://www.luxalgo.com/library/concept/false-breakout/
- Breakout-pullback-continuation: https://www.luxalgo.com/library/concept/breakout-pullback-continuation/
- Re-accumulation: https://www.luxalgo.com/library/concept/re-accumulation/
- Re-distribution: https://www.luxalgo.com/library/concept/re-distribution/
- Parabolic Phase: https://www.luxalgo.com/library/concept/parabolic-phase/
- Deviation Above/below Range: https://www.luxalgo.com/library/concept/deviation-above-below-range/

---

Source: https://www.luxalgo.com/library/concept/accumulation-vs-distribution-ranges/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/