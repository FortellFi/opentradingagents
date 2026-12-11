# Shark

A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Shark?

The Shark® is a five-point harmonic pattern introduced in 2011, and it breaks the naming convention of its siblings: its pivots are labeled 0, X, A, B, C rather than X, A, B, C, D, because the structure completes at C rather than at a D point. After an initial 0X leg and an XA reaction, the AB leg fails to hold the prior pivot and extends to between 1.13 and 1.618 of XA. The final BC leg then drives beyond the origin of the move, completing between the 0.886 retracement and the 1.13 extension of the 0X leg, commonly confluent with a 1.618 to 2.24 extension of the AB swing.

What makes the Shark distinct among [harmonic patterns](https://www.luxalgo.com/library/concept/harmonic-patterns/) is that its middle section is a failed structure: the extension of AB beyond X looks like a breakout or a run of the prior extreme, and the pattern treats that overextension as the setup rather than the signal. The completion zone between 0.886 and 1.13 of 0X is wider than the single-ratio completions of the [Gartley](https://www.luxalgo.com/library/concept/gartley/) or [Bat®](https://www.luxalgo.com/library/concept/bat/), so the usual treatment leans on active management, taking profit quickly rather than holding for a full reversal.

The Shark also has a defined afterlife: in the harmonic framework a completed Shark frequently becomes the first section of a [5-0®](https://www.luxalgo.com/library/concept/5-0/) pattern, with the reaction off the Shark's completion forming the 50 percent retracement leg that defines the 5-0. Traders who track one therefore often keep the other on the chart.

## How to identify a Shark pattern on a chart

Like every harmonic structure, the Shark is measured with a Fibonacci tool rather than recognized by shape alone.

1. Anchor 0 and X at a clear swing and mark the XA reaction; these two legs are the baseline for every later ratio.
2. Check the B point: the move from A must extend beyond X, landing between 1.13 and 1.618 of the XA leg. A B that holds inside X belongs to the retracement family instead.
3. Project the completion at C two ways: the 0.886 retracement to 1.13 extension of the 0X leg, and the 1.618 to 2.24 extension of AB. Overlap between the two defines the [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/).
4. Watch behavior in the zone rather than resting blind orders across it; the 0.886 to 1.13 band is wide, and the usual treatment emphasizes reaction, not location alone.
5. Treat sustained trade beyond the 1.13 extension of 0X as invalidation, and reassess the move as a continuation rather than a late completion.

## How traders use it

- As a countertrend entry against an overextended push: traders project the 0.886 to 1.13 zone in advance, wait for price to trade into it, and demand rejection before positioning back toward the origin of the move.
- With fast profit-taking: because the completion zone is wide and the pattern often precedes further ranging, common practice takes partial profits at the 0.382 to 0.618 retracement of the final leg rather than holding for a full reversal.
- As a 5-0 precursor: a completed Shark that reacts about 50 percent of its BC leg sets up the [5-0](https://www.luxalgo.com/library/concept/5-0/), so some traders manage the first trade with the second structure already mapped.
- As a failed-breakout frame: the AB extension beyond X resembles a stop run of the prior extreme, so Shark completions are sometimes paired with sweep or failed-breakout logic for confirmation. No completion is a certainty; strong trends run straight through the zone.

## Shark vs neighboring harmonic patterns

- **Crab®** (https://www.luxalgo.com/library/concept/crab/): Both complete on a deep extension, but the Crab is a standard XABCD structure finishing at a 1.618 extension of XA, while the Shark uses 0XABC labeling, requires the AB leg to extend beyond X, and completes against the 0X leg at 0.886 to 1.13.
- **Cypher** (https://www.luxalgo.com/library/concept/cypher/): The Cypher also features a C point extending beyond A, but it completes at a 0.786 retracement of the XC swing and keeps XABCD labeling; the Shark completes against the 0X leg, while the Cypher is credited to Darren Oglesbee.
- **5-0** (https://www.luxalgo.com/library/concept/5-0/): The 5-0 begins where the Shark ends: its defining feature is a 50 percent retracement of the final Shark-like leg, so the two are often analyzed as one sequence rather than competing labels.

## FAQ

### When was the Shark harmonic pattern introduced?

The Shark was introduced in 2011, one of the later additions to the harmonic canon. A completed Shark often sets up the 5-0 pattern, which was published earlier.

### What ratios define a Shark pattern?

The AB leg extends 1.13 to 1.618 of XA beyond the X pivot, and the completion at C lands between the 0.886 retracement and 1.13 extension of the 0X leg, typically confluent with a 1.618 to 2.24 extension of AB.

### How is the Shark different from other harmonic patterns?

It uses 0XABC labeling instead of XABCD, completes at its C point, and requires the middle leg to break the prior pivot rather than hold it. The completion zone is also a band rather than a single ratio, which pushes management toward quicker profit-taking.

### Is the Shark pattern reliable?

No rigorous public statistics settle the question, and the wide 0.886 to 1.13 completion band cuts both ways: it catches more turns but with looser location. The honest use is defined-risk reaction trading in the zone, not prediction.

### What happens after a Shark pattern completes?

In the harmonic framework the reaction off a Shark completion frequently forms the first leg of a 5-0 pattern, retracing about 50 percent of the final Shark leg. Many traders map both structures together for that reason.

## Implementations in the Library

- Overextension Reversal Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/shark/

## Related concepts

- Harmonic Patterns: https://www.luxalgo.com/library/concept/harmonic-patterns/
- ABCD: https://www.luxalgo.com/library/concept/abcd/
- Three Drives: https://www.luxalgo.com/library/concept/three-drives/
- Gartley: https://www.luxalgo.com/library/concept/gartley/
- Bat: https://www.luxalgo.com/library/concept/bat/
- Butterfly: https://www.luxalgo.com/library/concept/butterfly/
- Cypher: https://www.luxalgo.com/library/concept/cypher/
- 5-0: https://www.luxalgo.com/library/concept/5-0/
- Anti-patterns: https://www.luxalgo.com/library/concept/anti-patterns/
- Exotic Harmonics: https://www.luxalgo.com/library/concept/exotic-harmonics/

Bat®, Crab®, Shark®, AB=CD® and 5-0® are registered trademarks of their owner, used here only to identify the patterns. LuxAlgo's tools are independent implementations and are not affiliated with or endorsed by the trademark owner.

---

Source: https://www.luxalgo.com/library/concept/shark/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/