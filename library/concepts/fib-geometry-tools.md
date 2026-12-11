# Fib Geometry Tools

Also known as: fans, arcs, circles, spirals, channels.
A Support/Resistance & Levels concept (Fibonacci suite) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Fib Geometry Tools?

Fib geometry tools are the family of Fibonacci drawings that project ratio relationships as geometry instead of horizontal lines: fans (sloped rays), arcs and circles (curves at ratio-scaled radii), spirals (golden-ratio expansion curves), and channels (parallels spaced at ratio fractions and multiples of a base width). They start from the same input as a standard [Fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/), an anchor swing from a significant low to high or high to low, but instead of dividing only the vertical price distance they divide slope, radius, or channel width at the familiar ratios, most commonly 38.2%, 50%, and 61.8%.

The practical difference is that the geometry evolves with time: a fan ray or arc sits at a different price on every bar, so the tool proposes where a pullback might find support and, loosely, when. That comes at a cost. Arcs, circles, and spirals are drawn in chart space, so their shape depends on the [chart scale](https://www.luxalgo.com/library/concept/chart-scales/) and aspect ratio, and every tool in the family inherits the subjectivity of the anchor choice. Most practitioners treat these drawings as a confluence layer over structure and horizontal levels rather than as standalone signals.

## How to draw Fib geometry tools

Every tool in the family starts with the same decision, the anchor swing, and differs only in what it does with it.

1. Choose the anchor swing: a clean impulse from swing low to swing high (or high to low) on your trading timeframe. The drawing is only as meaningful as this choice, and two traders can reasonably pick different swings.
2. For a fan, divide the vertical distance at the swing's end point at 38.2%, 50%, and 61.8%, then draw rays from the swing's origin through each division. The rays extend forward as sloped support or resistance.
3. For arcs and circles, sweep curves centered on the swing's end point with radii at those same fractions of the swing. Price can meet a curve by moving in price, by drifting sideways in time, or both.
4. For channels, copy the base trendline at Fibonacci fractions and multiples of the channel's width; for spirals, wind outward from the anchor so the radius grows by the golden ratio each quarter turn in the classic construction (implementations vary). Verify curved tools on your working scale, since arcs, circles, and spirals reshape with chart scaling and aspect ratio in a way straight-line fans and channels do not.

## How it's calculated

Chart drawings that project Fibonacci ratios of a chosen price swing as fan rays, arcs and circles, parallel channels, or a golden spiral.

```
1. Anchor a baseline on a completed swing: A = (t_A, P_A) at the swing low and B = (t_B, P_B) at the swing high (reversed in a downtrend), with price range R = P_B - P_A.
2. Fan: on the vertical line through B, mark the prices P_B - r × R for r in {0.382, 0.5, 0.618}, then draw a ray from A through each mark and extend it to the right.
3. Arcs and circles: with center B, draw arcs or full circles of radius r × D for r in {0.382, 0.5, 0.618}, where D is the length of segment AB in chart units.
4. Channel: draw the base trendline through two swing points and a parallel guide through a third to set width W, then add parallels offset by r × W for r in {0.382, 0.5, 0.618, 1, 1.618, 2.618}.
5. Spiral: anchor a center pivot and a second point to set scale, then draw a logarithmic spiral whose radius multiplies by φ each quarter turn.

  A: baseline start anchor (swing low in an uptrend)
  B: baseline end anchor (swing high in an uptrend)
  t_A, t_B: times (bar positions) of anchors A and B
  P_A, P_B: prices of anchors A and B
  R: swing height in price, R = P_B - P_A
  r: Fibonacci ratio (fans and arcs commonly 0.382, 0.5, 0.618; channels add 1, 1.618, 2.618, with 0.236 and 0.786 as options)
  D: straight-line length of AB on the chart, mixing the price and time axes
  W: channel width, the offset from the base trendline to the parallel guide
  φ: golden ratio, (1 + sqrt(5)) / 2, approximately 1.618
```

Fan levels are pure price ratios, but arcs, circles, and spirals depend on chart scale, so their shape changes with zoom and differs across platforms.

The ratios come from the Fibonacci sequence: quotients of consecutive terms approach 0.618 = 1 / φ, and 0.382 = 0.618^2.

Exact centers, ratio sets, and full-circle versus half-arc rendering are platform conventions rather than a single standard.

## How traders use it

- As sloped pullback support in a trend: after an impulse, traders watch the 38.2% fan ray first, then the 50% and 61.8% rays, reading how deep into the fan a retracement cuts before a ray holds. Losing the last ray puts the anchored trend itself in question.
- As a price-and-time read: arcs and circles keep receding or advancing as bars elapse, so the same pullback depth means something different early versus late in a correction. They pose the question that [Fib time tools](https://www.luxalgo.com/library/concept/fib-time-tools/) ask on the time axis alone, combined with price.
- As graded channel targets: a Fib channel subdivides and extends a [parallel channel](https://www.luxalgo.com/library/concept/parallel-channel/) at ratio fractions and multiples of its width, giving reference lines for overshoots beyond the original channel.
- As confluence input: spots where a ray or arc crosses a horizontal retracement, prior high, or structural level draw more attention than either line alone, the same stacking logic formalized by [Fib clusters](https://www.luxalgo.com/library/concept/fib-clusters/).

## Fib geometry tools vs similar drawings

- **Fib Retracement** (https://www.luxalgo.com/library/concept/fib-retracement/): A retracement divides only the swing's vertical price range into horizontal levels; geometry tools divide slope, radius, or width, so the implied level changes as time passes.
- **Gann Fan & Angles** (https://www.luxalgo.com/library/concept/gann-fan-and-angles/): A Gann fan's rays have fixed price-per-time slopes (the 1x1 line plus set steeper and shallower ratios such as 2x1 and 1x2) set by a unit convention; a Fib fan's slopes come from ratio divisions of one specific anchor swing.
- **Speed Resistance Lines** (https://www.luxalgo.com/library/concept/speed-resistance-lines/): Same construction as a Fib fan, but the vertical distance is divided into thirds (1/3 and 2/3) rather than Fibonacci ratios, a convention associated with Edson Gould.

## FAQ

### Do Fibonacci arcs and circles depend on chart scaling?

Yes. Fan rays and channel lines are straight lines through fixed price-time points, so resizing or reproportioning the chart does not move them, but arcs, circles, and spirals are curves whose shape depends on the chart's aspect ratio and on linear versus log scaling. The same anchors can produce visibly different curves on different setups, so fix your scale settings before treating a curve as a level.

### Which ratios do Fibonacci fans and arcs use?

The common defaults are 38.2%, 50%, and 61.8%. The 50% line is not a true Fibonacci ratio but is included by convention, and most platforms let you add levels such as 23.6% or 78.6%. The ratios are the same ones used for retracements; what changes is the geometry they are applied to: slope for fans, radius for arcs, width for channels.

### Are Fib geometry tools more reliable than horizontal retracements?

There is no established evidence that they are. They express information a horizontal level cannot, namely time and slope, but they also add anchor subjectivity and, for the curved tools, scale sensitivity. Most traders who use them treat a ray or arc as one confluence input alongside structure and horizontal levels, not as a standalone signal.

## Implementations in the Library

- Fibonacci Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/fibonacci-toolkit/
- D-Shape Breakout Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/d-shape-breakout-signals/

## Related concepts

- Fib Retracement: https://www.luxalgo.com/library/concept/fib-retracement/
- Fib Extension: https://www.luxalgo.com/library/concept/fib-extension/
- Fib Projection: https://www.luxalgo.com/library/concept/fib-projection/
- Fib Time Tools: https://www.luxalgo.com/library/concept/fib-time-tools/
- Fib Clusters: https://www.luxalgo.com/library/concept/fib-clusters/
- Golden Pocket: https://www.luxalgo.com/library/concept/golden-pocket/

---

Source: https://www.luxalgo.com/library/concept/fib-geometry-tools/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/