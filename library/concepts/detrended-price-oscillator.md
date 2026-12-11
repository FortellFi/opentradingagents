# Detrended Price Oscillator

A Momentum & Oscillators concept (Rate-of-change cluster) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Detrended Price Oscillator?

The Detrended Price Oscillator (DPO) removes the longer trend from price so that shorter cycles stand out. It does this with a deliberately simple trick: subtract a displaced [simple moving average](https://www.luxalgo.com/library/concept/sma/) from price. The average is shifted back by roughly half its length, which centers it on the data it summarizes, and the difference between price and that centered average is plotted as an oscillator around zero. What remains is, approximately, the cyclical component shorter than the lookback.

The DPO exists because trend contaminates cycle measurement. A raw oscillator like [ROC](https://www.luxalgo.com/library/concept/roc/) mixes trend and cycle together, so its peaks and troughs drift with the trend. By centering the average, the DPO aligns the trend estimate with the price it is being subtracted from, making cycle peaks and troughs easier to space and count. This is why the indicator is used less for signals and more for estimating cycle length, a manual cousin of formal [dominant cycle measurement](https://www.luxalgo.com/library/concept/dominant-cycle-measurement/).

The displacement has an important consequence that trips up newcomers: because the average is shifted back, the most recent DPO values in many charting implementations correspond to price several bars ago, or the plot simply ends before the current bar. The DPO is therefore not a real-time timing tool in its pure form; it is an analytical lens on completed data. Its authorship is not clearly attributed, and it appears across charting platforms as a standard study.

## How it's calculated

The standard form subtracts a backward-displaced simple moving average from price.

```
k = n / 2 + 1
DPO = close[k bars ago] - SMA(close, n)

  n: lookback period, commonly 20 or 21
  k: displacement in bars, n/2 + 1 rounded to an integer
  SMA(close, n): simple moving average of the close over n periods
  close[k bars ago]: the closing price k bars before the bar where the value is plotted
```

Equivalently, some platforms compute close minus the SMA shifted back k bars and plot the result k bars in the past; the two descriptions produce the same curve.

Because of the shift, the plot lags or terminates before the most recent bars in faithful implementations. Versions that plot up to the current bar have quietly changed the alignment.

The oscillator is denominated in price units and is unbounded, so absolute values are not comparable across instruments.

## How traders use it

- To estimate cycle length: traders measure the bar count between successive DPO troughs (or peaks) and use the typical spacing to anticipate when the next low is due, accepting that cycle lengths drift.
- To choose indicator settings: an estimated cycle length from the DPO can inform lookbacks for other tools, for example setting an oscillator period near half the measured cycle.
- As an overextension gauge: unusually large positive or negative DPO readings relative to the instrument's recent history flag stretched departures from the local mean.
- For historical structure analysis: because the plot is displaced, it suits studying how past cycles behaved rather than triggering live entries.
- With clear limitations: the displacement means signals arrive late or not at all in real time, and the fixed lookback only isolates cycles shorter than n, so the choice of n shapes what you see.

## DPO vs. adjacent oscillators

- **ROC** (https://www.luxalgo.com/library/concept/roc/): ROC measures the speed of price change over a lookback and is usable in real time. The DPO measures displacement from a centered average and sacrifices timeliness to make cycle spacing cleaner.
- **MACD** (https://www.luxalgo.com/library/concept/macd/): MACD spreads two trailing EMAs and is built for signal generation via crossovers. The DPO uses a single centered SMA and is built for cycle inspection, not crossovers.
- **Momentum** (https://www.luxalgo.com/library/concept/momentum/): Raw momentum retains the trend inside its reading, so its zero line drifts in meaning during trends. The DPO explicitly subtracts a trend estimate so its oscillation reflects the shorter cycle.

## FAQ

### Why is my DPO plot shifted or ending before the last bar?

That is by design. The moving average is displaced back by about half its length to center it, so the oscillator's values align with older bars. Implementations that plot to the current bar have altered the standard alignment.

### Is the DPO a trend indicator?

No, it is the opposite: it removes the trend component longer than its lookback so shorter cycles are visible. It says nothing about the direction of the removed trend.

### What is the standard DPO setting?

20 or 21 periods is the common default, which targets cycles shorter than roughly a month on daily charts. Longer lookbacks expose longer cycles.

### Can I trade DPO zero crossings like MACD crossings?

You can, but the displacement means each crossing describes what happened several bars ago, so treating them as live signals repaints the timing story. Most practitioners use the DPO analytically instead.

## Implementations in the Library

- Detrended Price Oscillator (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/detrended-price-oscillator/

## Related concepts

- Momentum: https://www.luxalgo.com/library/concept/momentum/
- Disparity Index: https://www.luxalgo.com/library/concept/disparity-index/
- ROC: https://www.luxalgo.com/library/concept/roc/
- ROC-of-ROC: https://www.luxalgo.com/library/concept/roc-of-roc/
- Chande Momentum Oscillator: https://www.luxalgo.com/library/concept/chande-momentum-oscillator/
- Know Sure Thing: https://www.luxalgo.com/library/concept/know-sure-thing/
- Coppock Curve: https://www.luxalgo.com/library/concept/coppock-curve/
- TRIX: https://www.luxalgo.com/library/concept/trix/
- Psychological Line: https://www.luxalgo.com/library/concept/psychological-line/
- Special K: https://www.luxalgo.com/library/concept/special-k/

---

Source: https://www.luxalgo.com/library/concept/detrended-price-oscillator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/