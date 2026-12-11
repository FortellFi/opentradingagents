# Breakout-pullback-continuation

A Market Structure concept (Range anatomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Breakout-pullback-continuation?

Breakout-pullback-continuation is the three-phase sequence behind the classic break-and-retest trade: a breakout through a level, a pullback that returns to test the level from the other side, and a continuation in the breakout's direction once the test holds. The logic is role reversal: after resistance breaks, shorts covering and breakout buyers defending their entries should turn the old ceiling into a floor, so a held retest is read as evidence the break was genuine rather than a stop run.

The sequence predates its modern names. Role reversal, broken resistance acting as support, runs through the classical charting literature, and the return move has had a name at least since Edwards and Magee: a throwback after an upside break, a pullback after a downside one. The confirmation logic descends from [Dow Theory](https://www.luxalgo.com/library/concept/dow-theory/)'s insistence that a trend proves itself by holding successive levels. Newer structure-based vocabularies restate the same sequence as a [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) followed by a corrective retest, and break-and-retest is the everyday shorthand.

In swing terms the template is an [impulse leg](https://www.luxalgo.com/library/concept/impulse-leg/) through the level, a [corrective leg](https://www.luxalgo.com/library/concept/corrective-leg/) back into it, and a second impulse away from it. The retest's turning point prints a higher low above old resistance (or a lower high below old support), registering a fresh [swing high or low](https://www.luxalgo.com/library/concept/swing-high-low/) in the break's direction. That is what separates a continuation retest from chop around a level: structure keeps building one way while the level changes roles.

Entering on the pullback instead of the initial break trades immediacy for definition: the entry sits closer to its invalidation (a stop beyond the retested level) and avoids chasing an extended breakout bar. The costs are just as concrete. The strongest breaks sometimes never pull back, so the method misses them entirely, and a pullback that trades decisively back inside the prior range is the signature of a [false breakout](https://www.luxalgo.com/library/concept/false-breakout/), not a continuation setup.

## How to identify breakout-pullback-continuation on a chart

The sequence is only as good as the level it forms around, so identification starts before the breakout bar.

1. Start from a level that mattered: the boundary of a mapped [trading range](https://www.luxalgo.com/library/concept/trading-range/), a prior swing extreme, or a defended neckline.
2. Confirm the break: at least one decisive close beyond the level, ideally on an expanded bar, rather than a lone intrabar poke.
3. Wait for the return: a corrective drift or a sharp probe back into the level's vicinity, without demanding a to-the-tick touch.
4. Watch the hold: rejection wicks, a stall, then a turn that prints a higher low at or above the broken level in the bullish case (mirrored in the bearish one).
5. Enter on the turn with the stop beyond the retested level, and treat acceptance back inside the prior range as the exit condition.

## How traders use it

- As an entry template: skip the initial break, wait for price to return to the broken level, and enter when it holds and turns, with the stop placed beyond the level so the trade dies exactly where the idea does.
- As a breakout quality check: a shallow pullback that holds the broken level upgrades the breakout read, while a deep return into the old range downgrades it toward failure.
- As a regime cue for range traders: once a boundary breaks and survives its retest, fading that edge stops making sense and the playbook shifts from mean reversion to continuation.
- As a multi-timeframe routine: mapping the break on a higher timeframe and executing the retest on a lower one, an everyday form of [multi-timeframe structure alignment](https://www.luxalgo.com/library/concept/multi-timeframe-structure-alignment/), so direction comes from the larger structure while entry risk stays small.
- As a range-resolution classifier: a break that survives its retest suggests the range resolved with intent, while a poke that immediately returns inside reads as a [deviation above or below the range](https://www.luxalgo.com/library/concept/deviation-above-below-range/).

## Breakout-pullback-continuation vs neighboring structure concepts

- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): The same first two phases with the opposite ending: the retest fails, price accepts back inside the range, and the breakout entries become fuel for the reversal. The retest is where the paths separate.
- **Break of Structure** (https://www.luxalgo.com/library/concept/break-of-structure/): A break of structure labels the event, the close through a swing point. This template is the tradable sequence around it, adding the corrective retest and the second leg that turn a label into an entry, stop, and target.
- **Swing Failure Pattern** (https://www.luxalgo.com/library/concept/swing-failure-pattern/): A swing failure runs a level and reverses without acceptance beyond it. If the break cannot close beyond the level before reversing, swing-failure logic applies and the idea inverts.

## FAQ

### Do breakouts always pull back and retest the level?

No. Strong breakouts driven by heavy participation can run without returning, which is the built-in cost of waiting: fewer chases and cleaner risk, but some winners leave without you. How often a retest occurs varies by market and timeframe, so treat the pullback as one scenario to plan for, not something the market owes you.

### How do I tell a continuation pullback from a failed breakout?

Depth and behavior at the level. A pullback that stalls at or near the broken level, holds, and turns back in the breakout direction supports continuation. Price accepting back inside the prior range, especially on a closing basis, points to a failed break. Many traders require a confirming rejection bar or a small higher low at the retest before committing.

### How long after a breakout should the retest come?

There is no fixed window. Retests often arrive within a few bars, but they can come much later or never. The fresher the level and the cleaner the hold, the more weight the test carries; a return weeks later tests an old level, not the same setup.

### Where does the stop go on a break-and-retest trade?

Beyond the retested level, or beyond the swing point the retest printed, whichever matches the idea. The premise is that the broken level holds; once price accepts back through it, the stop belongs where the idea dies, not at an arbitrary distance.

### Is break and retest the same as support becoming resistance?

Role reversal is the principle; break and retest is the trade template built on it. Support-resistance flips describe what a broken level is expected to do. The template adds sequencing, break first, test second, continuation third, plus entry and invalidation rules around the test.

### Does breakout-pullback-continuation work on all timeframes?

The structure is fractal, appearing from monthly to minute charts, but costs are not: on very low timeframes spread and noise consume more of any edge, and individual levels are less widely watched. The sequence is a framework to test in a specific market, not a promise attached to a shape.

## Implementations in the Library

- Retest & Break Setup (LuxAlgo): https://www.luxalgo.com/library/indicator/retest-break-setup/

## Related concepts

- Trading Range: https://www.luxalgo.com/library/concept/trading-range/
- False Breakout: https://www.luxalgo.com/library/concept/false-breakout/
- Accumulation vs Distribution Ranges: https://www.luxalgo.com/library/concept/accumulation-vs-distribution-ranges/
- Re-accumulation: https://www.luxalgo.com/library/concept/re-accumulation/
- Re-distribution: https://www.luxalgo.com/library/concept/re-distribution/
- Parabolic Phase: https://www.luxalgo.com/library/concept/parabolic-phase/
- Deviation Above/below Range: https://www.luxalgo.com/library/concept/deviation-above-below-range/

---

Source: https://www.luxalgo.com/library/concept/breakout-pullback-continuation/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/