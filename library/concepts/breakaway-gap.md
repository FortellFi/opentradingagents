# Breakaway Gap

A Chart & Candlestick Patterns concept (Gap taxonomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Breakaway Gap?

A breakaway gap is the gap that starts a move. In the classical four-gap taxonomy (common, breakaway, runaway, exhaustion), it is the one that opens beyond the boundary of a recognizable structure, such as a trading range, a [triangle](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/) boundary, or the neckline of a [double top or bottom](https://www.luxalgo.com/library/concept/double-top-bottom/), leaving an untraded window behind, and it typically arrives with a clear volume expansion. The gap itself is the breakout: price jumps from ranging to trending without auctioning the levels in between.

The taxonomy comes from the classical stock-charting literature. Richard Schabacker sorted gaps by their position within a trend in the early 1930s, and Edwards and Magee carried the framework into Technical Analysis of Stock Trends (1948): common gaps inside congestion, breakaway gaps at the start of a move, runaway (or measuring) gaps near its middle, and exhaustion gaps at its end. The breakaway type arguably carries the most structural information of the four: it marks the moment a market leaves an area of accepted value.

Mechanically, the gap prints when the balance of orders shifts between sessions faster than price can adjust continuously. Earnings, news, or the exhaustion of one side of a long congestion leaves the next open trading away from the prior close, and everyone who meant to transact inside the skipped window went unfilled. That unfinished business is why the window's edges are watched afterward: trapped positions and unfilled orders give the gap its later relevance as support or resistance.

In the classical account, breakaway gaps are among the least likely of the gap types to fill quickly, because the imbalance that created them marks the start of new commitment rather than noise inside a range. None of that is assured. A breakaway gap that fills fast and completely is evidence the classification was wrong: either a common gap mislabeled, or a breakout that failed.

## How to identify a breakaway gap on a chart

The label depends on context, so identification starts with the structure the gap escapes, not with the gap itself.

1. Map the prior structure first: a multi-week trading range, a triangle or [rising or falling wedge](https://www.luxalgo.com/library/concept/rising-falling-wedge/) nearing its apex, or a completed top or base with a defined neckline.
2. Look for an open beyond that boundary leaving visible untraded space against the prior bar's range, so a genuine window exists rather than just a strong open.
3. Check volume: breakaway gaps classically arrive on a clear expansion versus recent sessions, while a quiet gap inside congestion is better filed as common.
4. Watch the next sessions: continued trade away from the structure, often on a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/), supports the breakaway read, while a prompt close back inside argues against it.
5. Mark the gap's upper edge, lower edge, and midpoint; these become the reference levels for any later retest into the window.

## How traders use it

- As breakout confirmation: gapping out of a base on expanded volume is read as stronger evidence of commitment than an intrabar poke through the same boundary.
- As a level source: the gap's edges and midpoint are treated as support after an upside break (resistance after a downside one), so retests into the window are watched as continuation entries, with no assurance the window holds.
- As a fill filter: classifying a gap as breakaway rather than common flips the default expectation away from an immediate [gap fill](https://www.luxalgo.com/library/concept/gap-fill/), which changes whether the gap is faded or followed.
- As a stop anchor: traders positioned with the break often trail stops beyond the far edge of the window, since a complete fill plus acceptance back inside the old structure voids the breakaway premise.
- In measured-move work: objectives projected from the broken pattern carry more weight when the exit came on a breakaway gap, which argues the resolution was decisive.
- With candlestick context: the gap day's close is read alongside [candlestick patterns](https://www.luxalgo.com/library/concept/candlestick-patterns/), where a strong close supports the break and a [doji](https://www.luxalgo.com/library/concept/doji/) or long rejection wick warns the gap is being sold into.

## Breakaway gap vs related concepts

- **Gap Fill** (https://www.luxalgo.com/library/concept/gap-fill/): Gap fill is the behavior, not the pattern: price returning through the window. A breakaway classification lowers the expectation of a quick fill, and a fast, complete fill with no follow-through is the standard evidence against the label.
- **Wide-range Bar** (https://www.luxalgo.com/library/concept/wide-range-bar/): A wide-range bar covers similar distance continuously, auctioning every price. A breakaway gap skips those prices entirely, which is why the untraded window itself becomes a mapped level while a big bar's interior usually does not.
- **Double Top/bottom** (https://www.luxalgo.com/library/concept/double-top-bottom/): A double top or bottom supplies the neckline; the breakaway gap is one way price can leave it. A gapped neckline break is conventionally read as stronger than a drift through the same level, though the measured objective comes from the pattern, not the gap.

## FAQ

### Do breakaway gaps get filled?

Sometimes, but the classical expectation is that they resist filling for longer than common gaps, because they mark the start of a new trend rather than noise inside a range. Neither outcome is assured. A fast, complete fill with no follow-through is usually read as evidence the break failed or the gap was misclassified.

### How do I tell a breakaway gap from a common gap?

Location, volume, and follow-through. A breakaway gap opens through the boundary of a defined structure on expanded volume and keeps going; a common gap opens inside an established range on unremarkable volume and fades. The label is partly retrospective: if the break holds, it was breakaway; if price fills the window and stalls, it was common.

### What are the four types of gaps in technical analysis?

Common, breakaway, runaway (also called measuring), and exhaustion. Common gaps occur inside congestion and tend to fill quickly; breakaway gaps launch a move out of structure; runaway gaps print mid-trend as a move accelerates; exhaustion gaps come late and often precede a stall or reversal.

### Does a breakaway gap need high volume?

Classical descriptions attach expanded volume to genuine breakaway gaps, and a gap on unremarkable volume deserves more suspicion. Volume is supporting evidence rather than a strict requirement, and follow-through in later sessions remains the more decisive test.

### Do breakaway gaps appear in forex and crypto?

Rarely, because gaps need a pause in trading. Forex gaps mainly over weekends, and continuously traded crypto spot barely gaps, though session-based venues such as CME futures do. In continuous markets the closest analogue is a high-momentum breakout bar.

### Is a breakaway gap bullish or bearish?

Either. The name describes the gap's role, starting a move out of structure, not its direction. An upside gap through resistance is bullish; a downside gap through support is bearish.

## Implementations in the Library

- Breakaway Fair Value Gaps (LuxAlgo): https://www.luxalgo.com/library/indicator/breakaway-fair-value-gaps/

## Related concepts

- Gap Fill: https://www.luxalgo.com/library/concept/gap-fill/
- Common Gap: https://www.luxalgo.com/library/concept/common-gap/
- Runaway Gap: https://www.luxalgo.com/library/concept/runaway-gap/
- Exhaustion Gap: https://www.luxalgo.com/library/concept/exhaustion-gap/
- Gap-and-go: https://www.luxalgo.com/library/concept/gap-and-go/
- Weekend Gap: https://www.luxalgo.com/library/concept/weekend-gap/

---

Source: https://www.luxalgo.com/library/concept/breakaway-gap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/