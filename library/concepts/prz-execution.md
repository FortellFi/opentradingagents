# PRZ Execution

Also known as: terminal price bars, type I vs type II reversals.
A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is PRZ execution?

PRZ execution is the trade-management layer of harmonic trading: the set of techniques, largely codified in the published literature, for handling price once it actually enters a [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/). Identifying a [Gartley](https://www.luxalgo.com/library/concept/gartley/) or [Bat®](https://www.luxalgo.com/library/concept/bat/) tells you where to pay attention; PRZ execution answers the harder questions of when to enter, where the pattern is wrong, and how to react to the different ways a zone can be tested.

Two pieces of harmonic-trading vocabulary anchor the topic. The terminal price bar is the bar that tests the full extent of the zone, trading through the range of confluent Fibonacci levels that define it; its character, size, close location, and follow-through carry most of the initial information about whether the completion will hold. The type I versus type II distinction then describes the two common reversal shapes: a type I reversal turns promptly at the zone and runs, while a type II reversal makes an initial reaction, comes back to retest the zone (often more deeply), and only then produces the larger move.

The distinction exists because zone retests are routine, not exceptional. A trader who treats every return to the PRZ as failure gets shaken out of valid type II reversals; a trader who ignores invalidation entirely donates money to every zone that simply breaks. Execution rules, defining acceptable retest depth, requiring reaction evidence, and locating the point beyond which the pattern is void, are what separate the two outcomes.

## How to read a PRZ test as it happens

The zone is drawn in advance; execution is about interpreting the bars that arrive in it.

1. Define the zone before arrival from the pattern's confluent measurements, and mark the level beyond it that would void the pattern entirely.
2. Watch the terminal price bar, the bar that tests the full zone: a rejection close back inside the structure is constructive, while a wide bar closing beyond the zone is the classic warning.
3. If price turns promptly and holds, treat it as a type I reversal and manage the position from the initial extreme.
4. If the first reaction fades and price returns to the zone, assess the retest: a type II reversal typically holds at or near the original extreme before producing the larger move.
5. Abandon the trade on decisive acceptance beyond the invalidation level; a violated zone is information about trend strength, not a reason to widen stops.

## How traders use it

- For entry discipline: rather than placing blind limit orders at D, many practitioners wait for the terminal bar to complete and enter on evidence of rejection, accepting a worse price for a better-qualified trade.
- For stop placement: the invalidation point sits beyond the far edge of the zone, and its distance from entry sets position size; a zone too wide for acceptable risk is a pass, not a bigger stop.
- For managing type II behavior: traders who took the first reaction often reduce size into the initial move and hold a plan for re-entry on a successful retest, since the deeper second test is common.
- For failure harvesting: a cleanly violated PRZ tells you the dominant flow absorbed the reversal attempt, and some practitioners trade the continuation through the zone rather than mourning the failed pattern.
- With honest limits: bar reading in a zone remains judgment; two disciplined traders can grade the same terminal bar differently, and no execution rule converts a losing zone into a winning one.

## PRZ execution vs neighboring concepts

- **Potential reversal zone** (https://www.luxalgo.com/library/concept/potential-reversal-zone/): The PRZ is the object, the confluence of measurements that defines where completion is expected. PRZ execution is the process applied when price gets there: reading the test, entering, and enforcing invalidation.
- **BAMM** (https://www.luxalgo.com/library/concept/bamm/): BAMM covers the leg before the zone, treating the break of B as a signal that price is headed to the completion. Execution takes over at arrival, and a fast BAMM-style arrival usually argues for demanding more reaction evidence.

## FAQ

### What is a terminal price bar?

A harmonic-trading term for the bar that tests the full extent of the potential reversal zone, trading through the range of confluent levels that define it. Its size, close location, and immediate follow-through are read as the first verdict on whether the completion is being accepted or rejected.

### What is the difference between a type I and type II reversal?

A type I reversal turns promptly at the zone and continues without returning. A type II reversal reacts, comes back to retest the zone, and only then delivers the larger move. The distinction matters because retests are common enough that treating them all as failure discards many valid trades.

### Should I place a limit order at the D point?

Approaches differ. Resting orders get the best price but take every zone, including the ones that break. Confirmation-based entry after the terminal bar sacrifices price for evidence. Many practitioners split the difference with partial size at the zone and the remainder after a reaction.

### When is a harmonic pattern actually invalidated?

When price is accepted decisively beyond the zone's far boundary, commonly marked by closes beyond the pattern's limiting level rather than a single wick through it. Defining that point before entry, and honoring it, is most of what PRZ execution adds over pattern spotting.

## Implementations in the Library

- PRZ Execution (LuxAlgo): https://www.luxalgo.com/library/indicator/prz-execution/

## Related concepts

- Harmonic Patterns: https://www.luxalgo.com/library/concept/harmonic-patterns/
- ABCD: https://www.luxalgo.com/library/concept/abcd/
- Three Drives: https://www.luxalgo.com/library/concept/three-drives/
- Gartley: https://www.luxalgo.com/library/concept/gartley/
- Bat: https://www.luxalgo.com/library/concept/bat/
- Butterfly: https://www.luxalgo.com/library/concept/butterfly/
- Shark: https://www.luxalgo.com/library/concept/shark/
- Cypher: https://www.luxalgo.com/library/concept/cypher/
- 5-0: https://www.luxalgo.com/library/concept/5-0/
- Anti-patterns: https://www.luxalgo.com/library/concept/anti-patterns/

Bat®, Crab®, Shark®, AB=CD® and 5-0® are registered trademarks of their owner, used here only to identify the patterns. LuxAlgo's tools are independent implementations and are not affiliated with or endorsed by the trademark owner.

---

Source: https://www.luxalgo.com/library/concept/prz-execution/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/