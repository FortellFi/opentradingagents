# Final Flag

Also known as: final bull flag, final bear flag, final flag reversal.
A Chart & Candlestick Patterns concept (Reversal chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Final Flag?

A final flag is Al Brooks' term for the last pause in a trend: a late flag whose breakout in the trend direction fails within a few bars and reverses. His list of abbreviations describes it as usually a horizontal pattern after a trend whose breakout often fails and reverses, and a final bull flag as a trading range or triangle late in a bull trend. It can be as small as two consecutive [inside bars](https://www.luxalgo.com/library/concept/inside-bar/).

In Reading Price Charts Bar by Bar, Brooks describes the sequence: a protracted trend forms a horizontal flag that extends sideways for several bars, breaks a [trendline](https://www.luxalgo.com/library/concept/trendline/), then breaks out to a new extreme but quickly reverses within the next few bars. That failed breakout often marks the end of the trend, and the countertrend move that follows usually has at least two legs. The logic is a trap: the sideways flag shows two-sided trading, the breakout draws in late with-trend traders, and their exits fuel the reversal.

The label is earned only in hindsight. Any late flag could be the final one and most flags in a strong trend are not, so Brooks treats it as a setup to act on after the breakout fails, never as a reason to fade a trend in advance. In a [spike and channel](https://www.luxalgo.com/library/concept/spike-and-channel/) trend, the final flag typically forms late in the channel as it flattens.

## How to identify a final flag

The trend's maturity matters as much as the flag itself.

1. Start with an extended trend, ideally one that has printed climactic bars or broken a trendline.
2. Find a late, mostly horizontal flag: a tight trading range, a small triangle, or two inside bars in a row.
3. Watch the breakout to a new trend extreme and judge its follow-through bar by bar.
4. Trigger on the failure: a reversal back into the flag within a few bars of the breakout, with the breakout extreme as invalidation.

## How traders use it

- Reversal entry: trade the failed breakout as price reverses back into the flag, stop beyond the breakout extreme, planning for a two-legged correction rather than an instant new trend.
- Exit signal: trend traders treat a late horizontal flag with a weak breakout as a cue to tighten stops.
- Failed failure: when the reversal itself fails within a bar or so and the breakout resumes, Brooks calls it a failed failure of the final flag, which turns the setup back into a with-trend signal.

## Final flag vs related patterns

- **Bull/bear Flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): An ordinary flag is a continuation pause; the final flag is the one whose breakout fails. The two look identical until the breakout, so position in the trend is the main clue.
- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): A false breakout is any failed break of a level; the final flag is the late-trend case, where the failed with-trend breakout ends the trend's current leg.

## FAQ

### How do you know a flag is the final flag?

Not until its breakout fails. Clues that raise the odds are an extended or climactic trend, a prior trendline break, a sideways rather than sloped flag, and a breakout with weak follow-through.

### What usually happens after a final flag reversal?

Brooks describes a countertrend move of at least two legs as the usual result. Most such reversals become a trading range rather than a new opposite trend, though some do turn the trend.

## Implementations in the Library

- Final Flag (LuxAlgo): https://www.luxalgo.com/library/indicator/final-flag/

## Related concepts

- Head & Shoulders: https://www.luxalgo.com/library/concept/head-and-shoulders/
- Inverse Head & Shoulders: https://www.luxalgo.com/library/concept/inverse-head-and-shoulders/
- Double Top/bottom: https://www.luxalgo.com/library/concept/double-top-bottom/
- Rounding Top/bottom: https://www.luxalgo.com/library/concept/rounding-top-bottom/
- V-top/V-bottom: https://www.luxalgo.com/library/concept/v-top-v-bottom/
- Diamond Top/bottom: https://www.luxalgo.com/library/concept/diamond-top-bottom/
- Island Reversal: https://www.luxalgo.com/library/concept/island-reversal/
- Key Reversal: https://www.luxalgo.com/library/concept/key-reversal/
- Wolfe Waves: https://www.luxalgo.com/library/concept/wolfe-waves/
- Bart Pattern: https://www.luxalgo.com/library/concept/bart-pattern/

---

Source: https://www.luxalgo.com/library/concept/final-flag/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/