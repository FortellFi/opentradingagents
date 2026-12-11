# Unfinished Auction

A Volume & Order Flow concept (Market profile / auction theory) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an unfinished auction?

An unfinished auction is a directional move that ended without the signature of proper completion. In auction theory a move is finished when price probes far enough to attract the opposite side and gets decisively rejected, leaving [excess](https://www.luxalgo.com/library/concept/excess/), a tail of briefly-traded prices at the extreme. When a high or low instead forms flat and heavily traded, with no tail, the auction is judged incomplete: it stopped because of exhaustion, the session clock, or a temporary absence of participants, not because the market found and refused a price. Traders often call the resulting reference unfinished business.

The concept matters because unfinished auctions behave like magnets. The market's job, in the auction framework, is to complete its auctions; an extreme that never got properly tested leaves an open question, and markets tend to return to open questions. The [poor high or poor low](https://www.luxalgo.com/library/concept/poor-high-poor-low/) is the most cited form: a blunt, multi-TPO extreme, often built by late momentum traders piling in just as the move dies, that subsequent sessions frequently revisit and trade through, a process traders call repairing the poor structure.

The idea generalizes beyond session extremes. Naked points of control, untouched gap edges, and other references left behind without a proper test all get folded into the same mental map: places the auction has reason to revisit. None of these references comes with a schedule; repair can happen within hours or weeks later, and strong trends can leave unfinished structure behind indefinitely.

## How to identify an unfinished auction

The read is made at extremes, by the absence of the completion signature.

1. Examine the session or swing extreme on a [TPO profile](https://www.luxalgo.com/library/concept/tpo-profile/): a finished auction shows a tail of [single prints](https://www.luxalgo.com/library/concept/single-prints/); an unfinished one shows stacked TPOs right at the extreme.
2. On candles, look for flat, repeated highs or lows at the same tick with small or absent wicks, often several bars sharing an identical extreme.
3. Check how the extreme formed: a slow grind into the level that simply stops, or an extreme printed at the closing bell, leans unfinished; a fast probe violently rejected leans finished.
4. Corroborate with volume: heavy trade at the exact extreme suggests two-sided business was still being done when the move stopped, supporting the unfinished read.
5. Log the level. Unfinished extremes are forward references; the actionable moment is usually the later revisit, not the moment of formation.

## How traders use it

- As targets: unfinished extremes above or below current price serve as destination candidates for subsequent sessions, and traders holding positions toward one often leave runners on until the structure is repaired.
- As a fade filter: shorting into a poor high is popular but risky, because the repair process frequently trades slightly through the old extreme first; many traders wait for the repair and rejection rather than fading the first touch.
- In session preparation: profile traders maintain a running list of unrepaired references, including poor highs and lows and [naked POCs](https://www.luxalgo.com/library/concept/naked-poc/), and rank them as the day's likely destinations.
- As trend fuel: a trend that keeps leaving finished, excess-marked extremes behind is auctioning cleanly, while one leaving repeated unfinished structure is storing up return trips, which some traders read as fragility.
- With honest limits: revisit tendencies are probabilistic and unscheduled. Some unfinished business never gets repaired, and the concept says nothing about timing, so it frames targets and context rather than generating standalone entries.

## Unfinished auction vs related references

- **Excess** (https://www.luxalgo.com/library/concept/excess/): Excess is the completion signature, a rejected tail at the extreme. An unfinished auction is defined by its absence: the extreme formed without any decisive test and refusal.
- **Poor High / Poor Low** (https://www.luxalgo.com/library/concept/poor-high-poor-low/): The poor high or low is the most common concrete print of an unfinished auction: a flat, heavily traded session extreme. Unfinished auction is the broader condition; poor structure is its best-known instance.
- **Unfinished Business** (https://www.luxalgo.com/library/concept/unfinished-business/): Unfinished business is the trader's shorthand for the whole family of references left behind without completion, including poor structure and naked POCs. The unfinished auction is the underlying auction-theory event that creates them.

## FAQ

### Does an unfinished auction have to be revisited?

No. The tendency to revisit is real enough that traders map these levels, but it is probabilistic, comes with no timetable, and strong trends can leave unfinished structure behind for a long time or permanently.

### What is the difference between an unfinished auction and a poor high?

A poor high is one specific print of the condition: a flat, tail-less session high. Unfinished auction is the general concept and also covers poor lows, untested references, and extremes cut off by the close.

### How is repair traded?

Repair usually means price returns and trades slightly through the old extreme, finally completing the auction there. Common tactics are targeting the level from a distance, then watching the post-repair reaction for a rejection or acceptance signal.

### Can an extreme formed at the session close be trusted?

Generally less than one formed intra-session, because the clock, not the auction, ended the move. Many profile traders treat closing-bell extremes as unfinished by default.

## Implementations in the Library

- Unfinished Auction (LuxAlgo): https://www.luxalgo.com/library/indicator/unfinished-auction/

## Related concepts

- Auction Market Theory: https://www.luxalgo.com/library/concept/auction-market-theory/
- Initial Balance: https://www.luxalgo.com/library/concept/initial-balance/
- TPO Profile: https://www.luxalgo.com/library/concept/tpo-profile/
- Single Prints: https://www.luxalgo.com/library/concept/single-prints/
- Poor High/poor Low: https://www.luxalgo.com/library/concept/poor-high-poor-low/
- Excess: https://www.luxalgo.com/library/concept/excess/
- Balance vs Imbalance: https://www.luxalgo.com/library/concept/balance-vs-imbalance/
- Rotation Factor: https://www.luxalgo.com/library/concept/rotation-factor/
- One-timeframing: https://www.luxalgo.com/library/concept/one-timeframing/
- Day-type Taxonomy: https://www.luxalgo.com/library/concept/day-type-taxonomy/

---

Source: https://www.luxalgo.com/library/concept/unfinished-auction/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/