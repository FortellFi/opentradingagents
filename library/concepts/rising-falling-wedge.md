# Rising/falling Wedge

A Chart & Candlestick Patterns concept (Continuation chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Rising/falling Wedge?

A wedge is a consolidation bounded by two converging [trendlines](https://www.luxalgo.com/library/concept/trendline/) that slope in the same direction. In a rising wedge both lines point up with the lower line steeper, so each new high gains less ground than the lows beneath it; in a falling wedge both point down with the upper line steeper. The slope is the tell: the side pressing the pattern keeps paying more for less progress, which is why the conventional resolution is against the slope (rising wedges break down, falling wedges break up).

Wedges play both roles. Formed against the prevailing trend they act as continuation patterns (a falling wedge in an uptrend is essentially a sloped [bull flag](https://www.luxalgo.com/library/concept/bull-bear-flag/) with converging edges), while a rising wedge grinding higher at the end of a mature advance is a classic reversal shape. Volume typically contracts as the lines converge. The against-the-slope break is a tendency, not a rule; wedges also break with the slope, so the break itself carries the information.

Targets come in two conventions. The conservative one projects the wedge's height, measured at its widest, from the break point; the ambitious one, used mostly for falling wedges, targets a return to the pattern's origin, where the converging structure began, on the logic that the entire grind is retraced once the compression releases. Published pattern statistics treat wedges kindly but conditionally: falling wedges rank among the better-performing bullish structures when the break arrives on expanding volume, while the rising wedge's bearish lean is real yet fails often enough that trading it before the line actually breaks is a donation.

The geometry has famous relatives. Elliott analysts know the terminal form as the ending diagonal, a fifth-wave wedge whose exhaustion message matches the classical rising-wedge read. Wolfe Waves impose a stricter five-point discipline on the same converging shape and project a target line from its first and fourth points, an approach automated by LuxAlgo's Wolfe Wave Detector; algorithmic detectors more generally, from Wedge Polaris to ProjectSyndicate's geometric engine, define the pattern from confirmed pivots, which turns a famously subjective shape into something testable, and edge fake-outs at the lines are the wedge-scale version of the trap logic bar traders know from the [hikkake](https://www.luxalgo.com/library/concept/hikkake/).

## How to identify a rising or falling wedge

The pattern is two lines and a context. Drawing the lines from confirmed pivots keeps the shape honest.

1. Connect at least two swing highs and two swing lows into boundary lines that converge while sloping the same direction; mixed or parallel slopes are some other pattern.
2. Classify it: both lines rising with the lower steeper is a rising wedge, both falling with the upper steeper is a falling wedge.
3. Read the context: against the prior trend the wedge leans continuation; a rising wedge at the top of a mature advance leans reversal, and the falling mirror applies at lows.
4. Check participation: range and volume contracting toward the apex fit the pattern's compression story, and an expanding-volume break validates it.
5. Define the trigger and the failure: the break of the counter-slope line is the entry event, the opposite edge is the invalidation, and a pattern that drifts past its apex without breaking has usually spent its energy.

## How traders use it

- As a continuation entry: a falling wedge forming as a pullback in an uptrend (or a rising wedge in a downtrend) is traded on the break of the counter-slope line, with a stop beyond the wedge's far edge.
- As an exhaustion warning: a rising wedge advancing on shrinking range and volume late in a trend is a common cue to tighten stops rather than add exposure.
- As a shape filter against [triangles](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): converging lines that slope the same way make a wedge; a flat side or opposing slopes make a triangle, and the two carry different conventional biases.
- As a target framework: the height projection from the break serves as the base case, with the origin-retrace target held as the extended scenario for falling wedges that break with conviction.
- With candle confirmation at the line: an [engulfing bar](https://www.luxalgo.com/library/concept/engulfing-bar/) or [pin bar](https://www.luxalgo.com/library/concept/pin-bar/) printing at the boundary as it breaks, or on the retest of the broken line, upgrades a line-touch into a structured trigger with a defined stop.

## Wedges vs related consolidation patterns

- **Triangles** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): Triangles converge with a flat side or opposing slopes and lean toward continuation; wedges converge while both lines slope the same way, and their conventional bias points against that slope. The slope agreement is the entire diagnostic difference.
- **Bull/Bear Flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): Flags drift against the trend between roughly parallel boundaries; wedges compress between converging ones. A falling wedge in an uptrend and a bull flag trade almost identically, but the wedge's narrowing range adds a coiled-spring element the flag lacks.
- **Double Top/Bottom** (https://www.luxalgo.com/library/concept/double-top-bottom/): The double top reverses off a discrete rejected level with a neckline trigger; the rising wedge reverses out of a process, effort shrinking against progress, with a sloped-line trigger. One encodes a price the market refused twice, the other a trend running out of fuel.

## FAQ

### Is a rising wedge always bearish?

No. The downside break is the conventional expectation because a rising wedge shows effort producing shrinking progress, but plenty of rising wedges resolve upward, especially in strong trends. Most traders treat the bias as conditional: lean bearish only once the lower line actually breaks, and respect an upside break as evidence the compression resolved the other way.

### What is the difference between a wedge and a flag?

Both are pauses after a directional move, but a flag's boundaries are roughly parallel while a wedge's converge, and a wedge's lines share the same slope direction. A falling wedge and a bull flag in an uptrend trade similarly, as countertrend drifts bought on the upside break; the wedge simply adds compression as the range narrows toward the apex.

### What is the price target after a wedge breaks?

Two conventions coexist. The height projection measures the wedge at its widest point and projects that distance from the break, the same measured-move logic used across chart patterns. The origin target, favored for falling wedges, aims for the price where the pattern began, expecting the whole compression to be retraced. Both are scenario estimates to plan scale-outs around, not obligations the market accepted.

### What is a Wolfe Wave?

A stricter, five-point cousin of the wedge, popularized by Bill Wolfe: alternating swings labeled 1 through 5, with the fifth point often overthrowing the line through points 1 and 3, and a target projected along the line through points 1 and 4. Where a generic wedge trades the boundary break, the Wolfe method trades the point-5 reversal toward that projected line. Detection tools automate the point-counting that makes the pattern notoriously subjective by hand.

### How does an ending diagonal relate to a rising wedge?

They are the same geometry in different languages. Elliott analysis reserves the ending diagonal for a terminal position, the final fifth wave, where its overlapping, converging structure signals a trend consuming its last fuel; classical charting reads the late-trend rising wedge the same way without the wave-count scaffolding. The practical convergence: both traditions treat the shape's downside break as the exhaustion confirmation.

### Why does volume matter for wedge patterns?

The pattern's story is compression: participation draining as the range narrows, which is what contracting volume into the apex documents. A break on expanding volume then shows fresh commitment resolving the coil, and published statistics consistently grade such breaks better than silent ones. A wedge that grinds to its apex on steady volume, or breaks in silence, is a shape without its story, and shapes without stories fail more.

## Implementations in the Library

- Wolfe Wave Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/wolfe-wave-detector/

## Related concepts

- Bull/bear Flag: https://www.luxalgo.com/library/concept/bull-bear-flag/
- Pennant: https://www.luxalgo.com/library/concept/pennant/
- Rectangle: https://www.luxalgo.com/library/concept/rectangle/
- Channel Continuation: https://www.luxalgo.com/library/concept/channel-continuation/
- Cup & Handle: https://www.luxalgo.com/library/concept/cup-and-handle/
- Scallop: https://www.luxalgo.com/library/concept/scallop/
- Measured-move Up/down: https://www.luxalgo.com/library/concept/measured-move-up-down/
- Ascending/descending/symmetrical Triangle: https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/
- High Tight Flag: https://www.luxalgo.com/library/concept/high-tight-flag/
- Broadening Formation: https://www.luxalgo.com/library/concept/broadening-formation/

---

Source: https://www.luxalgo.com/library/concept/rising-falling-wedge/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/