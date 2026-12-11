# Auction Failure

A Volume & Order Flow concept (Market profile / auction theory) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is auction failure?

Auction failure is the Market Profile term for a directional probe that fails to do its job. In auction theory, price moves directionally to advertise for business: an auction higher continues as long as higher prices keep attracting buyers, and it fails when the advertisement instead attracts sellers or attracts nothing at all. The failure is visible as a push beyond a meaningful reference, such as a prior high or low, a range extreme, or the [initial balance](https://www.luxalgo.com/library/concept/initial-balance/), that finds no follow-through participation and returns promptly back inside.

The concept matters because auction failures are information-rich. A market that probes above a prior high and fails has just tested the one question every breakout trader was asking, and answered it. Participants who bought the probe are trapped, responsive sellers have shown they will defend the area, and the market frequently rotates back toward the other side of its range to test the opposite extreme. Many profile traders consider a failed auction at one extreme the single best context for a trade toward the other.

Auction failure is the profile-native framing of what bar-chart traders call a [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) and what liquidity-focused traders describe as a sweep. The auction version adds a diagnostic layer: it asks whether the probe generated volume and time acceptance beyond the reference, not merely whether price ticked beyond it, and it distinguishes failure through rejection, where responsive traders fade the probe aggressively, from failure through abandonment, where the probe simply finds no interest.

## How to identify an auction failure

The read combines a reference, a probe beyond it, and evidence that the probe was not accepted.

1. Mark the reference being auctioned: a prior session high or low, the initial balance extreme, a range boundary, or the edge of the prior [value area](https://www.luxalgo.com/library/concept/value-area/).
2. Watch the probe beyond it. Acceptance looks like time spent and volume built beyond the reference; failure looks like a brief excursion on thin participation that cannot hold.
3. Rejection-type failures often print [excess](https://www.luxalgo.com/library/concept/excess/), a tail of quickly-rejected prices at the extreme, and sometimes a completed [swing failure pattern](https://www.luxalgo.com/library/concept/swing-failure-pattern/) on the bar chart.
4. Confirmation is the return: price trades back through the reference and holds on the original side, often accelerating as trapped breakout positions unwind.
5. Grade the failure by what follows. A failure at one range extreme with responsive activity behind it commonly targets the opposite extreme or at least the middle of the range.

## How traders use it

- As a fade trigger at range extremes: a failed auction above a prior high is a common short entry with the stop beyond the failure extreme and targets back into or across the range.
- As a breakout filter: traders waiting for genuine range expansion demand acceptance beyond the reference before joining, treating quick failures as proof the market is still in balance (see [balance vs imbalance](https://www.luxalgo.com/library/concept/balance-vs-imbalance/)).
- As directional context for the rest of the session: a failed auction early in the day, especially off the initial balance, often sets the rotation that dominates the remaining hours.
- With honest limits: not every failure reverses far. Some markets fail at an extreme, rotate partway, and re-auction in the original direction later in the session, so profit-taking rules matter as much as the entry read.
- In confluence with order flow: a failure accompanied by heavy volume absorbed at the extreme is generally a stronger signal than one on thin holiday-grade participation, where the lack of follow-through may just reflect absent players.

## Auction failure vs neighboring concepts

- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): A false breakout is the bar-chart description of the same event. Auction failure adds the acceptance test, asking whether time and volume built beyond the level, rather than judging by price alone.
- **Excess** (https://www.luxalgo.com/library/concept/excess/): Excess is the print a rejection-type failure leaves behind: a tail of quickly-refused prices at the extreme. Auction failure is the event; excess is one of its footprints.
- **Liquidity Sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): A liquidity sweep explains the same reversal through resting stops being taken before the true move. The auction framing explains it through failed advertisement; many traders find the two readings converge on the same trades.

## FAQ

### Is an auction failure the same as a false breakout?

They describe the same market event from different frameworks. The auction version emphasizes acceptance, whether time and volume built beyond the reference, rather than the simple fact that price poked through and came back.

### How long should price hold beyond a level before failure is ruled out?

There is no universal cutoff. Profile traders commonly use time-based acceptance, such as holding beyond the reference for one or more 30-minute periods with volume building, and treat quicker returns as failures.

### Do auction failures always lead to a full range rotation?

No. The opposite extreme is a common destination but partial rotations that stall mid-range happen regularly, which is why many traders scale out at interim references like the point of control.

### Can an auction fail without leaving a tail?

Yes. Abandonment-type failures, where the probe simply finds no participation, can end with a weak, flat extreme rather than a sharp rejection tail, and those extremes are often revisited later.

## Implementations in the Library

- Auction Failure (LuxAlgo): https://www.luxalgo.com/library/indicator/auction-failure/

## Related concepts

- Auction Market Theory: https://www.luxalgo.com/library/concept/auction-market-theory/
- Initial Balance: https://www.luxalgo.com/library/concept/initial-balance/
- TPO Profile: https://www.luxalgo.com/library/concept/tpo-profile/
- Single Prints: https://www.luxalgo.com/library/concept/single-prints/
- Poor High/poor Low: https://www.luxalgo.com/library/concept/poor-high-poor-low/
- Unfinished Auction: https://www.luxalgo.com/library/concept/unfinished-auction/
- Excess: https://www.luxalgo.com/library/concept/excess/
- Balance vs Imbalance: https://www.luxalgo.com/library/concept/balance-vs-imbalance/
- Rotation Factor: https://www.luxalgo.com/library/concept/rotation-factor/
- One-timeframing: https://www.luxalgo.com/library/concept/one-timeframing/

---

Source: https://www.luxalgo.com/library/concept/auction-failure/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/