# Inverse Head & Shoulders

A Chart & Candlestick Patterns concept (Reversal chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an Inverse Head & Shoulders?

The inverse head and shoulders is the bottoming mirror of the [head and shoulders](https://www.luxalgo.com/library/concept/head-and-shoulders/) top: three troughs, with the middle trough (the head) lower than the two flanking it (the shoulders), and a neckline drawn across the intervening rally highs. The pattern completes when price breaks up through the neckline. It is one of the most widely taught reversal structures in classical charting, standardized in the Edwards and Magee tradition.

The structure encodes a specific failure of a downtrend. The head is the trend's final push to new lows; the right shoulder is the sellers' attempt to resume that push, which halts at a higher low. That higher low is the tell: the supply that drove the trend is no longer being absorbed at ever-lower prices. When buyers then take out the neckline, the sequence of lower highs and lower lows has been fully reversed.

Volume matters more here than in the topping version, a point the classical literature makes explicitly. Because rallies need active buying in a way that declines do not need active selling, chartists conventionally want volume to be relatively subdued into the head, firmer on the rally that forms the right shoulder, and clearly expanding on the neckline [breakout](https://www.luxalgo.com/library/concept/breakout/). A breakout on listless volume is treated with suspicion.

## How to identify an inverse head & shoulders

Work from the lowest low outward, and let the neckline be what the chart gives you, flat or sloped.

1. Establish a preceding downtrend; without one there is nothing to reverse.
2. Locate the lowest trough (the head) and a trough on each side that bottoms clearly above it (the shoulders), ideally at roughly similar levels.
3. Draw the neckline across the two rally highs that separate the troughs; it may slope up or down, and a gently down-sloping neckline triggers earlier.
4. Check the volume template: lighter on the head's decline than the left shoulder's, then expanding on the right-side rally and the breakout.
5. Confirm completion only on a decisive close above the neckline; many traders also accept a successful [retest](https://www.luxalgo.com/library/concept/retest/) of the line from above as a second entry.
6. Invalidate the pattern if price closes below the right shoulder low, and abandon the bottoming case entirely below the head.

## How traders use it

- Breakout entry with a measured objective: buy the neckline break, stop under the right shoulder, and project the head-to-neckline height upward from the break via the [measure rule](https://www.luxalgo.com/library/concept/measure-rule/).
- Retest entry: because upside breakouts frequently pull back, many traders prefer buying the return to the neckline, which improves the entry price at the risk of missing runners that never look back.
- Volume as a filter: requiring [expanding volume on the breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/) is the classical defense against failed breaks, though it filters out some valid moves, particularly in markets where volume data is fragmented.
- Early positioning: aggressive traders buy the right shoulder itself, anticipating the neckline break with a stop under the head; the reward is a far better entry, the cost is acting on an unconfirmed pattern.
- Honest limitation: the pattern appears constantly to eyes looking for it, and most three-trough wiggles are not reversals; insisting on a real prior downtrend and a decisive break removes most of the noise.

## Inverse H&S vs. other bottoming patterns

- **Double top/bottom** (https://www.luxalgo.com/library/concept/double-top-bottom/): A double bottom has two troughs at roughly the same level; the inverse H&S has a middle trough distinctly below its neighbors, which gives it a built-in higher low the double bottom lacks.
- **Triple top/bottom** (https://www.luxalgo.com/library/concept/triple-top-bottom/): A triple bottom's three troughs sit at about the same depth; if the middle trough is clearly the lowest, the structure reads as an inverse H&S instead.
- **Complex H&S** (https://www.luxalgo.com/library/concept/complex-h-and-s/): The complex variant adds extra shoulders or a double head to the same underlying structure, and it occurs at bottoms as well as tops.

## FAQ

### Is the inverse head and shoulders bullish?

Only once completed by a neckline break after a downtrend. Before the break it is a hypothesis, and an uncompleted pattern that rolls over below the head is just a continuing downtrend.

### Does volume have to confirm the breakout?

Classical charting says an upside breakout should attract expanding volume, and quiet breakouts fail more often in most accounts of the pattern. It is a useful filter rather than an absolute requirement.

### Do the two shoulders need to be at the same level?

Rough symmetry is preferred in the literature but not required. What matters is that both shoulders bottom clearly above the head.

### How reliable is the pattern?

Pattern studies generally rank it among the better-performing classical reversals, but failure rates remain material and vary by market and period. Position sizing and a defined invalidation matter more than the pattern's reputation.

## Implementations in the Library

- Inverse Head & Shoulders (LuxAlgo): https://www.luxalgo.com/library/indicator/inverse-head-and-shoulders/

## Related concepts

- Head & Shoulders: https://www.luxalgo.com/library/concept/head-and-shoulders/
- Double Top/bottom: https://www.luxalgo.com/library/concept/double-top-bottom/
- Rounding Top/bottom: https://www.luxalgo.com/library/concept/rounding-top-bottom/
- V-top/V-bottom: https://www.luxalgo.com/library/concept/v-top-v-bottom/
- Diamond Top/bottom: https://www.luxalgo.com/library/concept/diamond-top-bottom/
- Island Reversal: https://www.luxalgo.com/library/concept/island-reversal/
- Key Reversal: https://www.luxalgo.com/library/concept/key-reversal/
- Wolfe Waves: https://www.luxalgo.com/library/concept/wolfe-waves/
- Bart Pattern: https://www.luxalgo.com/library/concept/bart-pattern/
- Rare Reversal Patterns: https://www.luxalgo.com/library/concept/rare-reversal-patterns/

---

Source: https://www.luxalgo.com/library/concept/inverse-head-and-shoulders/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/