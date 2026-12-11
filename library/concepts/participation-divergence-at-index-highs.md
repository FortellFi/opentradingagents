# Participation Divergence at Index Highs

Also known as: breadth washout markers, 90% down days.
A Breadth, Sentiment & External Data concept (Breadth) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Participation Divergence at Index Highs?

Participation divergence at index highs is the breadth analyst's core warning pattern: a cap-weighted index prints a new high while the measures of participation underneath it do not. The [advance/decline line](https://www.luxalgo.com/library/concept/advance-decline-internals/) fails to confirm, [net new highs](https://www.luxalgo.com/library/concept/new-highs-new-lows/) shrink, and the share of stocks above their own moving averages rolls over. The index is being carried by fewer, larger names, and the average stock has already stopped going up.

The lineage runs from Dow Theory's non-confirmations through a century of breadth work: analysts have documented deteriorating participation ahead of several of the market's famous tops, and the washout side rests on Paul Desmond's Charles Dow Award-winning research at Lowry, which formalized the 90% day as a measure of panic-grade unanimity. The tradition's claim is consistent across eras: indexes summarize price, breadth summarizes the crowd, and turns tend to show up in the crowd first.

The same lens is applied at the opposite extreme. Breadth washout markers such as 90% down days, sessions where at least 90% of up-plus-down volume and at least 90% of points gained and lost land on the declining side, describe near-total participation in selling. In the research tradition begun by Paul Desmond at Lowry, clusters of such days characterize capitulation, and durable lows tended to require panic selling followed by comparably lopsided buying. Both readings describe participation quality; neither is a standalone timing signal.

The arithmetic behind the pattern is capitalization weighting. A handful of mega-caps can carry a benchmark to new highs while most members decline, so the divergence is measured by lining the index against equal-count evidence: the A/D line, net new highs, the [share of members above their 200-day average](https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/), and the equal-weight version of the index itself, often watched as a [ratio chart](https://www.luxalgo.com/library/concept/ratio-charts/) against the cap-weighted benchmark. Divergences can also repair, participation broadening back out while the index consolidates, which is why the pattern is monitored rather than sold on sight.

## How to identify participation divergence at index highs

The pattern is a comparison between one price series and several participation series; every step is a confirmation check.

1. Start at the event: the cap-weighted index printing a new high (or pressing the prior one).
2. Check the A/D line: a lower high in cumulative advances minus declines while price makes a higher high is the classic non-confirmation.
3. Check net new highs: the count of members at fresh 52-week highs should expand with a healthy index high; shrinking counts flag narrowing leadership.
4. Check the diffusion gauges: the percentage of members above their 50- and 200-day averages rolling over while the index rises is the same message in bounded form.
5. Compare equal-weight against cap-weight: the equal-weight index or its ratio to the benchmark failing to confirm shows the average member lagging directly.
6. Demand persistence and a price trigger: one soft session proves nothing, and even a mature divergence is usually traded only after structure breaks.

## How it's calculated

Flags index highs made with shrinking participation, together with washout days where nearly all up/down volume is on the downside.

```
B_t = 100 × A_t / M_t
IndexHigh_t = 1 if I_t = max(I_j) over j = t-n+1..t, else 0
Divergence_t = 1 if IndexHigh_t = 1 and B_t < max(B_j) over j = t-n+1..t, else 0
DownShare_t = DV_t / (UV_t + DV_t)
Washout_t = 1 if DownShare_t >= 0.90, else 0

  t: index of the day being evaluated
  B_t: participation on day t, the percent of index members above their own moving average (commonly the 50 day or 200 day SMA); B_j likewise for day j
  A_t: number of members above that moving average on day t
  M_t: number of index members on day t
  I_t: index close on day t; I_j likewise for day j
  n: lookback for the high and divergence tests (commonly 63 to 252 days)
  j: day index inside the lookback window
  IndexHigh_t: 1 when the index closes at an n-day high
  Divergence_t: 1 when the index prints an n-day high while participation does not
  DV_t: total volume of declining issues on day t
  UV_t: total volume of advancing issues on day t
  DownShare_t: downside share of combined up and down volume on day t
  Washout_t: 1 on a 90% down day (breadth washout marker)
```

Participation can also be measured with the advance-decline line or the count of new 52 week highs; the divergence test is unchanged.

The 90% day rule follows Lowry Research (Paul Desmond); strict versions also require 90% of price points lost, and 90% up days are defined symmetrically.

Unchanged issues are excluded from the up/down volume totals.

## How traders use it

- As a topping filter: when an index makes a new high, check whether A/D internals, net new highs, and the share of stocks above their 50- and 200-day averages confirm it. Persistent non-confirmation has preceded some major tops, though divergences can also repair without any decline following.
- As washout markers: clustered 90% down days flag indiscriminate liquidation, and frameworks built on Desmond's work then look for a follow-on 90% up day or a [breadth thrust](https://www.luxalgo.com/library/concept/breadth-thrusts/) as evidence that real demand returned.
- As regime context: narrowing participation argues for tighter risk and more selective longs rather than an immediate reversal trade, since cap-weighted trends can run long after the average stock stalls.
- Through relative lenses: an equal-weight-to-cap-weight [ratio chart](https://www.luxalgo.com/library/concept/ratio-charts/) turns the breadth question into one plottable series, with its downtrends during index highs marking the narrowing directly.
- At session scale: intraday internals such as the [TICK index](https://www.luxalgo.com/library/concept/tick-index/) and up/down volume splits grade individual sessions, which is where the 90% day arithmetic actually lives.

## Participation divergence vs its measurement tools

- **Advance/decline Internals** (https://www.luxalgo.com/library/concept/advance-decline-internals/): A/D series are the raw material: cumulative and per-session counts of who rose and fell. Participation divergence is the pattern read across them, price at highs while the counts fail, so one is data and the other is the diagnosis.
- **% Stocks Above 20/50/200-day MA** (https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/): The diffusion gauge is one witness among several: bounded, equal-count, easy to compare across time. The divergence pattern cross-examines it together with A/D lines, new-high counts, and equal-weight ratios before concluding anything.
- **Ratio Charts** (https://www.luxalgo.com/library/concept/ratio-charts/): Ratio charts are the general instrument for relative reads; equal-weight versus cap-weight is the specific ratio that renders breadth as one line. The divergence pattern often cites that ratio, but it is a lens, not the phenomenon.

## FAQ

### Does a breadth divergence at new highs mean the market is about to top?

No. Non-confirmations have preceded several major tops, but lead times ranged from weeks to more than a year, and some divergences resolved when participation broadened again. The pattern is information about fragility, not timing. Most practitioners require price confirmation, such as a break of swing support, before treating a divergence as actionable.

### What counts as a 90% down day?

In the Lowry Research definition, a session where downside volume is at least 90% of the sum of upside and downside volume, and points lost are at least 90% of total points gained and lost. Such days mark panic-grade selling. The research associated durable bottoms with clusters of them followed by similarly lopsided up days, though that sequence is a tendency, not a requirement.

### What is a 90% up day and why does it matter after a washout?

The mirror image: at least 90% of up-plus-down volume and of points on the advancing side. In the Lowry framework, panic selling alone does not make a bottom durable; the follow-on evidence is buying with the same unanimity, one or more 90% up days or an equivalent breadth thrust, showing demand returned at scale rather than sellers merely pausing.

### Can a participation divergence repair itself?

Yes, and many do: the index consolidates or grinds while lagging members catch up, the A/D line and new-high counts turn back up, and the non-confirmation dissolves without any decline. That outcome is exactly why breadth analysts monitor divergences as conditions rather than trade them as signals, and why persistence across weeks carries far more weight than a single soft reading.

### Which breadth measure is most reliable for spotting divergence?

No single series earns that title, and the practice is deliberately plural: the A/D line, net new highs, diffusion percentages, and equal-weight ratios each fail in different ways (the A/D line, for instance, has its own composition quirks). Agreement across several is what upgrades a reading; a divergence visible in one series but contradicted by the rest is usually noise in that series.

### Does participation divergence apply outside stock indexes?

The concept transfers wherever an aggregate is built from many members. Crypto analysts read total-market capitalization against how many alts confirm, sector traders read a sector ETF against its members, and index traders abroad use local internals. The requirement is honest member-level data; without genuine breadth series the pattern cannot be measured, only guessed at.

## Implementations in the Library

- Participation Divergence at Index Highs (LuxAlgo): https://www.luxalgo.com/library/indicator/participation-divergence-at-index-highs/

## Related concepts

- Advance/decline Internals: https://www.luxalgo.com/library/concept/advance-decline-internals/
- Up/down Volume: https://www.luxalgo.com/library/concept/up-down-volume/
- TICK Index: https://www.luxalgo.com/library/concept/tick-index/
- % Stocks Above 20/50/200-day MA: https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/
- New Highs − New Lows: https://www.luxalgo.com/library/concept/new-highs-new-lows/
- TRIN: https://www.luxalgo.com/library/concept/trin/
- McClellan Oscillator: https://www.luxalgo.com/library/concept/mcclellan-oscillator/
- Breadth Thrusts: https://www.luxalgo.com/library/concept/breadth-thrusts/
- Equal-weight vs Cap-weight Ratio: https://www.luxalgo.com/library/concept/equal-weight-vs-cap-weight-ratio/
- Sector Breadth: https://www.luxalgo.com/library/concept/sector-breadth/

---

Source: https://www.luxalgo.com/library/concept/participation-divergence-at-index-highs/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/