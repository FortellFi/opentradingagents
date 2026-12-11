# Hammer

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 4 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Hammer?

A hammer is a single-candle bullish reversal pattern from Japanese candlestick analysis. It prints after a decline: a small real body near the top of the range, a lower shadow conventionally at least twice the body's height, and little to no upper shadow. The mechanics are the point: sellers extended the move down intrabar, buyers absorbed the selling and drove price back up, and the session closed near its high, rejecting the lower prices on offer. Body color matters less than position; a close above the open is often read as marginally stronger, but a red hammer still counts.

Context is definitional, not optional. The identical candle without a preceding decline is not a hammer, and near the top of an advance the same shape is read as the bearish hanging man. Candlestick tradition also treats the hammer as a warning that needs proof: the pattern marks rejection of lows, not a completed [reversal](https://www.luxalgo.com/library/concept/reversal/), so classical practice waits for bullish confirmation on the next candle and gives extra weight to hammers that form at a [support level](https://www.luxalgo.com/library/concept/support-level/) or prior swing low rather than in open space. Hammers fail often enough that the confirmation step is not a formality.

## How to identify a Hammer

The pattern is defined by trend context plus candle geometry.

1. Require a preceding decline: a hammer is only a hammer after a downswing, because its meaning is rejection at the lows of a move.
2. Check the geometry: a lower shadow at least about twice the height of the real body, the body in the upper portion of the range, and at most a token upper shadow.
3. Grade the location: hammers into support, a prior low, or a [fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/) zone carry more weight than hammers with nothing beneath them.
4. Wait for confirmation: common conventions are a next candle that closes above the hammer's body or high, ideally on firm volume, before treating the low as defended.

## How traders use it

- As a long trigger at demand: hammer at support, entry on confirmation or a break of the hammer's high, stop below the hammer's low, since a close beneath the tail negates the rejection.
- As one input in a [confluence](https://www.luxalgo.com/library/concept/confluence-and-scoring-systems/) stack: hammer plus level plus a [volume spike](https://www.luxalgo.com/library/concept/volume-spike/) on the rejection bar is a common composite, with the candle supplying the trigger rather than the whole thesis.
- As a risk cue for shorts: a hammer forming at a logical target area is a standard prompt to tighten stops or cover, whatever one thinks of trading the reversal itself.
- In pattern scanners: the definition reduces to body-position and shadow-ratio arithmetic, so hammers are easy to code, and coded versions make the otherwise fuzzy thresholds explicit.

## Hammer vs similar patterns

- **Inverted Hammer** (https://www.luxalgo.com/library/concept/inverted-hammer/): Same context, mirrored geometry: after a decline, the inverted hammer's long shadow points up, showing an attempted rally that faded within the session. It is still read as a bottoming candidate, but the rejection logic is weaker, so confirmation matters even more.
- **Pin Bar** (https://www.luxalgo.com/library/concept/pin-bar/): A bullish pin bar at a low and a hammer are the same shape described by two schools. Pin bar is the western bar-pattern term, direction-agnostic and usually tied to a level; hammer is the candlestick term with a required downtrend context.
- **Doji** (https://www.luxalgo.com/library/concept/doji/): A dragonfly doji closes where it opened, leaving effectively no body above its long lower shadow, while the hammer keeps a small but real body. Both reject lower prices; the doji version is a purer statement of indecision.

## FAQ

### Is a hammer candlestick always bullish?

No. The hammer is a bullish pattern only in its defined context, after a decline, and even there it is a warning that lows were rejected, not a promise of reversal. The same shape near the top of an advance is the bearish hanging man. Most practice requires the next candle to confirm before acting.

### What confirms a hammer?

The usual requirements are a following candle that closes above the hammer's real body or above its high, location at support or a prior low rather than open space, and ideally expanded volume on or right after the hammer. Absent confirmation, a hammer is just one bar with a long lower shadow.

### Does the hammer's color matter?

Only marginally. The defining features are the long lower shadow and the small body near the top of the range; the pattern is valid whether the close is above or below the open. A green hammer, closing above its open, is often read as slightly stronger because buyers finished in control, but tradition accepts both.

## Implementations in the Library

- Candlestick Channels (LuxAlgo): https://www.luxalgo.com/library/indicator/candlestick-channels/
- Candlestick Structure (LuxAlgo): https://www.luxalgo.com/library/indicator/candlestick-structure/
- Reversal Candlestick Structure (LuxAlgo): https://www.luxalgo.com/library/indicator/reversal-candlestick-structure/
- Swing Highs/Lows & Candle Patterns (LuxAlgo): https://www.luxalgo.com/library/indicator/swing-highs-lows-candle-patterns/

## Related concepts

- Bullish/bearish Engulfing: https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/
- Shooting Star: https://www.luxalgo.com/library/concept/shooting-star/
- Doji: https://www.luxalgo.com/library/concept/doji/
- Gravestone Doji: https://www.luxalgo.com/library/concept/gravestone-doji/
- Dragonfly Doji: https://www.luxalgo.com/library/concept/dragonfly-doji/
- Spinning Top: https://www.luxalgo.com/library/concept/spinning-top/
- Marubozu: https://www.luxalgo.com/library/concept/marubozu/
- Hanging Man: https://www.luxalgo.com/library/concept/hanging-man/
- Inverted Hammer: https://www.luxalgo.com/library/concept/inverted-hammer/
- Harami: https://www.luxalgo.com/library/concept/harami/

---

Source: https://www.luxalgo.com/library/concept/hammer/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/