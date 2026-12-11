# Volume Delta

Also known as: per-bar delta, delta flip, max/min delta.
A Volume & Order Flow concept (Order-flow & microstructure) in the LuxAlgo Library, with 11 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Volume Delta?

Volume delta is the difference between buying and selling volume within a bar, where buying means trades executed by lifting the offer and selling means trades hitting the bid. Every transaction has both a buyer and a seller, so delta is not net ownership; it measures which side was aggressive enough to cross the spread to get filled. A bar with 800 contracts bought at the ask and 500 sold at the bid prints a delta of +300.

Measurement quality depends entirely on the data. With tick-level bid/ask data, each trade is classified by the side it executed on and delta is close to exact. Bar-only platforms approximate it by splitting volume using intrabar price movement or candle direction, so the same bar can show different deltas on different tools. The running intrabar total also leaves a trace: max delta and min delta record the extremes buyers and sellers reached before the bar closed.

Delta matters because it separates price change from the initiative behind it. A rally on strong positive delta was driven by aggressive buyers; the same rally on flat or negative delta means passive bids did the lifting, a very different auction. Disagreement between price and delta is where the tool earns its keep, flagging [absorption and exhaustion](https://www.luxalgo.com/library/concept/absorption-and-exhaustion/), but delta extremes can mark climaxes as easily as strength, so direction should never be read from the sign alone.

## How to calculate Volume Delta

The definition is one subtraction; the real work is classifying each trade's aggressor.

1. Classify volume by aggressor: trades executing at or above the ask count as buy volume, trades at or below the bid count as sell volume. Without bid/ask data, platforms fall back on tick direction or intrabar candle logic, which is an approximation.
2. Subtract: delta equals buy volume minus sell volume for the bar. Positive means buyers were more aggressive, negative means sellers were.
3. Track the running intrabar sum to capture max delta (the buyers' best moment) and min delta (the sellers'), which show what happened inside the bar rather than only where it ended.
4. Compare delta with the candle. An up bar on positive delta is coherent; an up bar closing with negative delta says aggressive sellers were absorbed by passive buyers, and that disagreement is the signal worth investigating.

## How it's calculated

Volume delta is the net difference between buyer-initiated and seller-initiated volume inside each bar.

```
Delta_t = BuyV_t - SellV_t
BuyV_t = Σ v_i over trades i in bar t executed at or above the ask (buyer initiated)
SellV_t = Σ v_i over trades i in bar t executed at or below the bid (seller initiated)
CumDelta_t = CumDelta_{t-1} + Delta_t
MaxDelta_t = max of the running delta while bar t forms
MinDelta_t = min of the running delta while bar t forms

  t: bar index
  i: a trade inside bar t
  v_i: size of trade i
  BuyV_t: buyer-initiated volume of bar t
  SellV_t: seller-initiated volume of bar t
  Delta_t: per-bar volume delta
  CumDelta_t: cumulative delta, the running sum of per-bar deltas
  MaxDelta_t: highest value the running delta reaches within bar t
  MinDelta_t: lowest value the running delta reaches within bar t
```

Without bid/ask tick data, platforms approximate by classifying lower-timeframe bars: volume of up bars counts as buying, volume of down bars as selling.

BuyV_t + SellV_t equals the bar's total volume.

A delta flip is a change in the sign of Delta_t from one bar to the next.

## How traders use it

- To confirm or fade breakouts: a [breakout](https://www.luxalgo.com/library/concept/breakout/) accompanied by strong aligned delta shows initiative behind the move, while a break on weak or opposing delta is a candidate [false breakout](https://www.luxalgo.com/library/concept/false-breakout/).
- To read divergence: price making a new high while delta shrinks or flips negative is [delta divergence](https://www.luxalgo.com/library/concept/delta-divergence/), an early sign that the aggressive flow driving the leg is thinning.
- To accumulate context: summing per-bar delta into [cumulative volume delta](https://www.luxalgo.com/library/concept/cumulative-volume-delta/) tracks aggressor flow across a whole session or swing, where single-bar readings are mostly noise.
- To drill into levels: [footprint](https://www.luxalgo.com/library/concept/footprint-concepts/) charts distribute delta across each price within the bar, showing exactly where imbalances and absorption occurred rather than reporting one net figure for the bar.

## Volume Delta vs related flow measures

- **Cumulative Volume Delta** (https://www.luxalgo.com/library/concept/cumulative-volume-delta/): CVD is the running sum of per-bar deltas. Delta answers 'who was aggressive in this bar'; CVD answers 'who has been aggressive since the anchor,' making it the swing-level version of the same measurement.
- **OBV** (https://www.luxalgo.com/library/concept/obv/): On-balance volume assigns a bar's entire volume to one side based on whether it closed above or below the prior close, a proxy computable from any chart. Delta actually splits the bar's volume by aggressor, which requires, or approximates, trade-level data.
- **Bid/ask Imbalance** (https://www.luxalgo.com/library/concept/bid-ask-imbalance/): Imbalance compares buy and sell volume at individual prices inside a footprint, often diagonally between adjacent rows. Delta is the bar's net total of the same comparison: one bar-level number versus a per-price map.
- **Volume Imbalance** (https://www.luxalgo.com/library/concept/volume-imbalance/): Despite the name, an ICT volume imbalance is a price gap between consecutive candle bodies, a chart structure with no order-flow math involved. Volume delta is a measured quantity of aggressor flow; the two share a word, not a meaning.

## FAQ

### Is volume delta accurate on every platform?

No. True delta requires classifying each trade by the side it executed on, which needs tick-level bid/ask data. Platforms without it estimate from lower-timeframe bars or candle direction, so the same bar can print different deltas on different tools. Treat delta as feed-dependent and compare readings only within one platform and data source.

### Why does price sometimes rise while delta is negative?

Because delta only counts aggressors. If sellers hit bids aggressively but large passive buy orders keep refilling underneath, price holds or rises while delta prints negative: that is absorption. It can precede a turn against the aggressors, but it can also be a large player distributing slowly, so the level and follow-through matter.

### What is a delta flip?

Usage varies, and both readings are worth knowing. Some traders mean the bar delta changing sign relative to prior bars; others mean delta disagreeing with the candle, such as an up bar closing with negative delta. Either way the flip flags a handoff between aggressive buyers and sellers, and most treat it as an alert rather than a standalone signal.

### What are max delta and min delta?

They are the intrabar extremes of the running delta. Max delta is the most positive the count reached before the bar closed; min delta is the most negative. A bar that hit +500 but closed at +50 shows buyers pressed hard and were faded, a detail the closing figure alone hides.

### Which markets does volume delta work best in?

Markets with a centralized tape and real volume: futures and exchange-traded crypto are the natural homes, and equities work where trade data is available. Spot forex has no consolidated volume, so delta there is built from tick counts or one broker's feed and should be read as a rough proxy rather than a measurement.

## Implementations in the Library

- Volume Delta Candles (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-delta-candles/
- Volume Delta Methods (Chart) (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-delta-methods-chart/
- Volume Delta Trailing Stop (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-delta-trailing-stop/
- Volume Footprint (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-footprint/
- Delta ZigZag (LuxAlgo): https://www.luxalgo.com/library/indicator/delta-zigzag/
- Delta Flow Profile (LuxAlgo): https://www.luxalgo.com/library/indicator/delta-flow-profile/
- Dynamic Delta FVG (LuxAlgo): https://www.luxalgo.com/library/indicator/dynamic-delta-fvg/
- Volumetric Order Flow Structure (LuxAlgo): https://www.luxalgo.com/library/indicator/volumetric-order-flow-structure/
- Liquidity Structure & Order Flow (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-structure-order-flow/
- Order Flow VWAP Deviation (LuxAlgo): https://www.luxalgo.com/library/indicator/order-flow-vwap-deviation/
- Higher Timeframe Stochastic Buckets (LuxAlgo): https://www.luxalgo.com/library/indicator/higher-timeframe-stochastic-buckets/

## Related concepts

- Resting Liquidity / Liquidity Heatmap: https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/
- Cumulative Volume Delta: https://www.luxalgo.com/library/concept/cumulative-volume-delta/
- DOM: https://www.luxalgo.com/library/concept/dom/
- Delta Divergence: https://www.luxalgo.com/library/concept/delta-divergence/
- Footprint Concepts: https://www.luxalgo.com/library/concept/footprint-concepts/
- Bid/ask Imbalance: https://www.luxalgo.com/library/concept/bid-ask-imbalance/
- Absorption & Exhaustion: https://www.luxalgo.com/library/concept/absorption-and-exhaustion/
- Sweep Detection: https://www.luxalgo.com/library/concept/sweep-detection/
- Unfinished Business: https://www.luxalgo.com/library/concept/unfinished-business/
- Execution Algo Footprints: https://www.luxalgo.com/library/concept/execution-algo-footprints/

---

Source: https://www.luxalgo.com/library/concept/volume-delta/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/