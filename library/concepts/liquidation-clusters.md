# Liquidation Clusters

Also known as: cascades.
A Breadth, Sentiment & External Data concept (Crypto-native) in the LuxAlgo Library, with 5 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Liquidation Clusters?

Liquidation clusters are price zones where a large amount of leveraged derivative exposure would be force-closed if the market traded there. Every leveraged position, most visibly in crypto perpetual futures, carries a liquidation price set by its entry, leverage, and margin; when price reaches it, the exchange closes the position with a market order. Because traders enter at similar prices and choose round leverage tiers (10x, 25x, 50x), those liquidation prices bunch together. A cluster is therefore a pocket of conditional forced order flow: long liquidations sit below the market and fire as forced selling, short liquidations sit above and fire as forced buying.

When price enters a dense cluster, the forced orders themselves push price deeper, triggering the next tier of liquidations: a cascade. The footprint is a sudden wick, a vertical drop in [open interest](https://www.luxalgo.com/library/concept/open-interest/), and often a snap in the [funding rate](https://www.luxalgo.com/library/concept/funding-rate/). One caveat governs everything: exchanges do not publish individual liquidation prices, so cluster maps are estimates built from open-interest changes and assumed leverage distributions. Treat a liquidation heatmap as a probability surface, not a ledger of real orders.

## How to read a liquidation heatmap

Heatmaps paint estimated liquidation density above and below price, with brightness encoding the size of the estimated pool.

1. Orient by side: bands above price are estimated short liquidations (forced buying if reached), bands below are long liquidations (forced selling). The denser the band, the more fuel it is estimated to hold.
2. Judge asymmetry: a market with heavy clusters overhead and little below leans toward an upside squeeze as the path of least resistance, and the reverse for dense clusters underneath.
3. Watch behavior on contact: acceleration into the band followed by reversal once it clears suggests the fuel was swept and spent, while continued trending through it suggests genuine directional flow beyond the forced orders.
4. Confirm with open interest and funding: a real cascade shows OI collapsing as the band is hit; if OI barely moves, the map overstated what was there.

## How traders use it

- As magnet-style targets: dense clusters function like [liquidity pools](https://www.luxalgo.com/library/concept/liquidity-pool/), plausible destinations for a move, since forced flow and the traders anticipating it both live there. Price often works toward them, but nothing obliges it to arrive.
- As squeeze setups: entering after a cluster is swept and price reclaims the level treats the cascade as exhaust, similar in logic to trading a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/); once the forced side is cleared, one source of opposing pressure is gone.
- As risk management: placing a stop just inside a dense cluster invites being filled by cascade wicks, so stops go beyond the cluster, or the trade gets sized for the volatility those zones produce.

## Liquidation Clusters vs related concepts

- **Liquidity Pool** (https://www.luxalgo.com/library/concept/liquidity-pool/): A liquidity pool is the general concept: resting stops and orders gathered at obvious levels. Liquidation clusters are a specific, derivatives-driven case where the resting flow is forced closure of leveraged positions rather than chosen stop placement.
- **Resting Liquidity / Liquidity Heatmap** (https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/): Order-book heatmaps display limit orders actually visible in the book; liquidation heatmaps display estimated forced-order levels that do not exist until triggered. One shows orders that exist now but can still be pulled, the other a model of potential.
- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest measures how much leveraged exposure exists; liquidation clusters estimate where it breaks. OI is the fuel gauge, clusters are the map of where the fuel is stored.

## FAQ

### Are liquidation heatmaps accurate?

They are estimates, not records. Exchanges do not disclose individual liquidation prices, so providers infer them from open-interest changes and assumed leverage tiers, and different providers show meaningfully different maps. The dense zones are directionally useful, but exact levels and sizes should be treated as approximations with real error bars.

### What is a liquidation cascade?

A chain reaction: price hits one tier of liquidations, the forced market orders push price into the next tier, and so on until the cluster is exhausted. On a chart it prints as a violent wick with collapsing open interest, often followed by stabilization once the forced flow is spent.

### Do liquidation clusters act as price magnets?

Often enough that traders plan around it, but it is a tendency, not a rule. Large clusters attract because triggering them offers liquidity for big orders to fill into. Plenty of clusters are never reached, and some are ground through without any reversal, so confirmation at the zone still matters.

## Implementations in the Library

- Liquidation Levels (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidation-levels/
- Liquidations Meter (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidations-meter/
- Crypto Liquidation Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/crypto-liquidation-heatmap/
- Liquidation Estimates (Real-Time) (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidation-estimates-real-time/
- Volume Bubbles & Liquidity Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-bubbles-liquidity-heatmap/

## Related concepts

- Open Interest: https://www.luxalgo.com/library/concept/open-interest/
- On-chain Valuation Suite: https://www.luxalgo.com/library/concept/on-chain-valuation-suite/
- Crypto Cycle Models: https://www.luxalgo.com/library/concept/crypto-cycle-models/
- Exchange & Stablecoin Flows: https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/
- Power-law Growth Curves: https://www.luxalgo.com/library/concept/power-law-growth-curves/
- Whale-wallet Tracking: https://www.luxalgo.com/library/concept/whale-wallet-tracking/
- Funding Rate: https://www.luxalgo.com/library/concept/funding-rate/
- Futures Basis: https://www.luxalgo.com/library/concept/futures-basis/
- Long/short Account Ratio: https://www.luxalgo.com/library/concept/long-short-account-ratio/
- NVT Ratio: https://www.luxalgo.com/library/concept/nvt-ratio/

---

Source: https://www.luxalgo.com/library/concept/liquidation-clusters/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/