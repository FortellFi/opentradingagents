# Gap Rules Interaction

A Time, Sessions & Seasonality concept (Opening range) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Gap Rules Interaction?

Gap rules interaction is the practice of reading an [opening gap](https://www.luxalgo.com/library/concept/opening-gap/) together with the session's opening-range levels and the prior day's reference levels, rather than in isolation. A gap changes the meaning of everything around it: the prior close becomes a magnet or a wall, the prior high or low may already be behind price at the open, and the opening range forms in territory the market never traded the day before. The interaction of these layers, not the gap alone, is what shapes the day's playbook.

The core distinctions are locational. A gap that opens beyond the prior day's entire range starts the session out of balance, and days that hold outside that range tend to trend more often than days that re-enter it. A gap that opens inside the prior range is structurally weaker: the market is still trading in accepted territory, and a fill of the gap back to the prior close is a routine outcome. Where the opening range then forms relative to the gap edge and the prior levels determines whether early trade is confirming the gap or rejecting it.

Traders care because the same gap size can imply opposite trades depending on this context. A gap above the prior high that holds the top of its opening range invites continuation logic, while an identical gap that trades back below the prior high has failed a level and often rotates toward the prior close. The interaction rules turn three separate observations, gap, opening range, and prior-day map, into one coherent read.

## How to Read a Gap Against Its Levels

The read is a sequence of location checks in the first minutes of the session:

1. Before the open, mark the prior day's high, low, and close (or settlement), and note whether the indicated open is inside or outside that range.
2. Classify the gap: outside the prior range entirely, beyond the prior close but inside the range, or negligible relative to recent average daily range.
3. Let the opening range form and note where it sits: an opening range building above a gapped-over prior high is acceptance; one forming back inside the prior range signals the gap is being rejected.
4. Watch the first test of the nearest prior-day level; a clean hold of the prior high after a gap up is the continuation cue, while a failure back through it opens the path toward the unfilled gap and the prior close.
5. Track the gap-fill level (prior close) explicitly; partial fills that hold above the prior close preserve the bullish structure, full fills that keep going negate it.

## How traders use it

- Continuation traders require alignment before joining a [gap-and-go](https://www.luxalgo.com/library/concept/gap-and-go/): gap beyond the prior range, opening range holding its upper half, and no re-entry through the gapped-over level.
- Fade traders take the opposite alignment, treating an open back inside the prior day's range after a gap as the setup for a rotation to the prior close, the standard [gap fill](https://www.luxalgo.com/library/concept/gap-fill/) trade with defined risk at the opening-range extreme.
- The prior close doubles as a management level: gap-up longs are often reduced or exited if price trades below it, since a full fill converts the day's structure from imbalance back to balance.
- An [opening range breakout](https://www.luxalgo.com/library/concept/opening-range-and-orb/) in the gap's direction is generally rated stronger than one against it, though on large gaps much of the move may already be spent, so targets are set conservatively.
- None of these tendencies approaches certainty; base rates for gap continuation versus fill vary by instrument, gap size, and regime, and are worth measuring directly with [prior-period level](https://www.luxalgo.com/library/concept/prior-period-levels/) statistics on your own market.

## Gap Rules Interaction vs Related Concepts

- **Opening Gap** (https://www.luxalgo.com/library/concept/opening-gap/): The opening gap is the raw event: an open away from the prior close. Gap rules interaction is the layer above it, reading that event against the opening range and the prior day's map to choose between continuation and fade logic.
- **Opening Range and ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): Opening-range analysis works on any day. The interaction view adds the gap as context, since an ORB in the direction of an unfilled gap and an ORB back into a gapped-over range are very different trades.
- **Gap Fill** (https://www.luxalgo.com/library/concept/gap-fill/): Gap fill is one outcome path: price returning to the prior close. The interaction rules describe the conditions under which the fill becomes likely, chiefly a failed hold of the gap edge and re-entry into prior value.

## FAQ

### Does a bigger gap mean a stronger trend day?

Not reliably. Very large gaps can exhaust the move at the open, leaving the session to chop or retrace, while moderate gaps beyond the prior range that hold their opening range are the classic trend-day profile. Size matters mostly relative to average daily range.

### Which matters more, the prior close or the prior high/low?

They answer different questions. The prior high or low tells you whether the market opened outside accepted range, which frames trend odds. The prior close is the gap-fill target and the line where the gap's structure is fully negated.

### Do these rules work on 24-hour markets?

Partially. True opening gaps need a session close, so in futures the rules apply best to the regular-hours open against the prior settlement, and in crypto weekend gaps exist mainly in CME products rather than spot.

### How often do opening gaps fill the same day?

It depends heavily on gap size and location. Small gaps inside the prior range fill the same day much more often than large gaps beyond it. Published figures vary widely, so measure the base rate on your instrument before leaning on it.

## Implementations in the Library

- Gap Rules Interaction (LuxAlgo): https://www.luxalgo.com/library/indicator/gap-rules-interaction/

## Related concepts

- Opening Range & ORB: https://www.luxalgo.com/library/concept/opening-range-and-orb/
- Defining Range: https://www.luxalgo.com/library/concept/defining-range/
- ACD Method: https://www.luxalgo.com/library/concept/acd-method/

---

Source: https://www.luxalgo.com/library/concept/gap-rules-interaction/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/