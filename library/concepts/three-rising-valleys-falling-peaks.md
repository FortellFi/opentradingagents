# Three Rising Valleys/falling Peaks

Also known as: three rising valleys, three falling peaks, 3RV.
A Chart & Candlestick Patterns concept (Reversal chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Three Rising Valleys and Three Falling Peaks?

Three rising valleys and three falling peaks are a mirrored pair of chart patterns catalogued by Thomas Bulkowski in his Encyclopedia of Chart Patterns. Three rising valleys is three successive valleys, each bottom above the one before, confirmed when price closes above the highest peak in the pattern. Three falling peaks is three successive peaks, each lower than the one before, confirmed when price closes below the lowest valley in the pattern.

The read is structural. Rising valleys show buyers stepping in at higher prices on each dip; falling peaks show sellers arriving earlier on each rally, the higher-low and lower-high logic of [swing structure](https://www.luxalgo.com/library/concept/swing-structure-grammar/). Bulkowski keeps the shape rules loose: the valleys or peaks should look alike (all narrow or all wide, not mixed), and falling peaks need not line up on a [trendline](https://www.luxalgo.com/library/concept/trendline/). The confirming close is what makes it a pattern.

Bulkowski notes that price usually rises into both patterns, so three rising valleys can act as a continuation or a reversal (continuations performed better in his data), while three falling peaks after an advance records a weakening rally.

## How to identify three rising valleys or three falling peaks

Find the swings first, then let the confirmation level decide.

1. Find three swing lows, each above the last, or three swing highs, each below the last, similar in size and shape.
2. Mark the confirmation level: the highest peak inside the three rising valleys, or the lowest valley inside the three falling peaks.
3. Confirm only on a close beyond that level; until then the shape is just a sequence of swings.
4. For a target, Bulkowski's variant of the [measure rule](https://www.luxalgo.com/library/concept/measure-rule/) takes the height from the highest peak to the lowest valley, scales it by the share of his historical samples that reached a full-height target, and projects the result from the confirmation level.
5. Place stops beyond the latest swing: below the third valley for longs, above the third peak for shorts.

## How traders use it

- Confirmation entries: trade the close beyond the confirmation level, giving up entry price for a completed pattern.
- Early entry: when the highest peak of a three rising valleys sits between the first two valleys, Bulkowski draws a down-sloping trendline across the two highest peaks and treats a close above it as an earlier buy signal.
- Short management: after three falling peaks, his rule of thumb is to cover if price climbs back above any of the peaks.

## Rising valleys and falling peaks vs lookalikes

- **Triple Top/bottom** (https://www.luxalgo.com/library/concept/triple-top-bottom/): A triple top or bottom tests the same level three times. Here each swing steps away from the last, so the level is moving rather than holding.
- **Ascending/descending/symmetrical Triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): An ascending triangle also has rising lows, but against a flat ceiling with touches on both boundaries. Three rising valleys sets no rule for the peaks beyond the confirmation close.

## FAQ

### Is three rising valleys a bullish pattern?

It confirms as bullish only on a close above its highest peak. Before that, rising lows show improving demand and nothing more.

### Do three falling peaks have to follow a trendline?

No. Bulkowski states that the peaks do not have to follow a trendline; each peak only needs to be lower than the one before, and the peaks should look alike.

## Implementations in the Library

- Three Rising Valleys & Falling Peaks (LuxAlgo): https://www.luxalgo.com/library/indicator/three-rising-valleys-falling-peaks/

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

Source: https://www.luxalgo.com/library/concept/three-rising-valleys-falling-peaks/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/