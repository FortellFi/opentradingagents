# ABCD

Also known as: extended ABCD.
A Elliott & Harmonics concept (Harmonic patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an ABCD?

The ABCD, often written AB=CD®, is the simplest of the [harmonic patterns](https://www.luxalgo.com/library/concept/harmonic-patterns/): two price legs of matching length separated by a correction. Price travels from A to B, corrects to C (commonly 0.618 to 0.786 of AB), then travels from C to D until CD equals AB in price distance. In the common reading the completion also lands near a 1.27 to 1.618 extension of the BC leg, and the extended ABCD variant substitutes CD equal to 1.27 or 1.618 times AB when exact equality fails.

The measurement is usually traced to H.M. Gartley's Profits in the Stock Market (1935), with the ratio-driven modern version owed to later practitioners such as Larry Pesavento. It works as the building block of the larger XABCD patterns: an AB=CD finishing at the D point is part of what defines a [Gartley](https://www.luxalgo.com/library/concept/gartley/). Some practitioners also weigh time symmetry, preferring patterns where AB and CD consume a comparable number of bars. Equality is a zone to watch for reaction, not a wall; trending markets push through it routinely.

In the standard formulation the ratios pair reciprocally: a shallow 0.618 retracement at C points to a deeper 1.618 BC projection, while a deep 0.786 retracement pairs with 1.27. The broader [harmonic and Fib ratio set](https://www.luxalgo.com/library/concept/harmonic-and-fib-ratio-set/) built from these relationships turns four pivots into a measurement rather than a shape, and where the AB=CD completion, the BC projection, and larger-context levels agree, that confluence defines a [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/), the harmonic trader's actual trading object.

The same geometry lives inside [Elliott Wave Theory](https://www.luxalgo.com/library/concept/elliott-wave-theory/): a zigzag whose C wave equals its A wave traces an AB=CD, one of the standard [Fib wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/). Whether framed as a [corrective wave](https://www.luxalgo.com/library/concept/corrective-wave/) ending or a harmonic completion, it expresses the same observation: swings in liquid markets often travel in roughly equal legs, and the end of the second leg is a natural place for the larger flow to reassert itself.

## How to identify an ABCD pattern on a chart

The pattern is measured, not eyeballed; identification is disciplined use of a Fibonacci tool.

1. Anchor A at a swing extreme and B where the first leg ends; AB should be a clean directional [impulse](https://www.luxalgo.com/library/concept/impulse/), not a drift.
2. Track the retracement to C: textbook patterns hold C between 0.618 and 0.786 of AB, and C must never exceed A, or the structure is void.
3. Project D two ways, the length of AB measured from C and the 1.27 to 1.618 extension of BC; agreement between the projections makes the level worth watching.
4. For the extended variant, also mark 1.27 and 1.618 multiples of AB from C; markets that overrun exact equality often react near the next multiple.
5. Compare AB and CD bar counts if you weigh time symmetry, then let price reach the zone and show a reaction; a projection without a completed CD leg is a forecast, not a pattern.

## How it's calculated

A four-point harmonic pattern whose final leg mirrors the first, completing at a measured point D.

```
1. Mark the initial leg AB between swing points A and B (a decline for a bullish pattern, an advance for a bearish one).
2. Require a corrective leg BC with abs(C - B) / abs(A - B) between 0.618 and 0.786.
3. Project the final leg CD from C in the direction of AB with abs(D - C) = abs(B - A), the AB = CD condition.
4. Cross-check the projection as a BC extension: abs(D - C) / abs(C - B) between 1.272 and 1.618.
5. The pattern completes when price reaches D: below B for a bullish ABCD, above B for a bearish one.

  A: price of the first swing point
  B: price of the swing ending the initial leg
  C: price of the swing ending the corrective leg
  D: projected completion price of the final leg
  AB, BC, CD: the three legs of the pattern, named by their endpoint swings
  abs(): absolute value of the price difference
  0.618 to 0.786: Fibonacci retracement window for BC relative to AB
  1.272 to 1.618: Fibonacci extension window for CD relative to BC
```

The extended ABCD sets abs(D - C) = 1.272 × abs(B - A) or 1.618 × abs(B - A) instead of equality.

The ratios are tolerance zones rather than exact requirements.

Time symmetry, with CD lasting about as many bars as AB, is often preferred.

## How traders use it

- To project a completion in advance: once A, B, and C are in place, D is measurable (the length of AB projected from C), so traders set alerts or resting orders around the level and evaluate the reaction when price arrives.
- As a defined-risk reversal entry: at D, traders look for confirmation, place stops beyond the completion (or beyond the 1.27 extension when tracking the extended variant), and stage targets at retracements of the CD leg.
- As a component inside larger structures: XABCD detectors typically require an AB=CD or extended ABCD to terminate at the same place as the pattern's D point before flagging a Gartley, Bat®, or Butterfly.
- With trend filtering: completions that rejoin the larger [motive wave](https://www.luxalgo.com/library/concept/motive-wave/) or dominant trend are graded above countertrend ones, on the logic that the turn at D has the bigger flow behind it.

## ABCD vs related patterns

- **Three Drives** (https://www.luxalgo.com/library/concept/three-drives/): Three Drives chains three symmetric pushes to successive extremes with corrective pullbacks between them; the ABCD is a single two-leg symmetry, and a Three Drives often contains overlapping ABCD measurements.
- **Gartley** (https://www.luxalgo.com/library/concept/gartley/): The Gartley is a five-point pattern anchored at X whose D typically combines a 0.786 XA retracement with an AB=CD completion; the ABCD alone carries no X anchor and no retracement requirement against a prior leg.
- **Butterfly** (https://www.luxalgo.com/library/concept/butterfly/): The Butterfly's D completes beyond the X extreme, typically near a 1.27 XA projection with an extended AB=CD inside it. A plain ABCD needs no prior X leg and completes wherever its own symmetry lands.

## FAQ

### What is the difference between ABCD and extended ABCD?

In the classic AB=CD, the CD leg matches the AB leg in price distance. In the extended variant, CD runs to a fixed multiple of AB, most commonly 1.27 or 1.618. Traders track both projections because a market that ignores exact equality often reacts near the next harmonic multiple instead; neither level is guaranteed to hold.

### Does the ABCD pattern work in both directions?

Yes. A bullish ABCD declines from A to B, corrects up to C, and declines again into D, where buyers watch for a turn; the bearish version is the mirror image. The measurements are identical either way: C near 0.618 to 0.786 of AB, and CD matching AB or extending to 1.27 to 1.618 of it.

### What Fibonacci ratios define an ABCD pattern?

The common template holds C between 0.618 and 0.786 of AB, with D at 100 percent of AB projected from C and near a 1.27 to 1.618 extension of BC. In the usual treatment the ratios pair reciprocally, 0.618 with 1.618 and 0.786 with 1.27, while looser readings accept C anywhere from 0.382 to 0.886.

### How do you trade an ABCD pattern?

Project D while C is still forming, let price reach the zone, then demand evidence of a turn, such as rejection candles or a momentum shift. Stops go beyond the completion, or beyond the 1.27 extension for the extended variant, with initial targets at retracements of the CD leg. The pattern supplies location and invalidation, not certainty.

### Is the ABCD pattern the same as an Elliott A-B-C correction?

They overlap without being identical. A zigzag whose C wave equals wave A traces an AB=CD, but Elliott labeling also cares about the internal structure of each leg, which harmonic measurement ignores. Many valid ABCDs would fail an Elliott count, and many textbook corrections never satisfy the harmonic ratios.

### How reliable is the ABCD pattern?

No rigorous public statistics settle the question, and results depend heavily on how strictly C and D are qualified. The honest framing: equal-leg completions mark places where reactions occur often enough to be worth watching with defined risk, while strongly trending markets run straight through them.

## Implementations in the Library

- Measured Move Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/abcd/

## Related concepts

- Harmonic Patterns: https://www.luxalgo.com/library/concept/harmonic-patterns/
- Three Drives: https://www.luxalgo.com/library/concept/three-drives/
- Gartley: https://www.luxalgo.com/library/concept/gartley/
- Bat: https://www.luxalgo.com/library/concept/bat/
- Butterfly: https://www.luxalgo.com/library/concept/butterfly/
- Shark: https://www.luxalgo.com/library/concept/shark/
- Cypher: https://www.luxalgo.com/library/concept/cypher/
- 5-0: https://www.luxalgo.com/library/concept/5-0/
- Anti-patterns: https://www.luxalgo.com/library/concept/anti-patterns/
- Exotic Harmonics: https://www.luxalgo.com/library/concept/exotic-harmonics/

Bat®, Crab®, Shark®, AB=CD® and 5-0® are registered trademarks of their owner, used here only to identify the patterns. LuxAlgo's tools are independent implementations and are not affiliated with or endorsed by the trademark owner.

---

Source: https://www.luxalgo.com/library/concept/abcd/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/