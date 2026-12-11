# Autocorrelation Periodogram

A Statistics reference entry (Ehlers DSP cluster) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the Autocorrelation Periodogram?

The autocorrelation periodogram is John Ehlers' spectral estimator for finding the dominant cycle in price. Instead of Fourier-transforming price directly, it first computes the [autocorrelation](https://www.luxalgo.com/library/concept/autocorrelation/) of a band-limited version of price at a range of lags, then measures the power at each candidate period by correlating that autocorrelation series against sine and cosine waves of that period. The theoretical license is the Wiener-Khinchin relation: the power spectrum of a stationary series is the Fourier transform of its autocorrelation function. Working through autocorrelation adds a practical benefit: correlation values are bounded between -1 and +1, so the spectrum is normalized for swing size and quiet and volatile stretches become comparable.

The estimator arrived with Ehlers' Cycle Analytics for Traders in the early 2010s as the refinement of a career spent importing signal-processing spectral methods into charting, from maximum-entropy estimation onward. Within that lineage the autocorrelation periodogram is his practical favorite: cheap enough to run per bar, normalized by construction, and robust on the short, drifting samples that defeat textbook spectral analysis.

In Ehlers' presentation the input is conditioned with a [roofing filter](https://www.luxalgo.com/library/concept/roofing-filter/) to strip trend and high-frequency noise, the scan covers a bounded band of tradeable periods (roughly 10 to 48 bars in his examples), and the result is drawn as a spectrogram heatmap: time across, period up, color for normalized power. The dominant cycle is read as the power-weighted center of the strong periods and typically feeds [dominant cycle measurement](https://www.luxalgo.com/library/concept/dominant-cycle-measurement/) workflows that adapt indicator lookbacks. Market cycles drift, fade, and sometimes vanish entirely, so a smeared or shifting ridge is itself information: it says there is no stable cycle to tune to.

The craft points are few and load-bearing. Skip the roofing stage and trend energy floods the low periods, manufacturing a false ridge; scan too wide a band and the estimate wanders among harmonics; and read single columns rather than ridge persistence and every wobble becomes a 'cycle change'. Properly configured, the tool is causal, computed each bar from completed data only, so the history it draws is the history a live trader would have seen.

## How to read an autocorrelation periodogram

The display is a spectrogram; the discipline is reading ridges, not pixels.

1. Confirm the preprocessing: a roofing or equivalent band-pass stage should precede the estimator, or the low-period power is trend leakage.
2. Note the scanned band: the conventional 10-to-48-bar range covers swing-tradeable periods; wider bands invite harmonic confusion.
3. Find the ridge: a bright, narrow band of persistent power across recent columns is the operative cycle; its period is the reading.
4. Take the dominant cycle as a weighted center, not a spike: implementations average across the strong periods to steady the estimate.
5. Grade ridge persistence before using it: a ridge that has held for dozens of bars deserves parameter authority; a flickering one does not.
6. Treat a washed-out spectrum as an answer: no stable ridge means no cycle regime, and cycle-tuned tools should stand down.

## How it's calculated

Estimates the dominant market cycle period by applying a discrete Fourier transform to the autocorrelation of filtered price (John Ehlers).

```
r_t(L) = Pearson correlation between F_t and F_{t-L}, computed over the last M bars
C_t(P) = Σ over L = 3..N of r_t(L) × cos(2 × π × L / P)
S_t(P) = Σ over L = 3..N of r_t(L) × sin(2 × π × L / P)
R_t(P) = 0.2 × (C_t(P)^2 + S_t(P)^2)^2 + 0.8 × R_{t-1}(P)
MaxPwr_t = max(d × MaxPwr_{t-1}, max over P of R_t(P))
Pwr_t(P) = R_t(P) / MaxPwr_t
DC_t = ( Σ over P of P × Pwr_t(P) ) / ( Σ over P of Pwr_t(P) ), summing only periods with Pwr_t(P) >= 0.5

  F_t: price at bar t after Ehlers' roofing filter (48 bar high-pass, then 10 bar Super Smoother), input commonly the close
  t: bar index
  L: autocorrelation lag in bars
  N: maximum lag (default 48)
  M: bars used in each correlation (default 3; 0 means use the lag length itself)
  r_t(L): autocorrelation of the filtered series at lag L
  P: candidate cycle period in bars (scanned 10 to 48)
  π: the circle constant, approximately 3.14159
  C_t(P), S_t(P): cosine and sine transform sums at period P
  R_t(P): smoothed spectral power at period P (EMA of the squared raw power)
  d: decay factor of the normalization maximum (default 0.995)
  MaxPwr_t: running maximum of R_t across all periods
  Pwr_t(P): normalized spectral power, 0 to 1
  DC_t: dominant cycle estimate, the center of gravity of the power spectrum
```

From John Ehlers, Cycle Analytics for Traders (2013); the roofing filter removes trend and high frequency noise so only the 10 to 48 bar cycle band is measured.

Pwr_t(P) is typically drawn as a heatmap of period versus time, with DC_t overlaid as the dominant cycle line.

Ehlers' printed code works in degrees and uses a 370 degree factor in the transform angle; most implementations use the standard 360 degrees, the 2 × π form shown above.

## How traders use it

- Adaptive lookbacks: the measured dominant cycle sets oscillator and moving-average lengths on the fly (for example, tuning a stochastic to a fraction of the dominant period), replacing one fixed setting with a cycle-aware one.
- Regime filtering: a sharp, persistent ridge on the spectrogram argues for cycle-based tactics such as fading swings, while weak or smeared power argues the market is trending or noisy and cycle tools should stand down.
- Auditing cycle claims: because the display shows the whole spectrum through time, it exposes whether an apparent cycle was stable across history or an artifact of one lucky stretch.
- Cross-checking running estimators: the periodogram's windowed consensus audits the bar-by-bar period from [Hilbert-transform](https://www.luxalgo.com/library/concept/hilbert-transform/) estimators, with agreement licensing adaptation and disagreement counseling default settings.
- Timing within the cycle: once a persistent period is established, its phase frames swing rhythm, when the current rotation is stretched in time as well as price, the read sinewave-style tools formalize.

## Autocorrelation periodogram vs other cycle estimators

- **FFT/spectral Analysis** (https://www.luxalgo.com/library/concept/fft-spectral-analysis/): The plain FFT needs long, detrended, windowed samples and reports amplitude-weighted power. Routing through bounded autocorrelations normalizes for swing size and behaves better on short windows, which is exactly why Ehlers built the variant for charts.
- **Dominant Cycle Measurement** (https://www.luxalgo.com/library/concept/dominant-cycle-measurement/): Dominant cycle measurement is the job description; the autocorrelation periodogram is one instrument that performs it, alongside Hilbert estimators and band-pass banks. Workflows read the spectrogram for the consensus and the running estimators for speed.
- **Hilbert Transform** (https://www.luxalgo.com/library/concept/hilbert-transform/): Hilbert-based estimators output one instantaneous period per bar, fast and jittery. The periodogram outputs a whole spectrum per bar, slower-moving and richer, showing competing periods and their persistence rather than a single number.

## FAQ

### How is the autocorrelation periodogram different from a plain FFT of price?

Mathematically they target the same spectrum: the Wiener-Khinchin theorem links the two. Practically, transforming the autocorrelation instead of raw price normalizes amplitude, because correlations are bounded between -1 and +1, and Ehlers argues it resolves short data windows better. A plain FFT applied to price needs detrending, windowing, and relatively long stationary samples, which market data rarely supplies.

### What does the dominant cycle reading actually tell you?

It estimates the period, in bars, currently carrying the most spectral power, which is then used to tune lookbacks and anticipate swing rhythm. It is an estimate, not a schedule: market cycles drift and disappear, and during strong trends there may be no meaningful cycle at all. Most workflows require a clear, persistent spectral ridge before letting the reading drive parameters.

### Why does the input need a roofing filter first?

Because the estimator assumes the interesting variation lives in its scanned band. Trend is enormous low-frequency energy: unfiltered, it dominates the autocorrelations and paints false power at the longest periods, while high-frequency noise speckles the short ones. The roofing filter's band-pass leaves only the middle, so the spectrum describes cycles rather than drift.

### What period band should the scan cover?

Ehlers' examples run roughly 10 to 48 bars, wide enough to catch swing rhythms, narrow enough to avoid harmonic aliases of longer structure. Scanning shorter periods mostly measures noise; scanning much longer ones demands correlation windows the data cannot honestly support. Most implementations keep the band fixed and let the timeframe choice, rather than the band, set what 'a cycle' means.

### Why prefer the spectrogram over a single dominant-cycle line?

Because the line hides its own reliability. The heatmap shows whether power is concentrated in one persistent ridge (trustworthy), split between competing periods (ambiguous), or smeared everywhere (no cycle regime), distinctions a single number erases. Reading ridge quality first is what keeps adaptive systems from tuning themselves to noise.

### Does the autocorrelation periodogram repaint?

Properly implemented, no: each bar's spectrum is computed from completed bars only, so printed columns are final and the heatmap's history is what a live user saw. The reading is still provisional in a softer sense, the ridge can drift as new bars arrive, but that is the market changing, not the calculation rewriting itself.

## Related concepts

- Dominant Cycle Measurement: https://www.luxalgo.com/library/concept/dominant-cycle-measurement/
- Sinewave Indicator: https://www.luxalgo.com/library/concept/sinewave-indicator/
- Ehlers Bandpass Filter: https://www.luxalgo.com/library/concept/ehlers-bandpass-filter/
- Roofing Filter: https://www.luxalgo.com/library/concept/roofing-filter/
- Decycler: https://www.luxalgo.com/library/concept/decycler/
- Even-better Sinewave: https://www.luxalgo.com/library/concept/even-better-sinewave/
- Adaptive-parameter Technique: https://www.luxalgo.com/library/concept/adaptive-parameter-technique/

---

Source: https://www.luxalgo.com/library/concept/autocorrelation-periodogram/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/