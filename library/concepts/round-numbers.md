# Round Numbers

Also known as: 00, quarter levels 25/50/75, big figures, psychological levels.
A Support/Resistance & Levels concept (Horizontal S/R) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Round Numbers?

Round numbers, often called psychological levels, are prices ending in zeros or clean fractions: 1.1000 in FX (a big figure, with the double-zero 00 levels and the 25/50/75 quarter grid between them), $100 in a stock, thousand-point marks in an index. They act as ready-made [support and resistance](https://www.luxalgo.com/library/concept/s-r-zone/) because humans and the systems they configure anchor to memorable prices. Limit orders, take-profits, and stop-losses pile up at round figures, so a shelf of standing interest exists there before any chart history does; order concentration at round increments is among the better-documented regularities in market microstructure research.

The order-book evidence is unusually direct. Carol Osler's studies of a major FX dealer's orders found take-profits bunched precisely at round numbers and stop-losses just beyond them, which fits two familiar behaviors: price reversing at figures more often than chance suggests, and running fast once a figure breaks as stops behind it fire.

What counts as round scales with the instrument: every 100 pips in a major FX pair, whole and half dollars on a low-priced stock, thousand-dollar steps in bitcoin. More trailing zeros generally means more attention. Round numbers also gain weight from the options market, since strikes sit on clean increments and hedging around large [option strike walls](https://www.luxalgo.com/library/concept/option-strike-walls/) can pin price near a figure into expiry. These are tendencies, not rules; round numbers break constantly.

They are also the only levels needing no history and no judgment: every participant sees the same grid, making figures natural coordination points and obvious targets. Sweeps that run a figure by a few ticks before reversing are common enough that experienced traders treat the number as a zone, not a line, grading interactions there as at any [support level](https://www.luxalgo.com/library/concept/support-level/) or [resistance level](https://www.luxalgo.com/library/concept/resistance-level/).

## How to mark round numbers on a chart

Nothing needs detecting; the work is choosing grid density to fit the instrument and timeframe.

1. Identify the instrument's natural increments: 00 big figures and 50 half-figures in FX, whole and half dollars on cheaper stocks, hundreds and thousands on indexes and crypto.
2. Draw the grid across the visible range and thin it when lines crowd the chart; levels with more trailing zeros stay, finer subdivisions go first.
3. Highlight figures that coincide with independently derived levels such as [prior period levels](https://www.luxalgo.com/library/concept/prior-period-levels/), [floor pivots](https://www.luxalgo.com/library/concept/floor-pivots/), or a [Fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/); confluence upgrades both.
4. Treat each figure as untested until price interacts with it, then grade the reaction using the same [level interaction rules](https://www.luxalgo.com/library/concept/level-interaction-rules/) as anywhere else: rejection, absorption, or acceptance through.

## How traders use it

- As a pre-drawn level map: mark the 00 and 50 grid, or the instrument's equivalent, ahead of time and treat reactions there like reactions at any untested level, fading or breakout-trading only with confirmation.
- For stop and target hygiene: stops parked exactly at the figure sit inside an obvious pool of resting orders, so many traders place stops beyond the number and targets slightly in front of it, accepting that price can stall just short of the mark.
- As confluence: a round number that coincides with an independent technical level, a prior day high or a pivot, upgrades both; measured targets are commonly nudged to sit just in front of the nearest figure.
- As breakout fuel: once a defended figure gives way, stops stacked beyond it tend to accelerate the move, so breakout traders distinguish the first tick through a number from acceptance beyond it.
- As session context: a figure near one of the [period opens](https://www.luxalgo.com/library/concept/period-opens/) frames early bias, and into expiries price can gravitate toward strike-heavy figures under two-sided hedging flows.

## Round Numbers vs other pre-drawn levels

- **S/R Zone** (https://www.luxalgo.com/library/concept/s-r-zone/): Classic zones are earned by prior reactions; round numbers exist before the first trade prints. Both work best as areas, and a figure inside an established zone is the stronger case.
- **Floor Pivots** (https://www.luxalgo.com/library/concept/floor-pivots/): Both are known before the open, but pivots derive from the prior day's range and close and move every session; the round-number grid is fixed by the number system itself.
- **Option Strike Walls** (https://www.luxalgo.com/library/concept/option-strike-walls/): Strikes sit on clean increments, so walls and figures usually coincide. The wall adds positioning data, open interest at the strike, to the number's psychology, and the two are watched together into expiry.
- **Prior Period Levels** (https://www.luxalgo.com/library/concept/prior-period-levels/): Yesterday's high or last week's low mark where the auction actually turned; a figure marks where interest is merely expected. When the two land within a few ticks, traders treat the shared area as one stronger level.

## FAQ

### Why do round numbers act as support and resistance?

Because order flow concentrates there. People think, quote, and place orders in round terms: take-profits at $100, stops just under 1.2000, strikes on clean increments. That concentration creates real supply and demand at the level without any prior chart history. The effect is well documented in microstructure research, but it is a bias in where orders sit, not a promise the level holds.

### Which round numbers matter most?

It scales with the instrument. FX traders watch big figures like 1.1000 plus the 25/50/75 quarter levels; equity traders watch whole, half, and ten-dollar marks; index and crypto traders watch hundred and thousand steps. Generally the more trailing zeros, the more eyes on the level, and a figure gains further weight when it lines up with independent technical levels. All of them fail regularly, so most traders still wait for an actual reaction at the level before acting on it.

### What are the quarter levels in forex?

The 25, 50, and 75 marks between big figures: 1.1025, 1.1050, 1.1075. Intraday traders use them as a finer grid between figures 100 pips apart; the 50 is usually treated as strongest, though all are minor next to the 00 itself.

### Do stop hunts at round numbers really happen?

Order-book studies show stops genuinely bunch at and beyond figures, so probes a few ticks past a number that then reverse have a mechanical explanation. Whether a given sweep is deliberate is usually unknowable; either way, expect extra volatility right at the figure.

### Should a stop-loss go exactly at a round number?

Convention says no. Stops at the exact figure sit where sweeps most often reach, so common practice is a buffer beyond the number, or structure-based invalidation instead. That trades slightly worse risk-reward for fewer shakeouts; it shifts the failure mode rather than removing it.

### Do round numbers matter in every market?

The bias appears wherever humans quote prices, but its strength varies. FX order-book studies give the most direct evidence; round-figure attention is easy to see in equities and crypto. In instruments dominated by model-driven flow the effect can be faint, so verify it per market.

## Implementations in the Library

- Round Numbers (LuxAlgo): https://www.luxalgo.com/library/indicator/round-numbers/

## Related concepts

- S/R Zone: https://www.luxalgo.com/library/concept/s-r-zone/
- Level Interaction Rules: https://www.luxalgo.com/library/concept/level-interaction-rules/
- Level Clustering Algorithms: https://www.luxalgo.com/library/concept/level-clustering-algorithms/
- Support Level: https://www.luxalgo.com/library/concept/support-level/
- Resistance Level: https://www.luxalgo.com/library/concept/resistance-level/
- Level Freshness & Decay: https://www.luxalgo.com/library/concept/level-freshness-and-decay/
- Role Reversal: https://www.luxalgo.com/library/concept/role-reversal/
- Malaysian SnR: https://www.luxalgo.com/library/concept/malaysian-snr/

---

Source: https://www.luxalgo.com/library/concept/round-numbers/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/