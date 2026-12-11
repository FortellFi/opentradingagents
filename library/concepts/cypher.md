# Cypher

A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Cypher?

The Cypher is a five-point XABCD pattern attributed to Darren Oglesbee, and it breaks the mold of the Gartley-descended [harmonic patterns](https://www.luxalgo.com/library/concept/harmonic-patterns/) in one structural way: its C point extends beyond A. After the initial XA leg, B retraces 0.382 to 0.618 of XA, but instead of C holding inside the AB range, price pushes past the A extreme to a 1.272 to 1.414 extension of XA. The D completion is then measured from the full XC swing, landing at its 0.786 retracement.

That anchoring difference matters more than it first appears. Classic patterns key their completion off the XA leg; the Cypher keys off XC, the entire expanded swing. The practical effect is that the Cypher describes a market making a higher high (or lower low) at C that fails to hold, with the 0.786 pullback of the whole advance offering the entry back in the C direction. In common usage the Cypher is traded as a continuation-leaning pattern: the expectation is a resumption toward the C extreme rather than a full reversal of the structure.

The Cypher emerged from the online harmonic trading community rather than the published harmonic-trading books, and ratio tables vary slightly across platforms, particularly on the allowed B range. What implementations agree on is the skeleton: B inside XA, C beyond A at 1.272 to 1.414 of XA, and D at 0.786 of XC defining the [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/).

## How to identify a Cypher pattern on a chart

The C-beyond-A geometry is the visual tell; the XC-based measurement is the part most often done wrong.

1. Mark the XA impulse and confirm B retraces into the 0.382 to 0.618 range of XA; a deeper B disqualifies the pattern in most rule sets.
2. Watch for C to extend past the A extreme, reaching 1.272 to 1.414 of the XA swing; a C that stays inside XA points to Gartley-family patterns instead.
3. Draw the retracement over the full XC swing, from the X origin to the C extreme, and mark the 0.786 level as the D completion.
4. Let price trade into 0.786 of XC and look for reaction in the direction of the C leg; the X level is the natural structural invalidation behind the zone.
5. Grade the setup higher when the 0.786 XC level coincides with other independent references, such as prior structure or a higher-timeframe level.

## How traders use it

- As a failed-breakout entry: the pattern frames a push beyond A that retraces deeply, with the 0.786 XC level used to rejoin the direction of the C leg at defined risk.
- With stops behind X: because D sits at 0.786 of the full swing, the X origin provides a nearby structural stop, keeping risk small relative to targets back toward C.
- With staged targets: common practice takes partial profit at the 0.382 retracement of the CD leg and holds remainder toward the 0.618 retracement or the C extreme.
- With scanner caution: platforms differ on exact Cypher tolerances, so two tools can disagree on the same swings; checking the raw measurements beats trusting the label.
- With honest limits: the pattern's popularity rests on community-reported results rather than published statistics, so it warrants the same defined-risk skepticism as every completion pattern.

## Cypher vs confusable patterns

- **Shark®** (https://www.luxalgo.com/library/concept/shark/): The Shark also sends C beyond A, but completes deep, at 0.886 to 1.13 of an earlier swing, and is usually treated as a precursor to the 5-0®. The Cypher completes shallower, at 0.786 of XC, and leans continuation.
- **Gartley** (https://www.luxalgo.com/library/concept/gartley/): Both use a 0.786 completion, but the Gartley measures it from XA with C held inside the AB range. The Cypher's C exceeds A and its 0.786 is measured from the larger XC swing.
- **Butterfly** (https://www.luxalgo.com/library/concept/butterfly/): The Butterfly's extension happens at D, which completes beyond X after a deep 0.786 B. The Cypher's extension happens at C, while its D stays inside the structure.

## FAQ

### Who created the Cypher pattern?

The Cypher is attributed to Darren Oglesbee and spread through online harmonic trading communities rather than the earlier pattern literature. Because of that lineage, published ratio tolerances vary somewhat between platforms.

### What ratios define a Cypher?

B retraces 0.382 to 0.618 of XA, C extends to 1.272 to 1.414 of XA beyond the A point, and D completes at the 0.786 retracement of the full XC swing. The XC-based measurement of D is the pattern's distinguishing rule.

### How is a Cypher different from a Shark?

Both feature a C point beyond A, but the completions differ: the Cypher finishes at 0.786 of XC, while the Shark finishes deeper, near 0.886 to 1.13 of the relevant prior swing. They also carry different expectations, with the Cypher commonly traded toward the C extreme.

### Is the Cypher pattern reliable?

Claims of high win rates circulate in trading communities, but no rigorous public evidence supports a specific number, and results depend heavily on rule strictness and market. Treat the 0.786 XC zone as location with clear invalidation behind X, not as a probability statement.

## Implementations in the Library

- Cypher (LuxAlgo): https://www.luxalgo.com/library/indicator/cypher/

## Related concepts

- Harmonic Patterns: https://www.luxalgo.com/library/concept/harmonic-patterns/
- ABCD: https://www.luxalgo.com/library/concept/abcd/
- Three Drives: https://www.luxalgo.com/library/concept/three-drives/
- Gartley: https://www.luxalgo.com/library/concept/gartley/
- Bat: https://www.luxalgo.com/library/concept/bat/
- Butterfly: https://www.luxalgo.com/library/concept/butterfly/
- Shark: https://www.luxalgo.com/library/concept/shark/
- 5-0: https://www.luxalgo.com/library/concept/5-0/
- Anti-patterns: https://www.luxalgo.com/library/concept/anti-patterns/
- Exotic Harmonics: https://www.luxalgo.com/library/concept/exotic-harmonics/

Bat®, Crab®, Shark®, AB=CD® and 5-0® are registered trademarks of their owner, used here only to identify the patterns. LuxAlgo's tools are independent implementations and are not affiliated with or endorsed by the trademark owner.

---

Source: https://www.luxalgo.com/library/concept/cypher/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/