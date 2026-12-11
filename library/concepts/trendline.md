# Trendline

Also known as: trendline break, internal trendline.
A Trend concept (Channels, lines & geometry) in the LuxAlgo Library, with 10 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Trendline?

A trendline is a straight line drawn across successive [swing points](https://www.luxalgo.com/library/concept/swing-high-low/) and projected forward: under rising lows to mark diagonal support in an uptrend, over falling highs to mark diagonal resistance in a downtrend. Two touches define the line; by common convention a third touch validates it. Once in place it does two jobs at once: its slope states how fast the trend is running, and its line marks where that pace is being defended.

Drawing rules are genuinely contested, so most sources present conventions rather than laws. Some connect wicks, others closes or candle bodies; 'internal' trendlines deliberately cut through a few extremes to fit the bulk of price action. On higher timeframes the [chart scale](https://www.luxalgo.com/library/concept/chart-scales/) matters too, since a line that is straight on a linear chart curves on a logarithmic one. Automated detection sidesteps the subjectivity by fitting lines through [ZigZag](https://www.luxalgo.com/library/concept/zigzag-structure/) or fractal pivots and flagging breaks mechanically.

Trendlines matter because they encode the trend's rate, not just its direction, and a broken line is often the earliest warning that the rate has changed, well before horizontal levels give way. The hedge is equally important: steep lines break routinely while the trend survives at a shallower angle, and two people rarely draw the same chart identically. A trendline break is information about pace, not by itself a reversal signal.

## How to draw a trendline

The steps are simple; the discipline is in keeping your drawing rules consistent from chart to chart.

1. Locate at least two clear swing points moving in the same direction: higher swing lows for an up trendline, lower swing highs for a down trendline. Prominent pivots beat minor wiggles.
2. Connect them and extend the line to the right. Decide up front whether you draw on wicks, closes, or bodies and keep that choice fixed; on weekly and monthly charts, check the line on log scale.
3. Wait for a third touch before treating the line as validated. More touches at spaced intervals mean the market has repeatedly defended that pace, and likely that more stops have accumulated behind the line.
4. Judge breaks by closes, not pokes: a decisive close through the line, with follow-through or a [retest](https://www.luxalgo.com/library/concept/retest/) from the far side, carries far more weight than a single intrabar violation.

## How traders use it

- Trend participation: buying tests of a rising trendline (or shorting tests of a falling one) with a stop beyond the line, using the diagonal the way horizontal traders use a level.
- Break alerts and exit triggers: a close through a mature trendline is an early caution that the trend's pace has changed, commonly used to tighten stops, take partial profits, or arm a [breakout](https://www.luxalgo.com/library/concept/breakout/) entry in the new direction.
- Pattern construction: [triangles](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/), wedges, flags, and channels are all built from trendlines, and the measured objectives of those patterns inherit whatever drawing choices went into the lines.
- Automated trendline systems: algorithms fit lines through detected pivots, adjust slopes as swings evolve, and alert on breaks, trading human subjectivity for parameter sensitivity and the occasional line no human would draw.

## Trendline vs. related concepts

- **Parallel Channel** (https://www.luxalgo.com/library/concept/parallel-channel/): A channel is a trendline plus a parallel copy projected on the other side of price, adding an opposite boundary for targets and overextension reads. A single trendline defines only one side of the move.
- **Linear-regression Channel** (https://www.luxalgo.com/library/concept/linear-regression-channel/): A regression channel is fitted through every bar by least squares, so it has a statistical midline and symmetric bands. A trendline touches only selected swing extremes and encodes a judgment about which pivots matter.
- **Fan Principle** (https://www.luxalgo.com/library/concept/fan-principle/): The fan principle redraws successively flatter trendlines from the same anchor as steeper ones break. It exists precisely because a single trendline break so often means the trend slowed rather than ended.
- **Dynamic S/R Via MA** (https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/): A moving average also provides sloped support and resistance, but it recalculates each bar and curves with price. A trendline's slope is fixed by the swings it was drawn on and changes only when redrawn.

## FAQ

### How many touches make a trendline valid?

Convention says two touches to draw it and a third to validate it. More touches at spaced intervals generally make the line more meaningful, since the market has defended that pace repeatedly, but no touch count guarantees the next test holds. Heavily respected trendlines eventually break; the count tells you how watched the line is, not what happens next.

### Should trendlines connect wicks or closing prices?

Sources genuinely disagree. Wicks capture every traded price, so wick lines mark the true extremes; close or body lines filter one-off spikes and often fit the bulk of price action better. Internal trendlines deliberately ignore a few extremes altogether. Any of these works if applied consistently; mixing rules chart by chart is what makes lines arbitrary.

### Does a trendline break mean the trend is over?

Not by itself. A break says the trend's rate of climb or descent changed; the trend frequently continues at a shallower angle, which is what the fan principle formalizes. Reversal usually needs more evidence, such as a [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) in the swings or a failed retest of the broken line, and even then a [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) is always possible.

### Why do my trendlines look different on log scale?

Because a straight line on a linear chart implies a constant point change per bar, while on a logarithmic chart it implies a constant percentage change. Over short ranges the two nearly coincide; over long ranges or large moves they diverge badly. For multi-year charts and fast-growing assets many technicians draw on log scale; intraday it rarely matters.

### Can trendlines be detected automatically?

Yes. Algorithms anchor lines on detected pivots (fractals, ZigZag swings), fit or step the slope, and flag breaks mechanically, which removes drawing subjectivity and enables alerts. The cost is parameter sensitivity: pivot depth and fitting rules change which lines exist at all, so two automated detectors can disagree about a chart as much as two humans do.

## Implementations in the Library

- Trendlines Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/trendlines-oscillator/
- Trendlines with Breaks (LuxAlgo): https://www.luxalgo.com/library/indicator/trendlines-with-breaks/
- Trendline Breakout Navigator (LuxAlgo): https://www.luxalgo.com/library/indicator/trendline-breakout-navigator/
- Trendlines with Breaks Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/trendlines-with-breaks-oscillator/
- Rolling Trendline (LuxAlgo): https://www.luxalgo.com/library/indicator/rolling-trendline/
- Power Hour Trendlines (LuxAlgo): https://www.luxalgo.com/library/indicator/power-hour-trendlines/
- Machine Learning Trendlines Cluster (LuxAlgo): https://www.luxalgo.com/library/indicator/machine-learning-trendlines-cluster/
- Auto Trend Drawing (LuxAlgo): https://www.luxalgo.com/library/indicator/auto-trend-drawing/
- Parallel Pivot Lines (LuxAlgo): https://www.luxalgo.com/library/indicator/parallel-pivot-lines/
- Extrapolated Previous Trend (LuxAlgo): https://www.luxalgo.com/library/indicator/extrapolated-previous-trend/

## Related concepts

- Linear-regression Channel: https://www.luxalgo.com/library/concept/linear-regression-channel/
- Parallel Channel: https://www.luxalgo.com/library/concept/parallel-channel/
- Gann Method: https://www.luxalgo.com/library/concept/gann-method/
- Fan Principle: https://www.luxalgo.com/library/concept/fan-principle/
- Standard-error Channel: https://www.luxalgo.com/library/concept/standard-error-channel/
- Polynomial Regression Band: https://www.luxalgo.com/library/concept/polynomial-regression-band/
- Andrews' Pitchfork: https://www.luxalgo.com/library/concept/andrews-pitchfork/
- Gann Fan & Angles: https://www.luxalgo.com/library/concept/gann-fan-and-angles/
- Gann Box: https://www.luxalgo.com/library/concept/gann-box/
- Gann Square of 9: https://www.luxalgo.com/library/concept/gann-square-of-9/

---

Source: https://www.luxalgo.com/library/concept/trendline/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/