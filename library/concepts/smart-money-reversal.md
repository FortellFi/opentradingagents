# Smart Money Reversal

A Smart Money Concepts / ICT concept (Displacement & delivery) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Smart Money Reversal?

A smart money reversal is the turn that follows a liquidity grab: price runs through a level where resting orders collect (an old high or low, equal highs or lows) and instead of continuing, displaces back the other way and breaks structure. In the Smart Money Concepts reading, the [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) supplies the counterparties (stops and breakout entries) that larger participants are presumed to use to fill positions, and the [displacement](https://www.luxalgo.com/library/concept/displacement/) back through a structural level is the visible evidence the turn is underway. It is less a single pattern than the core sequence (sweep, shift, retrace) that most SMC reversal models are built around.

Usage varies. Some traders apply the term to any sweep-and-shift turn; in [market maker model](https://www.luxalgo.com/library/concept/market-maker-models/) vocabulary it names something narrower: the turning point at the far end of the curve, where delivery flips from buy-side to sell-side or the reverse. Both readings share the same mechanics; the difference is scope.

The full sequence has five acts, each checkable. The pool is mapped before anything happens, old extremes and equal highs or lows where stops predictably rest; the sweep takes it, often on a wick; displacement answers, an energetic leg the other way whose speed is the evidence; the structure break, a [change of character](https://www.luxalgo.com/library/concept/change-of-character/) through the swing that should have held, is the dividing line between a deep pullback and a reversal; and the retrace into the imbalance or [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) the displacement created is where the entry lives. Grading runs on three dials: the importance of the pool swept, the quality of the displacement, and the time context, sequences completing inside [killzones](https://www.luxalgo.com/library/concept/killzones/) carrying the doctrine's full weight.

Within the session template the smart money reversal is the hinge of the [accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) arc: the manipulation leg is the sweep, the reversal is the turn into distribution, and the target is the opposing pool the day's delivery now works toward. Detection tooling packages the sequence, trap detectors flagging sweep-and-shift events and reversal engines adding gap-quality dashboards. The honest footing is the family's: the mechanics are coherent and the sequence is auditable bar by bar, while the smart-money narrative behind it remains an interpretation, and no audited statistics establish how often swept pools resolve into reversals rather than continuation.

## How to identify a smart money reversal

Five checkable acts: pool, sweep, displacement, break, retrace.

1. Map the pools first: old highs and lows, equal extremes, session boundaries where stops predictably rest on both sides of price.
2. Watch the sweep: price running through a mapped pool, commonly on a wick, taking the resting orders.
3. Demand displacement: an energetic leg back the other way, leaving an imbalance behind; a drift back is not the pattern.
4. Require the structure break: a change of character through the swing that should have held, the line separating reversal from deep pullback.
5. Enter on the retrace: into the fair value gap or order block the displacement created, stop past the sweep's extreme, target the opposing pool.

## How traders use it

- As an entry sequence: wait for the sweep of a defined pool, require displacement back through a structural level (a [change of character](https://www.luxalgo.com/library/concept/change-of-character/)), then look for entries on the retrace into the imbalance or [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) that leg created.
- For invalidation, the sweep extreme is the natural stop: if price trades back beyond it, the reversal read is wrong, so stops sit just past that wick rather than at an arbitrary distance.
- As the hinge of market maker models, the reversal marks where the model's curve turns, telling the trader which earlier zones flip from entries to targets on the way back.
- With session timing: sequences completing inside the London or New York windows carry the doctrine's expected weight, while identical geometry in dead hours is downgraded, the time filter doing real selection work.
- For target selection: the reversal's objective is the opposing side's liquidity, with internal imbalances en route serving as partial-take points, so the exit map is drawn from the same pool inventory as the entry.

## Smart money reversal vs related patterns

- **Liquidity Sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): The sweep is one act; the reversal is the whole play. Plenty of sweeps resolve as continuation, the pool taken and the move carrying on, which is why the reversal label waits for displacement and a structure break before it applies.
- **Swing Failure Pattern** (https://www.luxalgo.com/library/concept/swing-failure-pattern/): The bar-geometry cousin: a push beyond a swing point that closes back inside. The SFP is defined by the failed close alone; the smart money reversal stacks SMC requirements on top, displacement, structure shift, retrace entry, trading later with more conditions met.
- **Optimal Trade Entry** (https://www.luxalgo.com/library/concept/optimal-trade-entry/): OTE is the entry module the sequence commonly plugs in: once the sweep and shift are confirmed, the retracement zone of the displacement leg supplies the entry window. The reversal names the market event; OTE names one convention for joining it.

## FAQ

### What confirms a smart money reversal?

Most models require two things after the sweep: displacement in the new direction and a break of a structural level (a change of character or market structure shift), often leaving a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) behind. A sweep alone is not confirmation; plenty of sweeps resolve as continuation, which is why the structure break is treated as the dividing line.

### Is a smart money reversal the same as a swing failure pattern?

They describe the same underlying event (a push beyond a swing point that fails) in different vocabularies. A [swing failure pattern](https://www.luxalgo.com/library/concept/swing-failure-pattern/) is defined mainly by the failed close back inside the range; a smart money reversal adds SMC requirements on top (displacement and a structure shift) before the retrace entry. [Turtle soup](https://www.luxalgo.com/library/concept/turtle-soup/) is a third name for the same family of trades.

### Where do targets go on a smart money reversal?

At the opposing liquidity: the pools on the other side of the range, prior extremes and equal highs or lows the new delivery direction can work toward, with unfilled imbalances along the path serving as interim objectives and partial-take points. The symmetry is deliberate, since the framework holds that price moves from liquidity to liquidity, so the same inventory that nominated the entry nominates the exits.

### How are smart money reversals graded?

Three dials dominate. The pool: higher-timeframe and engineered extremes outrank minor intraday swings, because more orders rested there. The displacement: speed and the imbalance left behind measure the answer's conviction, drifting returns failing the test. The clock: sequences completing inside active session windows carry the doctrine's expected weight. A reversal scoring high on all three is the model's A-grade; miss two and most practitioners pass.

### What if the sweep happens but structure never breaks?

Then the framework's own answer is stand down: without displacement and a broken swing, the event reads as a raid within continuation, the pool taken and the prior direction resuming, which is common. The structure break exists precisely to separate the two outcomes, and entering on the sweep alone converts a rule-bounded model back into guessing. No break, no reversal label, no trade under this playbook.

### Does the pattern work in trends as well as ranges?

Its natural habitat is the extremes of ranges and the ends of extended legs, where opposing liquidity has accumulated and a turn has somewhere to travel. Counter-trend reversals against a strong higher-timeframe trend are the model's lowest-grade application, sweeps against momentum resolving as continuation with punishing regularity, so practitioners demand higher-timeframe agreement, or at least neutrality, before treating a sweep-and-shift as a full reversal rather than a pause.

## Implementations in the Library

- Smart Money Reversal (LuxAlgo): https://www.luxalgo.com/library/indicator/smart-money-reversal/

## Related concepts

- Accumulation-manipulation-distribution: https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/
- Change in State of Delivery: https://www.luxalgo.com/library/concept/change-in-state-of-delivery/
- IPDA & Price Delivery Theory: https://www.luxalgo.com/library/concept/ipda-and-price-delivery-theory/
- Displacement: https://www.luxalgo.com/library/concept/displacement/
- Institutional Order Flow: https://www.luxalgo.com/library/concept/institutional-order-flow/
- Market Maker Models: https://www.luxalgo.com/library/concept/market-maker-models/
- Smart Money Technique Divergence: https://www.luxalgo.com/library/concept/smart-money-technique-divergence/

---

Source: https://www.luxalgo.com/library/concept/smart-money-reversal/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/