# Gaussian Filter

A Trend concept (Digital filters & smoothers) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Gaussian Filter?

A Gaussian filter smooths price with a weighting that follows the Gaussian bell curve, the shape of the normal distribution named for Carl Friedrich Gauss. In the direct form, a [windowed FIR smoother](https://www.luxalgo.com/library/concept/windowed-fir-smoothing/) with bell-curve weights, each bar's weight falls off exponentially with the squared distance from the window's center, so the middle of the lookback dominates and the edges taper smoothly toward zero. In the recursive form common on charting platforms, price is run through several identical one-pole smoothing stages in series; by the central limit theorem, cascading identical smoothers pushes the combined response toward that same bell shape.

Traders reach for it because of how it degrades noise. An [SMA](https://www.luxalgo.com/library/concept/sma/)'s rectangular window treats the oldest bar the same as the newest and drops it abruptly, which lets ripple through and makes the average lurch when a large bar exits the window; the Gaussian taper removes both effects, and its step response is essentially free of overshoot and ringing. The price is the universal one: lag. Period and pole count set the trade-off, with each extra pole adding smoothness and delay, and a one-pole version behaving much like an [EMA](https://www.luxalgo.com/library/concept/ema/).

## How to calculate a Gaussian Filter

Two constructions are common, one direct and one recursive. Both take a period; the recursive form adds a pole count.

1. Direct (FIR) form: choose a window length and a width parameter (sigma). Weight each bar by the bell curve evaluated at its distance from the window's center, normalize the weights to sum to one, and output the weighted average of price.
2. Recursive form: choose a cutoff period and a pole count N (a small integer; each pole is one smoothing stage). Derive the per-stage smoothing coefficient from the cutoff and N, then pass price through N identical one-pole stages in series.
3. Tune to purpose: longer periods and higher pole counts give a rounder, slower line; shorter periods and fewer poles track price more closely but let more noise through.

## How it's calculated

The Gaussian filter smooths price by passing it through N identical one-pole stages whose combined impulse response approximates a normal curve.

```
beta = (1 - cos(2 × pi / P)) / (2^(1/N) - 1)
alpha = -beta + sqrt(beta^2 + 2 × beta)
y_{0,t} = x_t
y_{k,t} = alpha × y_{k-1,t} + (1 - alpha) × y_{k,t-1}, for k = 1..N
GF_t = y_{N,t}

  x_t: source price at bar t (typically the close)
  t: bar index
  P: filter period in bars (commonly 14)
  N: number of poles, the count of cascaded stages (commonly 4, the cap in Ehlers' original)
  k: stage index
  y_{k,t}: output of stage k at bar t (stage 0 is the raw source)
  beta: intermediate coefficient set by the period and pole count
  alpha: per-stage smoothing coefficient
  pi: the circle constant, 3.14159...
  cos: cosine, with its argument in radians
  GF_t: Gaussian filter output at bar t
```

This is John Ehlers' recursive Gaussian filter; expanding the cascade gives the published binomial forms, e.g. 2 poles: GF_t = alpha^2 × x_t + 2 × (1 - alpha) × GF_{t-1} - (1 - alpha)^2 × GF_{t-2}.

More poles mean more smoothing and more lag at the same period.

A separate FIR variant weights the last few bars by a sampled normal curve and divides by the weight sum; the recursive version above is the common TA implementation.

## How traders use it

- As a trend baseline: the filter's slope and price's position relative to it give a bias read with fewer flips than a raw moving average of similar length.
- As the centerline of a channel: bands drawn a volatility multiple around the filter turn it into a mean-plus-envelope system for riding trends or fading extremes.
- As a pre-smoother: running price or an indicator input through a Gaussian stage before computing momentum reduces false crossings, at the cost of added delay.
- In crossover logic: pairs of Gaussian filters of different lengths, or price crossing the filter, reuse the standard [moving average crossover](https://www.luxalgo.com/library/concept/moving-average-crossovers/) grammar with smoother lines.

## Gaussian Filter vs related filters

- **Ehlers SuperSmoother** (https://www.luxalgo.com/library/concept/ehlers-supersmoother/): Both come from the DSP tradition John Ehlers brought to trading. The SuperSmoother is a specific two-pole recursive design aimed at removing very short cycle noise with minimal lag; a Gaussian filter targets the bell-shaped response and grows smoother, and slower, as poles are added.
- **ALMA** (https://www.luxalgo.com/library/concept/alma/): ALMA is a Gaussian-weighted average with an offset parameter that shifts the bell's peak toward recent bars to cut lag. A plain Gaussian filter keeps the kernel centered or uses the recursive cascade, so it is more symmetric but laggier at the same length.
- **SMA** (https://www.luxalgo.com/library/concept/sma/): The SMA is the rectangular-window case: equal weights with hard edges. The Gaussian's taper suppresses the ripple and the exit-jump an SMA shows when a large bar leaves its window.

## FAQ

### Is a Gaussian filter better than an EMA?

It is a different trade-off, not an upgrade. A multi-pole Gaussian filter delivers a visibly smoother line with an essentially overshoot-free response, but it lags more than an EMA of comparable length. The EMA reacts faster and is simpler, at the cost of passing more noise. Which wins depends on whether your method suffers more from whipsaw or from late signals.

### What does the number of poles in a Gaussian filter mean?

Each pole is one smoothing stage: the filter is price run through that many identical one-pole stages in series. More poles push the response closer to a true Gaussian shape and reject more noise, but lag grows with every stage at a fixed period, so practical implementations keep the count small. A single pole behaves much like an EMA.

### Why is it called a Gaussian filter?

Because its impulse response, the weight profile it applies to past prices, follows the Gaussian bell curve of the normal distribution, named after Carl Friedrich Gauss. The recursive trading version earns the name through the central limit theorem: cascading several identical simple filters drives the combined weighting toward that same bell shape.

## Implementations in the Library

- Gaussian Filter (LuxAlgo): https://www.luxalgo.com/library/indicator/gaussian-filter/

## Related concepts

- Butterworth Filter: https://www.luxalgo.com/library/concept/butterworth-filter/
- Chebyshev Filters: https://www.luxalgo.com/library/concept/chebyshev-filters/
- Elliptic Filter: https://www.luxalgo.com/library/concept/elliptic-filter/
- Bessel Filter: https://www.luxalgo.com/library/concept/bessel-filter/
- Ehlers SuperSmoother: https://www.luxalgo.com/library/concept/ehlers-supersmoother/
- Ehlers Instantaneous Trendline: https://www.luxalgo.com/library/concept/ehlers-instantaneous-trendline/
- Ultimate Smoother: https://www.luxalgo.com/library/concept/ultimate-smoother/
- Swiss Army Knife Filter: https://www.luxalgo.com/library/concept/swiss-army-knife-filter/
- Windowed FIR Smoothing: https://www.luxalgo.com/library/concept/windowed-fir-smoothing/
- Laguerre Filter: https://www.luxalgo.com/library/concept/laguerre-filter/

---

Source: https://www.luxalgo.com/library/concept/gaussian-filter/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/