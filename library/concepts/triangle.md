# Triangle

A Elliott & Harmonics concept (Elliott grammar) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a triangle in Elliott wave analysis?

In Elliott wave analysis, a triangle is a five-legged sideways corrective structure, labeled A-B-C-D-E, in which every leg subdivides into three waves. It is a precise grammatical object, distinct from the classical [chart-pattern triangle](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/) drawn from any converging trendlines: the Elliott triangle demands exactly five contacts, three-wave internals, and a specific set of allowed positions within the larger count, appearing in the wave 4, wave B, or final position of a combination, but never as wave 2 on its own.

The recognized variants describe how the boundary lines behave. In a contracting triangle, the most common form, each leg is shorter than the last and the boundaries converge. In a barrier triangle, one boundary is roughly horizontal while the other slopes toward it. In an expanding triangle, rare and difficult to trade, each leg exceeds the previous one and the boundaries diverge. A running triangle has its B wave exceeding the start of wave A, tilting the structure in the direction of the larger trend, which many analysts read as a sign of trend strength.

Traders care because triangles carry a strong positional message: they appear in the position immediately before the final actionable wave of the larger sequence. A triangle in wave 4 precedes the fifth wave; a triangle in wave B precedes the C wave. The energy compressed during the five overlapping legs tends to be released in a thrust out of the pattern, and the fact that the move after the triangle is typically the last leg of its sequence makes the structure as useful for exits as for entries.

## How to identify an Elliott triangle

The count of legs and their internal structure separate a genuine triangle from ordinary converging congestion.

1. Count exactly five legs, A through E, each subdividing into three waves; a leg that subdivides into five breaks the pattern.
2. Draw the A-C and B-D boundary lines and classify the variant: contracting, barrier, expanding, or running by the depth of wave B.
3. Check position in the larger count: wave 4, wave B, or the final position of a [combination](https://www.luxalgo.com/library/concept/combination-corrections/). A standalone wave 2 triangle violates convention.
4. Expect volume and volatility to shrink as a contracting triangle matures, and note that wave E frequently undershoots or briefly overshoots the boundary line before the thrust.
5. Treat a decisive five-wave move out of the pattern as the thrust, and a return deep into the triangle's body as evidence the count was wrong.

## How traders use it

- For thrust trades: a completed E wave sets up entry in the direction of the larger trend, with a common measuring convention projecting the triangle's widest part from the breakout area.
- As a sequence warning: because the post-triangle move is usually the final wave of its degree, traders treat the thrust as a move to take profits into rather than the start of a fresh campaign.
- For patience during wave 4: recognizing a developing triangle explains weeks of overlapping chop and discourages both premature breakout entries and abandoning the trend position.
- In alternation logic: a sharp wave 2 raises the odds that wave 4 forms a triangle or other sideways structure, per the [Elliott guidelines](https://www.luxalgo.com/library/concept/elliott-guidelines/).
- With honest limits: real-time E-wave identification is notoriously hard, since every leg looks like a breakout attempt, and expanding triangles in particular resist practical trading.

## Elliott triangle vs neighboring concepts

- **Ascending / Descending / Symmetrical Triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): The classical patterns need only converging trendlines and can break either way. The Elliott triangle requires five three-wave legs, restricted positions, and implies the thrust direction from the larger count.
- **Flat** (https://www.luxalgo.com/library/concept/flat/): A flat has three legs ending in a five-wave C. A triangle has five legs, all threes, and typically compresses volatility far more before releasing it.
- **Broadening Formation** (https://www.luxalgo.com/library/concept/broadening-formation/): The classical broadening formation resembles the expanding triangle variant, but the Elliott version adds the five-legs-of-threes requirement and positional constraints the classical pattern lacks.

## FAQ

### Where can a triangle appear in a wave count?

In wave 4 of an impulse, wave B of a correction, or as the final component of a combination. Orthodox convention excludes a standalone triangle in the wave 2 position.

### What is the thrust out of a triangle?

The move that follows wave E, usually in the direction of the larger trend. A common measuring convention projects the triangle's widest width from the breakout, though it is a tendency rather than a rule.

### What is a running triangle?

A variant whose B wave exceeds the start of wave A, tilting the pattern in the trend's direction. It is generally read as evidence of underlying trend strength.

### How is this different from a symmetrical triangle pattern?

The classical pattern is defined by shape alone. The Elliott triangle adds strict internal grammar: five legs, each a three, plus positional rules, which makes it rarer but more informative when valid.

## Implementations in the Library

- Triangle (LuxAlgo): https://www.luxalgo.com/library/indicator/triangle/

## Related concepts

- Motive Wave: https://www.luxalgo.com/library/concept/motive-wave/
- Impulse: https://www.luxalgo.com/library/concept/impulse/
- Corrective Wave: https://www.luxalgo.com/library/concept/corrective-wave/
- Diagonals: https://www.luxalgo.com/library/concept/diagonals/
- Wave Extension: https://www.luxalgo.com/library/concept/wave-extension/
- Truncation: https://www.luxalgo.com/library/concept/truncation/
- Flat: https://www.luxalgo.com/library/concept/flat/
- Wave Degree Hierarchy: https://www.luxalgo.com/library/concept/wave-degree-hierarchy/
- Elliott Hard Rules: https://www.luxalgo.com/library/concept/elliott-hard-rules/
- Elliott Guidelines: https://www.luxalgo.com/library/concept/elliott-guidelines/

---

Source: https://www.luxalgo.com/library/concept/triangle/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/