# QQE

Also known as: quantitative qualitative estimation.
A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is QQE?

QQE (Quantitative Qualitative Estimation) is a smoothed-RSI system with a built-in trailing level. It smooths a standard [RSI](https://www.luxalgo.com/library/concept/rsi/) with a short EMA, measures the typical size of that line's own bar-to-bar moves with a Wilder-style moving average, and offsets a trailing level from the line by a multiple of that value. The classic parameterization uses a 14-period RSI, a 5-period smoothing EMA, and a 4.236 multiplier. The result behaves like a chandelier stop applied to the oscillator instead of to price: the level ratchets behind the smoothed RSI and flips only when the line crosses it.

Authorship is uncertain. QQE spread through forex forums in the mid-2000s without a formal publication or an identified author, and it survives in many variants: single trailing line, fast and slow trailing lines, histogram renditions, and normalized versions. Any single formula is therefore one implementation among several. It shares that forum lineage with the Traders Dynamic Index, which wraps a similarly smoothed RSI in Bollinger-style bands and signal lines; QQE reduces the same input to one line and one trailing level.

Mechanically, QQE runs Wilder's smoothing twice. The absolute bar-to-bar change of the smoothed RSI is averaged over roughly twice the RSI length (27 bars in the common 14-period build) and smoothed again, giving in effect an average true range of the oscillator itself. Multiplying that by 4.236 sets the offset for the trailing level, which ratchets up beneath a rising line and down above a falling one.

The design matters because it changes what an oscillator signal is. Classic [momentum](https://www.luxalgo.com/library/concept/momentum/) tools trigger on fixed thresholds or on signal-line crosses, the way [MACD](https://www.luxalgo.com/library/concept/macd/) does; QQE triggers when momentum reverses by more than its own recent volatility, so quiet markets need only a small turn and noisy markets need a large one. Because the trailing level ratchets rather than tracking every wobble, QQE can hold a bias through oscillations that whipsaw raw-RSI rules, at the cost of reacting later when momentum genuinely turns. That places it closer to a trend-following device than to a classic [overbought/oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) oscillator.

## How to identify QQE signals on a chart

QQE plots in its own pane, usually a smoothed RSI line accompanied by a dotted or stepped trailing level on the familiar 0-100 RSI scale.

1. Apply a QQE indicator and note its settings; a 14-period RSI, a smoothing factor of 5, and a 4.236 multiplier are the common defaults.
2. Find the smoothed RSI line and its trailing level; the level steps and ratchets rather than following every fluctuation of the line.
3. Mark the most recent cross: line above the trailing level reads as bullish momentum, line below as bearish.
4. Check position against the 50 midline; many rule sets only honor crosses that occur on the matching side of 50.
5. Watch the gap between line and level: a widening gap shows momentum accelerating, a narrowing one warns the ratchet may soon flip.

## How it's calculated

Plots a smoothed RSI against a volatility-scaled trailing line derived from that RSI's own average change, with crosses between the two defining signals.

```
RSI_t = Wilder RSI of length n on close C
F_t = EMA_p(RSI) (smoothed RSI, the fast line)
D_t = abs(F_t - F_(t-1))
DAR_t = EMA_w(EMA_w(D)) × m, with w = 2 × n - 1
LongBand_t = max(LongBand_(t-1), F_t - DAR_t) while F_t and F_(t-1) stay above LongBand_(t-1), otherwise F_t - DAR_t
ShortBand_t = min(ShortBand_(t-1), F_t + DAR_t) while F_t and F_(t-1) stay below ShortBand_(t-1), otherwise F_t + DAR_t
Trend turns up when F_t crosses above ShortBand_(t-1), turns down when F_t crosses below LongBand_(t-1)
QQE_t = LongBand_t while the trend is up, ShortBand_t while the trend is down

  C: close price
  t: bar index (t-1 is the prior bar)
  n: RSI length (default 14)
  RSI_t: Wilder's RSI of the close, length n
  p: RSI smoothing length (default 5)
  EMA_x: exponential moving average over x bars (x stands for p or w)
  F_t: smoothed RSI, the QQE fast line
  D_t: absolute one-bar change of F
  w: Wilder smoothing length, 2 × n - 1 (27 when n = 14)
  m: QQE band multiplier (default 4.236)
  DAR_t: double-smoothed average change of F times m, the trailing distance (often called the dynamic ATR of RSI)
  LongBand_t: rising trailing band below F
  ShortBand_t: falling trailing band above F
  QQE_t: the slow trailing line plotted against F
```

Common defaults are n = 14, p = 5 and m = 4.236; some ports use 4.238, and fast/slow variants pair a smaller multiplier such as 2.618 with the 4.236 line.

Typical signals are F crossing the QQE trailing line plus crosses of the 50 midline; both lines live on the 0 to 100 RSI scale.

QQE originated as a MetaTrader community indicator with no single published source, so implementations differ in small details.

## How traders use it

- As a stop-and-reverse on momentum: bullish bias while the smoothed RSI holds above its trailing level, bearish once it crosses below, typically with fewer flips than raw RSI threshold rules produce.
- With the 50 midline as a second gate: many variants only honor trailing-level crosses that agree with which side of 50 the smoothed RSI occupies.
- At extremes as a stretch warning, where a smoothed RSI far from 50 argues against chasing even while the trailing level still holds the trend.
- As a cleaner input for downstream logic (divergence checks, threshold alerts), since the smoothing removes most one-bar spikes before they can trigger anything.
- For divergence reading: the line's smoothness makes [regular bullish/bearish divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) against price easier to compare across swings than on raw RSI, and some traders also track [hidden divergence](https://www.luxalgo.com/library/concept/hidden-divergence/) for continuation setups.

## QQE vs. other momentum oscillators

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): QQE is built from RSI but changes the trade grammar: instead of fixed 30/70 thresholds it smooths the RSI and tracks it with a ratcheting trailing level, so signals come from line crosses rather than zone exits.
- **Stochastic RSI** (https://www.luxalgo.com/library/concept/stochastic-rsi/): Stochastic RSI re-scales RSI to its own recent range, making it faster and twitchier. QQE goes the opposite direction, smoothing RSI and filtering signals through a trailing level to slow the signal rate down.
- **MACD** (https://www.luxalgo.com/library/concept/macd/): MACD measures the spread between two price EMAs and signals on a fixed-lag signal-line cross, with a scale that floats with price. QQE stays inside RSI's bounded scale and signals only when the oscillator retraces by a multiple of its own average change, a volatility-adjusted trigger.

## FAQ

### What does QQE stand for?

Quantitative Qualitative Estimation. The name predates any formal publication: the indicator circulated on forex forums without an identified author, and the acronym stuck. Despite the name there is nothing qualitative in the computation; it is a smoothed RSI plus a volatility-scaled trailing level derived from that RSI line's own movement.

### What are the standard QQE settings?

The commonly circulated defaults are a 14-period RSI, a 5-period smoothing EMA (often labeled SF), and a 4.236 multiplier for the trailing level's offset. Variants change all three, and some plot a second, faster trailing level, so check which construction an implementation uses before comparing signals across platforms.

### Is QQE better than RSI?

It is smoother, not better. The smoothing and trailing-level logic remove many of the whipsaw crosses raw RSI produces, which suits trending phases, but the same smoothing delays recognition of genuine turns and gives back more in fast reversals. Which trade-off wins depends on market and timeframe; neither version is reliable on its own.

### Is QQE a leading or lagging indicator?

Lagging, by construction. It starts from RSI, smooths it with an EMA, then waits for the line to reverse by a volatility-scaled amount before flipping. Each stage trades speed for stability, so QQE confirms turns rather than anticipating them; traders wanting earlier warnings pair it with faster tools such as the [Stochastic Oscillator](https://www.luxalgo.com/library/concept/stochastic-oscillator/).

### Can QQE be used for divergence signals?

Yes. The smoothed RSI line diverges against price the same way raw RSI does, and its smoothness makes swing points cleaner to compare. The usual caveats apply: divergences can keep stacking up while a strong trend runs, so most traders require the trailing-level cross, or a price trigger, before acting on one.

### Does QQE work on all timeframes and markets?

It computes anywhere RSI does, and the volatility-scaled offset adapts the trigger distance to each market automatically. It was popularized on intraday forex, though, and regime matters more than venue: trending phases flatter its ratcheting logic while tight ranges still produce alternating crosses. Test settings per instrument rather than assuming forex defaults transfer.

## Implementations in the Library

- QQE Weighted Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/qqe-weighted-oscillator/

## Related concepts

- Bill Williams Profitunity: https://www.luxalgo.com/library/concept/bill-williams-profitunity/
- Balance of Power: https://www.luxalgo.com/library/concept/balance-of-power/
- CCI: https://www.luxalgo.com/library/concept/cci/
- Williams %R: https://www.luxalgo.com/library/concept/williams-percent-r/
- Ultimate Oscillator: https://www.luxalgo.com/library/concept/ultimate-oscillator/
- True Strength Index: https://www.luxalgo.com/library/concept/true-strength-index/
- Relative Vigor Index: https://www.luxalgo.com/library/concept/relative-vigor-index/
- Awesome Oscillator: https://www.luxalgo.com/library/concept/awesome-oscillator/
- Accelerator Oscillator: https://www.luxalgo.com/library/concept/accelerator-oscillator/
- Gator Oscillator: https://www.luxalgo.com/library/concept/gator-oscillator/

---

Source: https://www.luxalgo.com/library/concept/qqe/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/