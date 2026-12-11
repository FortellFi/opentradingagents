# ICT Macros

A Smart Money Concepts / ICT concept (Time components (→ time-seasonality)) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are ICT Macros?

ICT macros are short, recurring windows of the trading day in which ICT teaching expects a concentrated burst of price delivery, canonically the xx:50–xx:10 shape, opening ten minutes before the top of the hour and closing ten minutes after. Inside a macro the expectation is binary: price either reaches for nearby resting orders (the [liquidity pool](https://www.luxalgo.com/library/concept/liquidity-pool/) beyond a recent high or low) or trades back to rebalance an inefficiency such as a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/), and often does one then the other. The most-quoted windows are the New York morning pair, 9:50–10:10 and 10:50–11:10 ET; fuller lists add pre-market, lunch, afternoon, and London windows, not all of which keep the xx:50–xx:10 shape.

The name borrows from programming: a macro as a small stored routine the delivery algorithm is said to execute at fixed times. That premise cannot be verified from public information: no exchange documents such a schedule, and the windows overlap stretches of the session that are busy for mundane reasons, including the batch of US economic releases at 10:00 ET. The honest reading is that macros are a structured attention model; they say when to expect a sweep-and-rebalance sequence, and their usefulness can be journaled and tested on your own instrument without settling the question of who or what moves price.

The expected anatomy inside a window is specific: an initial run that takes nearby resting orders, then displacement back the other way that repairs an imbalance, the whole sequence compressed into roughly twenty minutes. Day type modulates the expectation. On trending days the macro tends to extend the move, the burst resolving with the prevailing delivery rather than against it, while on rotational days the classic round trip, sweep then full rebalance, is the more common shape. Skeptics note that mundane market plumbing predicts bursts at similar times, scheduled data at 10:00 ET, hourly execution cadences, option and futures flows around round times, which is compatible with the windows mattering while explaining them differently.

Working with macros is mostly preparation and bookkeeping. Before each window the nearby pools and unfilled gaps on both sides are noted, so the burst, if it comes, is read against a pre-drawn map rather than improvised; annotation tooling like the Library's ICT Macros indicator shades the windows and tracks the projections automatically. The evaluation loop is the part that survives skepticism: tag every window with what actually happened, sweep, rebalance, both, or nothing, and let the per-instrument hit rate decide how much schedule-based attention the windows deserve.

## How to identify macro windows and their behavior

The windows come from the clock; the judgment is in the preparation and the scoring.

1. Mark the windows in New York time, remembering daylight-saving shifts move them relative to other zones twice a year.
2. Prepare the map before each window: the nearest untaken highs and lows, and any unfilled gaps, on both sides of price.
3. Watch the open of the window for the initial run: which side's resting orders get taken first.
4. Watch for the counter-leg: displacement back through the swept area, repairing an imbalance, completes the classic sequence.
5. Score the window afterward: sweep, rebalance, both, or quiet consolidation, building the per-instrument record that justifies or retires the schedule.

## How traders use it

- As attention timers: alerts fire a few minutes before xx:50, and the trader watches for a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) followed by displacement back inside the range, rather than scanning the whole session.
- As fine timing inside [killzones](https://www.luxalgo.com/library/concept/killzones/): the killzone sets the tradable hours, the macro narrows execution to the minutes where the expansion is expected to start.
- As a directional read: which side the macro runs first is taken as evidence for the session's [draw on liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/), especially when that run is sharply rejected.
- As a review filter: tagging journal entries by macro window shows whether the times add anything on your market; on instruments dominated by other clocks, they often don't.
- With gap grading: fair value gaps created by a macro's displacement are graded under the usual [behavior rules](https://www.luxalgo.com/library/concept/fvg-behavior-rules/) and traded as continuation references once the window's sequence completes.

## ICT macros vs the other ICT time tools

- **Killzones** (https://www.luxalgo.com/library/concept/killzones/): Session-scale windows measured in hours that define when to look for setups; macros are minute-scale windows inside them that time the actual burst of movement.
- **Silver Bullet** (https://www.luxalgo.com/library/concept/silver-bullet/): A named one-hour setup window (3–4 AM, 10–11 AM, 2–3 PM ET) tied to a specific fair-value-gap entry model; a macro is shorter and model-agnostic: a window of expected delivery, not a trade plan.
- **ICT Time Anchors** (https://www.luxalgo.com/library/concept/ict-time-anchors/): Fixed clock moments (the midnight open, the 8:30 open) whose prices become reference levels; macros are spans of expected movement, not anchor prices.

## FAQ

### What are the ICT macro times?

The most consistently quoted are the New York morning macros, 9:50–10:10 and 10:50–11:10 ET. Fuller lists circulate with 2:33–3:00 and 4:03–4:30 (London), 8:50–9:10 pre-market, 11:50–12:10 at lunch, and 13:10–13:40 and 15:15–15:45 in the afternoon, all New York time. Exact minutes vary between sources and course years, so treat any published list as convention to verify rather than specification.

### What is price supposed to do during a macro?

One of two things, in the ICT reading: run out to nearby resting liquidity (stops beyond a recent high or low) or trade back to rebalance an inefficiency such as a fair value gap, and frequently one after the other. That is an expectation, not a guarantee: plenty of macro windows pass in quiet consolidation, particularly away from the most active index-futures hours.

### Do ICT macros work on forex and crypto?

The windows are defined on the New York clock and anchored to US index-futures activity, so they translate best to markets sharing that rhythm. Forex traders mostly use the London and New York morning windows; on 24/7 crypto, where nothing closes, overnight and weekend windows lack the session activity the times were built around and cannot be assumed to behave the same way. Test the windows on your instrument before trusting them; the times are borrowed, not native.

### Why the ten-minutes-before, ten-minutes-after shape?

The ICT framing ties the shape to delivery-algorithm routines said to run around hour boundaries, which is the part of the story public information cannot confirm. What is checkable: the windows bracket moments when ordinary market plumbing concentrates activity, hourly execution schedules, the 10:00 ET data releases, round-time option and futures flows. The shape may simply be a memorable way of scheduling attention around real, mundane cadences.

### How do macros behave on trending days?

The taught expectation shifts: instead of the round-trip sweep and rebalance, a trending session's macros tend to extend the move, the burst resolving with the prevailing delivery and any counter-leg staying shallow. Practically that means the same window supports different plans by day type, continuation entries on one-sided days, fade-the-sweep setups on rotational ones, and the day-type call has to come from context outside the window itself.

### How should macros be tested?

By window-tagged bookkeeping. Log every macro on your instrument with its outcome, sweep, rebalance, both, or nothing, and compare movement statistics inside the windows against matched control periods outside them. If the windows genuinely concentrate the sequences the model predicts, the tags will show it within weeks; if they perform like any other twenty minutes, the schedule was borrowed authority. The test costs a journal column and settles the only question that matters.

## Implementations in the Library

- ICT Macros (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-macros/

## Related concepts

- Killzones: https://www.luxalgo.com/library/concept/killzones/
- ICT Time Anchors: https://www.luxalgo.com/library/concept/ict-time-anchors/
- Quarterly Theory: https://www.luxalgo.com/library/concept/quarterly-theory/
- ICT Session Ranges: https://www.luxalgo.com/library/concept/ict-session-ranges/

---

Source: https://www.luxalgo.com/library/concept/ict-macros/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/