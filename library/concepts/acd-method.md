# ACD Method

Also known as: ACD, ACD system, Logical Trader method, A and C levels, Fisher pivot range, number line.
A Time, Sessions & Seasonality concept (Opening range) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the ACD Method?

The ACD method is the opening-range system Mark B. Fisher set out in The Logical Trader: Applying a Method to the Madness (Wiley, 2002), built on A and C levels offset from the opening range and a pivot range from the prior session. It starts from the [opening range](https://www.luxalgo.com/library/concept/opening-range-and-orb/), the high and low of a fixed window after the open whose length Fisher set per market. An A up sits a set distance, the A value, above the opening range high, and an A down the same distance below the low; reaching and holding an A level is the method's directional entry.

C levels sit farther out and handle the opposite case. When an A in one direction fails and price instead drives through the other side of the opening range by the C value, the C (a C down after a failed A up, for example) is the signal to reverse, because traders who acted on the A are now trapped. A time rule filters both: price must hold beyond a level for a set period, commonly cited as half the opening-range window, before the signal counts. The A and C values are set per instrument and scale with its volatility.

Fisher pairs the levels with a pivot range from the prior session: the pivot, (high + low + close) / 3, and the midpoint, (high + low) / 2, define a band centered on the pivot, the same arithmetic later popularized as the [central pivot range](https://www.luxalgo.com/library/concept/central-pivot-range/). Where price trades relative to that band sets the day's context, and rolling multi-day versions extend it. Fisher also scores each day's outcome and keeps a rolling 30-day sum, the number line, as a gauge of the developing trend.

## How it's calculated

Signal levels offset from the session's opening range, plus a pivot range from the prior session.

```
ORH = max(H), ORL = min(L) over the opening window
A_up = ORH + A ; A_down = ORL - A
C_up = ORH + C ; C_down = ORL - C
A level counts as hit once price holds beyond it for at least t_hold
P = (H_prev + L_prev + Close_prev) / 3 ; M = (H_prev + L_prev) / 2
Pivot range = P ± abs(P - M)

  H, L: highs and lows of the bars inside the opening window
  ORH, ORL: opening range high and low
  A: market-specific offset for the A levels, in points or ticks
  C: market-specific offset for the C levels, usually larger than A
  A_up, A_down, C_up, C_down: the four signal levels
  t_hold: time price must stay beyond a level, commonly cited as half the opening window
  H_prev, L_prev, Close_prev: prior session's high, low and close
  P: daily pivot
  M: prior session's range midpoint
```

Fisher calibrated the opening window and both offsets per market.

The pivot range runs from M to its mirror image around P; which edge is on top depends on whether the prior close finished above or below the midpoint.

Rolling pivot ranges apply the same formulas to the high, low and close of the last several sessions.

## How traders use it

- Directional day trades: enter on a valid A in either direction, and treat a return into the opening range as the sign that the A has failed.
- Reversals: a failed A followed by a C on the opposite side is the method's stop-and-reverse, a codified way of trading a [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) of the opening range.
- Context filtering: an A up from above the pivot range is typically read as aligned with the day's context, while an A up that runs into the pivot range from below is treated with suspicion, and the reverse for A downs.
- Multi-day bias: the number line and rolling pivot ranges carry the read across sessions, and some practitioners apply the same logic to weeks or months, using the first day or first week as the opening range.
- Honest limits: the published calibrations came from exchange-traded futures, so the window, offsets and time rule need testing on any other market, including a chosen session open on forex or crypto, and like every opening-range method ACD struggles on rotational days.

## ACD vs related opening-range tools

- **Opening Range & ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): A plain opening range breakout trades the first break of the range. ACD demands a buffer (the A value) and a time hold before acting, and adds a defined reversal level for when that break fails.
- **Central Pivot Range** (https://www.luxalgo.com/library/concept/central-pivot-range/): The CPR uses the same three-price band as Fisher's pivot range, later popularized under its own name with an emphasis on width analysis. In ACD the band is context for opening-range signals rather than a standalone tool.
- **Initial Balance** (https://www.luxalgo.com/library/concept/initial-balance/): Market Profile's initial balance is the first hour's range, used to classify day types by how far the session extends beyond it. ACD's window is market-specific, and its levels are fixed offsets that trigger trades.

## FAQ

### How long is the opening range in the ACD method?

Fisher set it per market rather than using one number, typically a window of minutes after the open. Practitioners commonly test several lengths on their own instrument, since the window changes how often A levels are reached.

### How are the A and C values chosen?

They are market-specific offsets that scale with volatility, with C set farther out than A. Without Fisher's own values, traders commonly approximate them as a fraction of recent [average daily range](https://www.luxalgo.com/library/concept/average-daily-range/) and test the result.

### Is Fisher's pivot range the same as the central pivot range?

The arithmetic matches: the pivot, the high-low midpoint, and the midpoint mirrored around the pivot. The difference is use. Fisher reads the band as directional context for ACD signals; CPR traders focus mostly on its width.

## Implementations in the Library

- ACD Method (LuxAlgo): https://www.luxalgo.com/library/indicator/acd-method/

## Related concepts

- Opening Range & ORB: https://www.luxalgo.com/library/concept/opening-range-and-orb/
- Defining Range: https://www.luxalgo.com/library/concept/defining-range/
- Gap Rules Interaction: https://www.luxalgo.com/library/concept/gap-rules-interaction/

---

Source: https://www.luxalgo.com/library/concept/acd-method/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/