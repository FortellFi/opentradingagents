# Session Liquidity

A Smart Money Concepts / ICT concept (Liquidity concepts) in the LuxAlgo Library, with 4 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Session Liquidity?

Session liquidity is the resting-order pool that builds at the high and low of each major trading session. The trading day divides into the Asian, London, and New York sessions, and every completed session leaves a visible range behind: above its high sit the stops of shorts and the entries of breakout buyers ([buy-side liquidity](https://www.luxalgo.com/library/concept/buy-side-liquidity/)), and below its low, the mirror-image [sell-side liquidity](https://www.luxalgo.com/library/concept/sell-side-liquidity/). Because those extremes are obvious, widely watched reference levels, they become shared anchors for stop placement, which is exactly what loads them with orders.

Smart Money Concepts / ICT traders read those extremes as a schedule of targets: a later session frequently runs the high or low of an earlier one (London probing the Asian range, New York running London's extremes), consuming the triggered stops before the day's real expansion. A probe that trades through the level and snaps back inside is read as a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) rather than a breakout. Neither outcome is owed (some session extremes simply break and trend), so the levels mark decision points, not predictions.

## How to identify session liquidity

Session liquidity is session extremes plus the stops they attract, so mapping it is mostly disciplined bookkeeping.

1. Divide the day into sessions (Asia, London, New York) using one fixed convention. Boundaries vary by market and tool; consistency matters more than the exact minutes.
2. Mark the high and low of each completed session and project the lines forward: buy stops rest above each high, sell stops below each low.
3. Retire a level once price trades through it; that pool is spent. Untouched extremes, especially from the most recent session, are the live ones.
4. Watch how the next session treats a level: a fast probe that closes back inside the range reads as a sweep; sustained acceptance beyond it reads as expansion, not a grab.

## How it's calculated

Session highs and lows are treated as resting liquidity levels that stay active on the chart until price trades through them.

```
1. Fix the session windows in a single reference timezone, commonly Asia, London, and New York; the exact hours are a platform setting.
2. While session s is open, track SessionHigh_s = max(H_t) and SessionLow_s = min(L_t) over all bars t inside the window.
3. When the session closes, freeze both levels and extend them to the right as horizontal lines.
4. Read SessionHigh_s as buyside liquidity (buy stops resting above it) and SessionLow_s as sellside liquidity (sell stops resting below it).
5. A level is swept when a later bar trades through it, H_t > SessionHigh_s or L_t < SessionLow_s; mark the sweep and stop extending the line.
6. Optionally flag whether the sweeping bar closes back inside the level (a liquidity grab) or closes beyond it (a genuine break).

  s: session label (Asia, London, or New York window)
  t: bar index
  H_t: high of bar t
  L_t: low of bar t
  SessionHigh_s: highest high printed during session s
  SessionLow_s: lowest low printed during session s
```

Session hours vary by platform and market and shift with daylight saving; there is no single standard clock.

Some tools keep only the most recent session's levels, others keep every level until it is swept.

The same construction is applied to previous day, week, and month highs and lows in most SMC toolkits.

## How traders use it

- As a target map, the nearest untouched session extreme is a natural [draw on liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/): longs work toward a prior session high, shorts toward a prior session low, and profit is commonly taken into the pool rather than beyond it, since the level is where opposing interest is likeliest to appear.
- As a reversal setup, the classic sequence is one session running another's extreme and failing: London sweeping the Asian low and then displacing higher is the textbook [Judas swing](https://www.luxalgo.com/library/concept/judas-swing/). Most models require the rejection plus a structure shift before acting, not the touch alone.
- As a bias read, which side of the prior session's range is taken first, and whether price accepts or rejects beyond it, frames the day: rejection argues for rotation back through the range, acceptance for one-sided expansion.
- As timing context, a session-extreme sweep that occurs in the opening hours of London or New York carries more weight in ICT-style models than the same level breaking during the dead hours between sessions.

## Session liquidity vs related concepts

- **Equal Highs/lows As Liquidity** (https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/): Equal highs and lows flag liquidity by pattern: two or more matched extremes imply stacked stops wherever they appear. Session liquidity flags it by time: the extreme matters because a session printed it, even when nothing about its shape stands out.
- **Prior Period Levels** (https://www.luxalgo.com/library/concept/prior-period-levels/): Prior-period levels are calendar extremes: yesterday's or last week's high and low. Session liquidity slices the same day into Asia, London, and New York, giving several intraday reference pairs instead of one; the stop-run logic at both is identical.
- **Killzones** (https://www.luxalgo.com/library/concept/killzones/): Killzones are windows of time in which setups are hunted; session liquidity is the set of price levels sessions leave behind. They pair constantly (a sweep of the Asian high during the London killzone is a classic sequence), but one answers when, the other where.

## FAQ

### Do session highs and lows always get swept?

No. On many days one side of a prior session's range is taken while the other survives; on rotational days both sides go; on strong trend days price leaves a session behind and never returns to it. Treat a resting session extreme as a scenario (a level the market may draw toward) and let the reaction at the level, rejection or acceptance, do the deciding.

### Which session's liquidity matters most?

It depends on the instrument and your trading window. In FX, the Asian range frames London (its high and low are the first pools London can run), and London's extremes frame New York in turn. In index futures, overnight highs and lows play the same role for the cash session. Most traders prioritize the nearest untouched extreme rather than ranking sessions in the abstract.

### What times define the Asian, London, and New York sessions?

There is no single standard. Common New York–time conventions run Asia from the evening into the early morning, London from roughly 2–3 am, and New York from 8 am or the 9:30 cash open. Charting tools let you adjust the boundaries. Consistency matters more than the exact minutes: apply one convention every day so session highs and lows stay comparable.

## Implementations in the Library

- Session Sweeps (LuxAlgo): https://www.luxalgo.com/library/indicator/session-sweeps/
- ICT Killzones Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-killzones-toolkit/
- ICT Immediate Rebalance Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-immediate-rebalance-toolkit/
- Session Sweep & iFVG RR (LuxAlgo): https://www.luxalgo.com/library/indicator/session-sweep-ifvg-rr/

## Related concepts

- Liquidity Sweep: https://www.luxalgo.com/library/concept/liquidity-sweep/
- Liquidity Pool: https://www.luxalgo.com/library/concept/liquidity-pool/
- Buy-side Liquidity: https://www.luxalgo.com/library/concept/buy-side-liquidity/
- Sell-side Liquidity: https://www.luxalgo.com/library/concept/sell-side-liquidity/
- Inducement: https://www.luxalgo.com/library/concept/inducement/
- Equal Highs/lows As Liquidity: https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/
- Trendline Liquidity: https://www.luxalgo.com/library/concept/trendline-liquidity/
- Judas Swing: https://www.luxalgo.com/library/concept/judas-swing/
- Low-resistance vs High-resistance Liquidity Runs: https://www.luxalgo.com/library/concept/low-resistance-vs-high-resistance-liquidity-runs/
- Draw on Liquidity: https://www.luxalgo.com/library/concept/draw-on-liquidity/

---

Source: https://www.luxalgo.com/library/concept/session-liquidity/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/