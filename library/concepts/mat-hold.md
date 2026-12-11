# Mat Hold

A Chart & Candlestick Patterns reference entry (Candlestick catalog) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is a Mat Hold?

The mat hold is a five-candle continuation pattern from the Japanese candlestick catalog, and one of its rarer entries. The bullish form starts with a long white candle in an uptrend, followed by a gap up into a small dark candle. Two more small candles drift lower from there, typically holding inside or near the first candle's range, and the fifth candle is another long white body that closes at a new high for the sequence. The message is that a three-session pullback attracted no real selling: the dip stayed shallow, and the trend resumed from above or near where it paused.

Structurally it is a close cousin of the [rising/falling three methods](https://www.luxalgo.com/library/concept/rising-falling-three-methods/), with two distinctions in the classical description: the mat hold opens its pause with a gap, and its small candles are allowed to dip somewhat below the first candle's close rather than being fully contained. The gap matters because it shows initial continuation strength before the rest, which is why the pattern is traditionally graded slightly stronger than the three methods. The pattern reached Western readers through Steve Nison's work introducing Japanese candlestick analysis in the early 1990s.

Traders care about it for the same reason they care about any well-formed [continuation](https://www.luxalgo.com/library/concept/continuation/) structure: it offers a with-trend entry after a defined, contained rest, with an invalidation level (the low of the pause) that is close by. The honest caveats are that strict mat holds are rare, that most charting platforms and texts describe only the bullish version even though a bearish mirror can be defined, and that its rarity means published statistics rest on small samples.

## How to identify a mat hold on a chart

The pattern is a specific five-candle sequence; the fewer liberties taken with it, the more it means.

1. Establish context first: the pattern is a continuation signal, so price should already be in an uptrend when the first long white candle prints.
2. Check the gap: the second candle should open above the first candle's close, giving a small dark body that gaps up before the pullback begins.
3. Watch the pause: candles two through four are small-bodied and drift lower, staying above the first candle's low; a dip slightly below the first close is tolerated in most descriptions.
4. Require the resolution candle: the fifth candle is a long white body closing above the highs of the sequence, confirming the trend has resumed.
5. Place invalidation at the low of the pause; a close beneath it means the pullback was deeper than the pattern allows.

## How traders use it

- As a with-trend entry trigger: traders enter on or after the fifth candle's strong close, treating the pattern as evidence that a routine [pullback](https://www.luxalgo.com/library/concept/pullback/) has completed without damaging the trend.
- As a stop-placement template: the low of the three small candles is the natural invalidation point, keeping risk tight relative to the resumed move.
- As a scanner condition with relaxed rules: because strict mat holds are scarce, many implementations loosen the gap requirement or the containment rule, which increases signal count at the cost of fidelity to the classical form.
- As a strength read versus the three methods: the opening gap suggests buyers were aggressive even before the rest, so some traders weight a mat hold above an equivalent three methods, while accepting that neither pattern removes the need for trend and level context.

## Mat hold vs related continuation patterns

- **Rising/falling three methods** (https://www.luxalgo.com/library/concept/rising-falling-three-methods/): The three methods contains its small candles fully inside the first candle's range and has no gap; the mat hold gaps up into its pause and tolerates a slightly deeper dip. In practice many scanners blur the two.
- **Upside/downside Tasuki gap** (https://www.luxalgo.com/library/concept/upside-downside-tasuki-gap/): The Tasuki gap is a three-candle continuation built around a gap that is partially closed but not filled; the mat hold is a five-candle structure where the gap opens a multi-bar rest before resumption.
- **Bull/bear flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): A flag is the Western bar-chart analogue: an impulse followed by a small counter-trend drift and a breakout. The mat hold encodes roughly the same behavior with fixed candle counts and body-size rules.

## FAQ

### Is the mat hold bullish or bearish?

The classical pattern is bullish, a continuation signal within an uptrend. A bearish mirror (gap down, small rising candles, long dark resolution candle) can be defined and some platforms scan for it, but the traditional literature emphasizes the bullish form.

### How rare is the mat hold?

Genuinely rare in its strict form, mostly because the gap requirement filters out continuously traded markets where opens seldom gap. Relaxed definitions find it more often, but those signals are really closer to the rising three methods.

### Does the mat hold need volume confirmation?

The classical definition is price-only. Many practitioners still prefer light volume on the three small candles and expansion on the fifth, the same convention applied to most continuation patterns, but that is a preference rather than part of the pattern.

### What invalidates a mat hold?

A close below the low of the pause, or a pullback that runs materially below the first candle's low before the fifth candle prints. At that point the structure is a failed continuation, not a resting trend.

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

Source: https://www.luxalgo.com/library/concept/mat-hold/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/