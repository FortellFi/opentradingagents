# Williams VIX Fix

Also known as: VIX Fix, WVF, synthetic VIX.
A Volatility concept (Volatility estimators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Williams VIX Fix?

The Williams VIX Fix is Larry Williams' synthetic volatility index built from price alone: the drop from the highest close of the last 22 bars to the current bar's low, as a percentage of that highest close. Williams introduced it in The VIX Fix, an article in the December 2007 issue of Active Trader magazine, to reproduce the behavior of the [VIX](https://www.luxalgo.com/library/concept/vix/) on markets that have no options-based fear gauge of their own.

The construction targets what makes the VIX useful. The VIX jumps when stocks fall hard and fast, because demand for protection peaks at exactly those moments; the VIX Fix jumps when the current low sits far below the recent closing peak, the same condition read from the chart. Williams presented it as tracking the VIX's spikes closely on the S&P 500, and since it needs only highs, lows and closes it runs on any market. It is a short-memory drawdown gauge, not a statistical volatility estimate: upside movement never raises it.

Most of its current reach comes from ChrisMoody's CM_Williams_Vix_Fix, a widely used open-source TradingView script that plots the reading as a histogram and highlights bars above either an upper Bollinger Band of the series or 85 percent of its highest value over the last 50 bars. Those two thresholds turned a raw line into a spike detector, and most later versions keep them. Community variants also invert the formula, measuring the current high against the lowest close, to flag euphoric tops, a use outside Williams' original.

What a spike means is the contested part. Extreme readings mark capitulation-style selling, and in equity indices such panics have often clustered near swing lows, but a high reading describes how far price has fallen; it does not forecast a turn. In a sustained decline the VIX Fix can spike repeatedly on the way down, so traders treat a spike as a possible start of a bottoming process, confirmed when the reading rolls over and price stops making new lows.

## How it's calculated

The percentage drop from the recent closing high to the current low, plus the two spike thresholds from the widely used chart version.

```
HC_t = highest(C, n), over bars t-n+1 to t
WVF_t = 100 × (HC_t - L_t) / HC_t
Upper_t = SMA_b(WVF)_t + k × StDev_b(WVF)_t
RangeHigh_t = p × highest(WVF, w), over bars t-w+1 to t
Spike_t = WVF_t >= Upper_t or WVF_t >= RangeHigh_t

  t: bar index
  C: closing price series
  HC_t: highest close of the last n bars, including bar t
  L_t: low of bar t
  n: lookback (22 in Williams' version, about a month of trading days)
  WVF_t: Williams VIX Fix at bar t, in percent
  SMA_b, StDev_b: simple moving average and standard deviation over b bars (commonly 20)
  k: band multiplier (commonly 2)
  w: lookback for the range high (commonly 50)
  p: fraction of the range high (commonly 0.85)
  Upper_t, RangeHigh_t: the two spike thresholds
  Spike_t: true when the reading is extreme by either test
```

Lines 1 and 2 are Williams' formula; lines 3 to 5 are the thresholds popularized by the CM_Williams_Vix_Fix script, not part of the original article.

The reading cannot fall below 0, since the highest close is never below the current low; it rises only on downside travel.

Inverse variants for tops replace the highest close with the lowest close of the window and the current low with the current high.

## How traders use it

- As a capitulation flag: histogram bars breaking above the upper band or the range-high threshold mark panic selling, the moments when mean-reversion traders and long-term buyers start watching for a low.
- As a VIX substitute: on single stocks, commodities, currencies and crypto that lack a published volatility index, the VIX Fix supplies the same spike-at-lows read from the chart itself.
- With confirmation: a common trigger waits for the first bar back below the thresholds while price holds above the spike low, often alongside [oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) momentum or a [selling climax](https://www.luxalgo.com/library/concept/climactic-action/) on volume as independent evidence.
- As a regime read: a reading that stays elevated for weeks marks a drawdown regime in which fading every spike is dangerous; ranking it with a [volatility percentile](https://www.luxalgo.com/library/concept/volatility-percentile-rank/) puts today's spike in the market's own history.

## Williams VIX Fix vs related measures

- **VIX** (https://www.luxalgo.com/library/concept/vix/): The VIX is computed by Cboe from S&P 500 option prices and prices the next 30 days' expected volatility. The VIX Fix is a backward-looking drawdown percentage from price alone. It imitates the VIX's spikes, not its level: a VIX of 30 and a VIX Fix of 30 mean unrelated things.
- **Realized Volatility** (https://www.luxalgo.com/library/concept/realized-volatility/): Realized volatility measures the dispersion of returns in both directions. The VIX Fix measures only how far the low sits below the recent closing high, so a smooth rally reads near zero and a steady decline reads high even when daily returns are calm.
- **Williams %R** (https://www.luxalgo.com/library/concept/williams-percent-r/): Larry Williams' earlier oscillator locates the close within the lookback's high-low range and is read against overbought and oversold bands. The VIX Fix shares the stochastic-style geometry but anchors to the highest close and the current low, and it is read for spikes.

## FAQ

### What is the formula for the Williams VIX Fix?

Take the highest close of the last 22 bars, subtract the current bar's low, divide by that highest close, and multiply by 100. The 22-bar lookback approximates a trading month on daily charts; the same arithmetic runs on any timeframe.

### What do the highlighted bars on the VIX Fix mean?

In the popular CM_Williams_Vix_Fix version, a bar is highlighted when the reading exceeds its upper Bollinger Band (20 periods, 2 standard deviations) or 85 percent of its 50-bar high. Both mark unusually deep drops from the recent closing high.

### Is a VIX Fix spike a buy signal?

Not on its own. Spikes mark panic selling, which has often occurred near lows in equity indices, but declines can produce several spikes before a bottom forms. Most traders wait for the reading to fall back and for price to stop making new lows before acting.

### Does the VIX Fix work on crypto, forex and single stocks?

The calculation does, since it needs only price. The interpretation transfers less cleanly: markets with different drawdown behavior produce different typical readings, which is why relative thresholds (the band and the range high) work better than a fixed number.

## Implementations in the Library

- Williams VIX Fix (LuxAlgo): https://www.luxalgo.com/library/indicator/williams-vix-fix/

## Related concepts

- Volatility Estimators: https://www.luxalgo.com/library/concept/volatility-estimators/
- Close-to-close Historical Volatility: https://www.luxalgo.com/library/concept/close-to-close-historical-volatility/
- EWMA Volatility: https://www.luxalgo.com/library/concept/ewma-volatility/
- Parkinson Estimator: https://www.luxalgo.com/library/concept/parkinson-estimator/
- Garman-Klass Estimator: https://www.luxalgo.com/library/concept/garman-klass-estimator/
- Rogers-Satchell Estimator: https://www.luxalgo.com/library/concept/rogers-satchell-estimator/
- Yang-Zhang Estimator: https://www.luxalgo.com/library/concept/yang-zhang-estimator/
- Garman-Klass–Yang-Zhang Hybrid: https://www.luxalgo.com/library/concept/garman-klass-yang-zhang-hybrid/
- Jump Detection: https://www.luxalgo.com/library/concept/jump-detection/
- Volatility Signature Plot: https://www.luxalgo.com/library/concept/volatility-signature-plot/

---

Source: https://www.luxalgo.com/library/concept/williams-vix-fix/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/