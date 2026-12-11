# Supply & Demand Zones

Also known as: rally-base-rally, rally-base-drop, drop-base-drop, drop-base-rally.
A Support/Resistance & Levels concept (Supply & demand methodology) in the LuxAlgo Library, with 6 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Supply & Demand Zones?

Supply and demand zones mark the origins of imbalanced moves. A demand zone is a small consolidation, called a base, that price left with an impulsive rally; a supply zone is a base that price left with an impulsive drop. The methodology names four formations by their leg-base-leg sequence: rally-base-rally (continuation) and drop-base-rally (reversal) create demand zones, while drop-base-drop (continuation) and rally-base-drop (reversal) create supply zones.

The premise is that a fast, one-sided departure leaves unfinished business: orders at the base that never got filled before price ran away. A return to the zone is the scenario in which that interest, or interest like it, gets another chance to act. Quality is judged by the strength of the departure ([wide-range candles](https://www.luxalgo.com/library/concept/wide-range-bar/), ideally [breaking structure](https://www.luxalgo.com/library/concept/break-of-structure/)), how little time price spent at the base, whether the zone is still fresh, and its [curve position](https://www.luxalgo.com/library/concept/curve-position/) within the larger range.

The approach matters because it inverts classical support and resistance logic. An [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/) earns credibility through repeated touches; a supply or demand zone is considered strongest before it is touched at all, with each revisit consuming the resting interest that defined it. That gives the method clean bookkeeping (zones get used up and retired) and clean risk framing, since the far edge of the zone defines the stop. It guarantees nothing: impulsive departures are far easier to see in hindsight than in real time.

## How to identify supply and demand zones

The zone is found by working backward from an impulsive move to the consolidation that launched it.

1. Find the departure. Look for a run of strong, one-directional candles leaving an area quickly; a slow drift away does not qualify. Departures that break a prior swing point carry more weight.
2. Locate the base. Immediately before the departure there should be a compact consolidation, often just one to a handful of candles of overlapping range. That base is the zone.
3. Draw the edges. Place the distal line at the base's far extreme (lowest wick of a demand base, highest wick of a supply base) and the proximal line at the near edge, commonly the candle bodies. Conventions vary; pick one and apply it consistently.
4. Classify and grade. Label the sequence (rally-base-rally, rally-base-drop, drop-base-drop, drop-base-rally), then grade the zone on departure strength, time at base, freshness, and position on the curve.

## How traders use it

- For set-and-forget entries: a limit order at the proximal edge with the stop beyond the distal edge, accepting more failed touches in exchange for best price and a fixed, known risk per attempt.
- For confirmation entries: wait for the first [retest](https://www.luxalgo.com/library/concept/retest/) of a fresh zone and require a visible reaction, such as a rejection wick or a lower-timeframe structure shift, before committing; the fill is worse but the evidence is real.
- For target selection: longs from demand are commonly aimed at the next opposing supply zone and shorts from supply at the next demand, so the zone map supplies both ends of the trade.
- For bookkeeping: zones are marked consumed once price trades cleanly through them, and [zone scoring and refinement](https://www.luxalgo.com/library/concept/zone-scoring-and-refinement/) frameworks rank the survivors by freshness, departure strength, and higher-timeframe alignment.

## Supply & Demand Zones vs related concepts

- **Bullish/bearish Order Block** (https://www.luxalgo.com/library/concept/bullish-bearish-order-block/): The Smart Money Concepts analogue, drawn from the last opposing candle before a displacement rather than from a base. The two often mark overlapping areas while following different drawing and mitigation rules.
- **S/R Zone** (https://www.luxalgo.com/library/concept/s-r-zone/): Touch-based rather than origin-based. An S/R zone gains standing from repeated reactions; a supply or demand zone is prized fresh and conventionally weakened by every test.
- **Fair Value Gap** (https://www.luxalgo.com/library/concept/fair-value-gap/): An imbalance inside the departure itself, defined by a three-candle gap, rather than the consolidation the move departed from. The two frequently appear together, with gaps stacked just beyond a base.

## FAQ

### What do rally-base-rally and drop-base-rally mean?

They describe the sequence around the base. Rally-base-rally means price rallied, paused, and rallied on, leaving a continuation demand zone. Drop-base-rally means price fell into a base and reversed upward, a reversal demand zone. Their mirrors, drop-base-drop and rally-base-drop, create the supply-side versions. Many practitioners grade reversal formations at range extremes highest.

### Should I enter at the first touch of a supply or demand zone?

Two schools exist. Set-and-forget rests a limit order at the proximal edge before price arrives, taking the best available price and a predefined stop but eating more outright failures. Confirmation entry waits for the touch plus a visible reaction, filtering some losers at the cost of worse fills and missed trades. Neither removes the core risk: fresh zones still fail.

### How long does a supply or demand zone stay valid?

There is no expiry date; validity is behavioral. A zone is treated as consumed once price trades decisively through it and as degraded by each test that eats into the interest it represents. Age matters less than freshness, though many traders also retire zones created under market conditions that clearly no longer apply.

### Why does the move away from the zone need to be impulsive?

The impulse is the evidence. A fast, one-sided exit implies orders went unfilled at the base, which is the entire reason a return might find interest waiting there. A gradual drift away implies the auction finished its business and left nothing behind. Departure strength is the primary quality filter in most zone-grading approaches.

### Do supply and demand zones work on all timeframes?

The pattern is fractal: bases and impulsive departures print on everything from one-minute to monthly charts. Higher-timeframe zones are generally treated as more meaningful because more participation built them, while intraday zones are plentiful but noisier. A common compromise locates zones on a higher timeframe and times entries inside them on a lower one.

## Implementations in the Library

- Supply Demand Profiles (LuxAlgo): https://www.luxalgo.com/library/indicator/supply-demand-profiles/
- Rally Base Drop Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/rally-base-drop-signals/
- Rally Base Drop SND Pivots (LuxAlgo): https://www.luxalgo.com/library/indicator/rally-base-drop-snd-pivots/
- Supply and Demand Daily (LuxAlgo): https://www.luxalgo.com/library/indicator/supply-and-demand-daily/
- Supply and Demand Anchored (LuxAlgo): https://www.luxalgo.com/library/indicator/supply-and-demand-anchored/
- Supply and Demand Visible Range (LuxAlgo): https://www.luxalgo.com/library/indicator/supply-and-demand-visible-range/

## Related concepts

- Zone Scoring & Refinement: https://www.luxalgo.com/library/concept/zone-scoring-and-refinement/
- Curve Position: https://www.luxalgo.com/library/concept/curve-position/

---

Source: https://www.luxalgo.com/library/concept/supply-and-demand-zones/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/