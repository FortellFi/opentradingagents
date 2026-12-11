# Gap-and-go

A Chart & Candlestick Patterns reference entry (Gap taxonomy) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is Gap-and-go?

Gap-and-go is a momentum day-trading setup built on an opening gap that refuses to fill. A stock opens sharply away from the prior close, usually on a catalyst such as earnings or news, and instead of reverting it keeps moving in the gap's direction through the morning session. The premise is that the gap represents a genuine repricing: early sellers fading the move get run over, and the failure of the [gap fill](https://www.luxalgo.com/library/concept/gap-fill/) becomes fuel for continuation.

In the common execution, traders qualify the gap before the bell (a real catalyst, premarket volume far above the stock's norm) and then enter on strength after the open, typically on a break of the premarket high or the opening-range high, rather than buying the open blind. The setup is the intraday cousin of the classical breakaway gap: the same one-sided conviction, compressed into a single session.

The name comes from modern retail day-trading rather than the classical charting literature; it spread through US equity momentum communities in the 2000s and 2010s, where small-cap stocks gapping on news supplied a daily stream of candidates. The underlying observation is much older. Edwards and Magee's gap taxonomy treated the breakaway variety as the start of a move rather than an anomaly to fade, and Japanese candlestick analysis reads gaps as windows that should act as support beneath an advance, a thread that survives in modern [candlestick patterns](https://www.luxalgo.com/library/concept/candlestick-patterns/) work.

The mechanics reward preparation over reaction. The first minutes decide the trade: buyers defending the opening price, a shallow first pullback that prints as a tight flag above the gap, then a push through the premarket high, frequently on a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/), is the sequence longs want to see. The mirror image in a gap down defines the short version. What kills the setup is equally specific: immediate trade back inside the gap toward the prior close hands the session to the fill playbook, and a failed trigger break that closes back inside its launch range warns that the crowd chasing the open is the one trapped.

## How to identify a gap-and-go setup on a chart

Identification starts before the bell and confirms in the first minutes of the regular session.

1. Premarket, find stocks set to open well away from the prior close on an identifiable catalyst such as earnings, guidance, or news; a gap without a reason is a fade candidate, not a go candidate.
2. Check participation: premarket volume should be a large multiple of the stock's usual early activity, evidence that the repricing has real order flow behind it.
3. After the open, watch the opening price: a go candidate holds above it, and the first pullback stays shallow, often forming an [inside bar](https://www.luxalgo.com/library/concept/inside-bar/) or a small flag above the gap.
4. Wait for the trigger: a break of the premarket high or opening-range high on expanding volume, ideally a decisive full-bodied bar rather than a stalling wick.
5. Disqualify fast: if the first minutes trade back into the gap toward the prior close, the go scenario is off and the session belongs to the fill playbook.

## How traders use it

- As a long momentum entry: an up gap that holds above the open, then breaks the premarket or opening-range high, with the stop under the low of the consolidation that preceded the break.
- As a filter in reverse: if price starts filling the gap in the first minutes, the go scenario is off, and many traders flip to the fade playbook or stand aside.
- As a scan: gappers beyond a minimum percentage with elevated relative volume and a fresh catalyst form the morning watchlist from which individual setups are picked.
- For exit management: into a parabolic first-hour extension, exhaustion prints such as a [doji](https://www.luxalgo.com/library/concept/doji/) at the highs or a [two-bar reversal](https://www.luxalgo.com/library/concept/two-bar-reversal/) are common cues to take profit or tighten stops rather than round-trip the move.
- On the short side: gap-downs that hold below the open and break the premarket low mirror the long playbook, with borrow availability and halt risk as added practical constraints.

## Gap-and-go vs adjacent patterns

- **Gap Fill** (https://www.luxalgo.com/library/concept/gap-fill/): The two opposite resolutions of the same open: go means the gap holds and extends, fill means price rotates back toward the prior close. Behavior around the opening price in the first minutes usually reveals which playbook is live.
- **Wide-range Bar** (https://www.luxalgo.com/library/concept/wide-range-bar/): A wide-range bar expresses one-sided conviction inside traded prices, while a gap expresses it as a span nobody traded. Gap-and-go days often chain the two: the gap sets the stage and wide-range bars carry the move.
- **Ascending/descending/symmetrical Triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): Triangle breakouts build pressure gradually and leave a visible base for stops; gap-and-go compresses the repricing into the open itself, so structure has to form after entry rather than before it.

## FAQ

### What is the difference between gap-and-go and gap fill?

They are the two opposite resolutions of the same open. Gap-and-go means the gap holds and price extends in the gap's direction; gap fill means price reverses and trades back toward the prior close. Neither outcome is the default: which one plays out depends on the catalyst, participation, and how price behaves around the open, which is why traders wait for early confirmation instead of assuming either.

### What makes a gap-and-go setup stronger?

Commonly cited factors are a real catalyst behind the gap, unusually high relative volume in the premarket, price holding above the opening price on the first pullback, and a clean break of the premarket high. None of these guarantees continuation; they simply stack evidence that the repricing has committed participants behind it rather than a thin, easily faded print.

### What time of day do gap-and-go setups trade?

The setup is concentrated in the first 30 to 90 minutes, when the gap's order flow is resolving. Most practitioners either have the trade working early or drop the ticker; the behavior the playbook describes is an opening phenomenon, not an all-day condition.

### How big does the gap need to be for gap-and-go?

There is no universal threshold. Scanners commonly demand at least a few percent, scaled against the stock's normal daily range, so a move that would be noise in a volatile name still qualifies in a quiet one. Very large gaps cut both ways: more fuel behind the move, but also more temptation for holders to sell into the open.

### Does gap-and-go work outside stocks?

It is primarily an equities playbook, because single stocks gap on discrete news while their exchanges are closed. Continuous markets such as major forex pairs rarely gap except across weekends, and index futures gap less and behave differently around their session opens, so the setup translates only partially.

### What invalidates a gap-and-go trade?

Loss of the opening price and trade back inside the gap are the standard invalidation. Many traders also abandon the idea if the trigger break fails on its first attempt and price closes back inside the range that launched it, treating the failed break as information rather than a dip to buy.

## Related concepts

- Gap Fill: https://www.luxalgo.com/library/concept/gap-fill/
- Common Gap: https://www.luxalgo.com/library/concept/common-gap/
- Breakaway Gap: https://www.luxalgo.com/library/concept/breakaway-gap/
- Runaway Gap: https://www.luxalgo.com/library/concept/runaway-gap/
- Exhaustion Gap: https://www.luxalgo.com/library/concept/exhaustion-gap/
- Weekend Gap: https://www.luxalgo.com/library/concept/weekend-gap/

---

Source: https://www.luxalgo.com/library/concept/gap-and-go/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/