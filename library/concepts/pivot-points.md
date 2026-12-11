# Pivot Points

Also known as: floor trader pivots, standard pivot points, camarilla, woodie.
A Support/Resistance & Levels concept (Pivot families) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Pivot Points?

Pivot points are formula-derived support and resistance levels computed from the prior period's price data (usually the high, low, and close) and projected onto the current session before it opens. The original version, often called floor trader pivots or standard pivot points, comes from the pit-trading era, when floor traders needed likely reference prices for the day without access to charts. A central pivot averages the prior session's range and close, and a ladder of support and resistance rungs is reflected around it.

The idea grew into a family of systems that keep the projection logic but change the arithmetic: [floor pivots](https://www.luxalgo.com/library/concept/floor-pivots/), [Camarilla](https://www.luxalgo.com/library/concept/camarilla/), [Woodie pivots](https://www.luxalgo.com/library/concept/woodie-pivots/), and [Fibonacci pivots](https://www.luxalgo.com/library/concept/fibonacci-pivots/) all take the same inputs and emit different ladders. This page is the umbrella for the family; each system has its own entry with its exact formulas and conventions.

Traders care about pivots for two reasons. First, they are objective: everyone who computes them from the same session data gets the same lines, which removes the discretion involved in drawing levels by eye. Second, because they are widely watched, they can act as partly self-fulfilling references, with orders and reactions gathering near them. That said, pivots are arithmetic projections, not prices where trading necessarily occurred, so they earn respect only to the extent price actually reacts to them.

## How it's calculated

The classic floor-trader form is the reference implementation; variant systems replace these formulas with their own.

```
PP = (H_prev + L_prev + C_prev) / 3
R1 = 2 * PP - L_prev
S1 = 2 * PP - H_prev
R2 = PP + (H_prev - L_prev)
S2 = PP - (H_prev - L_prev)
R3 = H_prev + 2 * (PP - L_prev)
S3 = L_prev - 2 * (H_prev - PP)

  H_prev: prior period high
  L_prev: prior period low
  C_prev: prior period close
  PP: central pivot; R1..R3 and S1..S3: resistance and support rungs
```

The period can be daily, weekly, or monthly; longer anchors produce slower-moving levels.

Session definition matters: computing from the full 24-hour session versus regular hours yields different levels on futures and forex.

## How traders use it

- As a pre-session map: intraday traders mark the pivot ladder before the open and watch how the first tests of PP, R1, and S1 resolve, treating reactions there like tests of any [prior period level](https://www.luxalgo.com/library/concept/prior-period-levels/).
- As a directional bias filter: trading above the central pivot is often read as an intraday bullish lean and below it as bearish, though this is a coarse filter rather than a signal on its own.
- As profit-target scaffolding: a long from S1 might target PP or R1, giving predefined exits without waiting for structure to form.
- In confluence work: a pivot that lands on top of an independently derived reference, such as a volume node or round number, is generally weighted more than one sitting alone in space.
- With honest expectations: on trending days price can slice through the entire ladder, so pivots work best paired with a regime read rather than faded mechanically.

## Pivot points vs related level frameworks

- **Floor Pivots** (https://www.luxalgo.com/library/concept/floor-pivots/): Floor pivots are the specific classic system described above; pivot points is the umbrella term covering that system plus Camarilla, Woodie, and Fibonacci variants.
- **Central Pivot Range** (https://www.luxalgo.com/library/concept/central-pivot-range/): The central pivot range extends the single PP into a three-line zone (pivot, top central, bottom central) and emphasizes the width of that zone as a volatility and bias cue.
- **Prior Period Levels** (https://www.luxalgo.com/library/concept/prior-period-levels/): Prior highs, lows, and closes are actual traded prices; pivot rungs are arithmetic projections that may sit where nothing ever traded. Many traders trust the former more and use pivots as secondary references.

## FAQ

### Which pivot point system is best?

There is no demonstrated best. The systems differ in construction and level spacing, and most traders pick one, learn how their market behaves around it, and stay consistent rather than switching.

### Do pivot points work on all timeframes?

Daily pivots are the most common and are used intraday; weekly and monthly pivots serve swing traders. Computing pivots from very short anchor periods produces noisy, rarely watched levels.

### Why do my pivot levels differ from another platform's?

Usually the session definition differs (24-hour versus regular hours), or the platform uses a variant formula. Confirm the anchor session and the system before comparing.

### Are pivot points self-fulfilling?

Partly, at best. Enough participants watch daily pivots that reactions near them are common, but there is no reliable public evidence that any pivot system has stable predictive power on its own.

## Implementations in the Library

- Pivot Points Standard (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/pivot-points-standard/
- Pivot Points (LuxAlgo): https://www.luxalgo.com/library/indicator/pivot-points/

## Related concepts

- Floor Pivots: https://www.luxalgo.com/library/concept/floor-pivots/
- Camarilla: https://www.luxalgo.com/library/concept/camarilla/
- Woodie Pivots: https://www.luxalgo.com/library/concept/woodie-pivots/
- Fibonacci Pivots: https://www.luxalgo.com/library/concept/fibonacci-pivots/
- Central Pivot Range: https://www.luxalgo.com/library/concept/central-pivot-range/

---

Source: https://www.luxalgo.com/library/concept/pivot-points/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/