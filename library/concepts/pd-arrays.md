# PD Arrays

A Smart Money Concepts / ICT concept (Premium/discount framework) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are PD Arrays?

PD arrays (premium/discount arrays) are ICT's collective name for the reference points a market leaves behind as it trades: old highs and lows, [order blocks](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/), [fair value gaps](https://www.luxalgo.com/library/concept/fair-value-gap/), liquidity voids, breakers, mitigation and rejection blocks. "Array" is used in the sense of an ordered arrangement, not a vague zone. Take the dealing range (the swing high and swing low bracketing current price) and split it at equilibrium, the 50% mark: every array then sits in either the [premium or the discount](https://www.luxalgo.com/library/concept/premium-and-discount/) half. The claim built into the term is that price is delivered from one institutional reference point to the next, so the arrays in a range read as an ordered ladder of destinations rather than a scatter of zones.

The framework matters because it makes the arrays do two jobs. Ahead of price they are draws (candidate targets ranked by proximity and importance); behind price they are entry inventory (levels to trade from when price returns to them). With a bullish higher-timeframe read, the playbook is to buy from discount arrays and aim at premium arrays, mirrored when bearish. None of it is mechanical certainty: an array is a candidate reaction point, not an obligation, and the commonly cited matrix ordering shifts across different eras of the teaching. The stable core is buy-from-discount, sell-from-premium, and treat untouched arrays as open objectives the market may come back for.

## How traders use it

- To structure a dealing range: mark the bounding swing high and low, drop equilibrium at 50%, and inventory the arrays in each half. The output is a ranked map of where price is likely to react on the way up and on the way down, before any trade is considered.
- To locate entries in line with bias: with a bullish read, entries are hunted where price drops into a discount array (an unmitigated order block, an open gap), often refined with the [optimal trade entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) retracement; premium arrays serve the mirrored role for shorts.
- To set targets: the opposing arrays supply the [draw on liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/). The nearest untapped premium array is a first objective for a long, the range extreme a fuller one, and partials are commonly planned array-to-array rather than at arbitrary distances.
- To align timeframes: a higher-timeframe array (a daily gap or order block) defines the zone worth trading, and the lower-timeframe arrays that form inside it refine the actual entry, keeping execution and narrative on the same map.

## PD arrays vs nearby concepts

- **Premium & Discount** (https://www.luxalgo.com/library/concept/premium-and-discount/): Premium/discount is the frame: the halving of the dealing range at equilibrium. PD arrays are the contents: the specific reference points sitting inside each half. You can read premium versus discount with no arrays marked at all; the arrays tell you where within each half a reaction is actually expected.
- **Optimal Trade Entry** (https://www.luxalgo.com/library/concept/optimal-trade-entry/): OTE is one specific entry technique, a retracement into the 62–79% zone of an impulse leg. PD arrays are the whole catalog of levels, and an OTE is generally considered strongest when it lands on one of them. One is a measurement; the other is the inventory it's checked against.
- **Supply & Demand Zones** (https://www.luxalgo.com/library/concept/supply-and-demand-zones/): Supply and demand zones come from a different school and are drawn more loosely around areas price departed from. PD arrays are a stricter taxonomy: named structures with defined anatomy, explicitly ranked within a premium/discount split. The chart areas often overlap; the classification and the rules attached don't fully match.

## FAQ

### What does PD array stand for in ICT trading?

Premium/discount array. It's the umbrella term for the institutional reference points ICT catalogs (old highs and lows, order blocks, fair value gaps, liquidity voids, breakers, mitigation and rejection blocks) arranged inside a dealing range. Arrays above equilibrium are premium arrays, typically studied for sells and as targets for longs; arrays below are discount arrays, studied for buys and as targets for shorts.

### What is the PD array matrix and does the order matter?

The matrix is the taught ordering of arrays from a range extreme back toward equilibrium: old high or low first, then rejection block, order block, fair value gap, liquidity void, breaker, mitigation block, equilibrium. Treat it as a checklist of what to look for in sequence, not a law: which array price actually respects varies with context, and the list differs slightly across eras of the teaching.

### Are order blocks and fair value gaps PD arrays?

Yes. They're among the most commonly traded entries in the catalog. Calling one a PD array adds no new rules to it; it locates it in the dealing range: below equilibrium it's a discount array considered for longs, above equilibrium a premium array considered for shorts, always read alongside the higher-timeframe bias and the pool price is drawing toward.

## Implementations in the Library

- ICT Concepts (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-concepts/
- ICT NWOG/NDOG & EHPDA (LuxAlgo): https://www.luxalgo.com/library/indicator/ict-nwog-ndog-ehpda/
- Pure Price Action ICT Tools (LuxAlgo): https://www.luxalgo.com/library/indicator/pure-price-action-ict-tools/

## Related concepts

- Standard-deviation Projections: https://www.luxalgo.com/library/concept/standard-deviation-projections/
- Optimal Trade Entry: https://www.luxalgo.com/library/concept/optimal-trade-entry/
- Premium & Discount: https://www.luxalgo.com/library/concept/premium-and-discount/

---

Source: https://www.luxalgo.com/library/concept/pd-arrays/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/