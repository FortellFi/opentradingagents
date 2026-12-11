# Psychological Line

A Momentum & Oscillators concept (Rate-of-change cluster) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Psychological Line?

The Psychological Line (PSY) measures how often a market closes up, not how far. Over a lookback window, commonly 12 bars, it counts the bars that closed above the prior close and expresses that count as a percentage of the window: 50% means up and down closes are balanced, 75% means nine of the last twelve bars rose. The name reflects the intent, persistent one-sided closes read as a proxy for crowd mood, and the line is a staple of Japanese and Chinese charting traditions.

Unlike most Western oscillators, PSY has no celebrated inventor. It circulates through Japanese and Chinese technical-analysis literature, ships as a standard study on East Asian platforms while staying comparatively niche on Western ones, and no reliable attribution survives. Formally it is a rolling frequency statistic, the market's recent 'win rate': up closes in the window divided by window length, times 100. Twelve and thirteen bars are common fast settings; slower variants sit near 25.

Every bar votes equally regardless of size, so PSY is deliberately blind to magnitude: twelve small up closes score higher than eleven large ones, and the default line moves in discrete steps of one-twelfth. That bluntness is the trade-off. It isolates persistence, which magnitude-weighted gauges like [ROC](https://www.luxalgo.com/library/concept/roc/) blur together, but it says nothing about what the up closes achieved, so it is usually read alongside a magnitude-aware tool.

Placing PSY among oscillators clarifies its niche. [RSI](https://www.luxalgo.com/library/concept/rsi/) weighs average gain against average loss, the [stochastic oscillator](https://www.luxalgo.com/library/concept/stochastic-oscillator/) locates the close within the recent range, and PSY discards all of that to keep only each bar's sign. That makes it unusually robust to single outlier candles, which move it by at most one step, and equally blind to them. Its users value exactly that: a clean, bounded read on how one-sided the tape has been.

## How to read the Psychological Line on a chart

PSY plots as a stepped 0-100 oscillator; reading it well means respecting those steps.

1. Apply the indicator and set the window: 12 bars is the widespread default, and the coarse one-twelfth steps are normal, not a rendering error.
2. Mark the working bands: 75 and 25 are conventional extremes on the 12-bar setting, with 50 as the balance line.
3. Read persistence, not level alone: how long the line holds above 50 or pins near an extreme is the actual message.
4. Act on the turn, not the touch: the classical read waits for the line to step back through the band before treating an extreme as meaningful.
5. Cross-check with a magnitude gauge such as [momentum](https://www.luxalgo.com/library/concept/momentum/) or RSI: matching extremes strengthen the case, while a PSY extreme with tame magnitude often marks a grind, not a blow-off.

## How traders use it

- As an [overbought/oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) gauge: sustained readings above roughly 75% flag one-sided optimism that can precede a pause or pullback, with readings below roughly 25% as the mirror. Strong trends can hold extreme readings, so the thresholds are context, not automatic triggers.
- As a midline bias filter: holding above 50% says up closes dominate the recent window, a simple persistence check set alongside trend tools before taking directional signals.
- For [divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/): price pressing to new highs while the frequency of up closes fades suggests the advance is being carried by fewer, larger pushes, an early fragility cue rather than a signal on its own.
- As one half of a persistence-plus-magnitude pair: a fresh price high confirmed by both PSY and [MACD](https://www.luxalgo.com/library/concept/macd/) means the count of up bars and their size agree; when only one confirms, the disagreement is the finding worth investigating.
- In smoothed or slowed forms: a short moving average tames the discrete steps, and windows near 25 bars give a slower sentiment read; both trade responsiveness for fewer whipsaws.

## Psychological Line vs related concepts

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): RSI asks how much the market gained versus lost across the window; PSY asks only how often it closed up. Many small up closes max PSY while leaving RSI moderate; a few violent rallies do the reverse. They disagree in informative ways.
- **Stochastic Oscillator** (https://www.luxalgo.com/library/concept/stochastic-oscillator/): The stochastic locates the latest close within the recent high-low range, so a single dramatic bar can swing it sharply. PSY changes by at most one step per bar regardless of drama. The stochastic reads position; PSY reads persistence.
- **ROC** (https://www.luxalgo.com/library/concept/roc/): ROC is pure magnitude: the percentage change between now and N bars ago, path ignored. PSY is pure frequency: the path's composition, magnitudes ignored. Together they separate 'how far' from 'how consistently', which neither answers alone.

## FAQ

### What does the Psychological Line actually measure?

Only the frequency of up closes: the percentage of bars in the lookback window, commonly 12, that closed above the previous close. It ignores the size of every move, so it is a persistence and sentiment proxy rather than a momentum magnitude gauge. Two markets can print the same PSY value while one grinds sideways-up and the other trends powerfully.

### What are typical overbought and oversold levels for the Psychological Line?

Common practice marks roughly 75% as overbought and 25% as oversold on the 12-period default, meaning three quarters of recent closes went one way. Those levels flag stretched persistence, not automatic reversals: trending markets can hold extreme readings for extended stretches, so a common approach is to wait for the line to turn back through the threshold before acting on it.

### Who invented the Psychological Line?

No verifiable individual is credited. The indicator spread through Japanese and Chinese technical analysis, where it remains a standard platform study, and Western sources describe it without attribution. Treat origin stories naming an author with skepticism; the formula is simple enough to have been discovered more than once.

### What is the best period setting for PSY?

There is no demonstrated best. Twelve bars is the dominant default, thirteen appears on some platforms, and 24 to 25 gives a slower read. Short windows reach extremes readily and whipsaw more; longer ones flag only sustained one-sidedness. Consistency matters more than the number.

### Is the Psychological Line a sentiment indicator or a momentum indicator?

Both labels appear. It is computed purely from price, like any momentum oscillator, but what it measures, the frequency of up closes, is read as crowd mood, hence the sentiment grouping. In practice it behaves like a persistence oscillator: bounded, mean-reverting in ranges, prone to pegging in trends.

### Can the Psychological Line be used for divergence signals?

Yes, with a caveat: the line moves in discrete steps, so small divergences are often quantization noise. The readable version is blunt: price at new highs while PSY steps down because up closes are genuinely thinning. Confirm with a magnitude-based oscillator before acting.

## Implementations in the Library

- Psychological Line (LuxAlgo): https://www.luxalgo.com/library/indicator/psychological-line/

## Related concepts

- Momentum: https://www.luxalgo.com/library/concept/momentum/
- Disparity Index: https://www.luxalgo.com/library/concept/disparity-index/
- ROC: https://www.luxalgo.com/library/concept/roc/
- ROC-of-ROC: https://www.luxalgo.com/library/concept/roc-of-roc/
- Chande Momentum Oscillator: https://www.luxalgo.com/library/concept/chande-momentum-oscillator/
- Know Sure Thing: https://www.luxalgo.com/library/concept/know-sure-thing/
- Coppock Curve: https://www.luxalgo.com/library/concept/coppock-curve/
- Detrended Price Oscillator: https://www.luxalgo.com/library/concept/detrended-price-oscillator/
- TRIX: https://www.luxalgo.com/library/concept/trix/
- Special K: https://www.luxalgo.com/library/concept/special-k/

---

Source: https://www.luxalgo.com/library/concept/psychological-line/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/