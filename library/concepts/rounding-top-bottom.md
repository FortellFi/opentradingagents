# Rounding Top/bottom

Also known as: saucer.
A Chart & Candlestick Patterns concept (Reversal chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Rounding Top or Bottom?

A rounding bottom, or saucer, is a gradual bowl-shaped reversal: a downtrend loses slope, the lows flatten, and higher lows build until price exits the basin on the upside. A rounding top is the dome-shaped mirror at highs. There is no single dramatic pivot; the pattern is defined by a slow rotation of control from one side to the other, which is why it typically takes far longer to form than event-driven reversals. In the classic description of bottoms, volume traces a matching bowl: heavy into the decline, quiet through the middle, expanding on the right side.

The pattern sits in the oldest layer of Western charting: Edwards and Magee's Technical Analysis of Stock Trends (first published 1948) described rounding turns and their bowl-shaped volume as characteristic of quieter issues turning over long stretches. Unlike reversals announced by a compact candle formation, a [hammer](https://www.luxalgo.com/library/concept/hammer/) or a [morning star](https://www.luxalgo.com/library/concept/morning-star/), the saucer has no decisive pivot; control changes hands by attrition, so individual [candlestick patterns](https://www.luxalgo.com/library/concept/candlestick-patterns/) inside the base carry little weight.

Completion is usually read as the breakout above the rim of the bowl, or below it for a top. Add a shallow pullback after the recovery and the same base becomes a cup and handle; without the handle, the saucer stands on its own.

As an auction story, the bowl is exhaustion in slow motion: sellers who drove the left side run out of inventory, the middle drifts on small ranges and thin trade, and the right side shows buyers willing to pay up. The volume signature therefore matters as much as the price arc, and the slowness is a feature: a base built over months is tested repeatedly before an entry is ever triggered.

## How to identify a rounding bottom on a chart

The geometry is easiest to grade on daily and weekly charts, where curvature has room to show.

1. Start from an established downtrend that visibly decelerates: each new low undercuts the prior one by less, with no single capitulation bar required.
2. Look for a listless middle: contracting ranges, overlapping candles, frequent [doji](https://www.luxalgo.com/library/concept/doji/) and runs of [inside bars](https://www.luxalgo.com/library/concept/inside-bar/), the lightest volume in the structure.
3. Confirm the right side curves up in rough mirror of the left, higher lows building gradually; a vertical snapback is a V-reversal, not a saucer.
4. Check the volume signature: heaviest into the left-side decline, quietest through the middle, expanding as the right side advances.
5. Mark the rim, the horizontal where the decline began; the pattern completes only on acceptance above it, ideally via a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/) or an upside gap.
6. For a rounding top, invert everything: flattening highs, a quiet dome, then a breakdown through the rim.

## How traders use it

- As a position-trade reversal entry: buy the rim breakout of a mature saucer, with a measured objective taken from the bowl's depth and the stop under the right side of the base.
- As an anticipatory accumulation approach: entries along the right side as higher lows form, accepting an earlier price against the risk that the basin is still incomplete.
- As a volume check: volume drying up through the middle of the base and expanding on the right side supports the turn, while heavy selling reappearing inside the bowl warns that the base is failing.
- As a frame for lower-timeframe triggers: right-side entries are often timed with an [engulfing bar](https://www.luxalgo.com/library/concept/engulfing-bar/) or [pin bar](https://www.luxalgo.com/library/concept/pin-bar/) at a higher low, a defined risk point inside the larger arc.
- For failure management: a rim breakout that drops straight back into the bowl is a recognized trap, so many traders wait for a retest to hold, or watch how any [gap fill](https://www.luxalgo.com/library/concept/gap-fill/) behaves at the rim, before adding size.

## Rounding Top/Bottom vs related reversal patterns

- **Double Top/bottom** (https://www.luxalgo.com/library/concept/double-top-bottom/): Both reverse trends at extremes, but the W or M shape turns on discrete retests with a defined neckline, while the saucer rotates gradually with no distinct touches. Saucers take longer and give less precise triggers.
- **Ascending/descending/symmetrical Triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): Triangles compress price between converging straight boundaries and lean toward continuation; the saucer is curved and reversal-oriented. Both resolve on a boundary break, but triangle lines are drawn from swing points; the saucer's rim is inherited from where the decline began.
- **Two-bar Reversal** (https://www.luxalgo.com/library/concept/two-bar-reversal/): Opposite ends of the speed spectrum: a two-bar reversal marks the change of control in one violent rejection; the saucer stretches the same handover across weeks or months. Slow supplies more evidence; fast, a better price.

## FAQ

### What is the difference between a rounding bottom and a cup and handle?

The handle, and the context. A cup and handle recovers toward the prior high and then adds a brief, shallow pullback before breaking out, and is usually framed as a continuation pattern within a larger advance, a reading popularized by William O'Neil. A rounding bottom is the bare saucer, commonly a standalone reversal of a downtrend, completed when price clears the rim with no handle required.

### How long does a rounding bottom take to form?

Longer than most patterns, by design: gradual flattening of the lows is the identifying trait, so genuine saucers on daily or weekly charts commonly span many weeks to months. There is no fixed bar count, and the same geometry appears proportionally faster intraday. A base that turns sharply within a few bars is better described as a V-reversal than a rounding bottom.

### How do you set a price target from a rounding bottom?

The conventional measured objective projects the bowl's depth, rim minus lowest point, upward from the rim after the breakout. It is a convention, not a promise, so it is commonly paired with structural targets such as prior highs, with positions often scaled out rather than held for the full measure.

### What should volume look like in a rounding bottom?

The textbook signature mirrors the price bowl: elevated on the left-side decline, quietest through the middle, expanding as the right side advances. Real cases are messier than the diagram, and practitioners weight the right-side expansion most heavily, since that is the part demand has to prove.

### Is a rounding top bearish?

As a completed pattern, yes: it depicts distribution, demand fading gradually until rim support breaks. Before the breakdown it is only a warning, since slow dome-shaped highs sometimes resolve into ranges or renewed advances instead. Confirmation is acceptance below the rim, not the curvature itself.

### Do rounding patterns appear on intraday charts?

The geometry appears on any timeframe, proportionally faster intraday. The classical descriptions and most documented examples concern daily and weekly charts, so intraday saucers carry less evidence and more noise; traders typically demand the same volume behavior before trusting one.

## Implementations in the Library

- Half Cup (LuxAlgo): https://www.luxalgo.com/library/indicator/half-cup/

## Related concepts

- Head & Shoulders: https://www.luxalgo.com/library/concept/head-and-shoulders/
- Inverse Head & Shoulders: https://www.luxalgo.com/library/concept/inverse-head-and-shoulders/
- Double Top/bottom: https://www.luxalgo.com/library/concept/double-top-bottom/
- V-top/V-bottom: https://www.luxalgo.com/library/concept/v-top-v-bottom/
- Diamond Top/bottom: https://www.luxalgo.com/library/concept/diamond-top-bottom/
- Island Reversal: https://www.luxalgo.com/library/concept/island-reversal/
- Key Reversal: https://www.luxalgo.com/library/concept/key-reversal/
- Wolfe Waves: https://www.luxalgo.com/library/concept/wolfe-waves/
- Bart Pattern: https://www.luxalgo.com/library/concept/bart-pattern/
- Rare Reversal Patterns: https://www.luxalgo.com/library/concept/rare-reversal-patterns/

---

Source: https://www.luxalgo.com/library/concept/rounding-top-bottom/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/