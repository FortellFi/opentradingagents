# Delta Divergence

A Volume & Order Flow concept (Order-flow & microstructure) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Delta Divergence?

Delta divergence is a disagreement between price and the aggression behind it. [Volume delta](https://www.luxalgo.com/library/concept/volume-delta/) nets ask-executed volume (market buys) against bid-executed volume (market sells) for each bar; [cumulative volume delta](https://www.luxalgo.com/library/concept/cumulative-volume-delta/) (CVD) runs that total forward. When price prints a higher high but CVD prints a lower high, the second push carried less net buying: bearish delta divergence. A lower low in price against an equal or higher low in delta is the bullish mirror. Either way, price is moving without proportional aggressive participation.

Two mechanisms can produce it, and they mean different things. Aggression may simply be fading, with fewer market orders chasing each new extreme, or aggression may be arriving and getting absorbed by passive limit orders, which shows on [footprint](https://www.luxalgo.com/library/concept/footprint-concepts/) charts as heavy prints with little price progress. There is also a bar-level variant: a candle that closes up on negative delta, or down on positive delta. In every form it is a condition rather than a trigger; divergences can stack repeatedly while a trend keeps running, so most order-flow traders wait for structure to break before trading against the move.

## How to identify Delta Divergence

You need a delta source first: per-bar volume delta, a CVD line, or a footprint. The comparison itself is the same swing logic used for oscillator divergence.

1. Plot CVD (or per-bar delta) beneath price and note how it is anchored; a session-anchored CVD resets each day, so swings should only be compared within the same anchor period.
2. Mark two successive swing highs on price in an advance, or two successive swing lows in a decline.
3. Read the delta line at those same swings: a higher high in price with an equal or lower high in CVD is bearish delta divergence; a lower low in price with a higher low in CVD is bullish.
4. Before acting, check the footprint for absorption at the extreme and wait for price structure to confirm with a break or failed retest; the divergence alone is not an entry.

## How it's calculated

Flags bars or swings where a new price extreme or a directional close is not confirmed by net aggressive volume (delta).

```
Delta_t = BuyVol_t - SellVol_t
CVD_t = CVD_(t-1) + Delta_t
Bar divergence: C_t > O_t and Delta_t < 0, or C_t < O_t and Delta_t > 0
Bearish divergence: H_a > H_b and D_a < D_b
Bullish divergence: L_a < L_b and D_a > D_b

  Delta_t: bar delta, net aggressor volume of bar t
  BuyVol_t: volume executed at the ask (market buys) during bar t
  SellVol_t: volume executed at the bid (market sells) during bar t
  CVD_t: cumulative volume delta, the running sum of Delta up to bar t
  O_t: open of bar t
  C_t: close of bar t
  H: bar high
  L: bar low
  D: divergence input, the bar Delta or CVD value read at a swing pivot
  a: bar index of the current swing pivot
  b: bar index of the prior comparable swing pivot
  t: current bar index
```

Without exchange trade-side data, buy and sell volume are approximated with a tick rule or candle direction, so Delta is an estimate on most platforms.

Swing pivots are usually detected with a symmetric window, commonly 2 to 5 bars on each side.

CVD is the usual input for swing divergences; per-bar Delta drives the single-bar version.

## How traders use it

- To qualify reversals at levels: a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of a prior high that prints on a lower CVD high suggests the push above the level was thin, a common precondition in fade setups, with the trigger still coming from price.
- To detect absorption: delta pressing hard in one direction while price stalls (the inverse mismatch) points to passive orders soaking up aggression, the order-flow expression of [effort vs result](https://www.luxalgo.com/library/concept/effort-vs-result/).
- As a continuation filter: trend traders require new price extremes to come with new delta extremes and stand aside, or tighten risk, when the push is unconfirmed.
- At bar level on footprints: scalpers treat up-closes on negative delta near resistance, or down-closes on positive delta near support, as early evidence that the aggressive side is trapped.

## Delta Divergence vs related concepts

- **Cumulative Volume Delta** (https://www.luxalgo.com/library/concept/cumulative-volume-delta/): CVD is the raw input: the running net of market buys and sells. Delta divergence is a pattern read on that line against price swings, not a separate calculation.
- **Volume Divergence** (https://www.luxalgo.com/library/concept/volume-divergence/): Volume divergence compares price with total, unsigned volume, so it measures participation. Delta divergence uses signed flow, so it measures which side was aggressive.
- **Regular Bullish/bearish Divergence** (https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/): Oscillator divergence compares price with a transform of price itself, such as RSI or MACD. Delta divergence compares price with independent execution data, which is why order-flow traders treat it as a different class of evidence.

## FAQ

### Is delta divergence the same as CVD divergence?

In most usage, yes: the swing-level comparison of price highs and lows against cumulative volume delta is what traders mean by either term. Delta divergence also covers a bar-level mismatch, such as a candle closing up on negative delta, which footprint traders track as a separate, faster read of the same idea.

### Does delta divergence mean the trend is about to reverse?

No. It flags that price is progressing without proportional aggressive flow, which can precede a reversal but can also persist for many bars, and absorption can resolve in either direction. Most traders treat it as context and wait for a structural break or a failed retest before positioning against the trend.

### How can price rise while delta is negative?

Because passive orders move price too. If sellers hit the bid but resting buy orders absorb everything while offers above are lifted or pulled, price can climb on negative net market-order flow. That is exactly the situation delta divergence is built to surface, and it is also why the reading depends on clean bid/ask-attributed data.

## Implementations in the Library

- Standardized Cumulative Deltas (LuxAlgo): https://www.luxalgo.com/library/indicator/standardized-cumulative-deltas/

## Related concepts

- Volume Delta: https://www.luxalgo.com/library/concept/volume-delta/
- Resting Liquidity / Liquidity Heatmap: https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/
- Cumulative Volume Delta: https://www.luxalgo.com/library/concept/cumulative-volume-delta/
- DOM: https://www.luxalgo.com/library/concept/dom/
- Footprint Concepts: https://www.luxalgo.com/library/concept/footprint-concepts/
- Bid/ask Imbalance: https://www.luxalgo.com/library/concept/bid-ask-imbalance/
- Absorption & Exhaustion: https://www.luxalgo.com/library/concept/absorption-and-exhaustion/
- Sweep Detection: https://www.luxalgo.com/library/concept/sweep-detection/
- Unfinished Business: https://www.luxalgo.com/library/concept/unfinished-business/
- Execution Algo Footprints: https://www.luxalgo.com/library/concept/execution-algo-footprints/

---

Source: https://www.luxalgo.com/library/concept/delta-divergence/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/