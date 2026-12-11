# Three Inside Up/down

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Three Inside Up or Three Inside Down?

Three inside up and three inside down are three-candle reversal patterns built directly on the [harami](https://www.luxalgo.com/library/concept/harami/). The three inside up starts with a long dark candle in a decline, followed by a smaller white candle contained within the first candle's real body (the bullish harami), and completes with a third candle closing above the first candle's high or, in looser definitions, above the second candle's close. The three inside down is the mirror at the top of an advance: long white candle, contained dark candle, then a close below the first candle's low.

The pattern exists to solve the harami's central weakness. A harami on its own only records a pause: a big move followed by a session trapped inside it, which can precede reversal or nothing at all. The third candle converts that ambiguity into evidence by requiring price to actually leave the pattern in the reversal direction. In effect, the three inside patterns are the harami plus the confirmation candle most practitioners would have waited for anyway, formalized into a named pattern; that formalization is generally associated with Gregory Morris's work on candlestick pattern testing.

Traders care because confirmation-inclusive patterns are easier to act on and to code: the completion candle defines the entry, and the pattern's extremes define invalidation. The cost is the familiar one for all confirmed reversals, later entry. By the time the third candle closes beyond the first candle's range, a portion of the initial reversal move has already happened.

## How to identify three inside up/down

Verify the harami first; the third candle only means something if the containment was real.

1. Confirm trend context: a decline before a three inside up, an advance before a three inside down.
2. Require a long first body in the trend direction, then a second candle whose real body is contained within the first candle's real body and colored against the trend.
3. Check the third candle: it should close beyond the first candle's extreme in the reversal direction (above its high for up, below its low for down); looser variants accept a close beyond the second candle's close.
4. Prefer a decisive third body rather than a marginal poke; a [doji](https://www.luxalgo.com/library/concept/doji/)-like third candle leaves the reversal claim unconfirmed in spirit.
5. Set invalidation at the pattern's far extreme: a return through it negates the confirmed reversal.

## How traders use it

- As a self-confirming reversal entry: traders enter on the third candle's close, with the stop beyond the opposite end of the pattern, avoiding the separate wait-for-confirmation step a bare harami requires.
- As a screener signal: the three-candle structure is fully objective, which makes it common in scanners; the choice between the strict completion rule (beyond the first candle's extreme) and the loose one materially changes signal frequency.
- As a location-dependent setup: like most candlestick reversals, its practical value concentrates at meaningful spots, a [support level](https://www.luxalgo.com/library/concept/support-level/), a prior swing, or an extended trend, rather than mid-range.
- As a trade-off decision: the built-in confirmation lowers the false-signal rate relative to an unconfirmed harami in most tests, but the later entry worsens the achievable reward-to-risk, so neither version dominates the other.

## Three inside vs neighboring patterns

- **Harami** (https://www.luxalgo.com/library/concept/harami/): The three inside pattern is a harami plus a confirming third candle. The harami alone flags a pause; the third close is what asserts a direction.
- **Three outside up/down** (https://www.luxalgo.com/library/concept/three-outside-up-down/): The outside version is built on an engulfing candle instead of a contained one: the second candle wraps the first rather than fitting inside it. Both add the same style of confirmation candle.
- **Morning star** (https://www.luxalgo.com/library/concept/morning-star/): The morning star also uses a small middle candle and a confirming third, but its middle candle gaps or drops away from the first body rather than sitting inside it, marking a deeper stall before the turn.

## FAQ

### What exactly must the third candle do?

Definitions vary. The strict form wants a close beyond the first candle's extreme (above its high for three inside up); common looser forms accept a close beyond the second candle's close. Strict rules give fewer, cleaner signals.

### Is three inside up more reliable than a plain harami?

In most published testing, confirmed patterns fail less often than their unconfirmed bases, which is intuitive since the confirmation filters weak instances. The price is a later entry, so improved reliability does not automatically mean improved expectancy.

### Does the second candle's color matter?

The classical pattern wants it opposite to the first candle (white inside dark for three inside up). Some implementations relax this and accept any small contained body, including a doji, which shades the pattern toward the harami cross.

### Where does the stop go?

Beyond the pattern's far extreme: below the first candle's low for a three inside up, above its high for a three inside down. A close back through that level means the confirmed reversal has failed.

## Implementations in the Library

- Three Inside Up/down (LuxAlgo): https://www.luxalgo.com/library/indicator/three-inside-up-down/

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

Source: https://www.luxalgo.com/library/concept/three-inside-up-down/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/