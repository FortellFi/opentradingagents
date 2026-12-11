# BAMM

Also known as: Bat Action Magnet Move.
A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is BAMM?

BAMM, the Bat Action Magnet Move, is a harmonic-trading term for a specific price behavior inside a developing [Bat®](https://www.luxalgo.com/library/concept/bat/) pattern: once price breaks the B point of the structure, it tends to accelerate toward the 0.886 retracement completion as if drawn to it. The concept reframes the final CD leg of the Bat, instead of passively waiting at D, the harmonic trader treats the violation of B as an actionable event that projects where price is likely headed next.

The idea exists because harmonic patterns are usually traded only at completion, which leaves the often substantial CD leg unexploited. BAMM turns that leg into a trade of its own: the break of B becomes an entry in the direction of D, with the 0.886 level of the XA leg serving as the target rather than the reversal entry. It also sharpens the reversal trade at D, because a market that has just been magnetized through the CD leg arrives at the [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/) with measurable momentum, and the quality of the reaction there says a great deal about whether the completion will hold.

The same logic was later extended to momentum readings in the [RSI BAMM](https://www.luxalgo.com/library/concept/rsi-bamm/) methodology, where an indicator structure substitutes for part of the price structure. The core insight is shared: certain incomplete structures imply a probable destination, and the trip to that destination is tradable information, not just waiting time. As always, magnet is a metaphor for tendency; nothing about the move is assured.

## How to identify a BAMM setup on a chart

The setup is the front half of a Bat plus a trigger, so the measurements come first.

1. Establish a candidate Bat: an XA leg, a B retracement at or under 0.50 of XA, and a C point holding within the AB range.
2. Mark the B level as the trigger line and project the 0.886 retracement of XA as the destination.
3. Watch for price to break decisively through B in the direction of D; that violation is the BAMM event.
4. Treat the move from the break to the 0.886 level as the tradable leg, with the completion zone as the target rather than the entry.
5. At the 0.886 arrival, switch frameworks: the magnet trade is over, and the standard completion-zone reaction assessment begins.

## How traders use it

- As a CD-leg trade: traders short (or buy) the break of B and target the 0.886 completion, capturing the leg that pattern traders normally sit out.
- As advance warning for the reversal trade: a BAMM in progress tells the trader where the reversal zone will be well before price arrives, leaving time to plan entries, stops, and position size.
- As a filter on completion quality: when the CD leg arrives at 0.886 in a fast, extended state, many practitioners demand stronger reaction evidence before taking the reversal, since momentum arrivals overrun zones more often.
- With honest limits: not every B-point break resolves at 0.886; some keep going, which is why the companion Alt Bat completing at a 1.13 extension exists in the harmonic framework, and why the magnet target is traded with stops rather than certainty.

## BAMM vs related concepts

- **Bat** (https://www.luxalgo.com/library/concept/bat/): The Bat is the completed five-point pattern traded at its D point. BAMM is the behavior of the unfinished pattern: the break of B implying travel toward that same D.
- **RSI BAMM** (https://www.luxalgo.com/library/concept/rsi-bamm/): RSI BAMM applies the magnet logic to a momentum indicator, pairing an RSI structure with a price completion. Plain BAMM is defined entirely on price geometry.
- **PRZ execution** (https://www.luxalgo.com/library/concept/prz-execution/): PRZ execution governs what to do once price reaches the completion zone. BAMM covers the leg before arrival; the two hand off to each other at the 0.886 level.

## FAQ

### What does BAMM stand for?

Bat Action Magnet Move, a harmonic-trading term for the tendency of price to accelerate toward the 0.886 completion of a Bat pattern once the B point of the structure is broken.

### Is BAMM an entry signal or a target framework?

Both, depending on the leg. The break of B serves as an entry for the ride toward the 0.886 level, and that same level serves as the target. When price arrives, the framework hands off to the standard completion-zone reversal assessment.

### What invalidates a BAMM trade?

A failure to follow through after the B break, or price reclaiming the B level against the trade. On the destination side, a decisive run through the 0.886 area suggests the Alt Bat scenario completing near a 1.13 extension instead, which changes both target and risk.

### Does the magnet effect always work?

No. Magnet is shorthand for an observed tendency, not a mechanism with a known hit rate; no public statistics settle how often B-point breaks reach 0.886. It is traded like any breakout continuation, with defined risk and acceptance that some attempts fail outright.

## Implementations in the Library

- BAMM (LuxAlgo): https://www.luxalgo.com/library/indicator/bamm/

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

Source: https://www.luxalgo.com/library/concept/bamm/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/