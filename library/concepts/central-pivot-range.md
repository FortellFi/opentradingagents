# Central Pivot Range

Also known as: width analysis, virgin CPR.
A Support/Resistance & Levels concept (Pivot families) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Central Pivot Range?

The central pivot range (CPR) is a three-line pivot construct computed from the prior period's high, low, and close. The central pivot is the familiar (high + low + close) / 3; the bottom central line is the range midpoint, (high + low) / 2; the top central line mirrors it on the other side, (2 × pivot) - bottom central, so the pivot sits exactly halfway between the two. Plotted across the following session, the band frames the prior period's consensus area, a formula-based cousin of the volume profile's [value area](https://www.luxalgo.com/library/concept/value-area/).

The construct builds on [floor pivots](https://www.luxalgo.com/library/concept/floor-pivots/) and was popularized in pivot-trading literature largely for its width analysis. The width works out to two-thirds of the distance between the prior close and the prior range midpoint, so a narrow CPR marks a session that closed near the middle of its range (balance, indecision) and a wide CPR one that closed near an extreme (directional drive). The common reading follows from that: narrow CPRs are watched for breakout or trend days ahead, wide CPRs for rotation, as tendencies rather than guarantees. A virgin CPR, one price never touched during its own session, is kept plotted forward as an untested reference.

## How to calculate the Central Pivot Range

One prior period supplies every input; the prior day is the standard choice for intraday use.

1. Take the prior period's high (H), low (L), and close (C).
2. Compute the pivot: P = (H + L + C) / 3, the same central pivot used by floor traders.
3. Compute the pair around it: bottom central = (H + L) / 2 and top central = (2 × P) - bottom central. When the close finished below the range midpoint the two swap, so platforms simply draw the higher value on top.
4. Plot all three lines across the new session and compare the width, top minus bottom, against recent sessions to classify it as narrow or wide.

## How it's calculated

Three pivot lines built from the prior session's high, low, and close that frame the coming session's central range.

```
1. Take the prior session's high H, low L, and close C (daily by default; use weekly or monthly data for higher timeframe CPRs).
2. Pivot = (H + L + C) / 3
3. BC = (H + L) / 2
4. TC = (2 × Pivot) - BC
5. If TC computes below BC, swap the two labels so TC is always the upper boundary.
6. Plot Pivot, TC, and BC as horizontal lines spanning the current session.
7. Width analysis: Width% = abs(TC - BC) / Pivot × 100, compared against recent sessions.
8. A CPR that price never touches during its own session becomes a virgin CPR and is carried forward as a reference level.

  H: prior period's high
  L: prior period's low
  C: prior period's close
  Pivot: central pivot line, the classic floor-trader pivot
  TC: top central pivot
  BC: bottom central pivot
  Width%: CPR width as a percentage of the pivot price
```

Popularized by Frank Ochoa; a CPR that is narrow relative to recent sessions is read as favoring a trending day, a wide one as favoring rotation.

Virgin CPRs, those never traded through during their own session, are tracked afterward as support and resistance.

## How traders use it

- Width analysis: a notably narrow CPR flags a balanced prior session and puts traders on alert for expansion; a wide CPR follows a directional session and sets expectations for rotation. Both are tendencies to prepare for, not outcomes to assume.
- Intraday bias: sustained trade above the range reads bullish, below reads bearish, and time spent inside it is treated as balance, where traders more often look to fade the band's edges than to chase.
- Two-day relationships: today's CPR printing entirely above yesterday's supports a continuation lean, entirely below the reverse, and heavy overlap suggests a developing [trading range](https://www.luxalgo.com/library/concept/trading-range/).
- Virgin CPRs: ranges price never entered on their own day are tracked as future references, on the logic that untested consensus areas may matter later. Nothing obliges price to return or to react.

## Central Pivot Range vs related constructs

- **Floor Pivots** (https://www.luxalgo.com/library/concept/floor-pivots/): Floor pivots project a ladder of R1 to R3 and S1 to S3 around the pivot; the CPR keeps only the pivot and its midpoint pair and adds width analysis. Same inputs, different emphasis: a level ladder versus a day-type read.
- **Value Area** (https://www.luxalgo.com/library/concept/value-area/): Both frame a prior session's fair-price region. The value area is built from the actual volume distribution, commonly 70% of volume around the point of control; the CPR approximates a consensus zone from three prices with no volume input.
- **Initial Balance** (https://www.luxalgo.com/library/concept/initial-balance/): The initial balance is the current session's first-hour range, unknown until after the open. The CPR is known before the session starts, computed entirely from the prior period.

## FAQ

### What does a narrow CPR mean?

Mechanically, that the prior session closed near the midpoint of its range: CPR width equals two-thirds of the close-to-midpoint distance. A mid-range close signals balance, and in the popular reading balanced sessions set up expansion, so narrow-CPR days are watched for breakouts and trend. It is a tendency, not a promise; plenty of narrow-CPR days simply keep rotating.

### What is a virgin CPR?

A central pivot range that price never traded into during the session it was calculated for. Practitioners keep virgin CPRs plotted forward on the logic that an untested consensus area may produce a reaction when price finally returns. Treat that as a watch-level idea rather than a magnet: nothing obliges price to come back or to react when it does.

### What timeframe is the CPR calculated on?

Prior-day values driving an intraday chart are the standard use. Weekly and monthly CPRs are also common as swing context, and the same width and relationship analysis applies at each scale. As with all pivot families, the calculation period should sit above the timeframe you execute on, and the levels stay fixed until that period rolls over.

## Implementations in the Library

- Central Pivot Range (LuxAlgo): https://www.luxalgo.com/library/indicator/central-pivot-range/

## Related concepts

- Pivot Points: https://www.luxalgo.com/library/concept/pivot-points/
- Floor Pivots: https://www.luxalgo.com/library/concept/floor-pivots/
- Camarilla: https://www.luxalgo.com/library/concept/camarilla/
- Woodie Pivots: https://www.luxalgo.com/library/concept/woodie-pivots/
- Fibonacci Pivots: https://www.luxalgo.com/library/concept/fibonacci-pivots/

---

Source: https://www.luxalgo.com/library/concept/central-pivot-range/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/