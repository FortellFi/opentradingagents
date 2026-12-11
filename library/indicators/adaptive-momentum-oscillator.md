**Adaptive Momentum Oscillator** turns raw momentum into a filled oscillator you can read at a glance. It gauges the maximum price delta over the chosen period, smooths the series with a linear regression over the Smoothing Length, and paints the result as a line with a gradient fill around zero: above it buyers are pressing, below it sellers are. The plot is unbounded, with no preset ceilings (recent prints set the scale for what counts as stretched), and an adaptive moving average of the oscillator rides it as the signal line to time the shifts.

## How to Trade the Adaptive Momentum Oscillator?

- **Signal Line through 0**: the crossover marks the handover to positive or negative momentum, the primary regime cue.
- **Momentum crossing the Signal Line**: acceleration when it crosses up, deceleration when it crosses down, useful for timing within an established move.
- **Divergences**: on by default; tune the detector length (4 by default) or switch it off. Shorter catches frequent small turns, longer isolates the broader reversals.

The Data Length input swings the whole read between short-term and long-term market strength, so one pane serves scalp timing and position context alike. Under the hood, linear-regression smoothing keeps the oscillator free of the jitter a raw delta series would show, and the signal line follows it with an adaptive smoothing technique.

## Adaptive Momentum Oscillator Settings

- **Data** (default closing price): source series for the calculation.
- **Data Length**: the gathering period, the horizon momentum is measured over.
- **Smoothing Length**: how heavily the momentum data is smoothed; more length means a cleaner but slower line.
- **Divergences**: toggle detection and set the divergence length.

## Frequently Asked Questions

### What does the adaptive moving average actually add?

Less lag for the same smoothness. As the signal line, it helps separate genuine momentum shifts from single-bar noise without the delay a heavy fixed average would introduce, keeping trend direction clear while turns register sooner.

### How does it compare to the Awesome Oscillator?

The [Awesome Oscillator](/library/indicator/awesome-oscillator/) takes a fixed spread between two simple moving averages. This tool instead derives momentum from the maximum price delta and smooths it adaptively, then adds the signal line and an optional divergence detector on top.

### How do I access the Adaptive Momentum Oscillator?

It is available free in the LuxAlgo Library. This page also lets you run it inside Quant, our coding agent, before committing it to your chart layout. You can also copy the source code from this page and run it anywhere Pine Script® runs.