# Impulse

A Elliott & Harmonics concept (Elliott grammar) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an Impulse?

An impulse is the five-wave engine of Elliott wave theory: a move in the direction of the next larger trend that subdivides 1-2-3-4-5, with waves 1, 3, and 5 advancing and waves 2 and 4 retracing. Ralph Nelson Elliott bound the form with three hard rules: wave 2 never retraces all of wave 1, wave 3 is never the shortest advancing wave, and wave 4 does not overlap wave 1's price territory. Waves 1, 3, and 5 are themselves [motive waves](https://www.luxalgo.com/library/concept/motive-wave/) that subdivide into smaller fives, the [fractal nesting](https://www.luxalgo.com/library/concept/fractal-nesting/) that lets one count run across degrees.

The impulse is the theory's trend statement, which is why it matters beyond labeling. A completed five-wave advance implies the larger degree points up and that the following [corrective wave](https://www.luxalgo.com/library/concept/corrective-wave/) is countertrend, something to position into rather than flee. Just as important, the [hard rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/) make every impulse label falsifiable: each count carries exact prices where it dies, which separates wave work from free-form pattern reading. In practice, one of the three advancing waves typically extends, running far beyond the other two.

## How to identify an impulse

An impulse is verified by counting five swings and then trying to break the count against the rules.

1. Find five swings in the trend direction: three advances (1, 3, 5) separated by two retracements (2 and 4), each advance making clear directional progress.
2. Test the rules: wave 2 must hold above the start of wave 1, wave 3 must not be the shortest advance, and wave 4 must stay out of wave 1's price range.
3. Check subdivision: waves 1, 3, and 5 should themselves resemble smaller five-wave moves, while waves 2 and 4 subdivide in threes.
4. Cross-check proportions: typical impulses show one extended advancing wave and retracements near common fib ratios; if every wave needs an unusual proportion, suspect the label.

## How traders use it

- As directional bias: a clean five-wave advance off a low is read as evidence the larger trend has turned up, so subsequent three-wave pullbacks are treated as entry opportunities rather than reversals.
- As a falsifiable count: each rule doubles as an invalidation level. A presumed wave 2 that trades below the start of wave 1, or a wave 4 that trades into wave 1's range, kills the label and often anchors the stop.
- For targets: [fib wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/) project wave 3 and wave 5 objectives from the earlier waves, most commonly 1.618 times wave 1 for wave 3.
- For exhaustion: a wave 5 that makes a new price extreme on weaker momentum than wave 3 is the classic divergence context used to anticipate the coming correction.

## Impulse vs related concepts

- **Motive Wave** (https://www.luxalgo.com/library/concept/motive-wave/): Motive is the umbrella term for waves that travel with the larger trend. Every impulse is motive, but so are diagonals, wedge-shaped forms that permit the wave overlap an impulse forbids. A wave is an impulse only when it obeys all the impulse rules.
- **Impulse Leg** (https://www.luxalgo.com/library/concept/impulse-leg/): An impulse leg is the generic market-structure term for any fast directional swing, with no wave count implied. Elliott's impulse is a strict five-wave grammar with rules; an impulse leg only needs speed and direction.
- **Corrective Wave** (https://www.luxalgo.com/library/concept/corrective-wave/): The counterpart: corrective waves move against the one-larger trend and subdivide in threes. If a countertrend move develops five clean waves, Elliott practice re-labels it as wave A of a larger correction or the first wave of a new trend, because an impulse-shaped five is never a whole correction by itself.

## FAQ

### What are the three rules of an impulse wave?

Wave 2 may not retrace more than 100% of wave 1, wave 3 may never be the shortest among waves 1, 3, and 5, and wave 4 may not enter wave 1's price territory. The overlap rule is applied strictly in cash markets, though some practitioners tolerate marginal overlap in leveraged or thin markets. Break a rule and the count is wrong by definition.

### Does a completed impulse guarantee the trend continues?

No. The standard expectation is a corrective phase and then, provided the five did not complete a pattern at one larger degree, at least one more motive wave in the same direction, but wave counts are probabilistic and get re-labeled in real time. What a completed five gives you is a framework: defined invalidation levels and a map of what should happen next, not a certainty.

### Which wave of an impulse usually extends?

One of waves 1, 3, or 5 typically extends, meaning it runs far longer than the other two and subdivides visibly. Elliott literature treats third-wave extensions as the most common in stock indices, with fifth-wave extensions more frequent in commodities. Treat that as a guideline from the source texts, not a statistical law.

## Implementations in the Library

- Elliott Wave (LuxAlgo): https://www.luxalgo.com/library/indicator/elliott-wave/

## Related concepts

- Motive Wave: https://www.luxalgo.com/library/concept/motive-wave/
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

Source: https://www.luxalgo.com/library/concept/impulse/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/