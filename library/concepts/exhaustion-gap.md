# Exhaustion Gap

A Chart & Candlestick Patterns concept (Gap taxonomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an Exhaustion Gap?

An exhaustion gap is a price gap that appears late in an extended trend and marks its final push rather than its continuation. After a long advance, the last holdouts capitulate into buying, price jumps over a level on heavy volume, and then the move stalls: there is nobody left to buy. The mirror image ends downtrends, where a final panic gap lower flushes out the last sellers. The name records what the gap reveals, a trend that has spent its fuel.

The gap belongs to the classical taxonomy popularized by Edwards and Magee, which sorts gaps by their position in a trend: the [breakaway gap](https://www.luxalgo.com/library/concept/breakaway-gap/) starts a move, the [runaway gap](https://www.luxalgo.com/library/concept/runaway-gap/) extends it, and the exhaustion gap ends it. The catch is that the three can look identical on the day they print. Classification is largely retrospective, and the exhaustion gap in particular is confirmed by what happens next: it tends to be filled quickly, often within a few sessions, whereas continuation gaps tend to hold.

Traders care because a genuine exhaustion gap is one of the few chart events that flags a trend's terminal phase while emotion is at its peak. It often coincides with [climactic action](https://www.luxalgo.com/library/concept/climactic-moves/), a volume spike, and wide-range bars, and when price gaps back down across the same zone a few days later it leaves an [island reversal](https://www.luxalgo.com/library/concept/island-reversal/), one of the stronger classical reversal signatures.

## How to identify an exhaustion gap on a chart

Position in the trend and the behavior after the gap matter more than the gap itself.

1. Locate the gap late in a mature, extended trend, typically after the move has already accelerated and often after one or more earlier gaps in the same direction.
2. Look for climactic context: unusually heavy volume on the gap day, a wide-range bar, and price stretched far from its moving averages.
3. Watch the follow-through: an exhaustion gap tends to produce little or no further progress, and price frequently closes back inside the gap within a few sessions.
4. Treat a quick [gap fill](https://www.luxalgo.com/library/concept/gap-fill/) as the confirming evidence; continuation gaps tend to resist filling while the trend persists.
5. If price later gaps in the opposite direction across the same area, the isolated bars form an island reversal, strengthening the exhaustion reading.

## How traders use it

- As a warning to holders: longs in an extended trend often tighten stops or take partial profits when a late-trend gap prints on climactic volume, since the risk of a sharp reversal is elevated even if the top is not in.
- As a reversal setup after confirmation: rather than fading the gap immediately, many traders wait for price to close back inside the gap or complete an island reversal before positioning against the old trend.
- As a filter against chasing: a gap arriving after a long run is a poor candidate for [gap-and-go](https://www.luxalgo.com/library/concept/gap-and-go/) continuation tactics, so gap position within the trend is checked before momentum entries.
- With honest limits: exhaustion can only be distinguished from continuation after the fact, and strong trends sometimes print several gaps that each look terminal, so acting on the label without confirmation invites repeated early fades.

## Exhaustion gaps vs. other gap types

- **Breakaway Gap** (https://www.luxalgo.com/library/concept/breakaway-gap/): A breakaway gap launches a new trend out of a base and tends to stay unfilled; an exhaustion gap ends an old trend and tends to fill quickly.
- **Runaway Gap** (https://www.luxalgo.com/library/concept/runaway-gap/): A runaway gap prints mid-trend on healthy but not climactic volume and holds; exhaustion arrives after the move is stretched and fails to follow through.
- **Island Reversal** (https://www.luxalgo.com/library/concept/island-reversal/): An island reversal is what an exhaustion gap becomes when a second gap in the opposite direction strands the intervening bars; it is the confirmed form of the same event.
- **Common Gap** (https://www.luxalgo.com/library/concept/common-gap/): A common gap occurs inside a range with no trend to exhaust, carries little information, and also fills quickly, so fill speed alone cannot separate the two; trend context does.

## FAQ

### How do I know a gap is an exhaustion gap and not a continuation gap?

In real time you usually cannot know for certain. The evidence accumulates afterward: failure to make further progress, a quick fill of the gap, and ideally a reversal gap forming an island are what confirm the label.

### Do exhaustion gaps always get filled?

No signal is certain, but rapid filling is the defining tendency; classical literature treats a fill within a few sessions as the main confirming trait. A gap that holds for weeks was probably a continuation gap.

### Is high volume required?

Heavy, often climactic volume is typical because the gap represents the crowd's final rush in, but volume conventions vary by market, and thin instruments can exhaust with less dramatic prints.

### Should I short an exhaustion gap immediately?

Fading it on the gap day is aggressive, since strong trends can extend through what looks terminal. Most practitioners wait for price to re-enter the gap or for an island reversal before trading against the trend.

## Implementations in the Library

- Exhaustion Gap (LuxAlgo): https://www.luxalgo.com/library/indicator/exhaustion-gap/

## Related concepts

- Gap Fill: https://www.luxalgo.com/library/concept/gap-fill/
- Common Gap: https://www.luxalgo.com/library/concept/common-gap/
- Breakaway Gap: https://www.luxalgo.com/library/concept/breakaway-gap/
- Runaway Gap: https://www.luxalgo.com/library/concept/runaway-gap/
- Gap-and-go: https://www.luxalgo.com/library/concept/gap-and-go/
- Weekend Gap: https://www.luxalgo.com/library/concept/weekend-gap/

---

Source: https://www.luxalgo.com/library/concept/exhaustion-gap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/