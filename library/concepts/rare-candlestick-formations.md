# Rare Candlestick Formations

Also known as: advance block, deliberation, three stars in the south, unique three-river bottom, concealing baby swallow, side-by-side white lines, separating lines, meeting/counterattack lines, stick sandwich, homing pigeon, descending hawk, ladder top/bottom, upside gap two crows, three-line strike, 8–10 new price lines.
A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Rare Candlestick Formations?

Rare candlestick formations are the long tail of the Japanese candlestick catalog: patterns like the advance block, deliberation, three stars in the south, unique three-river bottom, concealing baby swallow, stick sandwich, homing pigeon, counterattack lines, upside-gap two crows, and three-line strike. Each is defined by a strict sequence of body sizes, colors, gaps, and shadow relationships. Most are variations on familiar mechanics: the homing pigeon is a harami built from two bearish candles (the [inside bar](https://www.luxalgo.com/library/concept/inside-bar/) strips the same idea down to pure range), the advance block is a three-candle advance with shrinking bodies and lengthening upper shadows, and counterattack lines are opposite-colored candles meeting at the same close.

The catalog has a traceable lineage. Steve Nison introduced Japanese candlestick charting to Western traders with his 1991 book, and later encyclopedic references, notably Greg Morris's pattern catalog and Thomas Bulkowski's statistical encyclopedia of candlesticks, standardized the definitions and counted occurrences across large stock databases. Those counts confirmed what the definitions imply: several formations, the concealing baby swallow chief among them, print so seldom that decades of daily data yield only a handful of examples.

Their rarity is arithmetic. Every added condition (an exact gap, a matching close, a third or fourth qualifying candle) multiplies away candidates, and several formations require true opening gaps that almost never print in around-the-clock markets. That same rarity makes the statistics thin: samples are too small for dependable base rates, so the traditional bullish or bearish labels rest on the classical literature rather than on strong evidence.

Read as a group, the rare tail still teaches the grammar of the catalog, because nearly every exotic name encodes a familiar mechanic. Shrinking bodies inside an advance (advance block, deliberation) describe fading momentum, the same message a [morning star](https://www.luxalgo.com/library/concept/morning-star/)'s stalled middle candle delivers. Long lower shadows probing and failing beneath a decline (three stars in the south) echo the rejection logic of a [hammer](https://www.luxalgo.com/library/concept/hammer/) or [pin bar](https://www.luxalgo.com/library/concept/pin-bar/), while the homing pigeon's shrinking second body tells the same stalling story as any harami. And multi-candle sequences such as the three-line strike compress a small trend plus its full retracement into one unit, kin to the [two-bar reversal](https://www.luxalgo.com/library/concept/two-bar-reversal/).

## How to identify rare candlestick formations

Manual identification means checking strict conditions in order; most traders let a screener surface candidates, then verify by hand.

1. Establish the prior trend first: almost every formation in this group is defined relative to an existing advance or decline, and a textbook-perfect candle sequence without the required context does not qualify.
2. Check the specification candle by candle: body color and relative size, whether each open gaps beyond the prior body, and where each close lands. Near-misses are how most misidentifications happen.
3. Confirm the venue can even produce the pattern: formations requiring true opening gaps effectively exist only in markets that close between sessions, such as daily stock charts.
4. Run a full-catalog screener to surface candidates, then verify the flagged bars against the written definition rather than trusting the label.
5. Before acting, note the location relative to support, resistance, and trend stage, and wait for the confirmation candle the classical texts usually require, typically a close beyond the pattern's extreme.

## How traders use it

- For screener completeness: full-catalog scanners flag every recognized formation so nothing slips past, leaving the context judgment to the trader.
- As taxonomy: mapping a rare pattern back to its common relative (a [doji](https://www.luxalgo.com/library/concept/doji/)-based star, an [engulfing](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/) variant) usually explains its intended logic better than memorizing the exotic name.
- With reduced weight: given tiny historical samples, these are best treated as context notes beside structure and volume, not standalone signals.
- As confirmation-dependent triggers: classical sources generally want the next candle to close beyond the formation's extreme, a filter that removes many prints that would otherwise fail immediately.
- As training material: working out why the advance block warns during an uptrend, or why the three-line strike is classically filed as continuation, builds pattern literacy faster than memorizing names.

## Rare formations vs. the common canon

- **Candlestick Patterns** (https://www.luxalgo.com/library/concept/candlestick-patterns/): The umbrella topic. The common canon prints often enough to test statistically and trade with known base rates; the rare tail shares the same grammar of bodies, shadows, and gaps but not the sample sizes.
- **Bullish/bearish Engulfing** (https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/): The high-frequency archetype of the two-candle reversal: one body swallowing the prior one. Rare relatives such as counterattack lines keep the color clash but demand matching closes instead of engulfment, one strict condition that turns a routine occurrence into a rarity.
- **Morning Star** (https://www.luxalgo.com/library/concept/morning-star/): A common three-candle reversal whose ingredients (strong candle, stalled middle, strong opposite candle) reappear throughout the rare catalog. Learning it first makes formations like three stars in the south read as variations rather than new material.

## FAQ

### Why are some candlestick patterns so rare?

Because their definitions stack conditions. A pattern requiring three specific bodies, a gap, and a matching close only prints when every element lines up, and each extra requirement multiplies away candidates. Several also depend on opening gaps, which barely exist in forex and crypto. On daily stock charts they appear occasionally; elsewhere some formations may not print for years.

### Are rare candlestick patterns more reliable than common ones?

There is no good evidence either way, and that is the point: patterns appearing a handful of times per decade cannot produce statistically meaningful base rates. The classical bullish and bearish labels come from the traditional Japanese literature, not from large-sample testing, so treat a rare formation as a curiosity to confirm with other tools, not a stronger signal.

### What is a three-line strike?

Three consecutive candles in one direction followed by a fourth that opens beyond the third close and reverses through all three bodies. Classical texts file it as a continuation pattern in the direction of the first three candles, but published tests disagree about how it actually resolves, a tidy example of why rare-pattern statistics deserve caution.

### Do rare candlestick patterns appear in forex and crypto?

The gap-dependent ones mostly cannot, because continuous sessions leave no room for true opening [gaps](https://www.luxalgo.com/library/concept/gap-fill/) outside weekend breaks. Screeners that flag upside-gap two crows or concealing baby swallows on 24-hour markets are almost always running loosened definitions, which changes the pattern actually being tested.

### What is the rarest candlestick pattern?

The concealing baby swallow, four black candles with strict gap and shadow requirements, is the usual answer; in Bulkowski's large stock database it ranked among the least frequent formations. Rarity rankings differ by market and era, but any pattern demanding multiple gaps plus specific shadow geometry will sit near the bottom of the frequency table.

### Should I trade a rare pattern when my screener flags one?

Treat the flag as an invitation to analyze, not an order. Verify the print against the strict definition, check where it sits relative to structure and volume, wait for the confirmation close, and size the trade as if the exotic name adds nothing, because statistically it may not.

### What does the advance block pattern signal?

Three rising candles whose bodies shrink and whose upper shadows lengthen, classically read as an advance running out of force. The traditional interpretation is a warning to tighten stops or take profits on longs rather than an outright short signal, and like the rest of this group it usually needs a confirming candle before it counts.

## Implementations in the Library

- Rare Candlestick Formations (LuxAlgo): https://www.luxalgo.com/library/indicator/rare-candlestick-formations/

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

Source: https://www.luxalgo.com/library/concept/rare-candlestick-formations/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/