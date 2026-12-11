# Killzones

Also known as: per-session delivery expectations.
A Smart Money Concepts / ICT concept (Time components (→ time-seasonality)) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Killzones?

Killzones are the windows of the trading day when ICT (Inner Circle Trader) methodology expects institutional participation, and therefore tradeable displacement, to concentrate. The standard set, conventionally quoted in New York time, is the Asian killzone (roughly 8:00–10:00 pm), London open (2:00–5:00 am), New York AM (7:00–10:00 am), London close (10:00 am–12:00 pm) and New York PM (1:30–4:00 pm). Exact boundaries vary by source and instrument, which is why most traders anchor their charts to New York time and treat the edges as soft.

Each window carries its own delivery expectation. Asia tends to build a range that later sessions raid. London open frequently sets the high or low of the day, often via a [Judas swing](https://www.luxalgo.com/library/concept/judas-swing/), a false push that runs the stops beyond an obvious level before reversing. New York AM delivers the day's main expansion or reverses what London built; London close leans corrective; New York PM makes the last push into settlement. These are tendencies with real failure rates, not rules: a killzone is a time filter under a price model, never a signal by itself.

The windows matter because intraday volatility is not evenly distributed: participation clusters around session opens and overlaps, so a setup that prints inside a killzone is more likely to be engaging genuine order flow, while the same pattern in the dead hours between sessions more often drifts or chops. Filtering by time also disciplines the trader: the day narrows to a few windows actually worth watching.

## How to mark killzones on a chart

Killzones are defined by the clock rather than by price action, so marking them is mechanical; the skill is in reading what price does inside them.

1. Set the chart's timezone to New York. Killzone boundaries are quoted in New York time; a chart left on UTC or local time puts the windows on the wrong candles, and daylight-saving weeks make the error worse.
2. Shade the windows you trade: Asia (~8:00–10:00 pm), London open (2:00–5:00 am), New York AM (7:00–10:00 am), London close (10:00 am–12:00 pm), New York PM (1:30–4:00 pm). Most traders mark only the two or three they can actually sit through.
3. Carry each window's high and low forward (the Asian range and the London extreme especially) because later sessions often trade back to those levels.
4. At each window's open, classify the first move: an immediate run of a prior extreme that stalls and reverses suggests manipulation before the real delivery; steady one-sided expansion suggests the move is already underway.

## How it's calculated

Fixed intraday time windows, anchored to the New York clock, that box off when each trading session's liquidity runs and directional moves are expected to occur.

```
1. Set the chart to New York time (America/New_York); killzone boundaries are defined on this clock so they stay aligned through US daylight-saving changes.
2. Mark the Asian killzone: 20:00 to 00:00 NY time.
3. Mark the London open killzone: 02:00 to 05:00 NY time.
4. Mark the New York open killzone: 07:00 to 10:00 NY time (index-futures variants use 08:30 to 11:00).
5. Mark the London close killzone: 10:00 to 12:00 NY time.
6. For each window record KZ_high = max(H_t) and KZ_low = min(L_t) over the bars inside it, and extend those levels forward as liquidity references.
7. Apply the per-session expectations from ICT teaching: the Asian range builds resting liquidity, London open tends to set the high or low of the day, New York open extends or reverses London's move, and London close often retraces the morning range.

  NY time: the America/New_York local clock that anchors every killzone boundary
  KZ_high: highest high printed inside the killzone window
  KZ_low: lowest low printed inside the killzone window
  H_t: high of bar t
  L_t: low of bar t
  t: index of a bar inside the window
```

Window boundaries differ by 30 to 90 minutes across ICT sources and platforms; the times above are the most widely cited set.

There is no indicator formula beyond the window high and low; killzones are clock filters layered under other ICT tools.

## How traders use it

- As a time filter on entry models: many traders only take a setup, such as an [optimal trade entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) retracement or a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) return, when it prints inside a killzone, on the logic that a level without participation behind it is just a line on the chart.
- To frame the daily narrative: Asia builds the range, London runs one side of it, New York continues or reverses. Reading the day as one [accumulation–manipulation–distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) cycle pinned to the killzones is the classic template.
- As scaffolding for named time models: the [Silver Bullet](https://www.luxalgo.com/library/concept/silver-bullet/) trades fixed one-hour windows (3–4 am, 10–11 am and 2–3 pm New York) that sit inside or beside the killzones, and [ICT macros](https://www.luxalgo.com/library/concept/ict-macros/) mark discrete ~20-minute delivery windows inside and around them.
- To pre-select targets: the highs and lows each window leaves behind become [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) for the next one, so traders project the Asian range or the London extreme forward as the draw for New York.

## Killzones vs other time-of-day concepts

- **Trading Sessions** (https://www.luxalgo.com/library/concept/trading-sessions/): A session is the full span of a regional market's hours: Tokyo, London, New York. A killzone is a narrow slice of one, usually around its open or close, where the meaningful delivery is expected. Every killzone sits inside a session; most of a session is not a killzone.
- **ICT Macros** (https://www.luxalgo.com/library/concept/ict-macros/): Macros go a level finer: specific ~20-minute windows (9:50–10:10 am New York, for example) when the delivery algorithm is said to reach for liquidity. Killzones set the hunting hours; macros are the minutes inside them that traders watch for the actual run.
- **ICT Time Anchors** (https://www.luxalgo.com/library/concept/ict-time-anchors/): An anchor is a single clock moment (the midnight New York open, the 8:30 am or 9:30 am opens) whose price becomes a reference level for the rest of the day. A killzone is a duration to trade within; an anchor is an instant to measure from.
- **ICT Session Ranges** (https://www.luxalgo.com/library/concept/ict-session-ranges/): Session ranges are the price footprints the windows leave behind (the Asian range being the classic) whose highs and lows become later targets. The killzone is the time container; the session range is the price object it produces.

## FAQ

### What are the ICT killzone times?

Quoted in New York time: Asia roughly 8:00–10:00 pm, London open 2:00–5:00 am, New York AM 7:00–10:00 am, London close 10:00 am–12:00 pm, and New York PM 1:30–4:00 pm. Sources disagree on several of the boundaries, sometimes by an hour or more, so treat the windows as zones of elevated activity rather than exact switches.

### Do killzones work for crypto and stocks?

They were built around forex and index futures, where session opens drive participation. Stocks concentrate their activity around the New York cash open and the closing hour, which the New York AM and PM windows roughly bracket. Crypto trades around the clock, yet volatility still tends to cluster near the traditional London and New York opens. The tendency is weaker and less consistent there, so test the windows on your instrument before trusting them.

### Which killzone is the best to trade?

There is no universally best window. London open and New York AM carry the deepest participation in forex and index futures and are the most-taught. The right answer also depends on your timezone and the instrument's own rhythm: a killzone you can watch consistently beats a theoretically better one you can't.

### Do killzones change with daylight saving time?

The windows are anchored to New York local time, so a chart set to New York time keeps them in place year-round. Everything else moves: traders in Europe or Asia see the windows shift by an hour twice a year, and the offset drifts further during the weeks when the US and UK change clocks on different dates.

### Are killzones a strategy on their own?

No. A killzone says when to look, not what to trade. It is a time filter that concentrates attention where participation is likely, and it only has teeth combined with a price-based model: structure, liquidity levels, imbalances. Taking random trades inside a killzone is still taking random trades.

## Implementations in the Library

- ICT Killzones (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-killzones/
- ICT Killzones Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-killzones-toolkit/

## Related concepts

- ICT Macros: https://www.luxalgo.com/library/concept/ict-macros/
- ICT Time Anchors: https://www.luxalgo.com/library/concept/ict-time-anchors/
- Quarterly Theory: https://www.luxalgo.com/library/concept/quarterly-theory/
- ICT Session Ranges: https://www.luxalgo.com/library/concept/ict-session-ranges/

---

Source: https://www.luxalgo.com/library/concept/killzones/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/