# Chaikin Volatility

A Volatility concept (Volatility estimators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Chaikin Volatility?

Chaikin Volatility, developed by Marc Chaikin, measures volatility as the rate of change of the average bar spread. It takes an exponential moving average of each bar's high minus low, then expresses how much that smoothed spread has grown or shrunk over a lookback, as a percentage. Rising readings mean bars are widening; falling readings mean the market is compressing.

The design choice that defines it is what it leaves out: by building on the high-to-low spread alone, it ignores gaps between sessions. That is the key contrast with [ATR](https://www.luxalgo.com/library/concept/atr/), whose true range anchors to the prior close precisely to capture gaps. On instruments that gap frequently, Chaikin Volatility can read quiet while ATR reads loud, because the movement is happening between bars rather than inside them.

Chaikin's suggested interpretation ties volatility change to market phase: a sharp rise in the indicator over a short period often accompanies panic selling into a bottom, while a slow decline in volatility can accompany a maturing top. These are tendencies observed in equities, not rules; the indicator itself is direction-blind and only describes how spread behavior is changing.

## How it's calculated

An EMA of the high-low spread, converted to a percentage rate of change over the same or a separate lookback.

```
Spread_t = H_t - L_t
SpreadEMA_t = EMA(Spread, n)
CV_t = 100 * (SpreadEMA_t - SpreadEMA_(t-m)) / SpreadEMA_(t-m)

  H_t: high of bar t
  L_t: low of bar t
  Spread_t: bar t's high-low range
  n: EMA smoothing length (commonly 10)
  m: rate-of-change lookback (commonly 10)
  CV_t: Chaikin Volatility at bar t, in percent
```

Many platforms use n = m = 10; both are adjustable and change the indicator's responsiveness materially.

Because it uses only high minus low, gaps between bars are invisible to it.

Readings oscillate around zero: positive means the average spread is wider than m bars ago, negative means narrower.

## How traders use it

- As an expansion alarm: a fast spike in Chaikin Volatility flags that bar ranges are blowing out, which in downtrends often coincides with capitulation-style selling and, in Chaikin's reading, can precede a bottom. It marks the environment, not the turn itself.
- As a compression screen: persistently falling readings identify quiet, narrowing markets, complementing tools like the [Bollinger Squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/) or [NR4/NR7 narrow-range bars](https://www.luxalgo.com/library/concept/nr4-nr7-narrow-range-bars/) when hunting for pre-breakout conditions.
- As a filter on breakout quality: a level break accompanied by rising Chaikin Volatility shows genuine range expansion behind the move, whereas a break on flat readings lacks that expansion evidence and has historically been more prone to failure, though neither reading settles the outcome by itself.
- Its main limitation is gap blindness: on stocks that move through earnings gaps or futures that jump at reopen, it understates realized movement, so many traders cross-check it against a gap-aware measure before trusting a quiet reading.

## Chaikin Volatility vs adjacent measures

- **ATR** (https://www.luxalgo.com/library/concept/atr/): ATR averages the true range, which includes gaps from the prior close, and is denominated in price units. Chaikin Volatility uses only the intrabar spread and outputs a percentage rate of change, so it measures how volatility is changing rather than its level.
- **Chaikin Oscillator** (https://www.luxalgo.com/library/concept/chaikin-oscillator/): Same author, different subject. The Chaikin Oscillator is a momentum reading on the accumulation/distribution line, built from volume and close location. Chaikin Volatility involves no volume at all.
- **Close-to-close Historical Volatility** (https://www.luxalgo.com/library/concept/close-to-close-historical-volatility/): Historical volatility is the annualized standard deviation of close-to-close returns and sees nothing inside the bar. Chaikin Volatility sees only inside the bar. The two can disagree sharply on gappy instruments.

## FAQ

### What are the standard settings for Chaikin Volatility?

A 10-period EMA of the high-low spread and a 10-period rate of change are the common defaults. Shorter values make it spiky and reactive; longer values smooth it into a slower regime gauge.

### Is a high Chaikin Volatility reading bullish or bearish?

Neither by itself. It says bar ranges are expanding, whichever way price is moving. Chaikin associated rapid spikes with selling climaxes near bottoms in equities, but that is a contextual tendency that needs price structure to confirm.

### How is Chaikin Volatility different from Chaikin Money Flow?

They share an author and nothing else. [Chaikin Money Flow](https://www.luxalgo.com/library/concept/chaikin-money-flow/) measures buying and selling pressure from volume and close location within the range; Chaikin Volatility measures the changing width of the range itself.

### Why does Chaikin Volatility stay low when my stock keeps gapping?

Because gaps happen between the prior close and the next bar's range, and the indicator only measures high minus low within each bar. A stock that gaps 3 percent overnight and then trades a tight session registers as quiet. Use ATR or a close-to-close measure alongside it.

## Implementations in the Library

- Chaikin Volatility (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/chaikin-volatility/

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

Source: https://www.luxalgo.com/library/concept/chaikin-volatility/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/