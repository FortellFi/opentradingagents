# Mitigation Block

A Smart Money Concepts / ICT concept (Order blocks) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a mitigation block?

A mitigation block is an order-block variant from Inner Circle Trader (ICT) vocabulary. It forms when price attempts to continue a trend, fails to take out the prior extreme, and then breaks structure in the opposite direction. In the bearish case, price makes a lower high, failing to exceed the previous swing high, then breaks below the prior low; the last up-closing candle or group of candles before that failed swing becomes the bearish mitigation block. When price later returns to it, the zone is expected to act as resistance. The bullish case mirrors this around a failed lower swing.

The stated logic is in the name. Traders who bought into the failed rally are trapped when structure breaks against them; when price rallies back to their entry area, they sell to escape at or near break-even, mitigating the loss. That exit flow, plus new positioning by trend traders, supplies the reaction at the zone. Like most order-flow narratives attached to [order blocks](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/), this is a plausible story rather than an observable fact, and the practical claim is simply that these zones often produce reactions.

The defining detail that separates a mitigation block from its near twin, the [breaker block](https://www.luxalgo.com/library/concept/breaker-block/), is the failed swing. A breaker forms when the final swing sweeps beyond the prior extreme before reversing; a mitigation block forms when the swing falls short of it. Traders care about the distinction mainly because the sweep version comes with trapped breakout traders as well, which many consider the stronger setup.

## How to identify a mitigation block on a chart

The sequence matters more than the candle: a failed swing followed by a structural break.

1. Establish the reference extreme: the prior swing high in an uptrend or swing low in a downtrend.
2. Watch the next swing fail: for a bearish mitigation block, price prints a lower high without trading above the reference high. Any sweep of the extreme reclassifies the setup as a potential breaker.
3. Confirm the shift: price must then [break structure](https://www.luxalgo.com/library/concept/break-of-structure/) beyond the opposite swing, ideally with displacement, marking a [change of character](https://www.luxalgo.com/library/concept/change-of-character/).
4. Mark the block: the last opposing candle or candles that launched the failed swing, using the same [refinement choices](https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/) as any order block, full range or body-only.
5. Trade the return: watch for rejection when price retraces into the zone, with invalidation on acceptance through its far side.

## How traders use it

- As a continuation entry after a trend change: once structure shifts, the retracement into the mitigation block offers an entry in the new direction with a stop beyond the zone or beyond the failed swing.
- As part of a reversal checklist: a failed swing, a displacement break, and a return to the block is a complete sequence some traders require in full before acting, rather than trading the zone in isolation.
- As a confluence layer: mitigation blocks that overlap a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) or a higher-timeframe level are generally weighted more heavily than a lone zone.
- With honest expectations: zones fail regularly, first tests are treated as more reliable than repeat visits in most order-block frameworks, and acceptance through the block is the signal to stand down rather than argue.

## Mitigation block vs related order-block concepts

- **Breaker block** (https://www.luxalgo.com/library/concept/breaker-block/): Both form around a reversal with a structural break. The breaker's final swing sweeps the prior extreme first; the mitigation block's swing fails short of it. Sweep means breaker, failure means mitigation block.
- **Bullish and bearish order blocks** (https://www.luxalgo.com/library/concept/bullish-bearish-order-block/): A standard order block is the last opposing candle before a strong move, typically traded with the prevailing trend. A mitigation block is a specialized case defined by the failed swing and the structure break that follows it.
- **Reclaimed order block** (https://www.luxalgo.com/library/concept/reclaimed-order-block/): A reclaimed order block concerns a zone that has already been used or violated and later reasserts itself. A mitigation block is defined at formation by the failed-swing sequence, not by the zone's later history.

## FAQ

### What is the difference between a mitigation block and a breaker block?

The behavior of the final swing. A breaker forms after price sweeps the prior extreme and then reverses through structure; a mitigation block forms after price fails to reach the extreme before the reversal. Many traders prefer breakers because the sweep adds trapped breakout traders.

### Do I trade a mitigation block on the first touch?

Most frameworks weight the first return to the zone most heavily, reasoning that whatever resting interest exists is consumed with each test. Later touches are usually treated with more caution.

### Where does the stop go when trading a mitigation block?

Common choices are beyond the far side of the block or beyond the failed swing that created it. The second is wider but survives deeper probes into the zone.

### Are mitigation blocks reliable?

No zone-based technique is reliable in isolation. They produce reactions often enough to be tradeable within a structured plan, but they fail routinely, especially against strong momentum or when taken counter to higher-timeframe direction.

## Implementations in the Library

- Mitigation Blocks (LuxAlgo): https://www.luxalgo.com/library/indicator/mitigation-block/

## Related concepts

- Bullish/bearish Order Block: https://www.luxalgo.com/library/concept/bullish-bearish-order-block/
- Breaker Block: https://www.luxalgo.com/library/concept/breaker-block/
- Order Block Anatomy & Refinement: https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/
- Propulsion Block: https://www.luxalgo.com/library/concept/propulsion-block/
- Rejection Block: https://www.luxalgo.com/library/concept/rejection-block/
- Reclaimed Order Block: https://www.luxalgo.com/library/concept/reclaimed-order-block/

---

Source: https://www.luxalgo.com/library/concept/mitigation-block/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/