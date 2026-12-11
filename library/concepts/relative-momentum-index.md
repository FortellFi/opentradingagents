# Relative Momentum Index

A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Relative Momentum Index?

The Relative Momentum Index is Roger Altman's 1993 modification of [RSI](https://www.luxalgo.com/library/concept/rsi/). Where RSI measures each up or down change from one close to the next, RMI measures the change against the close a set number of bars back (the momentum step), then applies the same Wilder-style smoothing and 0-100 scaling. With the momentum step set to 1, RMI is identical to RSI; with a step of several bars, each reading captures multi-bar momentum rather than single-bar noise.

Altman introduced the index in a 1993 Technical Analysis of Stocks & Commodities article, aiming at a specific complaint: on choppy data, RSI's bar-to-bar changes wash out into a mid-range wiggle that rarely reaches its own extreme zones. Substituting a multi-bar [momentum](https://www.luxalgo.com/library/concept/momentum/) step made the up-and-down components larger and more persistent, restoring the decisive swings that threshold-based reading needs.

The practical effect is a smoother oscillator that swings more decisively between extremes. Multi-bar changes tend to be larger and more persistent than bar-to-bar changes, so RMI spends more time in its [overbought and oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) zones and crosses thresholds with fewer whipsaws, at the cost of added lag. There is no single standard setting: published examples pair a longer smoothing length with a momentum step of several bars, and platform defaults vary.

Reading it is RSI grammar with recalibrated constants. Because the line visits extremes more readily, the classic 70/30 bands mark less exceptional conditions than they do on RSI, and many users widen them or define extremes by the instrument's own reading history instead. Divergence work carries over directly, with the multi-bar basis filtering some of the minor swings that clutter RSI pivots, and the same trend caveat applies: in a strong move, extreme readings are a feature of the trend, not a fade invitation.

## How to read the Relative Momentum Index

RMI plots 0-100 in its own pane; the reading is RSI practice adjusted for wider swings.

1. Add the indicator and note both settings: the smoothing lookback and the momentum step (a step of 1 collapses it into RSI).
2. Expect wider travel: with multi-bar steps the line reaches extreme zones more often, so thresholds calibrated for RSI mark commoner conditions here.
3. Set extreme bands from the instrument's own history, wider than 70/30 as a rule, or defined by the reading's own percentiles.
4. Read divergences on confirmed pivots exactly as with RSI, using the smoother line to skip the marginal swings.
5. Gate signals by trend context: extreme readings inside strong trends are persistence, not reversal setups, the same discipline every bounded oscillator demands.

## How it's calculated

An RSI variant that measures price change over a multi-bar momentum lookback instead of one bar, yielding a smoother 0 to 100 oscillator.

```
Up_t = max(C_t - C_t-m, 0)
Dn_t = max(C_t-m - C_t, 0)
AvgUp_t = (AvgUp_t-1 × (n - 1) + Up_t) / n
AvgDn_t = (AvgDn_t-1 × (n - 1) + Dn_t) / n
RMI_t = 100 × AvgUp_t / (AvgUp_t + AvgDn_t)
Equivalently: RMI_t = 100 - 100 / (1 + AvgUp_t / AvgDn_t)

  C_t: closing price at bar t
  m: momentum lookback in bars (commonly 5)
  Up_t: m-bar upward change, floored at 0
  Dn_t: m-bar downward change, floored at 0
  n: smoothing length (commonly 20, sometimes 14)
  AvgUp_t: Wilder-smoothed average of Up
  AvgDn_t: Wilder-smoothed average of Dn
  RMI_t: Relative Momentum Index at bar t, 0 to 100
  t: current bar
```

Published by Roger Altman (1993); with m = 1 it reduces exactly to Wilder's RSI.

The first AvgUp and AvgDn are seeded with a simple average of the first n values, as in RSI; some platforms use an EMA instead of Wilder smoothing.

Typical overbought and oversold thresholds are 70/30 or 80/20.

## How traders use it

- For overbought/oversold timing with RSI-style thresholds. The smoother line tags extreme zones more decisively, though an extreme reading is a condition to watch, not a reversal signal by itself.
- For divergence: the same [regular bullish and bearish divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) reads used on RSI apply, with RMI's multi-bar basis filtering out some of the minor swings that clutter RSI divergence.
- As a drop-in replacement for RSI inside existing rules when single-bar noise causes too many threshold whipsaws; the substitution changes signal frequency, so thresholds usually need retuning.
- As a smoother divergence engine in confluence stacks: pairing RMI with a differently built oscillator such as [MACD](https://www.luxalgo.com/library/concept/macd/) or the [stochastic oscillator](https://www.luxalgo.com/library/concept/stochastic-oscillator/) applies the standard rule that agreement between unlike constructions outranks either alone.
- As a template: the step trick generalizes, and the same substitution of multi-bar for single-bar change underlies other refinements in the family, the way [RSI of other sources](https://www.luxalgo.com/library/concept/rsi-of-other-sources/) generalizes RSI's input rather than its step.

## RMI vs neighboring oscillators

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): The parent: identical smoothing and scaling, with the momentum step as the only difference. Step 1 reproduces RSI exactly; larger steps trade responsiveness for decisive swings that actually reach the extreme zones.
- **Momentum** (https://www.luxalgo.com/library/concept/momentum/): Raw momentum is the unprocessed multi-bar change: unbounded, unsmoothed, in price units. RMI feeds that same quantity through Wilder averaging into a bounded 0-100 line, exchanging magnitude information for comparability and thresholds.
- **Stochastic Momentum Index** (https://www.luxalgo.com/library/concept/stochastic-momentum-index/): The SMI refines the stochastic by measuring the close against the range midpoint with double smoothing; RMI refines RSI by lengthening the change interval. Both chase smoother, more readable oscillators from different parents.

## FAQ

### How is the Relative Momentum Index different from RSI?

RSI compares each close with the previous close; RMI compares each close with the close a chosen number of bars earlier, then smooths and scales the result the same way. Set that momentum step to 1 and RMI equals RSI exactly. Larger steps make the line smoother and its swings wider, so it reaches extremes more often but reacts with somewhat more lag.

### What are the best settings for the Relative Momentum Index?

There is no universal default. Altman's original article paired Wilder-style smoothing with a momentum step of several bars, and most platforms expose both the lookback and the step. Short steps behave like RSI; longer steps smooth more and swing harder. Settings that look good in hindsight are not guaranteed to hold up, so test them on the instrument and timeframe you actually trade.

### Is RMI better than RSI?

It is smoother and more decisive at extremes, which suits threshold-and-divergence workflows on noisy data; it is also laggier and adds a parameter to tune, which suits nothing automatically. Studies do not crown either. The practical question is which failure hurts your method more, RSI's mid-range chatter or RMI's later turns, and that is answered by testing, not by preference.

### What overbought and oversold levels suit RMI?

Wider than RSI's, as a starting point: because the line visits extremes more readily, 70/30 flags routine conditions, and users commonly shift toward 80/20 or set bands from the reading's own percentiles on that instrument. The calibration matters more than the constants; whatever the bands, extreme readings remain conditions to monitor rather than standalone reversal triggers.

### Does the Relative Momentum Index repaint?

No. The calculation uses only completed closes at fixed offsets, so a printed value never changes once its bar closes. Live-bar values fluctuate until the close like any close-based oscillator, which is ordinary provisionality rather than repainting; signal-on-close settings remove even that. Any genuine repainting would be an implementation bug, not a property of the formula.

### How does RMI compare with Stochastic RSI?

Opposite directions from the same complaint. [Stochastic RSI](https://www.luxalgo.com/library/concept/stochastic-rsi/) makes RSI faster and twitchier by stochastic-scaling it within its own range, manufacturing more extreme visits at the cost of noise. RMI makes the oscillator slower and steadier by lengthening the change interval. One amplifies sensitivity, the other suppresses it, and they suit opposite problems.

## Implementations in the Library

- Relative Momentum Index (LuxAlgo): https://www.luxalgo.com/library/indicator/relative-momentum-index/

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

Source: https://www.luxalgo.com/library/concept/relative-momentum-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/