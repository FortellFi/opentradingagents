# Fixed Time Cycles

A Time, Sessions & Seasonality concept (Cycle analysis) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Fixed Time Cycles?

Fixed time cycles model a market as repeating a rhythm of constant length: a low or a turn every N bars, days, or weeks, projected forward from a chosen anchor. The analyst measures the spacing between past swing lows, settles on a period, and marks vertical lines or arcs at each multiple ahead, creating windows where the next turn is 'due'. It is the oldest style of cycle work, running from Gann's time counts to Hurst's nominal cycle model, and it contrasts with [dominant-cycle detection](https://www.luxalgo.com/library/concept/dominant-cycle-detection/), which re-estimates the period bar by bar instead of fixing it.

The honest limitation is drift: cycle lows arrive early or late, periods stretch and compress, and a fixed projection degrades the further it extrapolates. Practitioners treat the marked dates as attention windows that need a price trigger, in the same spirit as [Fib time tools](https://www.luxalgo.com/library/concept/fib-time-tools/), not as appointments the market must keep.

The traditions differ in what they fix. Gann-derived counts project sacred numbers, 45, 90, 144 bars or degrees, from significant extremes; Fibonacci cycle work spaces its verticals by the familiar sequence, the approach automated in cycle-finder tools; Hurst's nominal model proposes a nest of harmonically related periods, each roughly half the one above, with observed lows shared between them, easily the most systematic of the fixed frameworks. The exotic fringe is real too, calendar systems and astronomy-adjacent schemes, which chart tooling occasionally implements as curiosities. What unites them is the epistemic shape: a period asserted in advance, then imposed on the data.

The craft that survives skepticism is procedural. Windows get tolerance, commonly ten to fifteen percent of the period either side of the due date, because even genuine rhythms wobble; anchors matter enormously, since a projection from the wrong low marks noise with confidence; and Hurst's diagnostics add the useful concept of translation, cycle troughs arriving right of schedule in uptrends and left in downtrends, so the skew of arrivals reads as trend evidence. Fixed counts also cross-check naturally against the calendar: a count window landing on a known [seasonal](https://www.luxalgo.com/library/concept/seasonality-tooling/) turn date is two weak clocks agreeing, which is more than either alone.

## How to identify fixed time cycles

The workflow is measure, fix, project, and then insist on price confirmation.

1. Choose the anchor: a major, unambiguous swing low from which the count begins; the projection inherits every flaw of this choice.
2. Measure the spacing between successive significant lows across a long sample, looking for a repeating typical interval.
3. Fix the period only if the spacings agree tightly; scattered spacings mean no stable rhythm exists at that scale and the method does not apply.
4. Project the windows forward with honest tolerance, roughly ten to fifteen percent of the period either side of each due date.
5. Trade triggers, not dates: inside a window, hunt for reversal evidence, divergence, failed breaks, structure shifts, and skip windows where nothing sets up.

## How traders use it

- Projecting turn windows: anchoring on a major low, marking every Nth bar forward, and hunting for reversal evidence (divergence, reversal bars, structure breaks) only inside those windows.
- Auditing whether the model fits at all: if the spacing of historical swing lows varies widely, a fixed period is the wrong tool and adaptive cycle estimation is the better fit.
- Combining time with price: a cycle window plus a level or pattern gives a testable setup; time alone carries no direction and is rarely traded bare.
- Nesting the periods: Hurst-style analysis runs several harmonically related cycles at once, and windows where multiple periods project lows together are weighted above any single count's date.
- Cross-checking the calendar: fixed-count windows that coincide with recurring [calendar-cycle](https://www.luxalgo.com/library/concept/long-horizon-calendar-cycles/) dates or seasonal turn zones get extra attention, two independent clocks agreeing where one would be guesswork.

## Fixed cycles vs related time frameworks

- **Dominant-cycle Detection** (https://www.luxalgo.com/library/concept/dominant-cycle-detection/): The adaptive alternative: measure the current period continuously and let it change, rather than asserting one in advance. Fixed cycles win on simplicity and testability; adaptive detection wins wherever the rhythm genuinely drifts, which is most markets most of the time.
- **Fib Time Tools** (https://www.luxalgo.com/library/concept/fib-time-tools/): Fib time projections space their verticals by ratio, expanding intervals from an anchor, where fixed cycles repeat a constant interval. Both mark attention windows needing price triggers; they disagree about whether market time is periodic or proportional.
- **Seasonality Tooling** (https://www.luxalgo.com/library/concept/seasonality-tooling/): Seasonality anchors recurrence to the calendar, the same dates each year, with averages measured across many years. Fixed cycles anchor to a count from a chosen low, calendar-free. When a count window lands on a seasonal date, the two independent clocks reinforce each other.

## FAQ

### How do you find the length of a fixed market cycle?

Measure the bar count between successive significant swing lows over a long sample and look for a repeating typical spacing. If the spacings bunch tightly around one value, a fixed period is defensible; if they scatter, the market has no stable rhythm at that scale and fixed projections will mostly be marking noise.

### Do time cycles predict which way price will turn?

No. A cycle window only nominates when a turn is more likely under the model; it says nothing about direction or size. Most practitioners require price confirmation inside the window, such as a failed break or a momentum divergence, and simply skip windows where nothing sets up.

### What is Hurst's nominal cycle model?

J.M. Hurst's framework proposing that markets carry a nest of cycles in roughly two-to-one harmonic relation, from multi-year waves down to intraday rhythms, with the periods held nominally fixed and lows of shorter cycles nesting inside lows of longer ones. Its practical machinery, phased envelopes and multi-period low projections, made it the most systematic of the fixed-cycle traditions. Treat the specific periods as the model's assumptions rather than measured facts.

### What is cycle translation?

Hurst's term for the skew of cycle peaks within their span: in an uptrend, the peak between two cycle lows arrives late (right translation), because the rising larger trend stretches the advance; in a downtrend it arrives early. The concept earns its keep as a diagnostic, since consistent right translation across recent cycles is trend evidence read purely from timing, independent of levels.

### How wide should a cycle turn window be?

Convention says roughly ten to fifteen percent of the period on either side of the due date: a 60-bar cycle earns a window of about eight to nine bars either way. Tighter windows overstate the model's precision and miss genuine turns that wobble; wider ones stop being windows at all. The tolerance is also a running audit, since turns consistently missing even generous windows are the model failing in plain sight.

### Is there anything real behind Gann-style time counts?

The honest answer: the specific sacred numbers rest on assertion, and no rigorous public evidence supports fixed universal counts. What survives scrutiny is the weaker, useful practice the counts accidentally enforce, projecting attention windows from significant extremes and requiring price confirmation inside them, which is just disciplined anticipation. Treat the numbers as scheduling conventions for attention, not as physics.

## Implementations in the Library

- Fixed Time Cycles (LuxAlgo): https://www.luxalgo.com/library/indicator/fixed-time-cycles/

## Related concepts

- Dominant-cycle Detection: https://www.luxalgo.com/library/concept/dominant-cycle-detection/
- Long-horizon Calendar Cycles: https://www.luxalgo.com/library/concept/long-horizon-calendar-cycles/
- Astro Cycles: https://www.luxalgo.com/library/concept/astro-cycles/
- Hurst Cycle Analysis: https://www.luxalgo.com/library/concept/hurst-cycle-analysis/
- Gann Time Cycles/anniversaries: https://www.luxalgo.com/library/concept/gann-time-cycles-anniversaries/
- Crypto Halving Cycle: https://www.luxalgo.com/library/concept/crypto-halving-cycle/
- Delta Phenomenon: https://www.luxalgo.com/library/concept/delta-phenomenon/

---

Source: https://www.luxalgo.com/library/concept/fixed-time-cycles/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/