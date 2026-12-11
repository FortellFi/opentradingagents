# Role Reversal

Also known as: S/R flip.
A Support/Resistance & Levels concept (Horizontal S/R) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Role Reversal?

Role reversal, also called the polarity principle or the S/R flip, is the classical rule that a broken [support level](https://www.luxalgo.com/library/concept/support-level/) tends to act as resistance once price trades below it, and broken resistance tends to act as support once price is above. The standard behavioral story: traders who bought the old support and sat through the break look to exit near breakeven when price returns, sellers who covered too early re-enter, and breakout traders who missed the move leave orders at the old boundary. All of that interest clusters at the same price from the opposite side.

The classic expression is break, then [retest](https://www.luxalgo.com/library/concept/retest/), then continuation, and the logic recurs across schools: Smart Money Concepts' [breaker block](https://www.luxalgo.com/library/concept/breaker-block/) applies the same flip to order blocks. The honest caveat is that flips are a tendency, not a law. Some broken levels are never retested, some flips get run straight through, and a failed flip (price re-entering its old range and holding there) is itself evidence that the break was false.

Provenance and thickness both grade the flip. Levels with real transactional history, [prior period extremes](https://www.luxalgo.com/library/concept/prior-period-levels/), heavily traded shelf boundaries, well-tested range edges, carry the trapped positions and resting interest the behavioral story requires, while lines with no history flip weakly if at all; and the flip happens across a [zone](https://www.luxalgo.com/library/concept/s-r-zone/) rather than a tick, the old level's thickness carrying over to its new role, so grading tolerance belongs in the plan. Freshness applies too: the first return to a flipped level meets the fullest concentration of breakeven exits and re-entries, and each later test consumes part of it.

The playbook's edges are where discipline lives. Acceptance standards decide what counts as the flip holding, closes on the breakout side versus wick probes, reaction within a reasonable time; the failed flip is its own trade, price re-entering the old range and holding converting the setup into a false-break reversal with trapped breakout traders as fuel; and detection tools automate the bookkeeping, flip alerts and two-part supply-demand builds tracking which zones have changed roles. Formula levels join the game intraday, floor pivots and session opens flipping roles with the same grammar and shorter memories.

## How to identify a role reversal

A level with history, a decisive break, and a graded return: the sequence is the identification.

1. Start from a level with genuine history: multiple touches, real volume, a boundary the market demonstrably traded around.
2. Require a decisive break: full-bodied closes through the level, not a wick probe, since the flip thesis begins with a genuine change of hands.
3. Wait for the return from the far side, and treat the level as a zone whose old thickness carries into its new role.
4. Grade the reaction: prompt rejection in the breakout direction confirms the flip; hesitation, limp bounces, or re-entry into the old range degrade it.
5. Define the failure in advance: price accepted back inside the old range converts the event into a false-break read, with its own trade in the opposite direction.

## How traders use it

- Break-and-retest entries: wait for a decisive close through the level, then trade the first return to it in the breakout direction, with the stop placed beyond the flipped level where the thesis is invalid.
- Trend mapping: healthy uptrends repeatedly turn old resistance into support, so flipped levels become natural checkpoints for pullback entries and trailing decisions; downtrends mirror this.
- As an invalidation tripwire: when price trades back through a level that was supposed to have flipped and holds on the wrong side, downgrade the breakout to a suspected false break and reassess bias.
- On zones as well as lines: [supply and demand zones](https://www.luxalgo.com/library/concept/supply-and-demand-zones/) flip roles the same way, a violated demand zone becoming candidate supply, with the zone's width setting the grading tolerance.
- On formula levels intraday: [floor pivots](https://www.luxalgo.com/library/concept/floor-pivots/) and session references flip with the same grammar on shorter memories, giving day traders a steady diet of polarity tests with defined lifespans.

## Role reversal vs related level concepts

- **Retest** (https://www.luxalgo.com/library/concept/retest/): The retest is the observable event, the return to a broken level; role reversal is the principle the event tests, that the level now works for the other side. The retest can happen without a flip holding, and the flip can exist without ever being retested.
- **Breaker Block** (https://www.luxalgo.com/library/concept/breaker-block/): The SMC formalization of the same idea: an order block that failed, flipped, and is traded from its new side. Different vocabulary and zone construction, identical underlying claim about trapped positions converting a level's polarity.
- **Level Interaction Rules** (https://www.luxalgo.com/library/concept/level-interaction-rules/): The flip is one rule inside the broader playbook of how levels get approached, tested, broken and retested. Interaction rules supply the grading vocabulary, acceptance, rejection, failure, that turns the polarity principle into tradeable decisions.

## FAQ

### Why does support become resistance after it breaks?

The usual explanation is behavioral order clustering. Longs trapped by the break want out near breakeven, so they sell the first rally back to the old level; momentum sellers add at the same spot; and unfilled sell interest from the breakdown often remains nearby. None of this is directly observable on a price chart, but the resulting tendency, old floors acting as ceilings, is one of the oldest observations in technical analysis.

### Does price always come back to retest a broken level?

No. Plenty of breaks run away without returning, especially on strong momentum or news. Waiting for the retest trades some missed moves for better location and a cleaner invalidation point, an exchange many traders accept deliberately. When price does return, the quality of the reaction matters more than the touch itself; a limp bounce that fails quickly warns that the flip is not holding.

### How decisive does the break need to be?

Decisive enough to have actually changed hands: the working conventions demand full-bodied closes through the level, or displacement with follow-through, rather than a wick that probed and failed. A break that barely closes through on fading participation carries little of the trapped-position fuel the flip thesis runs on, and levels broken that way re-enter their old range with disappointing regularity. The break's quality is the flip's raw material.

### Do zones flip roles or only exact levels?

Zones, in practice. The interest that makes a level meaningful is distributed across a band of prices, so the polarity flip inherits that thickness: a violated demand zone becomes a candidate supply zone with roughly its old width, and grading the return means watching behavior across the band rather than at a tick. Two-part zone tools formalize exactly this, tracking each zone's original role and its post-break conversion.

### What is a failed flip?

The diagnostic opposite: price returns to the flipped level, fails to respect it, and re-enters the old range with acceptance, closes holding on the wrong side. That sequence says the break was false, the trapped traders are now the breakout crowd, and the higher-odds trade often points back across the old range. Treating the failed flip as its own setup, rather than a stopped-out disappointment, is what separates polarity traders from polarity victims.

### Does role reversal apply to formula levels like pivots?

Yes, with shorter memories. Floor pivots, session opens and other computed references flip intraday with the same grammar, broken resistance pivots acting as pullback support while the session's structure holds, and their flips expire with the period that defined them. Structural levels flip on the strength of remembered transactions; formula levels flip on the strength of shared attention, which is real but shallower fuel.

## Implementations in the Library

- Role Reversal (LuxAlgo): https://www.luxalgo.com/library/indicator/role-reversal/

## Related concepts

- S/R Zone: https://www.luxalgo.com/library/concept/s-r-zone/
- Level Interaction Rules: https://www.luxalgo.com/library/concept/level-interaction-rules/
- Level Clustering Algorithms: https://www.luxalgo.com/library/concept/level-clustering-algorithms/
- Support Level: https://www.luxalgo.com/library/concept/support-level/
- Resistance Level: https://www.luxalgo.com/library/concept/resistance-level/
- Level Freshness & Decay: https://www.luxalgo.com/library/concept/level-freshness-and-decay/
- Round Numbers: https://www.luxalgo.com/library/concept/round-numbers/
- Malaysian SnR: https://www.luxalgo.com/library/concept/malaysian-snr/

---

Source: https://www.luxalgo.com/library/concept/role-reversal/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/