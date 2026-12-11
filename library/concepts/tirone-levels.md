# Tirone Levels

Also known as: mean levels.
A Support/Resistance & Levels concept (Exotic level systems) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Tirone levels?

Tirone levels are horizontal support and resistance lines derived from the highest high and lowest low of a chosen lookback window, attributed to analyst John Tirone. Instead of projecting from a single prior session the way pivot systems do, they carve the traveled range itself into reference prices, on the premise that a market tends to react at simple fractions of its recent range.

Two constructions circulate. The midpoint method draws three lines splitting the high-to-low range into thirds plus its midpoint, giving a compact top, center, and bottom frame. The mean method, whose output is often called mean levels, builds five lines around an adjusted mean of the high, low, and close, producing a wider ladder that resembles a pivot grid stretched over the lookback range. Charting platforms vary in which variant they ship and in the exact line set, so two implementations labeled Tirone levels may not match.

Traders care about them for the same reasons as other computed levels: they are objective, reproducible, and available without discretion. Their obvious limitation is that the lines are arithmetic subdivisions rather than prices where notable business is known to have occurred, so they carry weight only when price demonstrates respect for them or when they coincide with independently derived references.

## How it's calculated

Both variants start from the extreme prices of the lookback window.

```
Midpoint method:
TopThird = H - (H - L) / 3
Center = L + (H - L) / 2
BottomThird = L + (H - L) / 3
Mean method (mean levels):
AM = (H + L + C) / 3
ExtremeHigh = AM + (H - L)
RegularHigh = 2 * AM - L
RegularLow = 2 * AM - H
ExtremeLow = AM - (H - L)

  H: highest high over the lookback window
  L: lowest low over the lookback window
  C: most recent close
  AM: adjusted mean, the anchor of the mean-method ladder
```

Lookback length is user-chosen; common defaults run from 20 bars to several months of data.

Some platforms also plot AM itself as a middle line, giving the mean method five or six lines depending on implementation.

## How traders use it

- As a range frame: in sideways markets the top and bottom thirds serve as fade zones and the center line as the mean-reversion target, similar in spirit to trading any well-defined [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/) structure.
- As breakout context: a close beyond the extreme lines of the mean method suggests the recent range is failing to contain price, prompting trend-continuation tactics rather than fades.
- As confluence input: a Tirone line gains standing when it overlaps a level with independent logic, such as a prior swing, a volume node, or a [round number](https://www.luxalgo.com/library/concept/round-numbers/).
- With refresh discipline: the levels move whenever the window's high or low changes, so traders either anchor the window to a fixed structural range or accept that the ladder redraws as new extremes print.
- Honestly weighted: Tirone levels see little modern usage and little published validation, so most practitioners treat them as a secondary frame rather than a primary edge.

## Tirone levels vs other computed ladders

- **Pivot Points** (https://www.luxalgo.com/library/concept/pivot-points/): Pivot systems project levels from one completed anchor session and refresh each period; Tirone levels subdivide the traveled range of a rolling or fixed lookback window, so they describe the range rather than forecast the next session.
- **Murrey Math Levels** (https://www.luxalgo.com/library/concept/murrey-math-levels/): Murrey math divides a framed range into eighths inside a self-similar grid with elaborate rules per line; Tirone levels are a simpler thirds or mean-based subdivision without the surrounding system.
- **Floor Pivots** (https://www.luxalgo.com/library/concept/floor-pivots/): The mean-method ladder looks like a floor pivot grid, but floor pivots use only the prior session's data while Tirone's mean method anchors to the extremes of a longer window plus the latest close.

## FAQ

### Which lookback should I use for Tirone levels?

There is no canonical setting. Anchoring the window to a structurally meaningful range, such as a completed consolidation, tends to give more defensible lines than an arbitrary rolling length.

### Midpoint method or mean method?

The midpoint method gives a minimal three-line frame for range trading; the mean method gives a wider five-line ladder closer to pivot-style usage. Neither has demonstrated superiority.

### Why do Tirone levels differ across platforms?

Implementations disagree on the variant, the exact line set, and whether the window is rolling or fixed. Check the formula your platform documents before comparing charts.

### Are Tirone levels still used?

They are a niche tool today, mostly encountered in charting-package indicator lists. Their logic survives more visibly in the general practice of marking range thirds and midpoints.

## Implementations in the Library

- Tirone Levels (LuxAlgo): https://www.luxalgo.com/library/indicator/tirone-levels/

## Related concepts

- Murrey Math Levels: https://www.luxalgo.com/library/concept/murrey-math-levels/
- Gann Square-of-9 Levels: https://www.luxalgo.com/library/concept/gann-square-of-9-levels/
- DiNapoli Levels: https://www.luxalgo.com/library/concept/dinapoli-levels/

---

Source: https://www.luxalgo.com/library/concept/tirone-levels/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/