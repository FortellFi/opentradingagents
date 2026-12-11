# Money Flow Index

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Money Flow Index?

The Money Flow Index (MFI) is a volume-weighted momentum oscillator bounded between 0 and 100, developed by Gene Quong and Avrum Soudack and often described as a volume-weighted [RSI](https://www.luxalgo.com/library/concept/rsi/). Each bar's typical price, the average of high, low, and close, is multiplied by volume to give raw money flow. Bars where typical price rose versus the prior bar contribute positive money flow, bars where it fell contribute negative money flow, and unchanged bars are skipped. Over the lookback (14 periods by default) the positive sum is divided by the negative sum to form the money flow ratio, and MFI equals 100 minus 100 divided by (1 plus that ratio).

Conventional reading places the [overbought/oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) thresholds at 80 and 20, set wider than RSI's customary 70/30. Divergences carry particular weight: a price high that MFI fails to confirm says the balance of dollar-weighted flow behind the advance was weaker than on the previous push. Because volume scales the calculation, MFI and RSI can disagree on the same chart, and that disagreement is itself information about participation.

The indicator matters because it folds participation into momentum: a rally on heavy volume registers differently from an identical rally on thin volume, a distinction pure price oscillators cannot make. The usual oscillator caveats apply in full. In strong trends MFI can stay pinned beyond 80 or 20 for extended stretches, so an extreme reading is a condition to monitor, not a standalone signal to fade.

## How to calculate the Money Flow Index

The standard 14-period construction, following Quong and Soudack's original design.

1. Compute each bar's typical price, (high + low + close) / 3, and multiply it by the bar's volume to get raw money flow.
2. Classify the bar: if typical price is above the prior bar's, its money flow is positive; if below, negative; if equal, the bar is skipped.
3. Sum positive and negative money flow separately over the lookback, 14 bars by default, and divide the positive sum by the negative sum to form the money flow ratio.
4. Convert to the index: MFI = 100 - 100 / (1 + money flow ratio). Readings run 0 to 100, with 80 and 20 the conventional extreme thresholds.

## How it's calculated

A volume-weighted momentum oscillator on a 0 to 100 scale that measures buying versus selling pressure from typical price and volume.

```
TP_t = (H_t + L_t + C_t) / 3
MF_t = TP_t × V_t
PosMF = Σ of MF_t over the last n bars where TP_t > TP_(t-1)
NegMF = Σ of MF_t over the last n bars where TP_t < TP_(t-1)
MFR = PosMF / NegMF
MFI = 100 - 100 / (1 + MFR)

  TP_t: typical price of bar t
  TP_(t-1): typical price of the previous bar
  H_t: high of bar t
  L_t: low of bar t
  C_t: close of bar t
  V_t: volume of bar t
  MF_t: raw money flow of bar t
  PosMF: sum of money flow on bars with rising typical price
  NegMF: sum of money flow on bars with falling typical price
  MFR: money flow ratio
  MFI: money flow index, 0 to 100
  n: lookback length (default 14)
  t: bar index
```

Equivalently MFI = 100 × PosMF / (PosMF + NegMF), which also handles the NegMF = 0 case.

Bars with an unchanged typical price add to neither sum.

Common bands are 80 overbought and 20 oversold; developed by Gene Quong and Avrum Soudack.

## How traders use it

- For overbought/oversold mean reversion in ranging markets: excursions beyond 80 or 20 that curl back toward the midline flag fading opportunities, ideally with a [trend/range classifier](https://www.luxalgo.com/library/concept/trend-range-classifiers/) first deciding whether fading is appropriate at all.
- For divergence analysis: price making a new extreme while MFI makes a lesser one is a classic [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) with an added claim, namely that dollar-weighted participation, not just momentum, failed to confirm.
- For breakout and trend confirmation: MFI pushing to new highs alongside price argues volume is sponsoring the move, whereas a flat MFI during a rally warns the advance is thin.
- For failure swings borrowed from Wilder's RSI playbook: an MFI that exceeds 80, pulls back, fails to regain the prior peak, and then breaks its interim low completes a bearish [failure swing](https://www.luxalgo.com/library/concept/rsi-failure-swing/), mirrored on the buy side below 20.

## Money Flow Index vs other volume-flow tools

- **RSI** (https://www.luxalgo.com/library/concept/rsi/): RSI runs a similar bounded-ratio normalization on price change alone, using Wilder's smoothing where MFI uses simple sums. MFI weights each bar by typical price times volume, so the two part ways when volume is lopsided, and MFI conventionally uses 80/20 rather than 70/30 thresholds.
- **OBV** (https://www.luxalgo.com/library/concept/obv/): OBV is an unbounded running total that adds or subtracts each bar's full volume by close direction. MFI is a bounded 0-100 oscillator over a fixed window, so OBV shows cumulative flow while MFI shows recent flow pressure.
- **Accumulation/Distribution Line** (https://www.luxalgo.com/library/concept/accumulation-distribution-line/): The A/D line weights volume by where the close sits within the bar's range and accumulates indefinitely. MFI classifies whole bars as positive or negative by typical-price direction and normalizes the result into an oscillator.
- **Twiggs Money Flow** (https://www.luxalgo.com/library/concept/twiggs-money-flow/): Twiggs Money Flow smooths a close-location-weighted volume measure into a ratio that oscillates around zero. MFI instead ratios positive against negative typical-price money flow and is read against 80/20 extremes.

## FAQ

### Is the Money Flow Index better than RSI?

Neither dominates; they answer different questions. RSI measures pure price momentum, while MFI measures momentum weighted by dollar volume, so MFI reacts when heavy participation accompanies a move that RSI scores the same as a quiet one. Many traders watch both and pay attention precisely when they disagree, since the gap isolates volume's contribution.

### Why does MFI use 80/20 instead of RSI's 70/30?

Convention, following the levels its developers worked with. Volume weighting tends to make MFI travel more abruptly than RSI, so wider thresholds help keep extreme readings meaningful. Some practitioners add 90 and 10 as a stricter tier for genuinely rare extremes. As with any oscillator, the thresholds are calibration choices, not laws.

### What is the default Money Flow Index period?

Fourteen bars, inherited from the RSI tradition. Shorter lookbacks such as 7 make the oscillator faster and noisier, reaching extremes more often; longer ones such as 21 smooth it and reserve extremes for larger episodes. The 80/20 thresholds are calibrated around the 14-period default, so changing the period usually means revisiting the thresholds too.

### Does MFI work on markets without real volume, like spot forex?

With caveats. Spot forex and CFD feeds report tick volume, the count of price updates, rather than traded size, so MFI there weights by activity instead of true dollar flow. Tick volume tracks real activity well enough that some traders accept the proxy, but readings deserve less confidence than on exchange-traded instruments with actual volume.

### What does a Money Flow Index divergence mean?

Price set a new extreme while the balance of volume-weighted flow behind it weakened: a bearish divergence pairs a higher price high with a lower MFI high, a bullish one the reverse. It suggests the move is losing sponsorship, though divergences can stack several deep in strong trends before mattering, so most traders demand a price-structure break as the trigger.

## Implementations in the Library

- Oscillator Matrix (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-oscillator-matrix/
- LuxAlgo - Screener (OSC) (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-screener-osc/
- Money Flow Index (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/money-flow-index/

## Related concepts

- Weis Wave Volume: https://www.luxalgo.com/library/concept/weis-wave-volume/
- OBV: https://www.luxalgo.com/library/concept/obv/
- OBV Divergence: https://www.luxalgo.com/library/concept/obv-divergence/
- Accumulation/Distribution Line: https://www.luxalgo.com/library/concept/accumulation-distribution-line/
- Chaikin Oscillator: https://www.luxalgo.com/library/concept/chaikin-oscillator/
- Chaikin Money Flow: https://www.luxalgo.com/library/concept/chaikin-money-flow/
- Twiggs Money Flow: https://www.luxalgo.com/library/concept/twiggs-money-flow/
- Williams A/D: https://www.luxalgo.com/library/concept/williams-a-d/
- Volume Price Trend: https://www.luxalgo.com/library/concept/volume-price-trend/
- Price Volume Trend: https://www.luxalgo.com/library/concept/price-volume-trend/

---

Source: https://www.luxalgo.com/library/concept/money-flow-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/