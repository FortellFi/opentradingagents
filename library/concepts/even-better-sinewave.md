# Even-better Sinewave

A Statistics concept (Ehlers DSP cluster) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Even-Better Sinewave?

The even-better sinewave is a John Ehlers indicator, published in Cycle Analytics for Traders (2013) as an improvement on his earlier [sinewave indicator](https://www.luxalgo.com/library/concept/sinewave-indicator/). It filters price to a chosen wavelength band, smooths the result, and then normalizes it by its own recent power so the output is confined between roughly -1 and +1. The name reflects the design goal: a cleaner, more usable wave than the original sinewave construction.

Its distinguishing behavior is how it treats trends. Most cycle oscillators become unreliable when the market stops cycling; the even-better sinewave instead saturates, pinning near +1 in sustained uptrends and near -1 in sustained downtrends, while oscillating through the range when the market is actually swinging. That makes it unusual among Ehlers tools: it is often read as a trend indicator built from cycle machinery rather than a pure cycle timer.

The construction chain is characteristic Ehlers DSP: a high-pass filter removes components slower than the selected duration, a smoother such as the [Ehlers SuperSmoother](https://www.luxalgo.com/library/concept/ehlers-supersmoother/) removes the fast noise, and the normalization step divides the smoothed wave by the square root of its average power. Because the normalization is local, the indicator adapts its amplitude automatically, without the fixed overbought and oversold levels that conventional oscillators need.

## How it's calculated

The standard form published by Ehlers, with the wave and power computed over the three most recent filtered values:

```
HP = high-pass filter of price with cutoff = duration
Filt = SuperSmoother(HP)
Wave = (Filt + Filt_prev + Filt_prev2) / 3
Power = (Filt^2 + Filt_prev^2 + Filt_prev2^2) / 3
EBSW = Wave / sqrt(Power)

  duration: wavelength setting in bars separating trend from cycle content (commonly around 40 in published examples)
  Filt_prev, Filt_prev2: filtered values one and two bars back
  EBSW: output, bounded approximately between -1 and +1
```

Implementations differ in the order and exact coefficients of the high-pass and smoothing stages; the wave-over-root-power normalization is the defining step.

## How traders use it

- Trend-mode reading: values pinned near +1 or -1 for many consecutive bars are taken as confirmation of an established trend, and traders stay with trend-following tactics until the reading leaves the extreme.
- Swing timing: when the line oscillates through its range instead of saturating, crossings away from the extremes are used as swing entries, in the same spirit as the original sinewave indicator.
- Regime filter: some traders use it purely as a switch, enabling trend systems while it is saturated and mean-reversion systems while it cycles, similar in intent to other trend-versus-range classifiers.
- The duration input matters: it sets which wavelengths count as signal. Choosing it badly filters out the very swings being traded, and estimates from [dominant cycle measurement](https://www.luxalgo.com/library/concept/dominant-cycle-measurement/) can help but carry their own error.
- Like all normalized oscillators it says nothing about the size of a move, and rapid regime flips can produce a saturated reading just before a reversal.

## Even-better sinewave vs related concepts

- **Sinewave Indicator** (https://www.luxalgo.com/library/concept/sinewave-indicator/): The original sinewave derives phase from a measured dominant cycle and plots sine and lead-sine lines; the even-better sinewave skips explicit phase measurement, normalizing a band-filtered wave instead, and tends to behave better when the market trends.
- **Reflex / Trendflex** (https://www.luxalgo.com/library/concept/reflex-trendflex/): Later Ehlers oscillators that also normalize by recent variability; Reflex is tuned to cycle content and Trendflex to trend content, while the even-better sinewave covers both modes in one bounded output.
- **Fisher Transform** (https://www.luxalgo.com/library/concept/fisher-transform/): The Fisher transform reshapes a normalized price position into a near-Gaussian variable to sharpen turning points; the even-better sinewave normalizes by signal power and is read as much for its saturation as for its turns.

## FAQ

### Is the even-better sinewave a trend or a cycle indicator?

Both, by design. It oscillates when the market swings within its tuned wavelength band and saturates near +1 or -1 when a trend dominates, so many traders read the saturation itself as the trend signal.

### What does the duration parameter control?

It sets the boundary between what the indicator treats as trend and as cycle. Longer durations classify more of the movement as cycle content; shorter ones push more of it into the saturated trend reading.

### Why doesn't it need overbought and oversold levels?

The division by the square root of average power scales the output to its own recent amplitude, so the bounds near +1 and -1 serve the role fixed levels play in oscillators like RSI.

### Does a reading pinned at +1 mean the uptrend will continue?

No. It means recent filtered movement has been one-sided. Trends often persist, but the indicator offers no assurance, and sharp reversals can begin from a fully saturated reading.

## Implementations in the Library

- Even-better Sinewave (LuxAlgo): https://www.luxalgo.com/library/indicator/even-better-sinewave/

## Related concepts

- Dominant Cycle Measurement: https://www.luxalgo.com/library/concept/dominant-cycle-measurement/
- Sinewave Indicator: https://www.luxalgo.com/library/concept/sinewave-indicator/
- Ehlers Bandpass Filter: https://www.luxalgo.com/library/concept/ehlers-bandpass-filter/
- Roofing Filter: https://www.luxalgo.com/library/concept/roofing-filter/
- Decycler: https://www.luxalgo.com/library/concept/decycler/
- Adaptive-parameter Technique: https://www.luxalgo.com/library/concept/adaptive-parameter-technique/
- Autocorrelation Periodogram: https://www.luxalgo.com/library/concept/autocorrelation-periodogram/

---

Source: https://www.luxalgo.com/library/concept/even-better-sinewave/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/