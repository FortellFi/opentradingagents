# Anti-patterns

A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are anti-patterns?

Anti-patterns are mirrored-ratio counterparts of the classic XABCD [harmonic patterns](https://www.luxalgo.com/library/concept/harmonic-patterns/): the anti-Gartley, anti-Bat, anti-Butterfly, anti-Crab, and anti-Cypher. Each is built by taking the parent pattern's defining ratios and replacing them with their reciprocals, so a retracement in the original becomes the corresponding extension in the anti version and vice versa. Where a [Gartley](https://www.luxalgo.com/library/concept/gartley/) completes at a 0.786 retracement of XA, the anti-Gartley completes near the reciprocal 1.272 extension; where a [Bat®](https://www.luxalgo.com/library/concept/bat/) finishes at 0.886, the anti-Bat looks toward roughly 1.128.

The intuition is directional. A classic Gartley is a deep pullback that resolves back in the direction of the initial XA leg, a countertrend completion. Its anti version describes the mirror situation: a shallow structure whose D point completes beyond the origin, so the expected resolution runs with the emerging move rather than against it. For that reason anti-patterns are often framed as continuation or early-trend structures, catching the turn back into a new trend after a failed attempt to resume the old one.

Attribution is looser here than for the named originals. The reciprocal-ratio idea circulates broadly in the harmonic community and appears in various pattern suites and scanners with slightly different ratio tables, so treat any specific set of numbers as one implementation among several. What stays constant is the construction rule, mirror the parent's ratios, and the completion logic: D defines a [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/) to be traded on reaction, exactly as with the parent patterns.

## How to identify an anti-pattern on a chart

Identification is the same measurement discipline as the classic patterns, with the ratio table inverted.

1. Label the XABCD swings as usual, anchoring X at the origin of the structure and confirming clean, measurable legs.
2. Measure the B retracement of XA: anti-patterns typically carry deeper B points than their parents, since the parent's shallow B mirrors into a deep one (the anti-Gartley's B, for example, sits near 0.618 to 0.786).
3. Project D from the reciprocal of the parent's completion ratio: near 1.272 of XA for the anti-Gartley, near 1.128 for the anti-Bat, with the anti-Butterfly completing inside XA around 0.786.
4. Cross-check with a BC projection as you would for the parent pattern, and prefer zones where multiple measurements agree.
5. Trade the reaction at D, not the arrival: the same confirmation-and-invalidation logic used for classic completions applies unchanged.

## How traders use it

- As continuation entries: because most anti versions complete in the direction of the newer move, traders use them to join an emerging trend after a corrective structure fails, rather than to fade an established one.
- As a fallback classification: scanners that miss a valid classic pattern will sometimes catch its anti counterpart in the same price data viewed from the opposite anchor, which helps explain overlapping alerts on the same swings.
- With ratio-table awareness: different platforms encode slightly different anti ratios, so practitioners verify what a given tool actually measures before trusting its labels.
- With honest limits: anti-patterns have even less published performance evidence than the classics, so most users treat them as location and invalidation frameworks, sized accordingly.

## Anti-patterns vs neighboring pattern sets

- **Gartley** (https://www.luxalgo.com/library/concept/gartley/): The Gartley completes at a deep retracement inside XA and trades against the CD leg back toward the old trend; its anti version completes near the reciprocal 1.272 extension and resolves with the newer move.
- **Butterfly** (https://www.luxalgo.com/library/concept/butterfly/): The Butterfly is already an extension pattern completing beyond X, so its anti version inverts into a retracement completion near 0.786. Confusing a Butterfly with an anti-Gartley is common since both involve 1.27-area measurements from different anchors.
- **Exotic harmonics** (https://www.luxalgo.com/library/concept/exotic-harmonics/): Exotic harmonics are additional named patterns with their own ratio sets. Anti-patterns are not new shapes at all; they are the classic shapes with reciprocal ratios, which keeps their geometry familiar.

## FAQ

### What makes a pattern an anti-pattern?

The construction rule: take a classic harmonic pattern and replace its defining ratios with their reciprocals, so retracements become extensions and extensions become retracements. The anti-Gartley, anti-Bat, anti-Butterfly, anti-Crab, and anti-Cypher all follow this mirroring.

### Are anti-patterns reversal or continuation setups?

Most are used as continuation or early-trend entries, because the mirrored geometry places the D completion so that the expected resolution runs with the newer directional move. The classic patterns, by contrast, are usually countertrend completions.

### Who invented the anti-patterns?

No single, universally credited originator exists. The reciprocal-ratio construction spread through the harmonic trading community and appears in multiple books and scanners with somewhat different ratio tables, so implementations vary more than they do for the named classics.

### Do anti-patterns work as well as the classic harmonics?

There is no rigorous public evidence either way, and the classics themselves lack settled statistics. The honest approach is identical for both: treat the completion zone as a place for defined-risk trades with clear invalidation, and expect trending markets to run through zones regularly.

## Implementations in the Library

- Anti-patterns (LuxAlgo): https://www.luxalgo.com/library/indicator/anti-patterns/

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
- Exotic Harmonics: https://www.luxalgo.com/library/concept/exotic-harmonics/

Bat®, Crab®, Shark®, AB=CD® and 5-0® are registered trademarks of their owner, used here only to identify the patterns. LuxAlgo's tools are independent implementations and are not affiliated with or endorsed by the trademark owner.

---

Source: https://www.luxalgo.com/library/concept/anti-patterns/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/