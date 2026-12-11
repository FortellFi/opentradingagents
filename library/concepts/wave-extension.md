# Wave Extension

A Elliott & Harmonics concept (Elliott grammar) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a wave extension?

A wave extension is an elongated [impulse](https://www.luxalgo.com/library/concept/impulse/) inside a five-wave advance: one of the three motive waves (1, 3, or 5) travels much farther than the other two and shows an exaggerated internal subdivision, so its own five sub-waves are nearly as large as the waves of the next higher degree. In [Elliott Wave Theory](https://www.luxalgo.com/library/concept/elliott-wave-theory/), extensions matter because most impulses contain exactly one, and knowing which wave extended tells you where you are in the count and roughly how much of the move remains.

The classic observation, going back to R.N. Elliott's original work and formalized in Frost and Prechter's Elliott Wave Principle, is that third-wave extensions dominate in stock indices, while fifth-wave extensions appear more often in commodities. Extensions interact with the [hard rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/): wave 3 can never be the shortest motive wave, so if waves 1 and 3 are about equal in length, the odds favor an extended fifth. A useful companion [guideline](https://www.luxalgo.com/library/concept/elliott-guidelines/) states that the two non-extended waves tend toward equality in price and time, one of the standard [Fib wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/) used to project targets.

Extensions are also where miscounting happens most. Because an extended wave subdivides visibly, its sub-waves are easily mistaken for waves of the higher degree, inflating the count. The [wave degree hierarchy](https://www.luxalgo.com/library/concept/wave-degree-hierarchy/) exists partly to manage this: an extension is normal behavior at one degree that merely looks like an extra pair of waves at the degree above. Practitioners care because an extension changes expectations, a market in an extended third tends to run through Fibonacci targets that would cap an ordinary wave.

## How to identify a wave extension on a chart

An extension is a relative judgment inside a count, so identification starts from a plausible five-wave structure.

1. Label a candidate impulse and compare the lengths of waves 1, 3, and 5; an extension often reaches 1.618 times the length of the next largest motive wave or more, though the label is ultimately about disproportion, not a fixed cutoff.
2. Check the internal structure: the extended wave should subdivide into a clear five of its own, with sub-waves large enough to be counted at the same visual scale as the parent waves.
3. Apply the rule filter: if your labeling makes wave 3 the shortest of the three motive waves, the count is invalid regardless of how the extension looks.
4. If waves 1 and 3 are near equal in length, treat an extended fifth as the live scenario and be slow to call a top on the first sign of hesitation.
5. After a fifth-wave extension, expect the subsequent correction to be sharp and to return roughly to the price territory of the extension's second sub-wave, a common Frost and Prechter guideline.

## How traders use it

- To set projections: once a third wave is identified as extending, traders often project wave 5 at equality with wave 1 or at 0.618 of the distance from the start of wave 1 to the end of wave 3, rather than expecting another oversized leg.
- As a patience filter: recognizing an extension in progress argues against fading strength, because extended waves habitually blow through single-level Fibonacci targets.
- For risk placement after the move: fifth-wave extensions are often followed by fast retracements, so profit-taking and stop tightening are commonly accelerated once an extended fifth shows signs of completion.
- As a count validator: if no wave in a supposed impulse extended, many analysts re-examine whether the structure is really an impulse at all, since most textbook impulses contain one extension. This remains a guideline, not a rule.

## Wave extension vs neighboring ideas

- **Truncation** (https://www.luxalgo.com/library/concept/truncation/): A truncation is the opposite failure mode: wave 5 fails to exceed the end of wave 3. An extension is a wave that travels much farther than normal; both alter expectations for the move that follows.
- **Fib extension** (https://www.luxalgo.com/library/concept/fib-extension/): A Fib extension is a measuring tool that projects levels beyond a prior swing. A wave extension is a structural label for an elongated wave; the tool is often used to set targets for it, but the two terms are unrelated in meaning.
- **Diagonals** (https://www.luxalgo.com/library/concept/diagonals/): Diagonals are wedge-shaped motive structures with overlapping waves that appear in the first or last position. Extensions keep normal impulse form; they are longer, not differently shaped.

## FAQ

### Which wave extends most often?

In stock indices the third wave is the most common extension, a point made consistently since Elliott's original work. Commodity markets, where fear-driven buying tends to arrive late, show fifth-wave extensions more often. These are tendencies drawn from practitioner observation, not fixed laws.

### Can more than one wave extend in the same impulse?

Standard Elliott practice expects one extension per impulse, and most counts are built on that assumption. Extensions within extensions do occur, where a sub-wave of the extended wave itself extends, but two separate extended waves at the same degree is treated as rare and usually prompts a recount.

### How does an extension affect price targets?

The guideline of equality says the two non-extended waves tend toward equal length, so identifying the extension tells you which projection to trust. If wave 3 extended, wave 5 is commonly projected near the length of wave 1; expecting every wave to match an extended third leads to systematically overshot targets.

### Why are extensions so easy to miscount?

Because an extended wave subdivides into five sub-waves of nearly the same visual size as the parent waves, a five-wave move can appear to have nine waves. The nine-wave look is itself a recognized signature that an extension occurred, even when you cannot tell which wave extended.

## Implementations in the Library

- Wave Extension (LuxAlgo): https://www.luxalgo.com/library/indicator/wave-extension/

## Related concepts

- Motive Wave: https://www.luxalgo.com/library/concept/motive-wave/
- Impulse: https://www.luxalgo.com/library/concept/impulse/
- Corrective Wave: https://www.luxalgo.com/library/concept/corrective-wave/
- Diagonals: https://www.luxalgo.com/library/concept/diagonals/
- Truncation: https://www.luxalgo.com/library/concept/truncation/
- Flat: https://www.luxalgo.com/library/concept/flat/
- Triangle: https://www.luxalgo.com/library/concept/triangle/
- Wave Degree Hierarchy: https://www.luxalgo.com/library/concept/wave-degree-hierarchy/
- Elliott Hard Rules: https://www.luxalgo.com/library/concept/elliott-hard-rules/
- Elliott Guidelines: https://www.luxalgo.com/library/concept/elliott-guidelines/

---

Source: https://www.luxalgo.com/library/concept/wave-extension/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/