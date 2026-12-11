# Hanging Man

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a hanging man?

The hanging man is a single-candle bearish alert that appears after an advance: a small real body near the top of the range, a long lower shadow at least about twice the body's height, and little or no upper shadow. The shape is identical to the [hammer](https://www.luxalgo.com/library/concept/hammer/); the label changes with the location. At the bottom of a decline the candle is a hammer and reads bullish, while at the top of an advance it is a hanging man and is watched as a warning.

The logic is less intuitive than most reversal candles and worth stating plainly. During the session, price broke sharply lower before recovering, which after a sustained rally is the first evidence that meaningful selling can appear at these levels. Buyers rescued the close, but the long lower shadow proves the market traded heavily lower intraday. In the classical treatment, popularized in the West through Steve Nison's work on Japanese candlesticks, the hanging man is explicitly a candle that requires bearish confirmation, typically a following close below the hanging man's body, because on its own the recovered close is not bearish at all.

Traders care about it as an early crack in an uptrend: it does not call the top so much as flag that the character of trade has changed, with intraday liquidation appearing where there had been none. Within the broader [candlestick catalog](https://www.luxalgo.com/library/concept/candlestick-patterns/) it is among the weaker signals unconfirmed and among the more useful ones once the next session validates it.

## How to identify a hanging man on a chart

Shape is necessary but not sufficient; the trend and confirmation requirements carry most of the weight.

1. Require a preceding advance; without an uptrend to reverse, the candle is just a lower-shadow bar.
2. Check the shape: a small body near the top of the range, a lower shadow at least about twice the body, and minimal upper shadow. Body color matters little, though a down-close is considered marginally more bearish.
3. Prefer prints at resistance, at measured targets, or after acceleration, where a supply response has context.
4. Demand confirmation: the classical rule is a following close below the hanging man's real body before the signal is considered active.
5. Use the candle's high as the invalidation reference once positioned, since new highs above it restore the uptrend reading.

## How traders use it

- As a warning for trend followers: longs seeing a hanging man after an extended run often tighten stops or take partial profits rather than exit outright, treating it as a change-of-character flag.
- As a confirmed reversal entry: shorter-term traders enter on the confirming down-close below the body, with stops above the pattern high, accepting that the entry is a session late by design.
- With volume context: a hanging man on elevated volume suggests real distribution met the intraday break, strengthening the warning; a quiet one is easier to dismiss.
- With honest limits: unconfirmed hanging men fail frequently, and in strong trends even confirmed ones often produce only shallow pullbacks. The candle supplies an alert and a risk framework, not a prediction.

## Hanging man vs look-alike candles

- **Hammer** (https://www.luxalgo.com/library/concept/hammer/): Identical shape, opposite context: the hammer prints after a decline and reads as rejection of lower prices, while the hanging man prints after an advance and reads as the first appearance of serious intraday selling.
- **Shooting star** (https://www.luxalgo.com/library/concept/shooting-star/): Both are bearish alerts at highs, but the shooting star carries its long shadow above the body, recording a failed push higher; the hanging man's shadow is below, recording an intraday break that was bought back.
- **Pin bar** (https://www.luxalgo.com/library/concept/pin-bar/): The pin bar is the bar-chart generalization of long-shadow rejection candles and is usually traded in the direction opposite its tail; the hanging man is the specific case where a lower tail after an uptrend is read bearishly, against the tail's naive direction.

## FAQ

### Why is the hanging man bearish if the candle closed near its high?

Because of what happened on the way. After a long advance, the deep intraday break shows sellers can move the market at these levels for the first time. The recovered close is why the classical treatment demands bearish confirmation before acting.

### What confirms a hanging man?

The standard rule is a following session that closes below the hanging man's real body. Some traders additionally want a gap lower or elevated volume. Without confirmation the pattern has a poor standalone record.

### What is the difference between a hanging man and a hammer?

Only location. The same small-body, long-lower-shadow candle is a hammer after a decline and a hanging man after an advance. Context decides the label and the expected implication.

### Does the color of the hanging man's body matter?

Marginally. A down-close (red body) is traditionally considered slightly more bearish because sellers held some of their gains, but both colors qualify, and confirmation matters far more than color.

## Implementations in the Library

- Hanging Man (LuxAlgo): https://www.luxalgo.com/library/indicator/hanging-man/

## Related concepts

- Hammer: https://www.luxalgo.com/library/concept/hammer/
- Bullish/bearish Engulfing: https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/
- Shooting Star: https://www.luxalgo.com/library/concept/shooting-star/
- Doji: https://www.luxalgo.com/library/concept/doji/
- Gravestone Doji: https://www.luxalgo.com/library/concept/gravestone-doji/
- Dragonfly Doji: https://www.luxalgo.com/library/concept/dragonfly-doji/
- Spinning Top: https://www.luxalgo.com/library/concept/spinning-top/
- Marubozu: https://www.luxalgo.com/library/concept/marubozu/
- Inverted Hammer: https://www.luxalgo.com/library/concept/inverted-hammer/
- Harami: https://www.luxalgo.com/library/concept/harami/

---

Source: https://www.luxalgo.com/library/concept/hanging-man/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/