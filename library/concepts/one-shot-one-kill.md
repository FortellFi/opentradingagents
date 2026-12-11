# One-shot-one-kill

A Smart Money Concepts / ICT concept (Named ICT models) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is One-shot-one-kill?

One Shot One Kill (OSOK) is an ICT weekly-range model built on sniper discipline: frame one directional idea for the week, take one precision entry, and stand down. The trader sets a weekly bias from higher-timeframe levels, waits for the week's low (in a bullish week) or high (in a bearish week) to form, anticipated Monday through Wednesday and often during the London session, then enters on an [optimal trade entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) retracement inside a [killzone](https://www.luxalgo.com/library/concept/killzones/), targeting the far side of the projected weekly range.

The name and template come from Michael J. Huddleston, the Inner Circle Trader, whose early mentorship and forum-era material framed OSOK as the cure for overtrading: a sniper fires once. It predates ICT's later, tightly specified releases such as the 2022 model, so no canonical rulebook exists and students reconstruct it with different confirmation tools. The versions share a skeleton: weekly bias, day-of-week timing for the weekly extreme, session timing for the entry, single execution.

The setup leans on the standard ICT stack. The weekly extreme is expected to arrive as a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of an obvious pool of resting orders, often the prior week's low or a build-up of [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/), mirroring the manipulation phase of the [accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) template at weekly scale. Displacement away from the sweep shifts lower-timeframe structure and leaves the entry inventory behind: a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) or [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) inside the retracement zone.

The model is as much about frequency as tactics: one quality fill per week instead of many marginal ones. A missed window means a flat week, not a downgraded setup, which is the discipline the name encodes. Targets sit at the far side of the anticipated weekly range, sometimes refined with [standard-deviation projections](https://www.luxalgo.com/library/concept/standard-deviation-projections/) off the manipulation leg; the stop belongs beyond the weekly extreme, because the idea is wrong if that level trades again.

## How to spot an OSOK setup on a chart

The checklist runs from the weekly chart down to execution timeframes.

1. Set the weekly bias from the weekly and daily charts, anchored to the nearest draw: an old high or low, or an unfilled imbalance the week could plausibly reach.
2. Mark the resting liquidity opposite that bias: the prior week's low in a bullish week, plus the early-week [ICT session ranges](https://www.luxalgo.com/library/concept/ict-session-ranges/) whose extremes collect stops.
3. Watch Monday through Wednesday, London especially, for a raid through one of those levels that fails to hold; that failure is the candidate weekly extreme.
4. Demand displacement, a fast structure-shifting move away from the raid that ideally leaves an imbalance, before assuming the extreme is in.
5. On 5- to 15-minute charts, wait for the retracement into the 62-79% zone of the displacement leg and take the single entry where it overlaps the gap or block left behind.

## How traders use it

- As a weekly campaign template: bias is set on the weekly and daily charts, and execution drops to intraday timeframes only after the projected weekly extreme appears to be in.
- As a frequency discipline: the one-trade constraint filters out mid-week chop, overtrading and revenge entries; a missed shot means a flat week, not a chase.
- As a management frame: the target is the weekly objective, so intraday pullbacks are held through rather than managed reactively, and the stop belongs beyond the weekly extreme that defines the idea.
- As a time-and-price filter: the entry is honored only where retracement level, premium or discount location, and session window agree; many practitioners execute strictly inside London or New York.
- As a training regimen: with at most one trade per week every decision is reviewable in full, so some traders adopt OSOK temporarily to rebuild patience before returning to higher-frequency ICT models.

## One-shot-one-kill vs related ICT concepts

- **Optimal Trade Entry** (https://www.luxalgo.com/library/concept/optimal-trade-entry/): OTE is the entry technique: the 62-79% retracement zone that prices the single shot. OSOK is the campaign around it, dictating weekly bias, the days and sessions to hunt, and the one-trade limit that names the model.
- **Accumulation-manipulation-distribution** (https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/): AMD describes the engineered sequence of quiet build-up, false move, then real delivery on any timeframe. OSOK is that sequence pinned to the weekly range: the manipulation is expected early in the week, and the distribution leg is the trade.
- **Killzones** (https://www.luxalgo.com/library/concept/killzones/): Killzones are standing time-of-day windows shared by all ICT models. OSOK uses them as a filter: the weekly extreme and the entry are both expected inside one, usually London or New York, narrowing the week to a handful of tradable hours.

## FAQ

### What does One Shot One Kill mean in ICT trading?

It is the discipline of taking one carefully selected trade per week: establish weekly bias, wait for the week's manipulation to set the weekly low or high, enter once at a precise retracement, and target the opposite end of the weekly range. The name is sniper language: precision and patience over volume of trades.

### When does the low or high of the week form in the OSOK model?

The template anticipates the weekly extreme forming Monday through Wednesday, frequently during the London session, after which the week trends toward its objective. That is a taught tendency, not a statistic to lean on blindly; plenty of weeks put their extreme on Thursday or Friday, which is why the model demands confirmation before the single entry.

### Is One Shot One Kill an official ICT model with fixed rules?

Not in the way later releases are. Because OSOK circulated through forums and early mentorship rather than a numbered model release, indicators and tutorials labeled OSOK can differ on entry confirmation, timing filters, and even which session to hunt. Compare any tool's rules against the taught skeleton before trusting its signals.

### What timeframes does the OSOK model use?

Bias and the weekly range projection come from weekly and daily charts, the raid and displacement are watched on the hourly, and the entry executes on 5- to 15-minute charts inside the session window: a weekly swing idea executed with intraday precision.

### Where do the stop and target go in an OSOK trade?

The stop sits beyond the weekly extreme created by the manipulation leg, because the idea is invalid if that level trades again. The target is the opposite end of the projected weekly range, often an old high or low; some traders scale out at interim levels while holding a portion for the full objective.

### What happens if I miss the OSOK entry?

By the model's logic, you stand down and wait for next week. Chasing mid-week reintroduces exactly the impulsive behavior the framework exists to remove, and a flat week costs nothing but patience. Honoring the one-shot constraint, missed weeks included, is the actual skill being trained.

## Implementations in the Library

- One-shot-one-kill (LuxAlgo): https://www.luxalgo.com/library/indicator/one-shot-one-kill/

## Related concepts

- Candle Range Theory: https://www.luxalgo.com/library/concept/candle-range-theory/
- Silver Bullet: https://www.luxalgo.com/library/concept/silver-bullet/
- Unicorn: https://www.luxalgo.com/library/concept/unicorn/
- Seek & Destroy Profile: https://www.luxalgo.com/library/concept/seek-and-destroy-profile/
- Session & Weekly Profiles: https://www.luxalgo.com/library/concept/session-and-weekly-profiles/
- Model 2022: https://www.luxalgo.com/library/concept/model-2022/

---

Source: https://www.luxalgo.com/library/concept/one-shot-one-kill/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/