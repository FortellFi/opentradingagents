# Flat

A Elliott & Harmonics concept (Elliott grammar) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a flat?

A flat is a sideways corrective structure in Elliott wave analysis, subdividing 3-3-5: wave A is a three, wave B is a three that retraces most or all of A, and wave C is a five. The name reflects the shape, since the structure tends to travel sideways rather than sharply against the trend. Flats typically appear where the larger trend is strong, most often in the wave 4 or wave B position, where the market pauses without giving up much ground.

Three variants are distinguished by how far wave B carries. In a regular flat, B retraces roughly to the start of A and C ends slightly beyond A's extreme. In an expanded flat, the most common variant in many markets, B exceeds the start of A and C then travels beyond A's extreme, producing a structure whose edges widen and famously trap traders on both sides. In a running flat, B exceeds the start of A but C fails to reach A's extreme, leaving the whole correction tilted in the direction of the larger trend; it is rare and usually signals unusual trend strength.

Traders care because the flat's B wave is a machine for generating false signals. An expanded flat's B wave makes a new price extreme against the recent swing, looking like trend resumption, right before the five-wave C leg goes the other way. Knowing the 3-3-5 blueprint helps a practitioner treat a three-wave push to marginal new extremes with suspicion rather than chase it, and to expect the C wave that a [corrective wave](https://www.luxalgo.com/library/concept/corrective-wave/) of this type implies.

## How to identify a flat

The diagnostic sequence is three up (or down), three back, five to finish, with the B-wave depth determining the variant.

1. Locate a correction that begins with a clearly three-wave A leg; a five-wave A argues for a zigzag instead.
2. Measure wave B: retracement of at least the large majority of A is required under common conventions, and beyond 100 percent indicates the expanded or running variants.
3. Expect wave C to subdivide into five waves and to show more impulsive character than A and B.
4. Classify the variant: regular (B near A's start, C slightly beyond A), expanded (B beyond A's start, C beyond A's extreme), or running (B beyond A's start, C short of A's extreme).
5. Check context: flats favor wave 4 and wave B positions, and via the guideline of alternation often follow a sharp wave 2 elsewhere in the same impulse.

## How traders use it

- To avoid B-wave traps: a three-wave push to a marginal new high or low, especially on weak internals, is treated as a possible expanded-flat B rather than confirmed continuation.
- For C-wave entries: once B completes, traders position for the five-wave C leg, often using [Fibonacci extensions](https://www.luxalgo.com/library/concept/fib-extension/) of A projected from B (commonly around 1.0 to 1.618) as targets.
- Through alternation: if wave 2 was a sharp zigzag, [Elliott guidelines](https://www.luxalgo.com/library/concept/elliott-guidelines/) suggest wave 4 may be a flat or other sideways structure, shaping expectations before the correction unfolds.
- As a trend-strength read: running flats, where even the C wave cannot reach A's extreme, are taken as evidence of a market so strong the correction could not complete normally. They are rare, and counts relying on them deserve extra skepticism.
- With honest limits: in real time, a developing flat is hard to distinguish from the start of a reversal or a combination, so most practitioners wait for the C wave's five-wave character before committing.

## Flats vs other corrections

- **Zigzag** (https://www.luxalgo.com/library/concept/zigzag/): A zigzag subdivides 5-3-5, moves sharply against the trend, and has a shallow B wave. A flat subdivides 3-3-5, moves sideways, and has a deep B wave.
- **Triangle** (https://www.luxalgo.com/library/concept/triangle/): A triangle has five legs, each a three, inside converging or diverging boundaries. A flat has only three legs and its final leg is a five, giving it a more decisive ending.
- **Combination Corrections** (https://www.luxalgo.com/library/concept/combination-corrections/): A flat is a single corrective unit; combinations chain multiple units together with X waves. A flat that keeps extending sideways may be relabeled as one component of a combination.

## FAQ

### What makes an expanded flat so deceptive?

Its B wave exceeds the start of the correction, printing a new extreme that looks like trend continuation. The five-wave C leg that follows moves the other way, often catching both breakout traders and early counter-trend traders.

### How deep should wave B retrace in a flat?

Common convention asks for roughly 90 percent of wave A or more. Well beyond 100 percent points to the expanded variant, which many practitioners consider the most frequent form.

### Where do flats usually appear?

Most often in wave 4 and wave B positions, where the larger trend is strong. Wave 2 corrections are more often sharp zigzags, per the guideline of alternation.

### How do I know a flat is finished?

The most useful evidence is a completed five-wave C leg, often reaching a measured extension of A, followed by an impulsive move in the prior trend's direction. Confirmation always trails the actual low or high.

## Implementations in the Library

- Flat (LuxAlgo): https://www.luxalgo.com/library/indicator/flat/

## Related concepts

- Motive Wave: https://www.luxalgo.com/library/concept/motive-wave/
- Impulse: https://www.luxalgo.com/library/concept/impulse/
- Corrective Wave: https://www.luxalgo.com/library/concept/corrective-wave/
- Diagonals: https://www.luxalgo.com/library/concept/diagonals/
- Wave Extension: https://www.luxalgo.com/library/concept/wave-extension/
- Truncation: https://www.luxalgo.com/library/concept/truncation/
- Triangle: https://www.luxalgo.com/library/concept/triangle/
- Wave Degree Hierarchy: https://www.luxalgo.com/library/concept/wave-degree-hierarchy/
- Elliott Hard Rules: https://www.luxalgo.com/library/concept/elliott-hard-rules/
- Elliott Guidelines: https://www.luxalgo.com/library/concept/elliott-guidelines/

---

Source: https://www.luxalgo.com/library/concept/flat/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/