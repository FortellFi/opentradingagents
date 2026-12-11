# Triple Top/bottom

A Chart & Candlestick Patterns concept (Reversal chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Triple Tops and Bottoms?

A triple top is a reversal pattern of three distinct peaks at roughly the same level, separated by two reactions, completed when price breaks below the lowest point between the peaks. The triple bottom mirrors it: three troughs near a shared level, completed by a break above the intervening highs. Both are classical formations, catalogued alongside the [double top and bottom](https://www.luxalgo.com/library/concept/double-top-bottom/) in the standard charting literature.

The pattern records repeated failure at a price. Three times the market pushes into the same zone and three times the push is refused, which demonstrates that meaningful supply (at a top) or demand (at a bottom) is resting there. Each failed attempt also traps late entrants whose exits fuel the eventual break the other way. The third test is the distinguishing moment: many double tops resolve on the second failure, so a market that returns for a third attempt and still fails has given an unusually thorough demonstration that the level holds.

Genuine triple tops and bottoms are considerably rarer than doubles, and the label is often applied prematurely. Until the breakout completes the pattern, three touches of a level are equally consistent with a [rectangle](https://www.luxalgo.com/library/concept/rectangle/) that will resolve as continuation, which is why classical charting insists the pattern does not exist until the confirming break.

## How to identify a triple top or bottom

Three touches alone are not the pattern; the confirming break is.

1. Establish a prior trend into the level: an advance for a triple top, a decline for a triple bottom.
2. Find three distinct swings into roughly the same level, separated by two clear reactions; the extremes need not match to the tick, but none should stand out the way a head does.
3. Check spacing and depth: well-separated touches with meaningful reactions between them carry more information than three rapid taps.
4. Watch volume: classically it tends to diminish across successive tests, then expand on the breakout, especially for triple bottoms.
5. Confirm only on a decisive close beyond the confirmation level, the lowest reaction low for a top or the highest reaction high for a bottom.
6. Measure the pattern height from the extreme to the confirmation level and project it from the break as the conventional objective.

## How traders use it

- Breakout trading: enter on the confirming break, stop beyond the nearest reaction swing, and project the pattern height via the [measure rule](https://www.luxalgo.com/library/concept/measure-rule/); waiting for a [retest](https://www.luxalgo.com/library/concept/retest/) of the broken level is the common conservative variant.
- Fading the third test: traders who read the level as strong [resistance](https://www.luxalgo.com/library/concept/resistance-level/) or [support](https://www.luxalgo.com/library/concept/support-level/) sometimes fade the third touch directly, with a tight stop beyond the extremes, accepting that a clean break through would stop them out.
- Level memory after completion: a broken triple top's confirmation level often behaves as resistance-turned-support territory in reverse, so the structure keeps informing trades after the pattern resolves.
- Honest limitation: before the break, the same three touches are indistinguishable from a range that will continue the trend, and a fourth touch that breaks through converts the pattern into a failed read; the label is only earned in hindsight of the confirming break.

## Triple tops/bottoms vs. lookalikes

- **Double top/bottom** (https://www.luxalgo.com/library/concept/double-top-bottom/): Same logic with two touches instead of three; doubles are far more common, and a would-be double that survives a third test becomes the triple.
- **Head and Shoulders** (https://www.luxalgo.com/library/concept/head-and-shoulders/): If the middle of the three peaks clearly exceeds the others it is a head and shoulders, not a triple top; when the peaks are nearly level the two readings converge in practice.
- **Rectangle** (https://www.luxalgo.com/library/concept/rectangle/): A rectangle is the same repeated-touch structure treated as trend-neutral consolidation; the triple top/bottom label applies only when the structure completes against the prior trend.

## FAQ

### How is a triple top confirmed?

Only by a decisive close below the lowest reaction low between the three peaks (or above the highest reaction high, for a triple bottom). Three touches without that break are not a completed pattern.

### Do the three peaks need to be at exactly the same price?

No. Rough equality is enough; small overshoots and undershoots are normal. If one peak clearly dominates, the head and shoulders reading fits better.

### Is a triple top stronger than a double top?

The third failed test arguably demonstrates more resting supply, and some pattern research reports solid post-break performance, but samples are small because genuine triples are rare. Treat any edge as a tendency, not a promise.

### What invalidates the pattern?

A decisive break through the tested level in the original trend direction. At that point the structure was consolidation, and the failed pattern often fuels a sharp continuation.

## Implementations in the Library

- Triple Top/Bottom (LuxAlgo): https://www.luxalgo.com/library/indicator/triple-top-bottom/

## Related concepts

- Head & Shoulders: https://www.luxalgo.com/library/concept/head-and-shoulders/
- Inverse Head & Shoulders: https://www.luxalgo.com/library/concept/inverse-head-and-shoulders/
- Double Top/bottom: https://www.luxalgo.com/library/concept/double-top-bottom/
- Rounding Top/bottom: https://www.luxalgo.com/library/concept/rounding-top-bottom/
- V-top/V-bottom: https://www.luxalgo.com/library/concept/v-top-v-bottom/
- Diamond Top/bottom: https://www.luxalgo.com/library/concept/diamond-top-bottom/
- Island Reversal: https://www.luxalgo.com/library/concept/island-reversal/
- Key Reversal: https://www.luxalgo.com/library/concept/key-reversal/
- Wolfe Waves: https://www.luxalgo.com/library/concept/wolfe-waves/
- Bart Pattern: https://www.luxalgo.com/library/concept/bart-pattern/

---

Source: https://www.luxalgo.com/library/concept/triple-top-bottom/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/