# False Breakout

Also known as: fakeout, failed breakout → range re-entry.
A Market Structure concept (Range anatomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a False Breakout?

A false breakout (or fakeout) is a [breakout](https://www.luxalgo.com/library/concept/breakout/) that fails: price pushes through a level the market visibly treats as a boundary, a [trading range](https://www.luxalgo.com/library/concept/trading-range/) extreme, a support or resistance level, or a well-watched trendline, then gives the ground back and closes on the original side. The penetration is real; the follow-through never arrives. Instead of new business being done beyond the level, the move stalls, and the re-entry into the prior area traps those who bought the breakout or sold the breakdown.

The mechanics are order-driven. Stops and breakout entries cluster just beyond obvious levels, so the initial push finds ready fuel; if no genuine imbalance stands behind it, that fuel is quickly spent and the unwind of trapped positions powers the snap back. Definitions vary by strictness: some traders call any poke beyond the level that re-enters a false break, while others require a close beyond followed by a close back inside. The same event carries different names across schools: a stop run or [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) in Smart Money vocabulary, a [spring](https://www.luxalgo.com/library/concept/spring/) or upthrust below or above a Wyckoff range, and a deviation in crypto range slang.

## How to identify a false breakout

A false breakout is only knowable after the failure, so identification is a two-stage watch: first the break, then the give-back.

1. Mark a level the market visibly respects: a range boundary tested more than once, a prior high or low, or a trendline that traders would realistically trade a break of.
2. Watch the break: price trades beyond the level, intrabar or on a close depending on your strictness. At this stage it is simply a breakout attempt and nothing more can be said.
3. Watch for the failure: price cannot hold beyond the level and closes back inside, often within a few bars. The close back inside is the common trigger that reclassifies the break as false.
4. Weigh the context: light volume on the break, heavy volume on the re-entry, or an immediate swift move away from the level all point to trapped breakout traders rather than a pause before a second attempt.

## How traders use it

- As a fade entry: the classic play is to trade the failure back toward the opposite side of the range, with a stop beyond the false-break extreme. Wyckoff springs, Sperandeo's 2B rule, and [turtle soup](https://www.luxalgo.com/library/concept/turtle-soup/) all codify versions of this trade.
- As a filter on breakout systems: requiring confirmation (a retest that holds, a second close beyond, above-average volume) trades a later entry for fewer fakeouts. False breakouts are the failure mode those confirmation rules exist to avoid.
- As information about the range: a failed break of resistance that collapses back implies supply overhead, and a failed breakdown that snaps back implies demand below. Repeated failures on one side feed the accumulation-versus-distribution read of the range.
- As a bias-flip trigger: many range traders treat a false break of one extreme as the cue to target the opposite extreme, since the trapped side's stops now line the path back across the range.

## False Breakout vs related concepts

- **Breakout** (https://www.luxalgo.com/library/concept/breakout/): A breakout is the genuine article: the level breaks and price is accepted beyond it with follow-through. The false breakout is the same event failing, and the two are indistinguishable at the moment of the break; only the hold or the give-back separates them.
- **Liquidity Sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): The Smart Money framing of similar price action, with the emphasis on stops beyond the level being collected rather than on the range failing to break. Sweeps are usually judged on a wick through a swing point; false breakouts cover any level and may spend several bars beyond it before failing.
- **Swing Failure Pattern** (https://www.luxalgo.com/library/concept/swing-failure-pattern/): An SFP is the tighter, more specific event: a poke beyond a prior swing high or low that closes back inside on the same or next candle. A false breakout is the broader category, applying to ranges, trendlines, and pattern boundaries over any number of bars.

## FAQ

### How do you tell a false breakout from a real one?

Not in advance. At the moment of the break the two look identical; the difference only shows in what follows. Common tells that tilt the read: a close back inside the range, weak volume on the break, and immediate rejection rather than a tight pause beyond the level. Confirmation rules (waiting for a retest or a second close) reduce fakeouts but cost entry price.

### Are false breakouts worth trading?

Fading them is a long-standing approach: enter back inside the range with a stop beyond the false-break extreme, targeting the opposite side. The appeal is a well-defined invalidation plus trapped traders fueling the move. It is not a sure thing; a level that produced one false break can still break cleanly on the next attempt.

### Why do false breakouts happen so often?

Because obvious levels concentrate orders. Stops from one side and breakout entries from the other rest just beyond well-watched highs and lows, so any push through finds instant activity. If no real shift in supply or demand stands behind the push, those orders are absorbed and the market falls back in. Some describe this as deliberate stop hunting; crowded order placement alone is enough to produce it.

## Implementations in the Library

- False Breakout (LuxAlgo): https://www.luxalgo.com/library/indicator/false-breakout/

## Related concepts

- Trading Range: https://www.luxalgo.com/library/concept/trading-range/
- Breakout-pullback-continuation: https://www.luxalgo.com/library/concept/breakout-pullback-continuation/
- Accumulation vs Distribution Ranges: https://www.luxalgo.com/library/concept/accumulation-vs-distribution-ranges/
- Re-accumulation: https://www.luxalgo.com/library/concept/re-accumulation/
- Re-distribution: https://www.luxalgo.com/library/concept/re-distribution/
- Parabolic Phase: https://www.luxalgo.com/library/concept/parabolic-phase/
- Deviation Above/below Range: https://www.luxalgo.com/library/concept/deviation-above-below-range/

---

Source: https://www.luxalgo.com/library/concept/false-breakout/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/