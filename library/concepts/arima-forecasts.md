# ARIMA Forecasts

Also known as: ARIMA, Box-Jenkins forecasting, autoregressive integrated moving average, ARMA.
A Statistics concept (Regression & filtering) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are ARIMA Forecasts?

ARIMA forecasts project a series forward with an autoregressive integrated moving-average model, drawn on a chart as a forecast path with prediction bands that widen with the horizon. The series is first differenced d times to remove trend (the integrated part); the differenced values are then modeled as a linear function of their own last p values (the autoregressive part) and the last q forecast errors (the moving-average part, unrelated to a charting moving average). The model is written ARIMA(p, d, q).

George Box and Gwilym Jenkins systematized the method in Time Series Analysis: Forecasting and Control (1970). Their three-stage cycle is still the standard workflow: identify candidate orders from the [autocorrelation](https://www.luxalgo.com/library/concept/autocorrelation/) and partial autocorrelation of a stationary series, estimate the parameters, then check that the residuals look like white noise (for example with the Ljung-Box test). Modern software automates the order choice with information criteria such as AIC, as in Rob Hyndman and Yeasmin Khandakar's auto.arima (2008).

On price charts the honest result is usually modest. Log prices typically need one difference, and returns in liquid markets carry little linear autocorrelation, so fitted models often sit close to ARIMA(0,1,0), the random walk: a flat forecast at the last price (sloped if a drift is fitted) with bands widening with the square root of the horizon. The bands often say more than the center line. The model also assumes constant variance, so with [volatility clustering](https://www.luxalgo.com/library/concept/garch-family-clustering/) and fat tails its bands run too narrow in turbulent regimes and too wide in quiet ones.

## How it's calculated

Difference the series, fit a linear ARMA equation to the result, then iterate it forward with future shocks set to zero.

```
w_t = y_t - y_(t-1)  (d = 1; difference again for d = 2)
w_t = c + Σ over i = 1..p of φ_i × w_(t-i) + ε_t + Σ over j = 1..q of θ_j × ε_(t-j)
ŵ_(T+h) = c + Σ over i = 1..p of φ_i × ŵ_(T+h-i) + Σ over j = h..q of θ_j × ε_(T+h-j)
ŷ_(T+h) = y_T + Σ over k = 1..h of ŵ_(T+k)
Band_(T+h) = ŷ_(T+h) ± z × σ_h
ARIMA(0,1,0) with drift: ŷ_(T+h) = y_T + h × c, σ_h = σ × sqrt(h)

  y_t: the series at bar t, commonly log price
  d: differencing order (1 for most price series)
  w_t: the differenced series (log returns when y is log price and d = 1)
  c: constant term; with d = 1 and no AR terms it is the drift per bar
  p, φ_i: autoregressive order and coefficients
  q, θ_j: moving-average order and coefficients
  ε_t: white-noise shock (one-step forecast error) with variance σ²
  σ: standard deviation of the shocks
  T, h: last observed bar and forecast horizon in bars
  i, j, k: summation indices
  ŵ, ŷ: forecasts of the differenced series and of the level; ŵ equals the observed w for bars at or before T
  z: normal quantile for the band (1.96 for a 95 percent band)
  σ_h: standard error of the h-step forecast, which grows with h
  Band_(T+h): upper and lower prediction band at horizon h
```

Parameters are estimated by maximum likelihood; orders come from ACF/PACF reading or from minimizing an information criterion such as AIC.

Once h exceeds q the MA terms drop out; with d = 1, σ_h keeps growing with h, while a stationary series (d = 0) reverts to its mean and σ_h levels off.

Bands assume normal, constant-variance errors. When y is log price, exponentiating the band gives asymmetric price bands.

## How traders use it

- As a forecast cone: the h-step bands drawn ahead of price act as a model-based dispersion envelope, the parametric cousin of [probability cones](https://www.luxalgo.com/library/concept/probability-cones/), for judging how unusual a later move is.
- As a benchmark: comparing out-of-sample errors against the plain random walk shows whether any linear structure exists, and on most liquid price series the random walk is hard to beat. The test only counts on data the fit never saw (see [in-sample / out-of-sample splits](https://www.luxalgo.com/library/concept/in-sample-out-of-sample-split/)).
- On series with more memory than returns: spreads, volume and volatility measures often carry real autocorrelation, so ARIMA earns its keep there more than on raw price, for example on the spread in a [pairs trade](https://www.luxalgo.com/library/concept/pairs-trading-stack/).
- As a surprise gauge: the one-step forecast error divided by its standard error turns each new bar into a measured surprise.

## ARIMA vs related forecasting tools

- **Exponential Smoothing Forecasts** (https://www.luxalgo.com/library/concept/exponential-smoothing-forecasts/): Close relatives: simple exponential smoothing gives the same forecasts as an ARIMA(0,1,1), and Holt's linear method corresponds to an ARIMA(0,2,2). Smoothing is specified by level, trend and season; ARIMA by the series' correlation structure.
- **Autocorrelation** (https://www.luxalgo.com/library/concept/autocorrelation/): Autocorrelation is the diagnostic; ARIMA is the model built on it. The ACF and PACF suggest the orders, and leftover autocorrelation in the residuals says the fit missed something.
- **GARCH-family Clustering** (https://www.luxalgo.com/library/concept/garch-family-clustering/): ARIMA models the conditional mean and assumes constant variance; GARCH models the conditional variance. Combined ARIMA-GARCH fits use one for the forecast path and the other for the width of its bands.

## FAQ

### Can ARIMA predict stock prices?

Not in a reliable directional sense on liquid markets. Daily returns carry little linear autocorrelation, so fitted models usually forecast something close to the last price with widening bands. ARIMA is better at quantifying uncertainty than at calling direction.

### What do p, d and q mean?

p is the number of lagged values in the autoregressive part, d the number of times the series is differenced, and q the number of lagged forecast errors in the moving-average part. ARIMA(1,1,0) differences once and regresses each change on the previous one.

### Why does my ARIMA forecast flatten into a straight line?

Because the forecast of the differenced series converges to its mean as the horizon grows. With one difference that mean is the drift: zero drift gives a flat line at the last price, nonzero drift a straight sloped line. Only the bands keep changing.

## Implementations in the Library

- ARIMA Forecasts (LuxAlgo): https://www.luxalgo.com/library/indicator/arima-forecasts/

## Related concepts

- Linear Regression: https://www.luxalgo.com/library/concept/linear-regression/
- Polynomial Regression: https://www.luxalgo.com/library/concept/polynomial-regression/
- Quantile Regression: https://www.luxalgo.com/library/concept/quantile-regression/
- Kalman Filter: https://www.luxalgo.com/library/concept/kalman-filter/
- Hodrick-Prescott Filter: https://www.luxalgo.com/library/concept/hodrick-prescott-filter/
- Wavelet Decomposition: https://www.luxalgo.com/library/concept/wavelet-decomposition/
- FFT/spectral Analysis: https://www.luxalgo.com/library/concept/fft-spectral-analysis/
- Maximum-entropy Spectrum: https://www.luxalgo.com/library/concept/maximum-entropy-spectrum/
- Hilbert Transform: https://www.luxalgo.com/library/concept/hilbert-transform/
- Exponential Smoothing Forecasts: https://www.luxalgo.com/library/concept/exponential-smoothing-forecasts/

---

Source: https://www.luxalgo.com/library/concept/arima-forecasts/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/