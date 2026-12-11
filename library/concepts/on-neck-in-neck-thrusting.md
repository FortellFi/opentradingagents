# On-neck / In-neck / Thrusting

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are the On-neck, In-neck, and Thrusting lines?

On-neck, in-neck, and thrusting are three closely related two-candle patterns from the Japanese candlestick catalog, all describing weak rallies inside a downtrend. Each begins the same way: a long dark candle in a decline, followed by a white candle that opens lower and recovers. What separates them is how far the recovery reaches. The on-neck line closes at or near the first candle's low, barely regaining anything. The in-neck line closes marginally into the first candle's body, just above its close. The thrusting line pushes further into the body but stops short of the midpoint.

All three are classically read as bearish continuation signals. The logic is the failed rally: buyers got a lower open, spent the session recovering, and still could not reclaim even half of the prior candle's loss. The taxonomy is really a depth scale, and it continues upward past these patterns. A close above the midpoint upgrades the formation to the bullish [piercing line](https://www.luxalgo.com/library/concept/piercing-line/), and a close above the first candle's open upgrades it again to a [bullish engulfing](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/). The three weak variants are what a piercing line looks like when it fails to pierce.

Traders care about the trio mostly as a grading tool. In a downtrend, seeing white candles that repeatedly stall below the midpoint of prior dark bodies is evidence that dip buying lacks force, which supports staying with the trend. The honest caveats: the distinctions between the three are fine enough that scanner tolerances blur them, the patterns are continuation signals with meaningful failure rates like everything else in the catalog, and the thrusting line in particular is described in parts of the literature as capable of bullish implications when it appears repeatedly.

## How to identify on-neck, in-neck, and thrusting lines

The setup candle is identical for all three; the classification hangs entirely on the second close.

1. Confirm a downtrend and a long dark first candle; without the decline these are just adjacent candles.
2. Require the second candle to open below the first candle's close, ideally below its low in the strict form.
3. Classify by the second close: at or near the first candle's low is on-neck; slightly above the first candle's close is in-neck; well into the body but below its midpoint is thrusting.
4. Check the midpoint boundary carefully: a close above it is a piercing line, a different and bullish pattern, so the midpoint is the line that matters most.
5. Read the resolution: classical continuation is confirmed when price breaks below the second candle's low.

## How traders use it

- As continuation evidence in downtrends: any of the three lines after a dark candle suggests the bounce lacked conviction, supporting existing shorts or delaying countertrend longs.
- As a short entry trigger with the classical rule: enter on a break below the pattern's low, with invalidation above the second candle's high, since a push through that high means the weak rally was actually absorbing supply.
- As a depth gauge for dip quality: traders tracking a decline can rank successive bounces on the on-neck to piercing scale, watching for the first rally that clears a midpoint as an early sign the sellers are losing control.
- As a scanner family with tolerance settings: the boundaries between the three patterns are a few ticks wide in liquid markets, so most implementations either merge them or expose a tolerance parameter, and results shift noticeably with that choice.

## The weak lines vs their stronger relatives

- **Piercing line** (https://www.luxalgo.com/library/concept/piercing-line/): The piercing line is the same setup with a close above the first body's midpoint, which flips the classical reading from bearish continuation to bullish reversal. The midpoint is the boundary between the families.
- **Bullish/bearish engulfing** (https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/): An engulfing close reclaims the entire prior body, the strongest rung of the depth scale; the on-neck, in-neck, and thrusting lines sit at the opposite, weakest end.
- **Dark cloud cover** (https://www.luxalgo.com/library/concept/dark-cloud-cover/): Dark cloud cover is the bearish mirror of the piercing line at the top of an advance; the mirror images of the weak lines exist in uptrends too, though the literature names the downtrend versions.

## FAQ

### What is the difference between on-neck and in-neck?

The second candle's close. On-neck closes at or near the first candle's low; in-neck closes slightly above the first candle's close, marginally inside the body. The difference is often only a few ticks, which is why many scanners treat them together.

### Is the thrusting line ever bullish?

Classically it is bearish continuation, but parts of the literature note that repeated thrusting lines, or a thrusting line in a strong uptrend context, can carry bullish implications. Treat the single instance as a weak-rally observation rather than a firm forecast.

### How do these patterns differ from a piercing line?

Only in depth. All four share the same two-candle setup; the piercing line closes above the first body's midpoint while these three stop below it. That single boundary flips the classical interpretation.

### Do these patterns work in 24-hour markets?

The strict definitions want a lower open, which is rare where trading is continuous. Most implementations relax the open requirement, but that removes part of the failed-rally logic, so the relaxed versions should be trusted less.

## Implementations in the Library

- On-neck / In-neck / Thrusting (LuxAlgo): https://www.luxalgo.com/library/indicator/on-neck-in-neck-thrusting/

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

Source: https://www.luxalgo.com/library/concept/on-neck-in-neck-thrusting/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/