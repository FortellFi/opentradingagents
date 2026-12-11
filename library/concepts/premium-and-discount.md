# Premium & Discount

Also known as: dealing range, premium/discount zones, equilibrium 50%.
A Smart Money Concepts / ICT concept (Premium/discount framework) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Premium & Discount?

Premium and discount is the SMC/ICT convention for pricing a range. Take the dealing range (the leg between a meaningful swing low and swing high) and split it at 50%. The midpoint is equilibrium; everything above is premium, everything below is discount. It is 'buy low, sell high' made mechanical: longs are only hunted in the lower half of the range and shorts in the upper half, because that is where a trade back toward and beyond equilibrium offers acceptable risk-reward.

The vocabulary comes from Michael J. Huddleston, who teaches as the Inner Circle Trader (ICT) and frames price delivery around dealing ranges and their midpoints. The idea is older: W.D. Gann emphasized the 50% level a century ago, and floor traders long treated the midpoint as a decision point. ICT made the split systematic: every price in a range is either expensive or cheap relative to equilibrium, and setups are graded by which half they form in.

The framework is context, not a signal. In bullish conditions the model waits for a retracement into discount, then looks for a PD array such as an [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) or a [fair value gap](https://www.luxalgo.com/library/concept/fair-value-gap/) to enter from; bearish conditions mirror this in premium. Equilibrium itself is watched as a magnet and a decision level: a market that keeps hesitating around 50% is telling you it is balanced.

The deeper logic is liquidity-driven. In the ICT narrative range extremes hold resting orders, and price is engineered from one [liquidity pool](https://www.luxalgo.com/library/concept/liquidity-pool/) toward the other. Buying in discount means buying where late sellers are flushed out, often via a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) of the lows; buying in premium means paying up just beneath the levels most likely to be sold. The split says nothing about direction, which is why it is paired with a read from structure or an [accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) profile.

## How to identify premium and discount on a chart

Marking the zones takes one drawing tool and one honest decision: which range is in play.

1. Define the dealing range: the swing low and high of the most recent leg that did something meaningful, such as sweeping a prior low or breaking structure. Minor swings produce random midpoints.
2. Anchor a Fibonacci retracement across the leg and mark 50% as equilibrium; many keep the 62-79% band visible too, since the optimal trade entry pocket sits there.
3. Label the halves: above 50% is premium, below is discount. Bullish read: longs only in discount. Bearish read: shorts only in premium.
4. Grade what sits inside the half you trade from: order blocks, gaps, unmitigated levels. The deeper an array sits in discount, the more room toward premium targets.
5. Re-anchor when the range changes: a close beyond either extreme, or a new leg through major liquidity, retires it; redraw from the new swings.

## How it's calculated

Splits a chosen dealing range at its 50% midpoint (equilibrium) so price can be read as trading at a premium in the upper half or at a discount in the lower half.

```
R_high = high of the dealing range (the reference swing high)
R_low = low of the dealing range (the reference swing low)
EQ = (R_high + R_low) / 2
Level(f) = R_low + f × (R_high - R_low)
pos_t = (P_t - R_low) / (R_high - R_low)
Premium zone: EQ < P_t <= R_high, i.e. pos_t > 0.5
Discount zone: R_low <= P_t < EQ, i.e. pos_t < 0.5

  R_high: high of the dealing range, typically the most recent significant swing high
  R_low: low of the dealing range, typically the most recent significant swing low
  EQ: equilibrium, the 50% midpoint of the range
  Level(f): price at fraction f of the range, used to draw intermediate levels
  f: fraction of the range, 0 at the low to 1 at the high
  P_t: price at bar t
  pos_t: position of price inside the range, 0 at the low and 1 at the high
  t: current bar
```

The range choice is discretionary or fractal-based, so different swing selections give different zones.

In ICT usage traders look to buy in discount within bullish ranges and sell in premium within bearish ranges.

Common refinements add quadrant levels at 0.25 and 0.75 and the 0.618 to 0.79 optimal trade entry retracement inside a zone.

## How traders use it

- As a filter that removes chasing: no longs in premium, no shorts in discount, judged against the dealing range that matters on your timeframe. Its main value is what it stops you from doing at the extended end of a leg.
- As an entry-stacking zone: arrays in discount (for longs) are generally ranked higher the deeper they sit; the [optimal trade entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) pocket, roughly the 62-79% retracement, sits below equilibrium by construction.
- As a target ladder: from a discount entry the first objective is typically equilibrium, then premium-side liquidity such as the old high, with the mirror for shorts. Typically, not always: trending markets can spend a long time on the 'wrong' side of 50% without ever rebalancing.
- As a time-and-place confluence: ICT models rank a discount entry higher when it forms inside the London or New York [killzones](https://www.luxalgo.com/library/concept/killzones/), where the day's real displacement tends to originate.
- On intraday structure: the same 50% split prices [ICT session ranges](https://www.luxalgo.com/library/concept/ict-session-ranges/), showing whether the afternoon trades at a premium to the morning and where untapped [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) sits.

## Premium & Discount vs related concepts

- **Optimal Trade Entry** (https://www.luxalgo.com/library/concept/optimal-trade-entry/): Premium and discount is the coarse half-split of a dealing range; OTE is a specific pocket inside it, the 62-79% retracement. Every OTE long is a discount purchase, but most of discount is not OTE. One sets context, the other refines the entry.
- **Fair Value Gap** (https://www.luxalgo.com/library/concept/fair-value-gap/): A fair value gap is an array, a specific imbalance left by displacement. Premium and discount decides which gaps deserve attention: a bullish FVG in deep discount is a candidate entry; the same gap in premium is usually left alone.
- **Standard-deviation Projections** (https://www.luxalgo.com/library/concept/standard-deviation-projections/): Premium and discount describe location inside a completed range; standard-deviation projections extend the range outward to estimate where a move beyond it might exhaust. One frames retracements, the other extensions.

## FAQ

### What is premium and discount in ICT?

A way of splitting any dealing range at its 50% midpoint, called equilibrium. Prices above the midpoint are premium (expensive, where shorts are preferred); prices below are discount (cheap, where longs are preferred). It is a filter for where to look for trades within a range, not an entry signal by itself.

### How do you draw a dealing range?

Anchor a fib tool from the swing low to the swing high of the leg you consider in play (commonly the most recent leg that took liquidity or broke structure) and mark the 50% level as equilibrium. Which swings count is the contested part: conventions differ, so the honest fix is to define your anchors in advance and keep them consistent.

### Is equilibrium just the 50% Fibonacci retracement?

Numerically yes, it is the 50% level of the dealing range. The difference is what you do with it: classical fib users treat 50% as one retracement among several, while ICT makes it the boundary that forbids chasing on the wrong side.

### Does price always return to equilibrium?

No. Equilibrium acts like a magnet in balanced conditions, but a trending market keeps forming new dealing ranges before the old midpoint is revisited. When 50% keeps getting left behind, that is information: the market is one-sided and the range you drew may be obsolete.

### Can you ever buy in premium?

The convention discourages it, with one exception: nested ranges. Premium in a small intraday range can be deep discount of the weekly range, and the higher-timeframe read usually wins. Momentum traders also buy premium knowingly, trading location for confirmation.

### What timeframe do premium and discount apply to?

All of them: dealing ranges are fractal. A common workflow defines the range on the 4-hour or daily chart and executes on lower timeframes inside the correct half, deferring to the higher timeframe when nested ranges conflict.

## Implementations in the Library

- Premium & Discount Dealing Range (LuxAlgo): https://www.luxalgo.com/library/indicator/premium-and-discount/

## Related concepts

- PD Arrays: https://www.luxalgo.com/library/concept/pd-arrays/
- Standard-deviation Projections: https://www.luxalgo.com/library/concept/standard-deviation-projections/
- Optimal Trade Entry: https://www.luxalgo.com/library/concept/optimal-trade-entry/

---

Source: https://www.luxalgo.com/library/concept/premium-and-discount/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/