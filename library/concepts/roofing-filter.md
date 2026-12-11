# Roofing Filter

A Statistics concept (Ehlers DSP cluster) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Roofing Filter?

A roofing filter is John Ehlers' preprocessing bandpass for indicator inputs. It chains two stages: a two-pole high-pass filter removes components with periods longer than an upper cutoff (48 bars in Ehlers' published defaults), stripping out trend and drift, then his SuperSmoother low-pass removes periods shorter than a lower cutoff (10 bars), suppressing bar-to-bar noise and aliasing. What survives is the band between the two, the 'roof': the cycle-scale swings oscillators are actually meant to trade.

Ehlers came to trading from aerospace engineering and built his career applying digital signal processing to price series. The roofing filter is the recommended first stage throughout his book Cycle Analytics for Traders (2013), and its rationale is what he calls spectral dilation: in his measurements, the amplitude of market swings grows roughly in proportion to their period, so slow components dominate any unfiltered calculation and drown out the shorter cycles a trader wants to see. The high-pass stage removes that heavy low-frequency content and corrects the tilt in one step.

Oscillators computed on raw price inherit trend distortion: in a persistent uptrend a stochastic pins high and its overbought readings stop marking reversals. Computed on roofed data, the same oscillator swings around a zero-mean input, so overbought and oversold regain meaning, and downstream [dominant cycle measurement](https://www.luxalgo.com/library/concept/dominant-cycle-measurement/) sees a much cleaner signal. The cost is the one all filters pay: a few bars of lag, and blindness to anything outside the passband, which is precisely the design intent.

The filter also matters as a gateway to frequency-domain work. Tools built on [FFT/spectral analysis](https://www.luxalgo.com/library/concept/fft-spectral-analysis/) or the [Hilbert transform](https://www.luxalgo.com/library/concept/hilbert-transform/) behave poorly on broadband input, where trend leakage smears every estimate; roofing the series first band-limits it so they measure the region of interest. On its own the filter produces no buy or sell information. It is plumbing, and its value shows up in whatever gets computed downstream.

## How to identify a roofing filter on a chart

Roofing filters live inside indicators rather than on price, so identifying one means recognizing roofed output and checking the settings behind it.

1. Open the indicator's settings and look for paired cutoffs, a high-pass period near 48 bars and a low-pass period near 10 in Ehlers' defaults; that pair defines the passband.
2. Check the pane: roofed output oscillates around zero with no persistent drift, even while the price series above it trends strongly.
3. Compare it with the same oscillator on raw price: the roofed version stops pinning at one extreme during trends and swings more symmetrically.
4. Expect a small delay: turns in roofed output arrive a few bars after the matching price turns, the normal cost of a causal filter.
5. Confirm the passband brackets your horizon: swings faster than the low cutoff or slower than the high cutoff are invisible to the filter by design.

## How it's calculated

A band-pass preprocessing filter that removes both slow trend and fast noise, keeping only cycle components in the tradable band.

```
alpha_1 = (cos(0.707 × 360 / T_hp) + sin(0.707 × 360 / T_hp) - 1) / cos(0.707 × 360 / T_hp)
HP_t = (1 - alpha_1 / 2)^2 × (P_t - 2 × P_t-1 + P_t-2) + 2 × (1 - alpha_1) × HP_t-1 - (1 - alpha_1)^2 × HP_t-2
a_1 = exp(-1.414 × pi / T_lp)
b_1 = 2 × a_1 × cos(1.414 × 180 / T_lp)
c_2 = b_1
c_3 = -(a_1)^2
c_1 = 1 - c_2 - c_3
Roof_t = c_1 × (HP_t + HP_t-1) / 2 + c_2 × Roof_t-1 + c_3 × Roof_t-2

  P_t: source price at bar t, usually the close
  T_hp: high-pass cutoff period in bars (default 48)
  T_lp: Super Smoother cutoff period in bars (default 10)
  alpha_1: high-pass filter coefficient
  HP_t: high-pass filter output at bar t
  a_1: Super Smoother decay coefficient
  b_1: Super Smoother cosine term
  c_1: Super Smoother input weight
  c_2: Super Smoother first feedback weight
  c_3: Super Smoother second feedback weight
  Roof_t: roofing filter output at bar t
  pi: the constant 3.14159
  t: current bar
```

From John Ehlers' Cycle Analytics for Traders (2013); the defaults pass cycle periods between roughly 10 and 48 bars.

Arguments of cos and sin are in degrees, matching Ehlers' original code.

Seed HP and Roof at 0 for the first two bars; the output is commonly fed into oscillators such as Ehlers' modified Stochastic.

## How traders use it

- As an oscillator front end: stochastics, RSI, and custom oscillators computed on roofed output produce cleaner, more symmetric overbought/oversold swings than the same tools on raw price.
- As the standard preprocessing stage before cycle measurement, including [autocorrelation](https://www.luxalgo.com/library/concept/autocorrelation/) periodograms, where leftover trend would otherwise dominate the spectrum and mask the tradable period.
- As a detrended series in its own right: zero crossings and turns of the roofed output mark cycle-scale swing shifts without any further indicator.
- With normalization stacked on top: roofed output has no fixed scale, so it is commonly standardized with automatic gain control, a rolling [Z-score](https://www.luxalgo.com/library/concept/z-score/), or a [percentile rank](https://www.luxalgo.com/library/concept/percentile-rank/) before fixed thresholds are applied.
- Inside regime-aware systems: because the bandpass deliberately discards trend, roofed-oscillator signals are often taken only in the direction of a separate trend measure, restoring the information the filter removed.

## Roofing Filter vs other cycle tools

- **Dominant Cycle Measurement** (https://www.luxalgo.com/library/concept/dominant-cycle-measurement/): One is preparation, the other estimation: the roofing filter shapes price into a band-limited series, and dominant cycle measurement estimates the strongest period inside that band. Ehlers' cycle estimators assume roofed or similarly filtered input.
- **FFT/spectral Analysis** (https://www.luxalgo.com/library/concept/fft-spectral-analysis/): Spectral analysis decomposes a series into its full spectrum of periods; a roofing filter simply passes one chosen band and discards the rest. They pair naturally, with roofing applied first so trend leakage does not smear the spectrum.
- **Hilbert Transform** (https://www.luxalgo.com/library/concept/hilbert-transform/): The Hilbert transform extracts instantaneous phase and period but assumes a narrowband input; fed raw price, its estimates wander. Roofing supplies the band-limited signal it needs, which is why the two appear together throughout Ehlers' work.

## FAQ

### What does a roofing filter remove from price data?

Both ends of the spectrum. The high-pass stage removes slow components, trend and drift with periods longer than the upper cutoff, and the SuperSmoother stage removes fast components, noise with periods shorter than the lower cutoff. What passes is the middle band of cycle-scale swings, roughly 10-to-48-bar periods at Ehlers' defaults, with both cutoffs adjustable.

### Why apply a roofing filter before an oscillator?

Because oscillators assume their input swings around a stable mean, and trending price does not. Trend leakage makes a stochastic or RSI pin at one extreme and produce false reversal readings. Roofing the input strips the trend and the finest noise first, so the oscillator measures the cycle it was designed for. The trade-off is a small amount of added lag.

### Who invented the roofing filter?

John Ehlers, the engineer behind MESA and decades of DSP-based trading tools. He presented the roofing filter in Cycle Analytics for Traders (2013) as a near-universal preprocessing stage, and popular charting implementations, including LazyBear's TradingView ports, are built from his published code.

### What are typical roofing filter settings?

Ehlers' defaults pass periods between roughly 10 and 48 bars. Both cutoffs are adjustable and should bracket the swing length you trade: widen the band and more trend and noise leak through; narrow it too far and the output starts ringing at whatever period the filter favors.

### Is a roofing filter the same as detrending?

Detrending is half of it. Subtracting a moving average or a [linear regression](https://www.luxalgo.com/library/concept/linear-regression/) fit removes only the slow side, leaving fast noise intact. A roofing filter is detrending plus smoothing in one causal chain: the high-pass handles trend, the SuperSmoother handles noise.

### Does a roofing filter predict price?

No. It is a transformation, not a forecast: it reshapes the input so cycle-scale structure is easier to measure, at the cost of lag and total blindness outside the passband. Any predictive claim belongs to the indicator built on top of it and has to be tested there.

## Implementations in the Library

- Roofing Filter (LuxAlgo): https://www.luxalgo.com/library/indicator/roofing-filter/

## Related concepts

- Dominant Cycle Measurement: https://www.luxalgo.com/library/concept/dominant-cycle-measurement/
- Sinewave Indicator: https://www.luxalgo.com/library/concept/sinewave-indicator/
- Ehlers Bandpass Filter: https://www.luxalgo.com/library/concept/ehlers-bandpass-filter/
- Decycler: https://www.luxalgo.com/library/concept/decycler/
- Even-better Sinewave: https://www.luxalgo.com/library/concept/even-better-sinewave/
- Adaptive-parameter Technique: https://www.luxalgo.com/library/concept/adaptive-parameter-technique/
- Autocorrelation Periodogram: https://www.luxalgo.com/library/concept/autocorrelation-periodogram/

---

Source: https://www.luxalgo.com/library/concept/roofing-filter/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/