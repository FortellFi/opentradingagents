# FVG Behavior Rules

Also known as: respect/disrespect, first presented FVG, displacement-leg FVGs.
A Smart Money Concepts / ICT concept (Imbalance taxonomy) in the LuxAlgo Library, with 7 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are FVG Behavior Rules?

FVG behavior rules are the conventions Smart Money Concepts / ICT traders layer on top of the basic [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) definition to decide which gaps matter and what price is expected to do with them. Not every three-candle imbalance is treated equally. The rules classify gaps by origin (formed inside a [displacement](https://www.luxalgo.com/library/concept/displacement/) leg, at a session open, straight off a stop run) and by order, with the first gap presented after a chosen anchor (commonly the New York open) ranked above everything that forms later. They then grade the reaction: a gap is respected when price trades into it and continues in the original direction, and disrespected when price closes through the far side, at which point many traders re-label the span an [inversion FVG](https://www.luxalgo.com/library/concept/inversion-fvg/) and flip its role.

Two further rules refine the read. Depth: a fill that reaches only the gap's midpoint ([consequent encroachment](https://www.luxalgo.com/library/concept/consequent-encroachment/)) still counts as respect, so many traders watch the midpoint rather than the far edge as the line between a shallow, healthy retest and a fill deep enough to question the gap. Expectation: gaps born of genuine urgency (breakaway gaps leaving a base or a sweep) are not expected to fill and stand as evidence of strength, while ordinary gaps are expected to rebalance eventually, sometimes on the very next candle (the [immediate rebalance](https://www.luxalgo.com/library/concept/immediate-rebalance/) case, usually read as continuation rather than weakness). None of this is standardized: the labels come from mentorship material, and different sources draw the lines differently, so treat the rules as shared vocabulary for describing gap behavior, not a fixed rulebook.

## How traders use it

- As a quality filter: instead of trading every imbalance, traders keep only gaps formed by displacement through a meaningful level or inside a recognized time window, and discard those printed in quiet, two-way conditions.
- To rank entries within a session: the first presented FVG after the chosen anchor becomes that window's reference entry zone; later, overlapping gaps are treated as progressively lower quality.
- To grade reactions in real time: respect at the edge or the midpoint keeps the original bias intact, while a close through the far side flips the gap's role, so it is watched as a candidate inversion setup rather than simply written off as invalidated.
- To set expectations per gap type: a breakaway gap is left open as evidence of strength (and sometimes becomes a target from the other side), a rebalancing gap is watched as an entry, and a gap that fills at once is read as the market squaring up before continuing.

## FVG behavior rules vs neighboring gap concepts

- **Fair Value Gap** (https://www.luxalgo.com/library/concept/fair-value-gap/): The FVG defines the object (three candles, an untraded span). Behavior rules are everything layered on top: which gaps to keep, how deep a fill may go, and what respect or disrespect implies for bias.
- **Inversion FVG** (https://www.luxalgo.com/library/concept/inversion-fvg/): An inversion FVG is one specific outcome the rules anticipate: the disrespect case codified. A gap traded fully through flips role, former support acting as resistance or the reverse.
- **Consequent Encroachment** (https://www.luxalgo.com/library/concept/consequent-encroachment/): Consequent encroachment is a level inside the gap: its 50% midpoint. The behavior rules use it as the boundary between a shallow, healthy fill and one deep enough to question the gap.

## FAQ

### What is the first presented fair value gap?

It is the first FVG that forms after a chosen anchor, most commonly the 9:30 New York open, though some traders anchor to a killzone or to the start of a displacement leg. It gets priority because it is the earliest imbalance of the new window, so it is tracked as that session's reference entry zone. Sources disagree on the anchor, so check which definition a given model uses.

### What does it mean when a fair value gap is respected?

Respect means price returned to the gap, traded part of the way in (often only to the midpoint), and then continued in the gap's original direction. Disrespect is the opposite: a candle closes beyond the far edge, and the gap is considered violated. Many traders then watch the same span as an inversion FVG, expecting it to act in the opposite role.

### Do FVG behavior rules make gaps more reliable?

They narrow the set you trade, which is a filtering benefit, but they do not guarantee outcomes: respected gaps fail, breakaway gaps sometimes fill, and first-presented gaps trade straight through on trend days. There are no dependable published hit rates for these classifications, so most traders pair the rules with structure, time-of-day context, and a defined invalidation rather than trusting a label alone.

## Implementations in the Library

- ICT Immediate Rebalance (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-immediate-rebalance/
- Breakaway Fair Value Gaps (LuxAlgo): https://www.luxalgo.com/library/indicator/breakaway-fair-value-gaps/
- FVG Instantaneous Mitigation Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-instantaneous-mitigation-signals/
- FVG Price & Volume Graph (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-price-volume-graph/
- ICT Immediate Rebalance Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-immediate-rebalance-toolkit/
- Fair Value Gap Absorption Indicator (LuxAlgo): https://www.luxalgo.com/library/indicator/fair-value-gap-absorption-indicator/
- Fair Value Gaps Mitigation Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/fair-value-gaps-mitigation-oscillator/

## Related concepts

- Fair Value Gap: https://www.luxalgo.com/library/concept/fair-value-gap/
- Inversion FVG: https://www.luxalgo.com/library/concept/inversion-fvg/
- Immediate Rebalance: https://www.luxalgo.com/library/concept/immediate-rebalance/
- Balanced Price Range: https://www.luxalgo.com/library/concept/balanced-price-range/
- Implied FVG: https://www.luxalgo.com/library/concept/implied-fvg/
- Volume Imbalance: https://www.luxalgo.com/library/concept/volume-imbalance/
- Opening Gap: https://www.luxalgo.com/library/concept/opening-gap/
- New Day Opening Gap: https://www.luxalgo.com/library/concept/new-day-opening-gap/
- New Week Opening Gap: https://www.luxalgo.com/library/concept/new-week-opening-gap/
- Consequent Encroachment: https://www.luxalgo.com/library/concept/consequent-encroachment/

---

Source: https://www.luxalgo.com/library/concept/fvg-behavior-rules/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/