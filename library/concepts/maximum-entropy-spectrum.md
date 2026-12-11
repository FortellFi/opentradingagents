# Maximum-entropy Spectrum

A Statistics concept (Regression & filtering) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Maximum-Entropy Spectrum?

Maximum-entropy spectral analysis, widely known by the acronym MESA, is a method for estimating which cycle periods are present in a data series. Rather than transforming the data directly as [FFT spectral analysis](https://www.luxalgo.com/library/concept/fft-spectral-analysis/) does, it fits an autoregressive model to the series and derives the spectrum from the fitted coefficients. Of all spectra consistent with the measured autocorrelations, it selects the one with maximum entropy, meaning the one that assumes the least about data outside the sample. The approach was introduced by geophysicist John Parker Burg in the late 1960s.

Its appeal for market work is resolution on short samples. A Fourier transform of 64 bars can only resolve a coarse grid of periods and implicitly assumes the sample repeats forever; the maximum-entropy spectrum can produce sharp spectral peaks from a few dozen observations without that assumption. Since market cycles drift in period and phase, any usable measurement window is necessarily short, which is precisely the regime where the technique tends to outperform the periodogram.

The method entered trading largely through John Ehlers, whose MESA software applied it to estimate the dominant market cycle and tune indicators to it. It sits alongside other period estimators in the Ehlers toolbox, such as the [Hilbert transform](https://www.luxalgo.com/library/concept/hilbert-transform/) approach and the [autocorrelation periodogram](https://www.luxalgo.com/library/concept/autocorrelation-periodogram/), all feeding the same downstream use: giving adaptive indicators a defensible cycle period instead of a guessed one.

## How it's calculated

The series is modeled as an autoregressive process, and the spectrum follows from the fitted coefficients. There is no single closed-form indicator; this is the standard AR spectral form:

```
x_t = a_1 * x_(t-1) + a_2 * x_(t-2) + ... + a_p * x_(t-p) + e_t
P(f) = s^2 / |1 - sum_(k=1..p) a_k * exp(-i * 2 * pi * f * k)|^2

  x_t: detrended input series at bar t
  a_k: autoregressive coefficients, typically fitted by Burg's method
  p: model order (a key tuning choice)
  s^2: variance of the residual e_t
  P(f): estimated spectral power at frequency f; the dominant period is 1 / f at the largest peak
```

Burg's method fits the coefficients by minimizing forward and backward prediction error, which is what gives the technique its short-sample resolution.

Input conditioning matters: practitioners detrend or high-pass the data first so the trend does not masquerade as a very long cycle.

## How traders use it

- Dominant cycle estimation: the location of the strongest spectral peak is read as the market's current dominant period, which then drives [dominant cycle measurement](https://www.luxalgo.com/library/concept/dominant-cycle-measurement/) applications like setting oscillator lookbacks to a half or full cycle.
- Adaptive indicator tuning: adaptive constructions such as [MAMA/FAMA](https://www.luxalgo.com/library/concept/mama-fama/) style tools depend on a period estimate; a maximum-entropy spectrum is one of the higher-resolution ways to supply it from short windows.
- Regime awareness: a spectrum with one sharp, persistent peak suggests a tradeable rhythm, while a flat or shifting spectrum warns that cycle-based timing has little to grip; some traders use that contrast as a filter before deploying cycle strategies.
- Its limitations are real: the AR model order is a sensitive choice (too low blurs peaks, too high invents them), trends and volatility shifts must be removed first, and a sharp peak in-sample says nothing about whether the cycle persists forward.

## Maximum-entropy spectrum vs related concepts

- **FFT Spectral Analysis** (https://www.luxalgo.com/library/concept/fft-spectral-analysis/): The FFT computes the spectrum directly and needs long, stationary samples for fine period resolution; the maximum-entropy approach models the data first, achieving sharper peaks from far shorter windows at the cost of a model-order choice.
- **Autocorrelation Periodogram** (https://www.luxalgo.com/library/concept/autocorrelation-periodogram/): Ehlers' later preferred period estimator, built from autocorrelations at multiple lags; it is simpler and tends to be more stable bar to bar, while the maximum-entropy spectrum offers finer resolution when its order is well chosen.
- **Hilbert Transform** (https://www.luxalgo.com/library/concept/hilbert-transform/): The Hilbert transform tracks the instantaneous phase of an assumed single dominant cycle; a maximum-entropy spectrum shows the whole period landscape at once, including competing cycles.

## FAQ

### What does MESA stand for?

Maximum Entropy Spectral Analysis. In trading circles the acronym is also associated with John Ehlers' MESA software, which applied the technique to market cycle measurement.

### Why not just use an FFT on price data?

Market cycles drift, so measurement windows must be short, and an FFT on a short window has coarse period resolution and leakage. The maximum-entropy approach extracts sharper period estimates from the same short data.

### How do I choose the autoregressive order?

It is a genuine trade-off: low orders smear peaks together, high orders can split one real cycle into spurious ones. Common practice keeps the order well below half the window length and checks stability across nearby choices.

### Does a strong spectral peak mean the cycle will continue?

No. It means a rhythm dominated the recent window. Market cycles appear, drift, and vanish, so cycle-tuned strategies still need forward validation.

## Implementations in the Library

- Maximum-entropy Spectrum (LuxAlgo): https://www.luxalgo.com/library/indicator/maximum-entropy-spectrum/

## Related concepts

- Linear Regression: https://www.luxalgo.com/library/concept/linear-regression/
- Polynomial Regression: https://www.luxalgo.com/library/concept/polynomial-regression/
- Quantile Regression: https://www.luxalgo.com/library/concept/quantile-regression/
- Kalman Filter: https://www.luxalgo.com/library/concept/kalman-filter/
- Hodrick-Prescott Filter: https://www.luxalgo.com/library/concept/hodrick-prescott-filter/
- Wavelet Decomposition: https://www.luxalgo.com/library/concept/wavelet-decomposition/
- FFT/spectral Analysis: https://www.luxalgo.com/library/concept/fft-spectral-analysis/
- Hilbert Transform: https://www.luxalgo.com/library/concept/hilbert-transform/
- Exponential Smoothing Forecasts: https://www.luxalgo.com/library/concept/exponential-smoothing-forecasts/
- LOESS Smoothing: https://www.luxalgo.com/library/concept/loess-smoothing/

---

Source: https://www.luxalgo.com/library/concept/maximum-entropy-spectrum/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/