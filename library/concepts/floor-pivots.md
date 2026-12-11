# Floor Pivots

Also known as: classic pivots, P, S1–S3, R1–R3, daily/weekly/monthly/yearly sets, pivot confluence.
A Support/Resistance & Levels concept (Pivot families) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Floor Pivots?

Floor pivots, also called classic or traditional pivot points, are a ladder of intraday reference levels computed from the high, low, and close of the [prior period](https://www.luxalgo.com/library/concept/prior-period-levels/). The central pivot P is the average of those three prices, and paired [resistance](https://www.luxalgo.com/library/concept/resistance-level/) and [support](https://www.luxalgo.com/library/concept/support-level/) levels (R1 through R3, S1 through S3) fan out around it. The name comes from the futures pits: floor traders needed reference levels they could compute from yesterday's figures before the open, with no chart at hand.

The common construction: P equals (high + low + close) / 3. R1 reflects the prior low through the pivot (2P - L) and S1 reflects the prior high (2P - H), while R2 and S2 sit one full prior range above and below P. Third-tier formulas vary by source, so two platforms can disagree on R3 and S3 while matching everywhere else. Sibling families (Camarilla, Woodie, Fibonacci pivots, the Central Pivot Range) keep the same inputs but change the arithmetic.

Their appeal is speed and coordination. The whole ladder exists before the session opens, so entries, stops, and targets can be planned in advance, and because many participants compute identical numbers, reactions at P, R1, and S1 are often visible even where the chart shows no other nearby structure. They are reference prices, not predictions: on a strong trend day price can march through the entire ladder, and the pivots' value then is in showing that this is happening, not in stopping it.

## How to calculate floor pivots

Everything derives from three numbers, so the real decision is which session's numbers to feed in.

1. Take the completed prior period's high, low, and close: the prior day for intraday sets, the prior week, month, or year for higher sets.
2. Settle the data convention before computing. [RTH versus ETH](https://www.luxalgo.com/library/concept/rth-vs-eth/) changes the high and low on futures, and 24-hour markets need an explicit day boundary for the close; mismatched conventions are the usual reason two charts disagree.
3. Compute the ladder: P = (H + L + C) / 3, then R1 = 2P - L, S1 = 2P - H, R2 = P + (H - L), S2 = P - (H - L), extending to R3 and S3 with your platform's variant.
4. Roll the set at each period boundary and leave it fixed until the next roll: nothing that prints today changes today's pivots.

## How it's calculated

A central pivot with three resistance and three support levels for the current period, projected from the prior period's high, low, and close.

```
1. Take the prior period's high, low, and close: H_p, L_p, C_p.
2. P = (H_p + L_p + C_p) / 3
3. R1 = 2 × P - L_p and S1 = 2 × P - H_p
4. R2 = P + (H_p - L_p) and S2 = P - (H_p - L_p)
5. R3 = H_p + 2 × (P - L_p) and S3 = L_p - 2 × (H_p - P)
6. Hold every level fixed for the whole period; recompute when a new period opens.
7. For weekly, monthly, or yearly sets, use the prior week's, month's, or year's H_p, L_p, C_p.

  H_p: prior period's high
  L_p: prior period's low
  C_p: prior period's close
  P: central pivot point
  R1: first resistance level
  R2: second resistance level
  R3: third resistance level
  S1: first support level
  S2: second support level
  S3: third support level
```

R3 and S3 formulas vary by source; a common alternative is R3 = P + 2 × (H_p - L_p) and S3 = P - 2 × (H_p - L_p).

On 24-hour markets the session close used (exchange settlement, 5 pm New York, or UTC midnight) shifts every level.

Woodie, Camarilla, and Fibonacci pivots keep the same inputs but change the weightings.

## How traders use it

- As a mean-reversion frame on rotational days: fading pushes into S1 or R1 back toward P, on the read that a [trading range](https://www.luxalgo.com/library/concept/trading-range/) session tends to oscillate around the central pivot.
- As a bias line: holding above P with P defended on dips keeps a long-leaning read, acceptance below flips it, and a one-sided open beyond R1 or S1 warns range traders to stop fading and consider following.
- As a pre-planned ladder for exits and risk: entries at one rung commonly target the next (long at S1, first target P, stretch target R1), fixing the reward-to-risk arithmetic before the session begins.
- As confluence material: a daily level landing on a weekly pivot, a prior extreme, or the [session VWAP](https://www.luxalgo.com/library/concept/session-vwap/) draws far more attention than any single line, and [confluence scoring](https://www.luxalgo.com/library/concept/confluence-and-scoring-systems/) formalizes exactly that stacking.

## Floor Pivots vs other pivot families

- **Camarilla** (https://www.luxalgo.com/library/concept/camarilla/): Camarilla anchors its ladder to the prior close rather than a computed pivot and spaces tiers at fixed fractions of the prior range, with a more prescriptive playbook: fade the H3/L3 ring, trade breaks through H4/L4.
- **Fibonacci Pivots** (https://www.luxalgo.com/library/concept/fibonacci-pivots/): Fibonacci pivots keep the same central P but place supports and resistances at Fibonacci ratios of the prior range (commonly 38.2% and 61.8%) instead of reflecting the raw high and low.
- **Woodie Pivots** (https://www.luxalgo.com/library/concept/woodie-pivots/): Woodie pivots reweight the pivot itself, doubling the close (some versions substitute the current open), so the center leans toward the most recent price rather than the plain three-way average.
- **Central Pivot Range** (https://www.luxalgo.com/library/concept/central-pivot-range/): The Central Pivot Range keeps the floor-pivot P but flanks it with top and bottom central levels built from the high-low midpoint, producing a band whose width practitioners read as a clue to the coming session's character.

## FAQ

### What is the formula for classic pivot points?

From the prior period: P = (high + low + close) / 3. Then R1 = 2P - L, S1 = 2P - H, R2 = P + (H - L), and S2 = P - (H - L). Third levels vary by source; one common form is R3 = H + 2 × (P - L) with S3 = L - 2 × (H - P). The whole set stays fixed for the session.

### Why are my pivot points different from another platform's?

Almost always the inputs, not the math. One platform may use regular-hours data while another uses the full 24-hour session, the daily close may differ (settlement versus last trade, midnight UTC versus New York close), and R3/S3 formulas vary by vendor. Match the session convention and the prior high, low, and close, and the ladders converge.

### Do pivot points work on forex and crypto?

They are widely applied there, with one caveat: a 24-hour market has no natural daily close, so the inputs depend on the chosen day boundary. Many forex traders use the New York 5 pm rollover, and crypto commonly uses midnight UTC. Different boundaries produce different pivots, so consistency matters more than which convention you pick.

### Are floor pivots predictive?

Not mechanically. They are reference prices derived from yesterday, and nothing obliges the market to respect them. Their practical value comes from being computed identically by many participants, which concentrates orders and attention at the same prices. How price behaves at P or R1 is informative about the session's character even when the level fails to hold.

### Which timeframe should pivots be calculated from?

Match the set to your holding period. Day traders usually run daily pivots and keep the weekly set for context, while swing traders lean on weekly and monthly sets. Higher-timeframe pivots are generally treated as more significant, and prices where two sets coincide (a daily R1 on a weekly pivot) are natural candidates for confluence-based plans.

## Implementations in the Library

- Floor Pivots (LuxAlgo): https://www.luxalgo.com/library/indicator/floor-pivots/

## Related concepts

- Pivot Points: https://www.luxalgo.com/library/concept/pivot-points/
- Camarilla: https://www.luxalgo.com/library/concept/camarilla/
- Woodie Pivots: https://www.luxalgo.com/library/concept/woodie-pivots/
- Fibonacci Pivots: https://www.luxalgo.com/library/concept/fibonacci-pivots/
- Central Pivot Range: https://www.luxalgo.com/library/concept/central-pivot-range/

---

Source: https://www.luxalgo.com/library/concept/floor-pivots/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/