# Motive Wave

A Elliott & Harmonics concept (Elliott grammar) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Motive Wave?

A motive wave is Elliott Wave theory's trend engine: a five-wave structure, labeled 1 through 5, that moves in the direction of the trend one degree larger. Waves 1, 3, and 5 advance the move while waves 2 and 4 interrupt it. Motive waves come in two forms: the [impulse](https://www.luxalgo.com/library/concept/impulse/), the strict version in which wave 4 never overlaps wave 1, and the diagonal, a wedge-shaped variant in which waves 1 and 4 typically do overlap.

The vocabulary comes from Ralph Nelson Elliott's work of the 1930s, published in The Wave Principle in 1938 and systematized for modern readers by Frost and Prechter's 1978 Elliott Wave Principle, which fixed the motive-versus-corrective terminology in common use. The theory's claim is structural: crowd-driven trends advance in fives and retrace in threes, nested across degrees.

The label carries a forecast: when a motive wave completes, the theory expects a [corrective wave](https://www.luxalgo.com/library/concept/corrective-wave/) against it, typically a three-wave form, rather than an immediate continuation, so identifying motive structure is how Elliott analysts locate themselves inside a larger cycle. Counts remain interpretive; two analysts can label the same chart differently while both staying inside the rules.

Internals give the counts their texture. In an impulse the actionary waves (1, 3, 5) subdivide into fives and the interruptions (2, 4) into threes; one actionary wave usually extends, subdividing visibly larger than its peers, and in equities that is most often wave 3. Diagonals come in leading and ending varieties and mark exhaustion when they terminate a larger move. Measurement leans on the standard [wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/): thirds commonly relating to wave one near 1.618, fifths often echoing wave one, the ruler-work that turns a count into targets.

## How to identify a motive wave on a chart

The count must survive the rules, not merely resemble five swings.

1. Find a five-swing progression with the larger trend: three advancing waves separated by two countertrend interruptions.
2. Test the [hard rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/): wave 2 may not retrace past the start of wave 1, wave 3 may not be the shortest actionary wave, and in an impulse wave 4 may not enter wave 1's territory.
3. Check the subdivisions: actionary waves should themselves read as fives at the next degree down, interruptions as threes.
4. Locate the extension: identify which actionary wave subdivided largest, since its identity changes the expectations for the remaining waves.
5. Classify the form: no overlap and straight structure is an impulse; overlapping, wedge-shaped structure is a diagonal, with an ending diagonal warning of exhaustion.
6. Measure before trusting: the count gains credibility when the waves land near standard [ratio relationships](https://www.luxalgo.com/library/concept/harmonic-and-fib-ratio-set/), and loses it when every measurement needs a special case.

## How traders use it

- To set directional bias: while a motive wave is judged incomplete, pullbacks are treated as corrective, so traders look to rejoin the larger direction around waves 2 and 4 instead of fading wave 3.
- To anticipate turns: a finished fifth wave, especially one accompanied by momentum divergence, flags that the motive phase may be over and a corrective phase beginning.
- To discipline counts: any labeling that violates the [hard rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/) (wave 2 retracing past the start of wave 1, wave 3 the shortest, wave 4 overlapping wave 1 in an impulse) is discarded and recounted rather than bent.
- To project targets: [wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/) convert a maturing count into levels, wave-3 objectives near 1.618 of wave 1, wave-5 objectives echoing wave 1 or relating to the whole 1-through-3 travel, always as zones rather than promises.
- To coordinate with pattern frameworks: ending diagonals and fifth-wave terminations frequently land inside harmonic completion areas, so some traders read a [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/) agreeing with a finished count as two languages describing one exhaustion.

## Motive Wave vs related Elliott terms

- **Impulse** (https://www.luxalgo.com/library/concept/impulse/): Every impulse is a motive wave, but not the reverse: impulse adds the no-overlap rule and requires the actionary subwaves to be motive themselves. Diagonals are motive waves that fail the impulse tests.
- **Corrective Wave** (https://www.luxalgo.com/library/concept/corrective-wave/): Corrective waves run against the one-larger-degree trend and typically subdivide into three waves or combinations; motive waves run with the larger trend and subdivide into five.
- **Elliott Wave Theory** (https://www.luxalgo.com/library/concept/elliott-wave-theory/): The theory is the whole framework: degrees, alternation, personality guidelines, and the motive-corrective cycle. The motive wave is its unit of trend, the building block the rest of the architecture positions and measures.

## FAQ

### Is a motive wave the same as an impulse wave?

Not quite. Motive is the umbrella term for five-wave structures that travel with the larger trend; impulse is its most common subtype. Diagonals are also motive waves but relax the impulse rules, allowing waves 1 and 4 to overlap and taking a wedge shape. Commentary often uses the two words interchangeably, which is worth remembering when comparing counts.

### How many waves does a motive wave have?

Five at its own degree, labeled 1 through 5, with waves 2 and 4 as the countertrend interruptions. Each subwave subdivides again at smaller degrees, motive subdivisions in the actionary positions of an impulse and corrective ones in between, which gives Elliott counts their nested, fractal character.

### What is an extended wave?

One actionary wave that subdivides far larger than its peers, so its internal five-wave structure prints at nearly the size of the parent. Elliott practice expects exactly one extension per impulse, most often wave 3 in equity indexes, and the guideline earns its keep in projection: if waves 1 and 3 are ordinary, analysts watch for the extension in wave 5, and vice versa.

### What is the difference between a leading and an ending diagonal?

Position and message. A leading diagonal takes the wave-1 (or wave-A) slot, beginning a move with overlapping, wedge-shaped structure that warns of a sputtering start rather than an ending. An ending diagonal occupies the wave-5 (or wave-C) slot and is exhaustion embodied: momentum narrowing into a terminal wedge, commonly followed by a sharp reversal once it completes.

### How do Fibonacci ratios apply to motive waves?

As measurement conventions between waves: wave 3 commonly relates to wave 1 near 1.618 (larger when extended), wave 5 often approximates equality with wave 1 or a 0.618 relation to the wave 1-through-3 span, and waves 2 and 4 retrace their predecessors in the usual 0.382-to-0.618 bands with alternation between them. All are guideline frequencies observed by practitioners, not rules, and are used to build target zones.

### Can a fifth wave fail to make a new extreme?

Yes: Elliott called it truncation, a fifth wave that completes its internal five-wave form but stops short of wave 3's extreme, usually after an exceptionally strong third wave. Truncations are read as severe weakness and tend to precede forceful reversals, though by definition they can only be labeled with confidence after the reversal confirms the count.

## Implementations in the Library

- Motive Wave (LuxAlgo): https://www.luxalgo.com/library/indicator/motive-wave/

## Related concepts

- Impulse: https://www.luxalgo.com/library/concept/impulse/
- Corrective Wave: https://www.luxalgo.com/library/concept/corrective-wave/
- Diagonals: https://www.luxalgo.com/library/concept/diagonals/
- Wave Extension: https://www.luxalgo.com/library/concept/wave-extension/
- Truncation: https://www.luxalgo.com/library/concept/truncation/
- Flat: https://www.luxalgo.com/library/concept/flat/
- Triangle: https://www.luxalgo.com/library/concept/triangle/
- Wave Degree Hierarchy: https://www.luxalgo.com/library/concept/wave-degree-hierarchy/
- Elliott Hard Rules: https://www.luxalgo.com/library/concept/elliott-hard-rules/
- Elliott Guidelines: https://www.luxalgo.com/library/concept/elliott-guidelines/

---

Source: https://www.luxalgo.com/library/concept/motive-wave/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/