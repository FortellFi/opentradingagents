# FFT/spectral Analysis

Also known as: Goertzel.
A Statistics concept (Regression & filtering) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is FFT/spectral Analysis?

Spectral analysis asks how much of a series' variance lives at each frequency. The discrete Fourier transform rewrites a window of data as a sum of sinusoids; the FFT (fast Fourier transform) is the efficient algorithm that computes it, and the resulting power spectrum shows which cycle periods carry the most energy. The Goertzel algorithm, a common alternative in trading tools, evaluates single frequency bins instead, which is cheaper when scanning a short list of candidate periods rather than the whole spectrum.

The mathematics is old and the algorithm is not: Fourier's decomposition dates to the early nineteenth century, while the FFT as computing knows it arrived with Cooley and Tukey's 1965 paper, which made spectral analysis cheap enough to be routine. Markets picked it up through the cycle-analysis tradition, from J.M. Hurst's 1970s work on price cycles to the digital-signal-processing indicators of later decades, which treat the chart as a noisy signal whose rhythms can be measured rather than guessed.

Raw price breaks the transform's assumptions: it is nonstationary and trend-dominated, so energy floods the lowest frequencies and spectral leakage smears the peaks. Practical use means detrending first (typically a high-pass or [roofing filter](https://www.luxalgo.com/library/concept/roofing-filter/)), analyzing short windows, and reading the spectrum as an estimate for that window only. Practitioners in the Ehlers tradition often prefer the [autocorrelation periodogram](https://www.luxalgo.com/library/concept/autocorrelation-periodogram/) for exactly this reason, but Fourier analysis remains the reference frame for [dominant cycle measurement](https://www.luxalgo.com/library/concept/dominant-cycle-measurement/).

The unavoidable trade-off is resolution against relevance. Frequency resolution improves with window length, but long windows average over regime changes, and markets rarely hold one rhythm for hundreds of bars; short windows stay relevant and blur the spectrum. Windowing functions manage leakage, spectrogram views stack windows over time to show rhythm stability, and every reading remains an estimate whose peaks shift as new bars arrive.

## How to read a spectrum or spectrogram on a chart

Spectral tools plot power against cycle period, sometimes stacked over time; the reading is about peak quality, not peak existence.

1. Confirm the preprocessing: the tool should detrend or high-pass the series first, since raw price spectra are dominated by trend energy.
2. Find the dominant peak and read its period; that is the window's best estimate of the operative cycle length.
3. Judge the peak's sharpness: a narrow, tall peak marks a coherent rhythm, while a broad or flat spectrum says no single cycle is in charge.
4. Check stability over time on a spectrogram: a period band that persists across successive windows is worth adapting to; one that jumps every window is noise.
5. Cross-check against a time-domain read, such as [autocorrelation](https://www.luxalgo.com/library/concept/autocorrelation/) or a [Hilbert-transform](https://www.luxalgo.com/library/concept/hilbert-transform/) period estimate, before feeding the period into adaptive indicators.

## How traders use it

- To estimate the dominant cycle period in a lookback window, which then sets adaptive lengths for oscillators and moving averages instead of one fixed setting.
- As a regime read: a sharp, stable spectral peak suggests a tradable cyclic rhythm, while a flat or constantly shifting spectrum argues the market is trending or too noisy for cycle tools.
- As a bandpass building block: once the dominant period is measured, filters can isolate that component and oscillators can be tuned to swing at its rate.
- To audit seasonality claims: a proposed session or weekly rhythm should appear as spectral energy at the matching period; its absence is evidence the pattern is imagination or already gone.
- As a model-selection gate: cycle-based strategies are switched off when spectral coherence collapses, the same way trend systems gate on regime labels, so the tool trades only in the conditions it assumes.

## FFT/spectral analysis vs other cycle tools

- **Dominant Cycle Measurement** (https://www.luxalgo.com/library/concept/dominant-cycle-measurement/): Dominant cycle measurement is the goal; the FFT is one instrument for it, alongside autocorrelation periodograms and Hilbert-based estimators. The Fourier route gives the full spectrum at once, at the cost of window-length compromises the specialized estimators try to soften.
- **Autocorrelation** (https://www.luxalgo.com/library/concept/autocorrelation/): Autocorrelation measures rhythm in the time domain, correlation of the series with its own lags, and the two views are mathematically linked. The autocorrelation route degrades more gracefully on short, noisy windows, which is why cycle tools for charts often prefer it.
- **Hilbert Transform** (https://www.luxalgo.com/library/concept/hilbert-transform/): Hilbert-based estimators track an instantaneous period bar by bar instead of averaging a window, reacting faster to rhythm changes but with jitter. The FFT answers with a window-wide spectrum; the Hilbert answers with a running scalar. Many adaptive indicators use the second and audit with the first.

## FAQ

### Can you run an FFT directly on price?

You can, but the output is mostly misleading. Price is nonstationary, so trend energy floods the low frequencies and leakage smears the peaks. Useful results require detrending or high-pass filtering first, windowing a recent segment, and accepting that the spectrum describes that window only. Even then the dominant period is an estimate that shifts as new bars arrive.

### What is the Goertzel algorithm and why do traders use it?

It evaluates the discrete Fourier transform at one chosen frequency instead of computing the whole spectrum. Cycle scanners use it to test a list of candidate periods, say 8 to 60 bars, cheaply and rank them by spectral power. At any given frequency its output matches the full transform's; it saves computation, not statistical difficulty, so detrending is still required.

### How long should the analysis window be?

Long enough to resolve the periods you care about, short enough to stay inside one regime. A window resolves cycles up to roughly its own length and distinguishes periods at a resolution set by its inverse, so measuring a 40-bar cycle wants a window of a few multiples of 40. Beyond that, every added bar buys resolution while averaging over more potential regime change; most tools live between 64 and 256 bars.

### Why do spectra need detrending and windowing?

Two separate leaks. Trend is enormous low-frequency energy that swamps genuine cycle peaks, so it is removed first with a high-pass or roofing filter. Windowing addresses the transform's assumption that the segment repeats forever: tapering functions such as Hann reduce the spectral leakage that hard segment edges create. Skip either step and the spectrum's peaks are artifacts as often as signals.

### How does the FFT compare with MESA and autocorrelation methods?

They estimate the same thing with different compromises. The FFT is exact for its window but needs long segments for resolution and handles regime change poorly. Maximum-entropy (MESA-style) and autocorrelation-periodogram methods trade some statistical purity for usable estimates on the short, noisy windows charts actually offer, which is why DSP-inspired trading tools usually reach for them first and keep Fourier as the reference.

### Can Fourier analysis forecast price?

Extrapolating the measured sinusoids forward is mechanically trivial and empirically fragile: phases and amplitudes drift, and a forecast built from a window's decomposition degrades as soon as the rhythm shifts. The defensible uses are indirect, adapting indicator lengths, gating cycle strategies, auditing seasonality, rather than projecting the waveform itself and trading its promises.

## Implementations in the Library

- Adaptive Harmonic Forecast (LuxAlgo): https://www.luxalgo.com/library/indicator/adaptive-harmonic-forecast/

## Related concepts

- Linear Regression: https://www.luxalgo.com/library/concept/linear-regression/
- Polynomial Regression: https://www.luxalgo.com/library/concept/polynomial-regression/
- Quantile Regression: https://www.luxalgo.com/library/concept/quantile-regression/
- Kalman Filter: https://www.luxalgo.com/library/concept/kalman-filter/
- Hodrick-Prescott Filter: https://www.luxalgo.com/library/concept/hodrick-prescott-filter/
- Wavelet Decomposition: https://www.luxalgo.com/library/concept/wavelet-decomposition/
- Maximum-entropy Spectrum: https://www.luxalgo.com/library/concept/maximum-entropy-spectrum/
- Hilbert Transform: https://www.luxalgo.com/library/concept/hilbert-transform/
- Exponential Smoothing Forecasts: https://www.luxalgo.com/library/concept/exponential-smoothing-forecasts/
- LOESS Smoothing: https://www.luxalgo.com/library/concept/loess-smoothing/

---

Source: https://www.luxalgo.com/library/concept/fft-spectral-analysis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/