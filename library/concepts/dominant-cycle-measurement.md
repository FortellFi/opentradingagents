# Dominant Cycle Measurement

A Statistics concept (Ehlers DSP cluster) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Dominant Cycle Measurement?

Dominant cycle measurement is a family of signal-processing techniques, developed for trading largely by John Ehlers, that estimate the period of the strongest cycle currently present in price. The premise treats a price series as a mix of trend (very low frequency), one or more cycles, and noise; the dominant cycle is the periodic component carrying the most power right now, usually searched within a practical band such as 10 to 48 bars. Standard estimators include the [Hilbert transform](https://www.luxalgo.com/library/concept/hilbert-transform/) phase method, the [autocorrelation periodogram](https://www.luxalgo.com/library/concept/autocorrelation-periodogram/), and banks of band-pass filters, typically fed by a [roofing filter](https://www.luxalgo.com/library/concept/roofing-filter/) that strips trend and high-frequency noise first.

The point of measuring the period is adaptation. Fixed-length indicators implicitly assume one cycle length forever; feeding a measured period into an [adaptive RSI](https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/), stochastic, or moving-average length lets the tool retune as the market's rhythm changes. The honest caveat comes from the premise itself: markets are not stationary sine waves. A dominant cycle is only meaningful while cycle content actually dominates; in strong trends the estimate degrades or wanders, so cycle tools are normally paired with a trend/cycle mode check before being trusted.

## How to measure the dominant cycle

Ehlers-style measurement pipelines share the same three-stage shape, plus a hand-off to the indicators they tune.

1. Precondition the series: apply a roofing or band-pass filter so trend below the search band and noise above it are removed, leaving the frequencies a trader could plausibly act on.
2. Estimate the period: find the autocorrelation lag structure with the most power (the periodogram approach), measure the bar-to-bar rate of phase change via the Hilbert transform, or scan a bank of band-pass filters and take the strongest response.
3. Stabilize the estimate: clamp it to the search band and smooth it, because a period that jumps around whipsaws every indicator tuned by it.
4. Feed it forward: set indicator lookbacks as a fraction of the measured period (half the cycle is Ehlers' common prescription for oscillators) and let them update as it changes.

## How traders use it

- As the tuning input for adaptive indicators: oscillator and moving-average lengths tied to the measured period aim to stay in phase with the current swing rhythm instead of a fixed default.
- As a timing map in ranging conditions: with a period in hand, phase tools project where the current cycle's trough and crest should fall, staging entries near the projected turns. Projections are schedule estimates, not commitments.
- As a regime tell: a stable, strong measurement argues for cycle-mode tactics, while a weak or erratic reading suggests trend dominates and mean-reversion timing should stand down ([trend/range classifiers](https://www.luxalgo.com/library/concept/trend-range-classifiers/)).

## Dominant Cycle Measurement vs related concepts

- **FFT/spectral Analysis** (https://www.luxalgo.com/library/concept/fft-spectral-analysis/): A Fourier transform decomposes a fixed block of data into many frequencies at once and assumes the content is stationary across that block. Dominant cycle measurement is built to track one period bar by bar as it drifts, trading spectral completeness for responsiveness.
- **Fixed Time Cycles** (https://www.luxalgo.com/library/concept/fixed-time-cycles/): Fixed cycle work projects a constant, pre-chosen period forward from anchor lows or dates. Measurement makes the opposite bet: that the period itself changes and must be re-estimated continuously. The two disagree exactly when the market's rhythm shifts.
- **Sinewave Indicator** (https://www.luxalgo.com/library/concept/sinewave-indicator/): The sinewave is a downstream display: it uses the measured cycle's phase to show where price sits within the cycle and anticipate turns. Measurement is the machinery that supplies the period; the sinewave is one consumer of it.

## FAQ

### What is a typical dominant cycle length?

There is no fixed number; the estimate moves with the market and the timeframe. Ehlers' tools commonly restrict the search to roughly 10 to 48 bars, on the argument that shorter periods are mostly noise and longer ones behave like trend at trading horizons. Within that band the measured period is expected to drift continuously.

### How is the dominant cycle used to set indicator lengths?

The measured period, or a fraction of it, replaces the fixed lookback. A common Ehlers prescription is half the dominant cycle for oscillators such as the RSI or stochastic, so the indicator spans one half-swing of the current rhythm. When the measurement updates, the indicator retunes automatically instead of staying anchored to a default like 14.

### Does dominant cycle measurement work in trending markets?

Poorly, and by design. After detrending, a strongly trending series contains little genuine cycle power, so the estimator locks onto noise or drifts toward the edges of its search band. Practitioners treat an unstable or weak measurement as evidence of trend mode and switch to trend-following tools rather than forcing cycle timing onto the chart.

## Implementations in the Library

- Normalized Resonator (LuxAlgo): https://www.luxalgo.com/library/indicator/normalized-resonator/
- Adaptive Harmonic Forecast (LuxAlgo): https://www.luxalgo.com/library/indicator/adaptive-harmonic-forecast/
- Variable Sine Wave Fit (LuxAlgo): https://www.luxalgo.com/library/indicator/variable-sine-wave-fit/

## Related concepts

- Sinewave Indicator: https://www.luxalgo.com/library/concept/sinewave-indicator/
- Ehlers Bandpass Filter: https://www.luxalgo.com/library/concept/ehlers-bandpass-filter/
- Roofing Filter: https://www.luxalgo.com/library/concept/roofing-filter/
- Decycler: https://www.luxalgo.com/library/concept/decycler/
- Even-better Sinewave: https://www.luxalgo.com/library/concept/even-better-sinewave/
- Adaptive-parameter Technique: https://www.luxalgo.com/library/concept/adaptive-parameter-technique/
- Autocorrelation Periodogram: https://www.luxalgo.com/library/concept/autocorrelation-periodogram/

---

Source: https://www.luxalgo.com/library/concept/dominant-cycle-measurement/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/