# Value Area

Also known as: developing VA.
A Volume & Order Flow concept (Volume profile) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Value Area?

The value area is the price band containing a set share of a period's trade, 70% by convention. It is built from a [volume profile](https://www.luxalgo.com/library/concept/volume-profile/) or [TPO profile](https://www.luxalgo.com/library/concept/tpo-profile/): starting at the [point of control](https://www.luxalgo.com/library/concept/point-of-control/), the busiest price, the calculation expands outward, adding whichever adjacent level holds more activity, until the target share of total volume or TPO count is enclosed. The boundaries are the value area high (VAH) and value area low (VAL). The 70% figure is a market profile convention chosen to approximate one standard deviation of a bell-shaped distribution, which covers about 68%.

In auction terms, the value area is where the market did most of its two-sided business: the prices both buyers and sellers accepted. Trade rotating inside it signals balance; sustained trade beyond VAH or VAL signals that value may be migrating. The developing value area is the same calculation run live as the session builds, so the band shifts until the close, after which the completed value area is carried forward as a reference for later sessions. None of these boundaries are guaranteed to hold; they mark where acceptance ended last time, not where it must end next time.

## How to calculate the Value Area

The standard algorithm builds the band outward from the point of control until the target share of activity is enclosed.

1. Build a profile for the period: total traded volume (or TPO count for a time-based profile) at each price increment.
2. Locate the point of control, the increment with the most activity; it seeds the value area.
3. Compare the levels adjacent to the current band above and below, and add whichever side holds more activity, repeating until the band contains the target share, customarily 70%. Implementations differ on whether levels are added singly or in pairs, which shifts results slightly.
4. Mark the band's boundaries as VAH and VAL; running the same routine bar by bar produces the developing value area.

## How it's calculated

The value area is the price range around the point of control that contains a set share of the period's traded volume, typically 70%, bounded by VAH above and VAL below.

```
1. Build a volume profile for the period: divide its price range into rows of equal height and total the volume traded within each row, V_row.
2. Locate the POC, the row with the largest V_row.
3. Start the value area at the POC row and set VA_vol = V_POC.
4. Compare the combined volume of the two rows directly above the area with the combined volume of the two rows directly below it.
5. Add the pair with more volume to the area and add its volume to VA_vol; if one side runs out of rows, keep taking from the other.
6. Repeat steps 4 and 5 until VA_vol ≥ VA% × V_total.
7. Set VAH to the top of the highest included row and VAL to the bottom of the lowest included row.
8. For the developing VA, rerun steps 1 to 7 on every bar as the session builds.

  row: one horizontal price bin of the profile (bin height varies by platform, often a fixed row count or one row per tick)
  V_row: volume traded within a row's price range
  POC: point of control, the row with the largest V_row
  V_POC: volume of the POC row
  VA_vol: running total of volume included in the value area
  VA%: target share of total volume (default 70%)
  V_total: total volume across all rows of the period
  VAH: value area high, the upper boundary of the value area
  VAL: value area low, the lower boundary of the value area
```

The 70% default approximates one standard deviation of a normal distribution around the mean.

Platforms differ on stepping one row or two at a time and on tie breaks, so VAH and VAL can vary slightly between tools.

Applied to TPO counts instead of volume, the same recipe gives the Market Profile value area.

## How traders use it

- As responsive-trade boundaries: in balanced conditions, traders fade moves at VAH and VAL back toward the point of control, and stop doing so once price is accepted outside the band.
- For the classic 80% rule: when price opens outside the prior value area, re-enters, and holds inside for roughly two 30-minute periods, the market profile playbook targets a rotation to the opposite boundary. It is a scenario drawn from profile practice, not a measured guarantee.
- To read value migration: comparing successive sessions' value areas (higher, lower, or overlapping) is a compact way to classify trend versus [balance](https://www.luxalgo.com/library/concept/balance-vs-imbalance/) without any indicator.
- As next-session reference levels alongside the POC and other prior-period levels, particularly for judging whether an open outside value gets accepted or rejected.

## Value Area vs related concepts

- **Point of Control** (https://www.luxalgo.com/library/concept/point-of-control/): The POC is the single price with the most activity; the value area is the band built outward from it. One is a level, the other is a zone with two tradable edges.
- **Volume Profile** (https://www.luxalgo.com/library/concept/volume-profile/): The profile is the entire distribution of volume at price. The value area is a summary statistic of it: the central 70%. Different profile windows (session, composite, visible range) produce different value areas.
- **Initial Balance** (https://www.luxalgo.com/library/concept/initial-balance/): The initial balance is a time bracket, customarily the session's first hour. The value area is activity-based and usually finishes shaped differently; profile traders compare how range extension beyond the IB relates to where value actually built.

## FAQ

### Why is the value area 70%?

It is a convention from market profile practice, chosen because roughly 68% of a normal distribution falls within one standard deviation of the mean, making 70% a round-number stand-in. Most platforms let you change it. The exact figure matters less than applying one setting consistently so levels stay comparable across sessions.

### What do VAH, VAL, and POC stand for?

Value area high, value area low, and point of control. The POC is the price with the greatest traded volume, or the most TPOs in a time-based profile. The VAH and VAL are the upper and lower boundaries of the band that holds the chosen share of activity around it, customarily 70%.

### Does price always rotate back through the value area?

No. The 80% rule describes what profile traders expect after re-entry and acceptance, but an open outside value can also drive away without ever re-entering, which is characteristic of trend days. Whether the market is balancing or [one-timeframing](https://www.luxalgo.com/library/concept/one-timeframing/) determines which behavior is more plausible, so most traders classify the day type first.

## Implementations in the Library

- Supply Demand Profiles (LuxAlgo): https://www.luxalgo.com/library/indicator/supply-demand-profiles/
- KDE Value Clouds (LuxAlgo): https://www.luxalgo.com/library/indicator/kde-value-clouds/
- Value Area Reversion Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/value-area-reversion-signals/

## Related concepts

- Volume Profile: https://www.luxalgo.com/library/concept/volume-profile/
- High/low-volume Nodes: https://www.luxalgo.com/library/concept/high-low-volume-nodes/
- Delta Profile: https://www.luxalgo.com/library/concept/delta-profile/
- Point of Control: https://www.luxalgo.com/library/concept/point-of-control/
- Naked POC: https://www.luxalgo.com/library/concept/naked-poc/
- Profile Shape Taxonomy: https://www.luxalgo.com/library/concept/profile-shape-taxonomy/

---

Source: https://www.luxalgo.com/library/concept/value-area/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/