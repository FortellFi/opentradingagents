The **Forward-Backward Exponential Oscillator** measures momentum by running an EMA through price twice (once forward, once backward) and normalizing the summed changes into an oscillator. The result is two lines: a steadier Backward line (grey) computed the conventional way, and a more reactive Forward-Backward line (blue) recalculated on every bar, with a histogram of their difference centered at 50.

## How to Trade the Forward-Backward Exponential Oscillator?

- **Forward-Backward line (blue) above the Backward line (grey)**: momentum is tilting upward.
- **Forward-Backward line below the Backward line**: momentum is tilting downward.
- **Histogram around the 50 centerline**: tracks the spread between the two values, sizing the strength of the current shift.
- **Projection ahead of the last bar**: the indicator extends estimated future readings of the Forward-Backward line, a compact exponential smoothing forecast, so you can see where the calculation is heading before price confirms it.

Forward-backward filtering yields a zero-phase response: the second, backward pass cancels the lag the first pass introduces. Applied naively this approach repaints, which is why the oscillator plots only the normalized sum of changes from the filtered EMA. The printed values are final.

## Forward-Backward Exponential Oscillator Settings

- **Length**: the lookback used to sum EMA changes. Larger values produce slower, more gradual swings and stretch the projection further ahead.
- **Smoothing**: the length of the underlying EMAs. Higher settings return a smoother, less noisy oscillator.
- **Source**: the price series fed into the calculation.

## Frequently Asked Questions

### Does the Forward-Backward Exponential Oscillator repaint?

No. Backward recalculation is normally prone to repainting, but only the normalized sum of changes is plotted, so values never change once printed. The forward projection is an estimate by nature and updates as new bars arrive.

### How does it differ from a zero-lag moving average?

A tool like the [Zero-Lag EMA](/library/indicator/zlema/) corrects lag inside a single forward pass and lives on the price chart. This oscillator instead doubles the filter run (forward, then backward) and presents the outcome as a normalized momentum reading rather than an overlay.

### How do I access the Forward-Backward Exponential Oscillator?

It is free: add it to your chart straight from this page in the LuxAlgo Library. You can also run it in Quant, our coding agent, directly from here to explore how its momentum shifts played out historically. You can also copy the source code from this page and run it anywhere Pine Script® runs.