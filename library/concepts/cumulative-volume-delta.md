# Cumulative Volume Delta

A Volume & Order Flow concept (Order-flow & microstructure) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Cumulative Volume Delta?

Cumulative volume delta (CVD) is a running total of [volume delta](https://www.luxalgo.com/library/concept/volume-delta/), the difference between volume traded aggressively at the ask (market buys) and volume traded aggressively at the bid (market sells). Each bar's delta is added to the sum, so the line tracks net aggression through time: rising CVD means buyers have been lifting the offer harder than sellers have been hitting the bid, and falling CVD means the reverse.

How trades are classified matters. With bid/ask or tick data, executions can be assigned to the aggressor side directly. Chart platforms without that feed approximate the split from lower-timeframe bars or candle geometry, so CVD from different tools and feeds (one exchange versus an aggregate, spot versus perpetual futures) will not match exactly. The anchor matters too: CVD can run continuously or reset each session or week, which shifts the absolute level without changing the shape. Traders therefore read slope, swing structure, and divergence rather than the raw number.

CVD matters because it separates aggression from result. Every trade pairs an aggressive order with passive liquidity resting at a level, so laying CVD against price shows whether aggression is being rewarded. When a new high in price comes with a new high in CVD, aggressive buyers are in control and being paid. When the two disagree, someone passive is usually absorbing the flow, and that tension is where many order-flow reads begin.

## How to calculate Cumulative Volume Delta

CVD is computed rather than drawn, and each step of the pipeline involves a choice that changes the output.

1. Classify volume by aggressor. Trades executing at the ask count as buy volume; trades at the bid count as sell volume. Without tick data, approximate by splitting each bar with lower-timeframe up and down volume, and accept that the result is an estimate.
2. Compute each bar's delta: buy volume minus sell volume. A bar can close higher on negative delta, or lower on positive delta; that mismatch is information about absorption, not an error.
3. Accumulate: add every bar's delta to a running sum, either continuously or reset at a chosen anchor (session, day, week). Intraday traders often reset at the open so the line reads as net flow for the current session.
4. Plot it as a line or as CVD candles (the open, high, low, and close of the running sum within each bar), then compare swing highs and lows in CVD against swing highs and lows in price.

## How it's calculated

A running total of aggressive buy volume minus aggressive sell volume since a chosen anchor.

```
BuyVol_t = volume traded at the ask (or on upticks) during bar t
SellVol_t = volume traded at the bid (or on downticks) during bar t
Delta_t = BuyVol_t - SellVol_t
CVD_t = CVD_(t-1) + Delta_t, with CVD_(a-1) = 0
Equivalently: CVD_t = Σ_(i=a..t) Delta_i

  t: bar index
  i: bar index inside the sum
  a: anchor bar where the total resets (session open, week open, or a fixed date)
  BuyVol_t: volume from market buy trades in bar t
  SellVol_t: volume from market sell trades in bar t
  Delta_t: net volume delta of bar t
  CVD_t: cumulative volume delta at bar t
```

Exact delta needs trade by trade bid/ask classification; charting platforms usually approximate it by signing lower timeframe candles by their direction.

When quote data is unavailable, the tick rule (uptick = buy, downtick = sell) is the standard fallback classification.

The absolute CVD level depends entirely on the anchor, so its slope and divergences carry the information, not the raw value.

## How traders use it

- As a divergence tool: price prints a higher high while CVD prints a lower high ([delta divergence](https://www.luxalgo.com/library/concept/delta-divergence/)), suggesting the push was not backed by net aggressive buying. Most traders treat this as a warning that needs price confirmation, not a standalone reversal signal.
- As an absorption read: when CVD drops hard while price holds a level, sellers are hitting the bid into passive buyers who keep refilling ([absorption](https://www.luxalgo.com/library/concept/absorption-and-exhaustion/)). If price then lifts, the aggressive sellers are trapped; if the level gives way, the absorption failed.
- As breakout confirmation: a break that extends on strongly expanding CVD shows real initiative participation, while a break on flat or fading CVD looks more like stops being triggered than new aggression ([volume at breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/) applies the same test with total volume).
- As an effort-versus-result gauge: a large CVD thrust that produces almost no price progress is heavy effort with poor result ([effort vs result](https://www.luxalgo.com/library/concept/effort-vs-result/)), often read as the aggressive side exhausting itself into resting liquidity.

## Cumulative Volume Delta vs related concepts

- **Volume Delta** (https://www.luxalgo.com/library/concept/volume-delta/): Per-bar versus cumulative: volume delta is the buy-minus-sell figure for a single bar, while CVD is the running sum of those figures. Delta shows who was aggressive in one bar; CVD shows how that aggression trends and diverges across a session or swing.
- **OBV** (https://www.luxalgo.com/library/concept/obv/): OBV adds or subtracts each bar's entire volume based on whether it closed above or below the prior close; it never looks inside the bar. CVD splits volume by aggressor side within each bar, so it needs tick data or an intrabar approximation. OBV is best understood as a close-direction proxy for the same idea.
- **Footprint Concepts** (https://www.luxalgo.com/library/concept/footprint-concepts/): A footprint chart shows delta at every price level inside each bar, exposing exactly where the aggression happened. CVD compresses each bar to a single number and accumulates it, trading that granularity for a clean long-run line.
- **Bid/ask Imbalance** (https://www.luxalgo.com/library/concept/bid-ask-imbalance/): Imbalance compares buying and selling at individual price levels within the footprint (usually diagonally) to flag stacked one-sided prints. CVD is the market-wide running total; imbalances are the localized, level-by-level version of the same buy/sell comparison.

## FAQ

### How is cumulative volume delta calculated?

Each trade is classified as a market buy (executed at the ask) or a market sell (executed at the bid). Sell volume is subtracted from buy volume to get each bar's delta, and every delta is added to a running total. Platforms without tick data estimate the split from lower-timeframe bars, so values differ across tools and data feeds.

### What does a CVD divergence mean?

Price made a new extreme but the running total of aggression did not, or the reverse. Either way, aggressive flow and price disagree, which usually means passive limit orders are absorbing one side. It flags a fragile move rather than an automatic reversal; most traders still wait for price confirmation, such as a failed high or structure break, before acting.

### Why does CVD fall while price rises?

Sellers are aggressive but passive buyers keep absorbing them, or the buying that drives price is happening on venues your feed does not measure. Persistent negative CVD under rising price is a classic absorption footprint, and it can resolve in either direction, so the deciding read is how price behaves once the selling dries up. Aggregated multi-exchange feeds reduce, but do not remove, the venue problem.

### Should CVD reset every session?

It is a choice, not a rule. A session reset makes the line read as net aggressive flow since the open, which suits intraday work; a continuous anchor preserves multi-day swings for divergence analysis. Because the absolute value depends entirely on the anchor, compare swings within one anchoring scheme instead of quoting the raw number.

### Is CVD the same as OBV?

No. [OBV](https://www.luxalgo.com/library/concept/obv/) assigns all of a bar's volume to one side according to whether it closed above or below the prior close, so it can be computed from any OHLCV chart. CVD classifies volume by aggressor within each bar, which requires tick data or an intrabar approximation. They often agree in steady trends but diverge when bars close against their internal order flow.

## Implementations in the Library

- Volume Delta Methods (Chart) (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-delta-methods-chart/
- Standardized Cumulative Deltas (LuxAlgo): https://www.luxalgo.com/library/indicator/standardized-cumulative-deltas/

## Related concepts

- Volume Delta: https://www.luxalgo.com/library/concept/volume-delta/
- Resting Liquidity / Liquidity Heatmap: https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/
- DOM: https://www.luxalgo.com/library/concept/dom/
- Delta Divergence: https://www.luxalgo.com/library/concept/delta-divergence/
- Footprint Concepts: https://www.luxalgo.com/library/concept/footprint-concepts/
- Bid/ask Imbalance: https://www.luxalgo.com/library/concept/bid-ask-imbalance/
- Absorption & Exhaustion: https://www.luxalgo.com/library/concept/absorption-and-exhaustion/
- Sweep Detection: https://www.luxalgo.com/library/concept/sweep-detection/
- Unfinished Business: https://www.luxalgo.com/library/concept/unfinished-business/
- Execution Algo Footprints: https://www.luxalgo.com/library/concept/execution-algo-footprints/

---

Source: https://www.luxalgo.com/library/concept/cumulative-volume-delta/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/