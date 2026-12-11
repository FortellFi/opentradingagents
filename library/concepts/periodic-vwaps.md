# Periodic VWAPs

Also known as: weekly, monthly, quarterly, yearly.
A Volume & Order Flow concept (VWAP family) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Periodic VWAPs?

Periodic VWAPs are volume-weighted average price lines anchored to the start of standard calendar periods: the week, month, quarter, or year. Each line begins at the period's first bar and accumulates from there, dividing the running sum of price times volume by the running sum of volume, then resets when the next period opens. The result is a family of curves, each tracking the average price actually paid across everything traded so far in that period: a weekly VWAP restarts at the week's first session, a monthly VWAP on the month's first trading day, and the quarterly and yearly lines at their own boundaries.

They matter because they extend the logic of the [session VWAP](https://www.luxalgo.com/library/concept/session-vwap/) to horizons that swing and position traders care about. A quarterly VWAP approximates the average entry of everyone who traded that quarter, so price holding above it says the period's average buyer is in profit, and returns to it are watched for a response. As the period matures, the volume behind a long-period VWAP becomes enormous, so the line moves slowly and gets treated as a higher-timeframe reference in the same spirit as [prior period levels](https://www.luxalgo.com/library/concept/prior-period-levels/). Reactions there are common but never guaranteed; the level is context, not a signal.

Mechanically they are calendar-anchored special cases of the [anchored VWAP](https://www.luxalgo.com/library/concept/anchored-vwap/): same arithmetic, with the anchor chosen by the calendar instead of by judgment. That standardization is the point, everyone's weekly VWAP starts at the same boundary, but the boundary itself depends on the chart: time zone, session template, and whether the week opens Sunday evening or Monday morning all shift the anchor bar, which is why the same line can differ slightly across platforms. Most implementations weight a typical price such as the bar's high-low-close average, another small source of cross-platform disagreement.

The line's behavior changes character across its life. In the first bars after a reset it rests on little volume and swings with every print; by period's end it carries so much accumulated weight that almost nothing moves it, and its final value becomes a natural static reference for the next period, which is exactly what LuxAlgo's VWAP Periodic Close plots. The institutional backdrop gives the levels real mechanics: VWAP is a standard execution benchmark, and monthly and quarterly flows are often worked against period averages, so the average-cost story is more than folklore, even if a chart line only approximates any desk's actual benchmark.

## How to identify periodic VWAPs on a chart

Setup choices decide whether two charts even show the same lines, so identification starts with the anchors.

1. Choose the periods to plot, weekly through yearly, and confirm each one's anchor boundary in your chart's time zone and session template.
2. Check the price input, typically the high-low-close average per bar, since input choice shifts the line slightly.
3. Treat the young line with suspicion: in the first sessions after a reset it rides on thin volume and jumps easily, so early crosses mean little.
4. Mark where the prior period's VWAP finished as a static level; the handoff value often stays relevant into the new period.
5. Read the stack: which periodic lines price is above or below, their slopes, and the distance to each, which together give the higher-timeframe context.

## How it's calculated

Volume weighted average price recalculated from the start of each calendar period, giving that period's average traded price so far.

```
1. At the first bar s of each new period (week, month, quarter or year), reset all running sums to zero.
2. TP_i = (H_i + L_i + C_i) / 3 for every bar i from s to the current bar t.
3. PV_t = Σ TP_i × V_i, for i = s to t.
4. TV_t = Σ V_i, for i = s to t.
5. VWAP_t = PV_t / TV_t.
6. sd_t = sqrt( Σ V_i × (TP_i - VWAP_t)^2 / TV_t ), for i = s to t.
7. Optional bands: VWAP_t + m × sd_t and VWAP_t - m × sd_t.

  s: first bar of the current period
  t: current bar index
  i: bar index running from s to t
  H_i: high of bar i
  L_i: low of bar i
  C_i: close of bar i
  V_i: volume of bar i
  TP_i: typical price of bar i (hlc3)
  PV_t: cumulative typical price × volume since the period start
  TV_t: cumulative volume since the period start
  VWAP_t: volume weighted average price of the period so far
  sd_t: volume weighted standard deviation of TP_i around VWAP_t
  m: band multiplier (commonly 1, 2 or 3)
```

Each line resets at its anchor, so weekly, monthly, quarterly and yearly VWAPs run in parallel and the youngest line is the most volatile just after a reset.

hlc3 is the usual price source; some platforms offer close or hl2 instead.

Volume data quality drives the result, so the same instrument can print different VWAPs on different venues.

## How traders use it

- As a higher-timeframe bias filter: price above a rising weekly or monthly VWAP keeps the period's average buyer in profit, so many traders only hunt longs in that state and treat a decisive loss of the line as a caution flag.
- As reference levels: the monthly, quarterly, and yearly lines are plotted as a slow-moving skeleton of [support and resistance zones](https://www.luxalgo.com/library/concept/s-r-zone/), and the first return to a long-untested periodic VWAP is watched for a bounce or a rejection, with no assumption it must hold.
- For stretch and reversion: distance from the active periodic VWAP, often framed with [VWAP bands](https://www.luxalgo.com/library/concept/vwap-bands/), flags when price is extended for that horizon, which reversion traders fade and trend traders use to time pullback entries instead of chasing.
- As a stack: alignment across periods, such as price above the weekly, monthly, and quarterly lines at once, works as a quick trend-health checklist, and losing them one by one maps a deteriorating trend.
- As handoff levels: the closing value of each completed period's VWAP is kept as a static line into the following period, marking where the previous period's average business was concluded and giving the new period an inherited reference to trade around.

## Periodic VWAPs vs other VWAP variants

- **Session VWAP** (https://www.luxalgo.com/library/concept/session-vwap/): Session VWAP resets every trading day and speaks to intraday auction context; periodic VWAPs apply the same arithmetic to weekly, monthly, quarterly, or yearly anchors for slower horizons.
- **Anchored VWAP** (https://www.luxalgo.com/library/concept/anchored-vwap/): Anchored VWAP starts from a user-chosen event such as an earnings bar or a swing extreme; periodic VWAPs anchor automatically to calendar boundaries, trading flexibility for consistency.
- **Rolling VWAP** (https://www.luxalgo.com/library/concept/rolling-vwap/): A rolling VWAP drags a fixed-length window forward and never resets, so it behaves like a moving average; periodic VWAPs have a hard anchor and expanding memory within each period.

## FAQ

### Which periodic VWAP matters most?

It depends on the horizon you trade. Intraday and swing traders lean on the weekly and monthly lines for context, while position traders and longer-horizon participants pay more attention to the quarterly and yearly VWAPs. None is objectively dominant; a level matters to the extent participants at that horizon are actually active around it.

### Do periodic VWAPs act as support and resistance?

Often, but not reliably enough to trade blind. They are averages, not order walls, and price can slice through them in fast conditions. The common practice is to treat a periodic VWAP as a decision zone, require an actual reaction there, and prefer spots where it clusters with other independent levels.

### When does a weekly or monthly VWAP reset?

At the first bar of the new period in your chart's data: typically Monday's open for the week (Sunday evening on 24-hour markets) and the first trading day for the month. Session conventions and time zones shift that anchor bar, which is why the same weekly VWAP can differ slightly between platforms and feeds.

### Why does my weekly VWAP differ from another platform's?

Three usual suspects: the anchor bar (session template and time zone decide which bar starts the week), the price input (high-low-close average versus close versus other blends), and the volume data itself, which differs across feeds and venues, especially in crypto and spot FX. Each difference is small, but they compound, so cross-platform lines rarely match tick for tick.

### Why is a periodic VWAP so jumpy right after its reset?

Because the denominator is still small. In the first bars of a new period the line averages only a sliver of volume, so each print moves it visibly; as the period accumulates, the line gains inertia and settles. Practically, crosses of a day-old monthly VWAP carry far less information than the same cross three weeks in, and many traders simply ignore the line until it stabilizes.

### Do institutions actually trade around these lines?

VWAP is a genuine execution benchmark: algorithms are routinely instructed to track it, and period-scale flows are often evaluated against average prices. That gives periodic VWAPs real mechanical relevance, order flow that references the average, without making any chart line an exact institutional level, since desks benchmark against their own windows and venues. Treat the lines as good approximations of where average business was done, not as precise footprints.

## Implementations in the Library

- VWAP Periodic Close (LuxAlgo): https://www.luxalgo.com/library/indicator/vwap-periodic-close/

## Related concepts

- VWAP Bands: https://www.luxalgo.com/library/concept/vwap-bands/
- Anchored VWAP: https://www.luxalgo.com/library/concept/anchored-vwap/
- Session VWAP: https://www.luxalgo.com/library/concept/session-vwap/
- Rolling VWAP: https://www.luxalgo.com/library/concept/rolling-vwap/
- VWAP Mean-reversion vs Trend Regimes: https://www.luxalgo.com/library/concept/vwap-mean-reversion-vs-trend-regimes/
- VWAP Pinch: https://www.luxalgo.com/library/concept/vwap-pinch/
- Midpoint/half-back of Session: https://www.luxalgo.com/library/concept/midpoint-half-back-of-session/

---

Source: https://www.luxalgo.com/library/concept/periodic-vwaps/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/