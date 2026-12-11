# Futures Basis

Also known as: perpetual basis, carry.
A Breadth, Sentiment & External Data reference entry (Crypto-native) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is futures basis?

Futures basis is the gap between a derivative's price and the spot price of the same asset, quoted as a raw spread or annualized into a percentage yield. Futures above spot is contango, a positive basis; futures below spot is backwardation. In crypto, the premium on dated futures is the classic carry number: buy spot, short the future, and the spread converges to you by expiry regardless of direction.

Perpetual swaps never expire, so perp basis is the gap between the perp's price and the exchange's spot index. With no convergence date, that gap is disciplined by the [funding rate](https://www.luxalgo.com/library/concept/funding-rate/), the periodic payment pushing perps back toward the index.

Read as sentiment, basis is a leverage gauge. A fat annualized premium means traders are paying up for long exposure through derivatives, while a collapsed or negative basis usually accompanies deleveraging and fear. Arbitrage desks harvest the spread, so extremes tend to mean-revert, but rich and thin regimes can persist for months, which is why basis is read alongside [open interest](https://www.luxalgo.com/library/concept/open-interest/) rather than traded off a single print.

## How to read the basis

Whether from a vendor dashboard or a hand-built spread chart, the routine is the same:

1. Compute the premium: futures price minus spot index, divided by spot, using the same asset and timestamp.
2. Annualize dated contracts by time to expiry so a weekly and a quarterly premium are comparable.
3. Compare venues: CME basis against offshore perp basis is often read as a rough institutional-versus-retail split in leverage demand.
4. Add context: a rising basis with rising [open interest](https://www.luxalgo.com/library/concept/open-interest/) reads as leverage building, while a collapsing basis into heavy [liquidation clusters](https://www.luxalgo.com/library/concept/liquidation-clusters/) reads as forced unwind.

## Why there's no indicator for this

Basis is a spread across two instruments: it needs synchronized quotes for the future or perp and for a spot reference, plus contract specifications to annualize. An indicator bound to one symbol's candles sees exactly one leg. The spot reference is itself a composite, typically built from prices across several venues to resist manipulation, and that construction is invisible in any single price series. The aggregated dashboards traders actually quote come from data services that collect and normalize quotes across exchanges and expiries.

Subtracting a spot series from a futures series with symbol math gives an honest hand-built spread chart; that is reading two feeds, not computing an indicator from one. Anything claiming to infer the basis from a lone chart's price and volume is inventing the missing leg.

## How traders use it

- Carry harvesting: cash-and-carry desks buy spot and short futures when the annualized basis is rich against stablecoin or T-bill yields, the very force that fades extreme premiums.
- Froth detection: double-digit annualized premiums have historically coincided with overheated long positioning, often alongside elevated funding and one-sided [long/short account ratios](https://www.luxalgo.com/library/concept/long-short-account-ratio/).
- Capitulation marking: dated futures flipping into backwardation is rare in crypto and has clustered around forced deleveraging episodes.
- Flow attribution: basis moves are read against [exchange and stablecoin flows](https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/) to judge whether spot demand or derivative leverage is driving a rally.

## Futures basis vs adjacent leverage gauges

- **Funding Rate** (https://www.luxalgo.com/library/concept/funding-rate/): Funding is the payment stream that enforces perp convergence; basis is the price gap it responds to. Annualized funding and dated-futures basis are two views of the same carry.
- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest measures how much derivative exposure exists; basis measures how expensively it is carried. Together they describe the size and the cost of leverage.

## FAQ

### What does negative basis mean?

Futures trading below spot, known as backwardation. It signals strong demand for short exposure or hedging and, in crypto, has clustered around panics and post-liquidation environments rather than normal conditions.

### What is a cash-and-carry trade?

Buying the asset in the spot market while shorting an equivalent amount of futures, locking in the premium as the prices converge. The return is direction-neutral in price terms, but venue risk, margin management, and execution costs are real.

### Is a high basis bullish or bearish?

It cuts both ways: a rich basis confirms demand for long exposure, but it also means leverage is crowded, raising the odds of sharp unwinds. Most traders treat extremes as a caution flag and the trend as the signal.

## Related concepts

- Liquidation Clusters: https://www.luxalgo.com/library/concept/liquidation-clusters/
- Open Interest: https://www.luxalgo.com/library/concept/open-interest/
- On-chain Valuation Suite: https://www.luxalgo.com/library/concept/on-chain-valuation-suite/
- Crypto Cycle Models: https://www.luxalgo.com/library/concept/crypto-cycle-models/
- Exchange & Stablecoin Flows: https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/
- Power-law Growth Curves: https://www.luxalgo.com/library/concept/power-law-growth-curves/
- Whale-wallet Tracking: https://www.luxalgo.com/library/concept/whale-wallet-tracking/
- Funding Rate: https://www.luxalgo.com/library/concept/funding-rate/
- Long/short Account Ratio: https://www.luxalgo.com/library/concept/long-short-account-ratio/
- NVT Ratio: https://www.luxalgo.com/library/concept/nvt-ratio/

---

Source: https://www.luxalgo.com/library/concept/futures-basis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/