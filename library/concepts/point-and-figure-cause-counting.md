# Point & Figure Cause Counting

Also known as: horizontal count, stepping-stone confirmation.
A Wyckoff concept (Analytics) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Point & Figure cause counting?

Point & Figure cause counting, often just called the horizontal count, is the Wyckoff technique of measuring the width of a completed trading range on a [point & figure chart](https://www.luxalgo.com/library/concept/point-and-figure/) and projecting that width into a price objective for the move that follows. It is the practical arithmetic behind the Wyckoff law of [cause and effect](https://www.luxalgo.com/library/concept/cause-and-effect/): the sideways congestion is the cause, the subsequent trend is the effect, and the count converts one into an estimate of the other.

The mechanic relies on a property unique to point & figure charts: because columns print only when price moves, not when time passes, the horizontal width of a range approximates how much two-sided trade was needed to complete the campaign. The analyst draws a count line across the range at a level where most columns are filled, counts the columns along it, multiplies by the box size and reversal value, and adds the product to a base level for upside objectives (or subtracts from a top level for downside objectives).

Wyckoff practitioners also use the count for what is often called stepping-stone confirmation: when the trend pauses, a count taken across the new congestion ([re-accumulation](https://www.luxalgo.com/library/concept/re-accumulation/) in an uptrend) frequently projects to roughly the same objective as the original base, and agreement between the two counts raises confidence in the target. Counts are estimates of potential, not promises; ranges can deliver more or less than they project, and the count says nothing about timing.

## How it's calculated

The standard horizontal count for an upside objective from an accumulation range:

```
count = number of columns along the count line
projection = count * box_size * reversal
conservative objective = range_low + projection
aggressive objective = count_line_level + projection

  count line: a horizontal row chosen through the range, typically at a level where most columns have printed a box, often anchored at the last point of support or the spring
  count: the number of columns the count line crosses, including the walls of the range
  box_size: the price value of one box on the chart
  reversal: the reversal setting, e.g. 3 for a 3-box reversal chart
  range_low: the low of the trading range (using it gives the more conservative target)
```

Downside objectives from distribution mirror the arithmetic: subtract the projection from the range high or the count line level.

Conventions differ on where to anchor the count line and whether to segment long ranges into phases and add the segments; treat the resulting objective as a zone, not a precise level.

Classic Wyckoff counting was done on 1-box reversal charts, where the multiplier is simply the box size; multiplying by the reversal value is the common adaptation for 3-box charts.

## How traders use it

- To set campaign targets: after a base resolves upward, the count gives an objective zone used for scaling out or for judging whether the remaining potential justifies holding through pullbacks.
- To size the opportunity before entry: one of the [nine buying tests](https://www.luxalgo.com/library/concept/nine-buying-selling-tests/) asks whether the base projects far enough to make the trade's reward-to-risk acceptable, and the count is how that is checked.
- For stepping-stone confirmation: counts taken across pauses within the trend are compared with the original base count, and convergence toward a common objective zone supports staying with the position.
- With honest limits: the count is an empirical rule of thumb, not a law of nature. Objectives are zones that markets overshoot and undershoot, counts are sensitive to box size and count-line choice, and a count should never override what current price and volume behavior is saying.

## Cause counting vs related measuring techniques

- **Measured move** (https://www.luxalgo.com/library/concept/measured-move/): A measured move projects a vertical distance, the prior swing's length, from a breakout or pullback. Cause counting projects a horizontal quantity, the width of congestion, so the two answer the same question from different geometry.
- **Cause and effect** (https://www.luxalgo.com/library/concept/cause-and-effect/): Cause and effect is the general law that moves are proportional to the preparation behind them; the horizontal count is its concrete measuring tool on a point & figure chart.

## FAQ

### Where should the count line be placed?

Common practice anchors it at a level through the range where most columns are filled, frequently the row of the last point of support or the spring, then counts across to the range's opposite wall. Different sources teach slightly different anchors, which is one reason objectives should be treated as zones.

### How accurate are point & figure price objectives?

They are rough. Practitioner experience and the limited published testing suggest markets frequently stop short of or run beyond count objectives, so the count is best used for opportunity sizing and scaling decisions, not as a precise exit level.

### Does the count tell you when the objective will be reached?

No. Point & figure charts strip out time entirely, so a count projects magnitude only. A projection can take weeks or years to fulfill, or fail outright if the campaign is cut short.

### What is stepping-stone confirmation?

It is the practice of taking a fresh count across a consolidation that forms during the trend and checking whether it projects to about the same objective as the original base. Agreement between counts is read as confirmation that the campaign is still on plan.

## Implementations in the Library

- Point & Figure Cause Counting (LuxAlgo): https://www.luxalgo.com/library/indicator/point-and-figure-cause-counting/

## Related concepts

- Re-accumulation vs Re-distribution Diagnosis: https://www.luxalgo.com/library/concept/re-accumulation-vs-re-distribution-diagnosis/
- Absorption: https://www.luxalgo.com/library/concept/absorption/
- Trading-range Position: https://www.luxalgo.com/library/concept/trading-range-position/
- Nine Buying/selling Tests: https://www.luxalgo.com/library/concept/nine-buying-selling-tests/
- Wyckoff Wave & Volume Studies: https://www.luxalgo.com/library/concept/wyckoff-wave-and-volume-studies/
- Composite Man: https://www.luxalgo.com/library/concept/composite-man/
- Shortening of the Thrust: https://www.luxalgo.com/library/concept/shortening-of-the-thrust/

---

Source: https://www.luxalgo.com/library/concept/point-and-figure-cause-counting/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/