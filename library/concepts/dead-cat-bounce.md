# Dead-cat Bounce

Also known as: DCB, inverted dead-cat bounce.
A Chart & Candlestick Patterns concept (Continuation chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Dead-cat Bounce?

A dead-cat bounce is a short-lived recovery after a steep collapse that fails and gives way to further decline. The name comes from the market saying that even a dead cat will bounce if it falls from a great height; its earliest widely cited appearance in print is a December 1985 Financial Times report on the Singapore and Malaysian stock markets, which kept falling after the rebound it described. In loose usage the label covers any relief rally inside a downtrend, and it is always applied in hindsight: a bounce only becomes a dead-cat bounce once it fails.

Thomas Bulkowski gave the term a testable definition as an event pattern in the second edition of his Encyclopedia of Chart Patterns. His version starts with a one-day collapse, a stock closing 15 to 70 percent below the prior day's close, usually on a downward gap. Price often keeps sliding for a few more sessions to an event trend low, then bounces, then rolls over into a post-bounce decline that in most of his samples carried price below the event low. The book's third edition drops event patterns, but his pattern site still documents the definition.

The mechanics explain why the bounce happens even when the bad news is real. A collapse that ends in [capitulation](https://www.luxalgo.com/library/concept/climactic-moves/) exhausts the urgent sellers and leaves short sellers on large gains, so covering and bargain-hunting lift price off the low. Nothing in that flow repairs the reason for the collapse. When the buying dries up, holders trapped by the gap sell into the higher prices, and the decline resumes.

## How to identify a dead-cat bounce

Bulkowski's event version on a single stock is the strict form; the same sequence on an index is the loose form.

1. Find the event: a one-day collapse, often on bad news such as an earnings miss, in Bulkowski's terms a close 15 to 70 percent below the prior close, usually on a downward gap.
2. Mark the event trend low; price often extends lower for several sessions after the event day before a low holds.
3. Watch the bounce: a rebound that retraces part of the collapse but stalls below the pre-event price, often under the gap and on lighter volume than the collapse.
4. Look for the failure: the bounce rolls over into a lower high, the bearish step in [swing structure](https://www.luxalgo.com/library/concept/swing-structure-grammar/), and heads back toward the event low.
5. Settle the label only in hindsight: a break of the event trend low confirms it, and until then the bounce could still be the start of a bottom.

## How traders use it

- As an exit for trapped holders: Bulkowski's suggestion for owners is to sell into the bounce, near its peak if it can be judged, rather than at the event low.
- As a short setup for experienced traders: short the bounce's failure, after a lower high or a rejection at the gap, with the stop above the bounce high and the event low as the first objective.
- As a brake on bottom-fishing: buying the first rebound after a collapse is the trade this pattern punishes. Bulkowski limits bounce buying to short-term swing trades near the event low after very large declines, which he puts at over 30 percent.
- As a structure test: a rebound that reclaims the gap and then holds a higher low argues for a base or a [V-bottom](https://www.luxalgo.com/library/concept/v-top-v-bottom/); one that fails into a lower high argues for continuation.

## Dead-cat bounce vs related moves

- **Bull/bear Flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): A bear flag is a brief, shallow drift after a sharp pole that resolves quickly in the pole's direction. A dead-cat bounce is a larger rebound after an event collapse, defined by its failure rather than by a channel shape.
- **Pullback** (https://www.luxalgo.com/library/concept/pullback/): A pullback is any countertrend move inside an intact trend; the dead-cat bounce is the specific case after a collapse, named for the expectation that the low will be revisited.
- **V-top/V-bottom** (https://www.luxalgo.com/library/concept/v-top-v-bottom/): A V-bottom is the opposite outcome: the rebound retraces the collapse at comparable speed and keeps going. A dead-cat bounce recovers only part of the decline before failing.
- **Exhaustion Gap** (https://www.luxalgo.com/library/concept/exhaustion-gap/): An exhaustion gap ends a move, so its extreme should hold. When a bounce fails and the event low breaks, the gap was not exhaustion.

## FAQ

### How do you tell a dead-cat bounce from a real bottom?

Not with certainty while the bounce is underway. Rebounds that stall below the gap, fade on lighter volume and turn into a lower high lean toward a dead cat; rebounds that reclaim the gap and hold a higher low lean toward a bottom. The break or hold of the event low decides it.

### How long does a dead-cat bounce last?

It varies. In Bulkowski's event samples the bounce typically took a few weeks to peak and the decline that followed ran longer, but individual cases range from days to months, and market-wide relief rallies follow no fixed schedule.

### What is an inverted dead-cat bounce?

Bulkowski's mirror-image event pattern: a stock jumps sharply on news, roughly 5 to 20 percent or more in a day, then gives the gain back at a slower pace.

## Implementations in the Library

- Dead Cat Bounce (LuxAlgo): https://www.luxalgo.com/library/indicator/dead-cat-bounce/

## Related concepts

- Rising/falling Wedge: https://www.luxalgo.com/library/concept/rising-falling-wedge/
- Bull/bear Flag: https://www.luxalgo.com/library/concept/bull-bear-flag/
- Pennant: https://www.luxalgo.com/library/concept/pennant/
- Rectangle: https://www.luxalgo.com/library/concept/rectangle/
- Channel Continuation: https://www.luxalgo.com/library/concept/channel-continuation/
- Cup & Handle: https://www.luxalgo.com/library/concept/cup-and-handle/
- Scallop: https://www.luxalgo.com/library/concept/scallop/
- Measured-move Up/down: https://www.luxalgo.com/library/concept/measured-move-up-down/
- Ascending/descending/symmetrical Triangle: https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/
- High Tight Flag: https://www.luxalgo.com/library/concept/high-tight-flag/

---

Source: https://www.luxalgo.com/library/concept/dead-cat-bounce/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/