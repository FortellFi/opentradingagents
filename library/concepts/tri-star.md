# Tri-star

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Tri-Star?

The tri-star is a rare three-candle reversal pattern from the Japanese candlestick tradition: three consecutive [doji](https://www.luxalgo.com/library/concept/doji/) in which the middle doji gaps away from its neighbors. A bearish tri-star forms after an advance, with the middle doji gapping above the other two; the bullish version forms after a decline, with the middle doji gapping below. Three straight sessions in which open and close finish essentially equal signal that directional conviction has drained out of the trend entirely.

The logic is exhaustion stacked on exhaustion. A single doji after a trend is a pause; three in a row, with the middle one stranded at a gap extreme, records a market that pushed to a new price zone and found no acceptance there on either side. That stranded middle doji resembles the island of an [island reversal](https://www.luxalgo.com/library/concept/island-reversal/) compressed into a single indecisive bar.

Traders care about it mostly because of its rarity and its context. Strict tri-stars are genuinely uncommon on liquid daily charts, since three consecutive doji with clean gaps require a very specific fade in participation. When one does appear at the end of an extended move, candlestick literature treats it as a strong reversal warning, though sample sizes are small enough that its statistics are less settled than those of common patterns, and confirmation from the next candle is conventionally required.

## How to identify a tri-star on a chart

Strictness matters here; loosening the doji or gap requirements turns a rare pattern into ordinary chop.

1. Establish a clear preceding trend, since three doji inside a sideways range signal nothing.
2. Require three consecutive doji: each candle's open and close should be essentially equal, with real bodies far smaller than recent bars.
3. Check the middle doji: it should gap above the first and third doji at a top, or below them at a bottom, even if only by a small margin.
4. Distinguish doji from [spinning tops](https://www.luxalgo.com/library/concept/spinning-top/); small but visible bodies weaken the pattern.
5. Wait for confirmation: a decisive candle in the reversal direction closing beyond the third doji.
6. In 24-hour markets where true gaps are rare, accept that strict tri-stars will almost never print, rather than relaxing the definition.

## How traders use it

- As a reversal alert rather than a standalone entry: most practitioners wait for a confirming close against the prior trend before acting, because doji signal indecision, not direction.
- Stop placement is naturally defined by the extreme of the middle doji; acceptance beyond it reinstates the prior trend and invalidates the read.
- Some traders treat a loose tri-star, three near-doji without perfect gaps, as a milder exhaustion note and combine it with support, resistance, or momentum divergence rather than trading it alone.
- Rarity is a real limitation: the pattern appears too infrequently to anchor a systematic strategy, so it functions best as one input among broader [candlestick patterns](https://www.luxalgo.com/library/concept/candlestick-patterns/) analysis.

## Tri-star vs. related exhaustion patterns

- **Abandoned Baby** (https://www.luxalgo.com/library/concept/abandoned-baby/): The abandoned baby isolates a single gapped doji between two directional candles; the tri-star replaces those directional candles with doji as well, showing indecision across all three sessions.
- **Evening Star** (https://www.luxalgo.com/library/concept/evening-star/): An evening star's first and third candles have real bodies that show the handoff from buyers to sellers; a tri-star never shows that handoff, only a total stall, which is why it leans harder on confirmation.
- **Doji** (https://www.luxalgo.com/library/concept/doji/): A lone doji is a common pause that resolves either way; the tri-star is three of them with a gapped middle, a far rarer and conventionally stronger exhaustion signal.

## FAQ

### How rare is the tri-star pattern?

Very rare in strict form. Three consecutive doji with a gapped middle candle seldom occur on liquid daily charts, and in continuously traded markets such as crypto or forex, true gaps make the strict pattern rarer still.

### Is the tri-star reliable?

Its rarity means published statistics rest on small samples, so treat claims of high reliability cautiously. Most practitioners require a confirming candle before acting on it.

### Do the gaps have to be large?

No. Even a small gap between the middle doji and its neighbors satisfies the classical definition; what matters is that the middle doji sits isolated at the extreme.

### Can a tri-star appear mid-trend as continuation?

The pattern is defined as a reversal signal at the end of a trend. Three doji inside a consolidation carry no tri-star meaning and are better read as ordinary low-conviction chop.

## Implementations in the Library

- Tri-star (LuxAlgo): https://www.luxalgo.com/library/indicator/tri-star/

## Related concepts

- Hammer: https://www.luxalgo.com/library/concept/hammer/
- Bullish/bearish Engulfing: https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/
- Shooting Star: https://www.luxalgo.com/library/concept/shooting-star/
- Doji: https://www.luxalgo.com/library/concept/doji/
- Gravestone Doji: https://www.luxalgo.com/library/concept/gravestone-doji/
- Dragonfly Doji: https://www.luxalgo.com/library/concept/dragonfly-doji/
- Spinning Top: https://www.luxalgo.com/library/concept/spinning-top/
- Marubozu: https://www.luxalgo.com/library/concept/marubozu/
- Hanging Man: https://www.luxalgo.com/library/concept/hanging-man/
- Inverted Hammer: https://www.luxalgo.com/library/concept/inverted-hammer/

---

Source: https://www.luxalgo.com/library/concept/tri-star/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/