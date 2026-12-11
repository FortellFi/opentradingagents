# Upside/downside Tasuki Gap

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Upside and Downside Tasuki Gaps?

The tasuki gap is a three-candle continuation pattern from Japanese candlestick analysis. The upside version prints in an uptrend: a white candle, a second white candle gapping higher, then a black candle that opens inside the second body and closes into the gap without filling it. The downside version mirrors this in a downtrend with black candles and a white third candle. In both cases the third candle pushes against the trend, tests the gap, and fails to close it.

The gap is the information. A gap in the trend direction shows one-sided initiative, and the third candle is the counterattack: profit-taking or countertrend positioning pressing back into the void. When that press cannot fill the gap, the pattern reads it as evidence the gap is being defended, so the prior trend is expected to resume. The unfilled portion behaves like the support or resistance a [runaway gap](https://www.luxalgo.com/library/concept/runaway-gap/) conventionally provides.

Steve Nison's work introducing candlestick charting to Western readers describes the tasuki gap as a continuation signal, while noting that the classical Japanese sources treated it as a relatively minor pattern. Modern pattern statistics broadly agree that its continuation tendency is modest and context-dependent, so most practitioners treat it as a gap-defense observation rather than a standalone system.

## How to identify a tasuki gap on a chart

The pattern is defined by the gap surviving the third candle's test; a filled gap voids it.

1. Confirm a trend: upside tasuki gaps belong in advances, downside in declines.
2. Find two same-color candles in the trend direction separated by a real gap between their bodies.
3. Require the third candle to be the opposite color, open within the second candle's body, and close inside the gap.
4. Verify the gap is not fully closed; a complete [gap fill](https://www.luxalgo.com/library/concept/gap-fill/) invalidates the pattern.
5. Prefer examples where the gap itself printed on elevated volume, consistent with genuine initiative rather than thin-market noise.
6. Treat continuation as confirmed when price moves beyond the second candle's extreme in the trend direction.

## How traders use it

- As a continuation entry in an established trend: classical usage enters in the trend direction after the third candle holds the gap, with invalidation placed beyond the far edge of the gap, since a full fill breaks the premise.
- The unfilled gap serves as a reference zone afterward; traders watch later [pullbacks](https://www.luxalgo.com/library/concept/pullback/) into it, expecting defense on first touch and treating acceptance through it as a character change.
- In 24-hour markets, strict tasuki gaps are scarce because true gaps rarely form; some traders apply the same logic to intrabar imbalances instead, accepting that this departs from the classical definition.
- Its limitations are real: the pattern is uncommon in strict form, its measured edge is modest, and a third candle probing a gap is routine behavior, so most treat it as supporting evidence within a trend thesis rather than a signal to initiate one.

## Tasuki gaps vs. other gap continuations

- **Runaway Gap** (https://www.luxalgo.com/library/concept/runaway-gap/): A runaway gap is a mid-trend gap classified by its position in the move; the tasuki gap adds a specific three-candle script in which the gap is tested and defended immediately.
- **Rising/falling Three Methods** (https://www.luxalgo.com/library/concept/rising-falling-three-methods/): Both are candlestick continuation patterns, but three methods shows a multi-bar countertrend drift contained within one large candle's range, with no gap involved.
- **Mat Hold** (https://www.luxalgo.com/library/concept/mat-hold/): The mat hold also opens with a gap in the trend direction, but its pullback lasts several small candles before continuation, whereas the tasuki gap resolves the test in a single third candle.

## FAQ

### What does "tasuki" mean?

A tasuki is a Japanese sash used to hold back kimono sleeves; the crossing shape of the third candle against the gapped pair suggested the name in the classical literature.

### Is the tasuki gap bullish or bearish?

It is a continuation pattern, so it takes the direction of the prevailing trend: the upside version is bullish in uptrends, the downside version bearish in downtrends.

### What invalidates a tasuki gap?

A complete fill of the gap. The pattern's whole premise is that the countertrend candle tests the gap and fails, so a close through the far side of the gap removes the signal.

### How reliable is the pattern?

Modestly at best. It is rare in strict form and its continuation tendency depends heavily on the strength of the underlying trend, so it works better as confirmation than as a standalone trigger.

## Implementations in the Library

- Upside/downside Tasuki Gap (LuxAlgo): https://www.luxalgo.com/library/indicator/upside-downside-tasuki-gap/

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

Source: https://www.luxalgo.com/library/concept/upside-downside-tasuki-gap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/