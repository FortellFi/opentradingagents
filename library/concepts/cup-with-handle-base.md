# Cup-with-handle Base

A Chart & Candlestick Patterns concept (O'Neil base taxonomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Cup-with-handle Base?

The cup-with-handle base is the flagship pattern of William O'Neil's growth-stock methodology, described in How to Make Money in Stocks. A leading stock corrects off a high, rounds out a U-shaped bottom over a number of weeks, recovers toward the old high, and then drifts down one final time in a short, shallow handle before breaking out. The cup shows the correction being absorbed; the handle is the last shakeout of weak holders before the advance resumes.

The IBD specification is unusually concrete for a chart pattern. The base is generally expected to run at least about seven weeks when a handle is present, with cup depth commonly in the 12 to 33 percent range in normal markets and deeper in bear markets. The handle should form in the upper half of the base, drift downward on contracting volume for a week or more, and stay proportionate, typically retracing only modestly. The buy point is the handle's high plus a small margin, and a valid [breakout](https://www.luxalgo.com/library/concept/breakout/) is expected on volume around 40 to 50 percent above average, the same demand test covered under [volume at breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/).

Traders care because the pattern encodes a supply story rather than a shape for its own sake. The rounded low reflects gradual accumulation, the quiet handle with [volume dry-up](https://www.luxalgo.com/library/concept/volume-dry-up/) shows selling pressure exhausted near the highs, and the high-volume pivot clears the last overhead supply. It is the O'Neil taxonomy's most common valid base and the template against which the others in [O'Neil base analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) are judged.

## How to identify a cup-with-handle base on a chart

Work on a weekly chart first; the proportions are the pattern.

1. Require a prior uptrend worth correcting, conventionally a gain of about 30 percent or more before the base begins.
2. Trace a U-shaped cup rather than a sharp V, with depth typically 12 to 33 percent from the left-side high in normal market conditions.
3. Check duration: the structure generally spans at least about seven weeks, with the handle itself lasting a week or more.
4. Find the handle in the upper half of the base, drifting down along its lows on notably light volume; a handle that slopes upward or forms deep in the base is a flaw.
5. Set the pivot just above the handle's high and demand a strong volume expansion on the move through it.
6. Reject loose versions: wide weekly swings inside the cup, a handle deeper than roughly the low teens in percent, or breakouts on quiet volume all reduce the odds.

## How traders use it

- Pivot buying: the standard application is buying the push through the handle high within a small buy zone above it, avoiding both early entries inside the handle and chases far past the pivot.
- Quality grading: depth, tightness, and volume behavior are graded before the breakout; shallow, tight cups with quiet handles in strong markets historically outperform deep, loose ones in IBD's own studies of past leaders.
- Risk control: the methodology pairs every pivot buy with a fixed maximum loss, conventionally 7 to 8 percent below the purchase price, because a proper base failing quickly is itself information.
- Confirmation stacking: practitioners often require supporting evidence such as a rising relative strength line or a prior [pocket pivot](https://www.luxalgo.com/library/concept/pocket-pivot/) inside the base before trusting the breakout.
- With limits: the pattern is heavily publicized, failure and shakeout rates around obvious pivots are material, and hindsight makes many ordinary corrections look like cups, so rule adherence matters more than pattern spotting.

## Cup with handle vs. related structures

- **Cup and Handle** (https://www.luxalgo.com/library/concept/cup-and-handle/): The generic cup and handle is the same shape treated as a classical pattern on any instrument; the O'Neil base adds strict depth, length, handle, and volume rules aimed specifically at growth-stock leadership.
- **Double-bottom Base** (https://www.luxalgo.com/library/concept/double-bottom-base/): The double-bottom base carves a W with a second undercut low instead of a rounded U, and its buy point comes off the middle peak rather than a handle.
- **Flat Base** (https://www.luxalgo.com/library/concept/flat-base/): A flat base is shallower and shorter, moving sideways within about 15 percent; it often forms as the next base after a cup-with-handle breakout advances.

## FAQ

### Is the handle required?

No; O'Neil's taxonomy includes cups without handles, which use the left-side high as the pivot. Handles are considered desirable because the final shakeout tends to improve breakout quality.

### What invalidates a cup with handle?

Common defects include a V-shaped low, a handle in the lower half of the base, a handle that wedges upward, excessive depth for the market environment, and a breakout attempt on weak volume.

### Where does the stop go?

IBD practice caps the loss at 7 to 8 percent below the buy point regardless of chart structure, on the logic that correctly bought breakouts from sound bases should not fall that far.

### How reliable is the pattern?

It is a tendency backed by O'Neil's historical studies of leading stocks, not a certainty. Plenty of textbook cups fail, especially in weak general markets, which the methodology addresses by gating buys on market direction.

## Implementations in the Library

- Cup-with-Handle Base (LuxAlgo): https://www.luxalgo.com/library/indicator/cup-with-handle-base/

## Related concepts

- Flat Base: https://www.luxalgo.com/library/concept/flat-base/
- Double-bottom Base: https://www.luxalgo.com/library/concept/double-bottom-base/
- Ascending Base: https://www.luxalgo.com/library/concept/ascending-base/
- IPO Base: https://www.luxalgo.com/library/concept/ipo-base/
- O'Neil Base Analysis: https://www.luxalgo.com/library/concept/oneil-base-analysis/

---

Source: https://www.luxalgo.com/library/concept/cup-with-handle-base/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/