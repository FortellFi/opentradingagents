# NeoWave Logic

A Elliott & Harmonics concept (Elliott grammar) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is NeoWave logic?

NeoWave is Glenn Neely's reformulation of Elliott wave analysis, presented in his book Mastering Elliott Wave (1990). Neely's complaint was that orthodox [Elliott wave theory](https://www.luxalgo.com/library/concept/elliott-wave-theory/) leans heavily on the analyst's eye, letting two competent practitioners produce contradictory counts from the same chart. NeoWave answers with a stricter, more rule-bound system: quantified requirements for how waves relate in price and time, additional pattern categories, and logic tests that a count must pass before it is accepted.

Several ideas distinguish the approach. Charts are built from specific data points plotted against true elapsed time rather than casually eyeballed bar charts, on the argument that consistent inputs are a precondition for consistent counts. Waves are compared through explicit price and time ratios, and a structure that breaks the expected proportions is discarded rather than rationalized. Neely also added structures not in the orthodox catalog, including the neutral triangle and the diametric formation, a seven-legged structure, to cover price action he argued the classic patterns could not honestly describe.

The core contribution most practitioners take from NeoWave is post-pattern logic: every completed structure carries implications for what must follow, and the follow-through is a test of the count. If a correction was truly a fourth wave, the subsequent move should behave a specific way in both extent and speed; if it does not, the count is wrong and must be abandoned. This turns wave analysis from a labeling exercise into a sequence of falsifiable claims, which is why NeoWave attracts traders frustrated by the flexibility of conventional counting.

## How traders use it

- As a discipline layer over standard counting: analysts adopt NeoWave's logic checks, especially the requirement that post-pattern behavior confirm the label, without necessarily adopting the full system.
- For count elimination: quantified price and time relationships between waves let a practitioner discard candidate counts mechanically, narrowing the field faster than visual judgment alone.
- For self-invalidation: because each accepted count carries specific expectations for the next move, failure of those expectations is a clear exit or re-analysis trigger rather than an invitation to relabel.
- In sideways markets: the added corrective categories give analysts vocabulary for extended congestion that orthodox counting often forces into strained [combination](https://www.luxalgo.com/library/concept/combination-corrections/) labels.
- With honest limits: NeoWave is demanding to learn, its extra patterns are not universally accepted, and stricter rules reduce but do not eliminate subjectivity. Independent evidence that it outperforms orthodox counting is thin.

## NeoWave vs orthodox Elliott practice

- **Elliott Wave Theory** (https://www.luxalgo.com/library/concept/elliott-wave-theory/): Orthodox theory supplies the wave taxonomy and a small set of rules, leaving much to judgment. NeoWave keeps the wave premise but adds quantified relationships, extra structures, and mandatory confirmation logic.
- **Elliott Guidelines** (https://www.luxalgo.com/library/concept/elliott-guidelines/): Guidelines like alternation and channeling are soft tendencies an orthodox analyst may weigh loosely. NeoWave hardens many comparable observations into requirements whose violation kills the count.
- **Elliott Hard Rules** (https://www.luxalgo.com/library/concept/elliott-hard-rules/): The orthodox hard rules are three brief prohibitions. NeoWave expands the rule set substantially, governing time, proportion, and post-pattern behavior in addition to price overlap and retracement limits.

## FAQ

### Who created NeoWave?

Glenn Neely, an American analyst, who published the approach in Mastering Elliott Wave in 1990 and has continued developing it through his advisory work since.

### Is NeoWave compatible with standard Elliott counting?

Partly. It shares the impulsive and corrective foundation, but its stricter rules and additional patterns mean a valid NeoWave count can conflict with a valid orthodox count on the same chart.

### What is a diametric formation?

A seven-legged corrective structure Neely introduced, not found in orthodox Elliott literature. Acceptance outside the NeoWave community is limited, and skeptics view it as a way to fit difficult price action.

### Does NeoWave remove subjectivity from wave analysis?

It reduces it by replacing many visual judgments with measurable conditions, but interpretation still enters at several points. No counting method makes wave analysis mechanical end to end.

### Do I need special charts for NeoWave?

Neely specifies particular data construction, plotting chosen price points against elapsed time, arguing standard bar charts distort wave proportions. Practitioners who skip this step are not applying the method as designed.

## Implementations in the Library

- NeoWave Logic (LuxAlgo): https://www.luxalgo.com/library/indicator/neowave-logic/

## Related concepts

- Motive Wave: https://www.luxalgo.com/library/concept/motive-wave/
- Impulse: https://www.luxalgo.com/library/concept/impulse/
- Corrective Wave: https://www.luxalgo.com/library/concept/corrective-wave/
- Diagonals: https://www.luxalgo.com/library/concept/diagonals/
- Wave Extension: https://www.luxalgo.com/library/concept/wave-extension/
- Truncation: https://www.luxalgo.com/library/concept/truncation/
- Flat: https://www.luxalgo.com/library/concept/flat/
- Triangle: https://www.luxalgo.com/library/concept/triangle/
- Wave Degree Hierarchy: https://www.luxalgo.com/library/concept/wave-degree-hierarchy/
- Elliott Hard Rules: https://www.luxalgo.com/library/concept/elliott-hard-rules/

---

Source: https://www.luxalgo.com/library/concept/neowave-logic/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/