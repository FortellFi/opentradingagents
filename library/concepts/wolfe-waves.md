# Wolfe Waves

A Chart & Candlestick Patterns concept (Reversal chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Wolfe Waves?

Wolfe Waves are a five-point reversal pattern developed by Bill Wolfe, built from swing points labeled 1 through 5 inside a converging channel. In the bullish case, 1 is a swing low, 2 a high above it, 3 a low beneath 1, 4 a high beneath 2, and 5 a final undercut that breaks the trendline drawn through points 1 and 3, often overshooting it into what practitioners call the sweet zone. That terminal break behaves like a false breakout: the final flush takes out stops in the very area where the pattern looks for the turn.

What separates it from a generic [falling wedge](https://www.luxalgo.com/library/concept/rising-falling-wedge/) is the projection. The target is not a fixed level but the EPA line (estimated price at arrival), drawn from point 1 through point 4 and extended forward; some practitioners also estimate timing, the ETA, from the intersection of the extended 1-3 and 2-4 lines. Wolfe emphasized symmetry, preferring waves of similar duration and slope, and strict point selection is what separates a tradable wave from wishful line drawing.

Wolfe, who taught the pattern from the 1990s onward through course materials, framed it on the intuition that every action has an equal and opposite reaction: waves 1 through 4 wind the spring, wave 5's overshoot is the action, and the travel back toward the 1-4 line is the reaction to ride. The idea spread through forums and books in the 2000s; practitioners differ on exact point rules while agreeing on the five-touch converging skeleton and the sloping target.

The skeleton is kin to other converging formations such as the [ascending, descending or symmetrical triangle](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/), and the wave-5 flush often ends with recognizable bar behavior: a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/) through the 1-3 line, a [pin bar](https://www.luxalgo.com/library/concept/pin-bar/) rejecting the sweet zone, or a [two-bar reversal](https://www.luxalgo.com/library/concept/two-bar-reversal/) back inside the channel; the pattern adds a plan, defined invalidation beyond the overshoot and a target that moves with time.

## How to identify Wolfe Waves

Wolfe Waves are drawn rather than detected from a single bar: the construction is the identification. The steps below describe the bullish case; the bearish case mirrors every rule.

1. Locate a converging swing sequence: low 1, high 2, lower low 3, lower high 4, with the 1-3 and 2-4 trendlines narrowing toward each other.
2. Check symmetry: Wolfe's guidelines prefer waves of similar duration and slope, so wildly uneven legs disqualify the count.
3. Wait for point 5: price breaks the 1-3 trendline, often overshooting into the sweet zone, then stalls. This break is the trigger, not the earlier touches.
4. Demand confirmation at 5: a reversal bar such as a [hammer](https://www.luxalgo.com/library/concept/hammer/) or [bullish engulfing](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/) closing back inside the 1-3 line distinguishes a sweet-zone rejection from a channel that simply broke down.
5. Project the exit: draw the EPA line from point 1 through point 4 and extend it forward as the target; optionally estimate timing from where the extended 1-3 and 2-4 lines intersect.

## How traders use it

- As a countertrend entry at point 5: taken on the break or overshoot of the 1-3 trendline, with the stop beyond the sweet-zone extreme.
- As a moving target: profit is measured against the sloping 1-4 EPA line as of when price reaches it, so the objective drifts with time rather than sitting at one fixed price.
- As a filter on wedge-shaped reversals: only structures with five clean, roughly symmetric touches qualify, which discards most casual channel drawings.
- As a mirror image: the bearish count flips every relation (high 1, low 2, higher high 3, higher low 4, overshoot above the 1-3 line at point 5) and is traded short with identical logic, often where a final high overthrows a prior high near [double top](https://www.luxalgo.com/library/concept/double-top-bottom/) structures.

## Wolfe Waves vs other converging patterns

- **Rising/falling Wedge** (https://www.luxalgo.com/library/concept/rising-falling-wedge/): A wedge is traded on the break, whichever way it comes, with a target projected from its height. A Wolfe Wave requires a specific five-touch count, enters against the terminal overshoot, and projects to the sloping 1-4 line.
- **Ascending/descending/symmetrical Triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): Triangles are usually continuation structures resolved by breakout, with loose touch counts and a fixed measured move. The Wolfe count is stricter, the trade is countertrend at point 5, and the objective drifts with time.
- **Double Top/bottom** (https://www.luxalgo.com/library/concept/double-top-bottom/): A double top or bottom is defined by two roughly equal horizontal extremes and a neckline, with a fixed measured target. A Wolfe Wave is built from five converging swings; when wave 5 undercuts wave 3 it can resemble a failed double bottom, exactly the trap the pattern tries to exploit.

## FAQ

### Are Wolfe Waves related to Elliott Waves?

Only superficially. Both count five swings, but Elliott's five waves describe a trending impulse inside a larger wave model, while a Wolfe Wave is a self-contained converging pattern whose fifth point is a terminal overshoot to trade against. Wolfe Waves also come with a built-in target, the 1-4 line, which has no direct Elliott equivalent.

### What is the EPA line in a Wolfe Wave?

The line drawn from point 1 through point 4 and extended into the future, short for estimated price at arrival. It serves as the pattern's target: because the line slopes, the objective depends on when price gets there, not just where. Reaching it is a scenario, not a certainty, and plenty of waves stall well short of it.

### What is the sweet zone in a Wolfe Wave?

The area just beyond the 1-3 trendline where wave 5 is expected to end. Practitioners often bound it with a parallel line (anchor conventions vary) and treat entries inside it as the highest-quality fills. An overshoot that keeps extending through the zone is the pattern failing, not improving.

### How reliable are Wolfe Waves?

No rigorous public statistics exist, and discretionary point selection makes honest measurement hard: loose rules find waves everywhere in hindsight. What can be said is structural: the entry fades a stop-run into defined invalidation, and detectors such as LuxAlgo's Wolfe Wave Detector fix the rules firmly enough to backtest. Treat any reliability figure quoted without that context with suspicion.

### Where does the stop go on a Wolfe Wave trade?

Beyond the sweet zone's outer boundary, past the point-5 extreme. The premise is that wave 5 is a terminal overshoot; if price keeps traveling well beyond the zone the premise is wrong and the move is ordinary continuation. The stop belongs where that distinction is made, not at an arbitrary distance.

## Implementations in the Library

- Wolfe Wave Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/wolfe-wave-detector/

## Related concepts

- Head & Shoulders: https://www.luxalgo.com/library/concept/head-and-shoulders/
- Inverse Head & Shoulders: https://www.luxalgo.com/library/concept/inverse-head-and-shoulders/
- Double Top/bottom: https://www.luxalgo.com/library/concept/double-top-bottom/
- Rounding Top/bottom: https://www.luxalgo.com/library/concept/rounding-top-bottom/
- V-top/V-bottom: https://www.luxalgo.com/library/concept/v-top-v-bottom/
- Diamond Top/bottom: https://www.luxalgo.com/library/concept/diamond-top-bottom/
- Island Reversal: https://www.luxalgo.com/library/concept/island-reversal/
- Key Reversal: https://www.luxalgo.com/library/concept/key-reversal/
- Bart Pattern: https://www.luxalgo.com/library/concept/bart-pattern/
- Rare Reversal Patterns: https://www.luxalgo.com/library/concept/rare-reversal-patterns/

---

Source: https://www.luxalgo.com/library/concept/wolfe-waves/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/