# Fair Value Gap

Also known as: FVG, imbalance, inefficiency, liquidity void.
A Smart Money Concepts / ICT concept (Imbalance taxonomy) in the LuxAlgo Library, with 39 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Fair Value Gap?

A fair value gap is a three-candle imbalance. When the middle candle moves so fast that the first candle’s high and the third candle’s low never overlap (in the bullish case), the untraded span between them is the gap: price skipped through those levels without auctioning both sides. Smart Money Concepts / ICT traders read that as an inefficiency, one-sided delivery the market may later revisit and rebalance.

The concept treats the gap as a footprint of [displacement](https://www.luxalgo.com/library/concept/displacement/): a move aggressive enough to outrun available liquidity, usually attributed to institutional participation. Traders mark the gap as a zone on the chart, treat its midpoint (the [consequent encroachment](https://www.luxalgo.com/library/concept/consequent-encroachment/)) as the decision line, and judge the market by how price behaves when it trades back into it.

Why it matters is auction logic: a span where only one side traded is a span where the market never established two-sided fair value. That gives price a reason to return and finish the auction, and it gives traders a mappable, objective zone to plan around. It is why the FVG became one of the most implemented concepts in modern technical analysis.

## How to identify a fair value gap

The pattern is a three-candle scan. Here is the bullish case; mirror every condition for a bearish gap:

1. Find a displacement candle: a wide-range middle candle moving decisively in one direction.
2. Compare the first candle’s high with the third candle’s low. If the third candle’s low sits above the first candle’s high, the span between those two levels is a bullish fair value gap.
3. Draw the zone across that span and mark its midpoint, the consequent encroachment. Many models treat a touch of the midpoint as “filled enough.”
4. Filter for significance. Raw three-candle gaps print constantly, so most tools require a minimum size (ATR- or percentage-based) or confluence with [market structure](https://www.luxalgo.com/library/concept/break-of-structure/) before a gap makes the chart.

## How traders use it

- As a retracement target: continuation setups wait for price to trade back into the gap (a mitigation or fill) before rejoining the direction of the original displacement.
- As an entry zone: entries inside the gap, commonly at the midpoint, with invalidation beyond the far edge, often inside [premium or discount](https://www.luxalgo.com/library/concept/premium-and-discount/) context for direction.
- As a read on strength: gaps that hold on the first return suggest the displacement is being defended, while gaps that trade straight through and invert ([inversion FVGs](https://www.luxalgo.com/library/concept/inversion-fvg/)) flip the bias.
- In confluence: FVGs are rarely traded alone. They pair with [order blocks](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/), [liquidity sweeps](https://www.luxalgo.com/library/concept/liquidity-sweep/), and shifts in structure like a [change of character](https://www.luxalgo.com/library/concept/change-of-character/).

## Fair value gap vs related concepts

- **Inversion FVG** (https://www.luxalgo.com/library/concept/inversion-fvg/): a fair value gap that fails and flips. Price closes through it and the zone’s role inverts; broken support becomes resistance, and vice versa.
- **Volume imbalance** (https://www.luxalgo.com/library/concept/volume-imbalance/): a gap between candle bodies whose wicks still overlap. Thinner than an FVG: price technically traded there, just one-sidedly.
- **Opening gap** (https://www.luxalgo.com/library/concept/opening-gap/): a session-boundary gap between one close and the next open. FVGs, by contrast, print intraday from pure displacement, with no session boundary involved.
- **Balanced price range** (https://www.luxalgo.com/library/concept/balanced-price-range/): two opposing FVGs overlapping: the same span rebalanced from both directions, which traders read as a completed two-way auction.

## FAQ

### Is a fair value gap the same as an imbalance?

The terms overlap in practice. Fair value gap is the specific three-candle definition; imbalance and inefficiency describe the same one-sided condition more loosely, and liquidity void usually refers to a larger untraded span. All four names point at the same underlying idea.

### Do fair value gaps always get filled?

No. Some fill quickly, some fill only partially (often to the midpoint), and some never fill. A fill is a scenario to plan around, not a certainty, which is why most models require additional confirmation before trading one.

### What is the difference between a bullish and a bearish fair value gap?

A bullish FVG forms in an up-move, spanning the first candle’s high to the third candle’s low, and is watched as support when price retraces into it. A bearish FVG is the mirror image: it forms in a down-move, between the first candle’s low and the third candle’s high, and is watched as resistance.

### What is an inversion fair value gap (IFVG)?

An [inversion FVG](https://www.luxalgo.com/library/concept/inversion-fvg/) is a fair value gap that price has closed through. The failed gap flips roles (a broken bullish gap starts acting as resistance), and some models trade the inversion itself as the signal.

### What timeframes do fair value gaps work on?

The definition is timeframe-agnostic: any three candles can print one. Higher-timeframe gaps are watched by more participants, so a common workflow maps gaps on the higher timeframe and executes against them on a lower one.

## Implementations in the Library

- Fair Value Gap Absorption Indicator (LuxAlgo): https://www.luxalgo.com/library/indicator/fair-value-gap-absorption-indicator/
- Fair Value Gaps Mitigation Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/fair-value-gaps-mitigation-oscillator/
- Breakaway Fair Value Gaps (LuxAlgo): https://www.luxalgo.com/library/indicator/breakaway-fair-value-gaps/
- HTF Fair Value Gap (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-fair-value-gap/
- Inversion Fair Value Gaps (IFVG) (LuxAlgo): https://www.luxalgo.com/library/indicator/inversion-fair-value-gaps-ifvg/
- ICT Implied Fair Value Gap (IFVG) (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-implied-fair-value-gap-ifvg/
- Liquidity Voids (FVG) (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-voids-fvg/
- FVG Channel (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-channel/
- FVG Sessions (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-sessions/
- Imbalance Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/imbalance-detector/
- FVG Positioning Average (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-positioning-average/
- FVG Trailing Stop (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-trailing-stop/
- FVG + Liquidity Sweep + CISD (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-liquidity-sweep-cisd/
- FVG Instantaneous Mitigation Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-instantaneous-mitigation-signals/
- FVG Price & Volume Graph (LuxAlgo): https://www.luxalgo.com/library/indicator/fvg-price-volume-graph/
- Dynamic Delta FVG (LuxAlgo): https://www.luxalgo.com/library/indicator/dynamic-delta-fvg/
- Significant Breakout Levels (FVG) (LuxAlgo): https://www.luxalgo.com/library/indicator/significant-breakout-levels-fvg/
- AMD FVG Trade Setup (LuxAlgo): https://www.luxalgo.com/library/indicator/amd-fvg-trade-setup/
- HTF Volume Spike & Imbalance Projection (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-volume-spike-imbalance-projection/
- Displacement Sweep Reversal (LuxAlgo): https://www.luxalgo.com/library/indicator/displacement-sweep-reversal/
- EQH/EQL FVG Breakouts (LuxAlgo): https://www.luxalgo.com/library/indicator/eqh-eql-fvg-breakouts/
- PDH/L FVG (CRT) (LuxAlgo): https://www.luxalgo.com/library/indicator/pdh-l-fvg-crt/
- Sweeps & IFVGs (LuxAlgo): https://www.luxalgo.com/library/indicator/sweeps-ifvgs/
- Order Flow VWAP Deviation (LuxAlgo): https://www.luxalgo.com/library/indicator/order-flow-vwap-deviation/
- Protected Swings (LuxAlgo): https://www.luxalgo.com/library/indicator/protected-swings/
- Pure Price Action ICT Tools (LuxAlgo): https://www.luxalgo.com/library/indicator/pure-price-action-ict-tools/
- ICT Immediate Rebalance Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-immediate-rebalance-toolkit/
- ICT Immediate Rebalance (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-immediate-rebalance/
- ICT Unicorn Model (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-unicorn-model/
- Fair Value Gap (LuxAlgo): https://www.luxalgo.com/library/indicator/fair-value-gap/
- ICT Silver Bullet (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-silver-bullet/
- ICT Concepts (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-concepts/
- Smart Money Concepts (SMC) (LuxAlgo): https://www.luxalgo.com/library/indicator/smart-money-concepts-smc/
- Price Action Concepts (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-price-action-concepts/

## Related concepts

- FVG Behavior Rules: https://www.luxalgo.com/library/concept/fvg-behavior-rules/
- Inversion FVG: https://www.luxalgo.com/library/concept/inversion-fvg/
- Immediate Rebalance: https://www.luxalgo.com/library/concept/immediate-rebalance/
- Balanced Price Range: https://www.luxalgo.com/library/concept/balanced-price-range/
- Implied FVG: https://www.luxalgo.com/library/concept/implied-fvg/
- Volume Imbalance: https://www.luxalgo.com/library/concept/volume-imbalance/
- Opening Gap: https://www.luxalgo.com/library/concept/opening-gap/
- New Day Opening Gap: https://www.luxalgo.com/library/concept/new-day-opening-gap/
- New Week Opening Gap: https://www.luxalgo.com/library/concept/new-week-opening-gap/
- Consequent Encroachment: https://www.luxalgo.com/library/concept/consequent-encroachment/

---

Source: https://www.luxalgo.com/library/concept/fair-value-gap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/