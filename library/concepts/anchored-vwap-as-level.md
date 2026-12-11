# Anchored VWAP As Level

A Support/Resistance & Levels concept (Anchored/reference levels) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Anchored VWAP As Level?

Anchored VWAP as level is the practice of trading an [anchored VWAP](https://www.luxalgo.com/library/concept/anchored-vwap/), the volume-weighted average price measured from a chosen event forward, as support and resistance in its own right. The line answers one question: what has the average participant paid, weighted by volume, since the anchor? Anchored to a major swing low, an earnings gap, or a breakout bar, it becomes the running break-even of everyone positioned since that event, so a return to the line tests a specific cohort rather than an arbitrary price. The idea descends from Paul Levine's MIDAS studies of the mid-1990s, which launched VWAP curves from reversal points, and was later popularized as a general anchoring workflow by Brian Shannon.

The level logic is positional. While price holds above a rising anchored VWAP, the average buyer since the anchor is in profit, and pullbacks into the line are where that cohort can defend break-even and latecomers find average cost. Acceptance below the line leaves the same cohort trapped, and retests from beneath are then watched as resistance, a volume-weighted form of [role reversal](https://www.luxalgo.com/library/concept/role-reversal/). None of this is guaranteed: the line is a reference for observing whether a cohort is defending, and a clean failure there is as informative as a hold.

Mechanically the line differs from every horizontal reference because it keeps moving. Each new bar folds its volume into the cumulative average, so the level drifts toward wherever business is being done, and its sensitivity decays as the anchor ages: early on, one heavy session can bend the line visibly, while months later the accumulated volume behind it makes the level slow and stable. That maturing behavior is part of the read. A young anchored VWAP hugging price says the market is still trading near the cohort's cost; an old, flat one sitting far away marks a deep, slow reference that only major moves revisit.

The practice matters because it adds an independent source of levels to a chart otherwise built from price memory. Horizontal references such as a [support level](https://www.luxalgo.com/library/concept/support-level/) or [resistance level](https://www.luxalgo.com/library/concept/resistance-level/) mark where price reversed before; an anchored VWAP marks where the money is even when price never reversed there. The two families are strongest together: a test of a prior low that also lands on the anchored line from the last major high is a double argument for a reaction, the same confluence logic behind an [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/) built from several inputs.

## How to identify anchored VWAP levels on a chart

The level is only as meaningful as its anchor, so identification starts with the event, not the line.

1. Pick the anchor bar: a major swing high or low, an earnings or news gap, a breakout bar, an IPO day, or a year or quarter open. The test is whether a real cohort measures its position from that event.
2. Apply the anchored VWAP tool from that bar and let it plot forward; the line is the cumulative volume-weighted average price since the anchor.
3. Treat the line as a thin zone rather than an exact tick, since wick tests and close tests differ, the same tolerance you would give any [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/).
4. Watch the first few interactions: rejection wicks and defended closes at the line show the cohort protecting its basis, while acceptance through it puts the role-reversal read in play under standard [level interaction rules](https://www.luxalgo.com/library/concept/level-interaction-rules/).
5. Mark confluence where the moving line crosses fixed references such as [prior period levels](https://www.luxalgo.com/library/concept/prior-period-levels/), [floor pivots](https://www.luxalgo.com/library/concept/floor-pivots/), or a [Fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/); the overlap is a stronger zone than either input alone.

## How it's calculated

The volume-weighted average price of all trading since a chosen anchor bar, tracked as a support and resistance level.

```
TP_i = (H_i + L_i + C_i) / 3
AVWAP_t = (Σ TP_i × V_i for i = a to t) / (Σ V_i for i = a to t)

  TP_i: typical price of bar i
  H_i: high of bar i
  L_i: low of bar i
  C_i: close of bar i
  V_i: volume of bar i
  a: index of the anchor bar (swing point, session start, news or earnings event)
  t: current bar index
  i: bar index inside the sums
  AVWAP_t: anchored VWAP at bar t
```

Typical price is the usual source; variants use the close or include the open in the average.

Session VWAP is the special case with the anchor at the session open.

Nothing before the anchor enters the sums, so the anchor choice defines the level.

## How traders use it

- As trend pullback support: anchor at the event that started the move (a major low, a gap, a high-volume news bar) and watch the first returns to the line for defended tests, a volume- and event-aware cousin of [dynamic S/R via MA](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/).
- As a polarity line: once price accepts below an anchored VWAP from a significant low, retests from underneath are treated as resistance, and a later reclaim of the line is watched as an early repair signal.
- As a two-sided bracket: anchors from the last major high and the last major low frame the current auction, and compression between the two lines sets up the [VWAP pinch](https://www.luxalgo.com/library/concept/vwap-pinch/) resolution trade.
- As confluence: where the developing line crosses a horizontal reference such as [prior period levels](https://www.luxalgo.com/library/concept/prior-period-levels/) or a high-volume node, the overlap is treated as a stronger zone than either reference alone.
- As standing references: a small set of always-on anchors from the year open, the quarter open, and the last major pivot gives every chart a consistent frame, the anchored cousin of watching [period opens](https://www.luxalgo.com/library/concept/period-opens/) as levels.
- As a stretch gauge: distance from the anchored line shows how far price has run from the cohort's average cost, which helps judge late entries and frames fade-back-to-the-line ideas in ranging conditions.

## Anchored VWAP As Level vs related tools

- **Anchored VWAP** (https://www.luxalgo.com/library/concept/anchored-vwap/): The parent concept is the calculation itself, which also serves trend reading and execution benchmarking; this page covers the narrower practice of trading the line as support and resistance.
- **Session VWAP** (https://www.luxalgo.com/library/concept/session-vwap/): Session VWAP re-anchors automatically at every session open, so its cohort resets daily; an anchored VWAP is pinned to one chosen event and carries that cohort's cost basis for as long as you keep it on the chart.
- **Dynamic S/R Via MA** (https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/): Moving averages also act as moving support and resistance, but they weight price over a fixed lookback; an anchored VWAP weights by traded volume from an event, so it tracks actual average cost rather than smoothed price.
- **Floor Pivots** (https://www.luxalgo.com/library/concept/floor-pivots/): Floor pivots are horizontal formula levels everyone computes identically from the prior session. An anchored VWAP moves with traded volume and depends on the anchor you chose, so it reflects a cohort's cost rather than a shared formula.

## FAQ

### Why does an anchored VWAP act as support or resistance?

Two reinforcing reasons. Mechanically, it is the volume-weighted break-even of everyone who traded since the anchor, so decisions concentrate there: defending positions, adding, or exiting at cost. Behaviorally, it is a widely watched reference, which concentrates orders around it. Neither makes a hold certain; the value is in watching whether the cohort defends the line or lets it go.

### Where should you anchor a VWAP when using it as a level?

Anchor where a distinct positioning episode began: major swing highs and lows, earnings or news gaps, breakout bars, an IPO day, or year and quarter opens. The test is whether a real cohort would measure its position from that bar. An arbitrary anchor produces a mathematically valid line that few other participants are watching, which defeats the purpose.

### Is anchored VWAP better than a moving average for support and resistance?

Neither is demonstrably stronger; they encode different things. An anchored VWAP has no lookback parameter, weights by volume, and is tied to an event you chose, so it represents a cohort's cost basis. A moving average is time-weighted, parameterized, and event-agnostic. Many traders watch both and give more weight to places where the two agree.

### Can an anchored VWAP act as resistance after a breakdown?

Yes, and that flip is one of its most watched behaviors. Once price accepts below the line, the cohort anchored to that event is underwater on average, and rallies back into the line meet holders who can exit at break-even. Treat the first retest from below as the informative one: rejection keeps the bearish read, while a reclaim and hold above the line argues the breakdown failed.

### Does the anchored VWAP level work on intraday charts?

Yes, the calculation is timeframe-agnostic as long as the chart carries volume. Intraday anchors from the session open, a news bar, or the first swing of the day behave the same way daily anchors do, just faster. The caveat is data quality: in markets without centralized volume, such as spot forex, the line is built from whichever feed's volume your platform uses, so treat it as approximate.

### What happens to the level as the anchor gets older?

The line stiffens. Because the calculation is cumulative, each new bar is a smaller share of total volume, so an old anchored VWAP flattens and reacts slowly. That makes mature anchors good structural references but poor short-term signals, and it is why practitioners re-anchor at each fresh significant event instead of stretching one anchor forever.

## Implementations in the Library

- VWAP Periodic Close (LuxAlgo): https://www.luxalgo.com/library/indicator/vwap-periodic-close/

## Related concepts

- Prior Period Levels: https://www.luxalgo.com/library/concept/prior-period-levels/
- All-time & 52-week Extremes: https://www.luxalgo.com/library/concept/all-time-and-52-week-extremes/
- Period Opens: https://www.luxalgo.com/library/concept/period-opens/
- Monday Range: https://www.luxalgo.com/library/concept/monday-range/
- Overnight & ETH Levels: https://www.luxalgo.com/library/concept/overnight-and-eth-levels/
- Naked POC As Level: https://www.luxalgo.com/library/concept/naked-poc-as-level/
- Max Pain Level: https://www.luxalgo.com/library/concept/max-pain-level/
- Option Strike Walls: https://www.luxalgo.com/library/concept/option-strike-walls/
- Wickless Candle Levels: https://www.luxalgo.com/library/concept/wickless-candle-levels/

---

Source: https://www.luxalgo.com/library/concept/anchored-vwap-as-level/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/