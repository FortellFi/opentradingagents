# VSA Test Bar

A Volume & Order Flow concept (VSA (volume spread analysis)) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a VSA test bar?

A test bar is a volume spread analysis (VSA) signal in which price dips into an area where supply previously appeared, on a narrow spread and noticeably low volume, and closes in the middle or upper part of its range. The logic, popularized by Tom Williams and rooted in Wyckoff's reasoning, is that strong hands who have been absorbing stock will mark price down deliberately to see whether sellers remain. If the dip attracts almost no volume, the test succeeded: supply is gone, and the path of least resistance is up. If the dip attracts heavy volume, the test failed, and more work (or lower prices) is needed.

The concept exists because absorption alone does not prove a market is ready to rise. Heavy buying at lows, visible as [stopping volume](https://www.luxalgo.com/library/concept/stopping-volume/) or a [spring](https://www.luxalgo.com/library/concept/spring/)-like shakeout, tells you demand appeared, but not whether sellers are finished. The test is the follow-up question, and its answer is read in the volume, not the price. That is why VSA traders insist volume on a test must be low relative to recent bars, judged against a baseline such as [relative volume](https://www.luxalgo.com/library/concept/relative-volume/) rather than eyeballed.

Traders care about tests because they offer a low-risk entry location: the signal itself defines the invalidation (the test bar's low), and a successful test that is then confirmed by an up bar on expanding volume is one of the classic VSA long entries. Like every single-bar read, though, it depends heavily on context; a "test" in a downtrend with no prior evidence of accumulation is usually just a pullback.

## How to identify a test bar

A valid test needs prior evidence of demand; the bar itself only asks the question.

1. Establish context: recent high-volume down bars that held, a shakeout, or other signs of absorption near a low.
2. Watch for a bar that trades below the prior bar's low or into the earlier high-volume area during the bar.
3. Require low volume, clearly below the recent average and well below the volume of the original supply bars.
4. Require a narrow to moderate spread with the close in the middle or upper third of the bar's range.
5. Wait for the response: a successful test is typically confirmed within a few bars by an up bar closing firm on rising volume. No response, or a slide below the test low, negates the read.

## How traders use it

- As a long entry after accumulation evidence: enter on the confirmation bar following a successful test, with the stop below the test bar's low.
- As a supply gauge on breakouts: a low-volume test back into a broken level is read as confirmation that sellers there are exhausted, similar in spirit to classical [breakout confirmation](https://www.luxalgo.com/library/concept/breakout-confirmation/) via retest.
- As a warning when it fails: a test that draws high volume tells the trader supply is still present, often preceding another leg down or more ranging.
- With discipline about context: Williams-style teaching, echoed in Wyckoff's [nine buying tests](https://www.luxalgo.com/library/concept/nine-buying-selling-tests/), treats the test as one item of evidence within a background of strength, not a standalone buy signal.

## Test bar vs neighboring concepts

- **Spring** (https://www.luxalgo.com/library/concept/spring/): A spring breaks below a defined range low to flush sellers and can print meaningful volume; a test is a quieter, later event that probes on deliberately low volume. Springs are often followed by tests.
- **No Demand / No Supply Bars** (https://www.luxalgo.com/library/concept/no-demand-no-supply-bars/): A no-supply bar shares the low-volume down-bar anatomy but is a passive observation anywhere on the chart. A test is that anatomy in a specific place: probing into prior supply after evidence of accumulation.

## FAQ

### What volume counts as low enough for a test?

There is no fixed threshold. Most practitioners want volume below the recent average and clearly below the volume printed when supply originally appeared; comparing against typical volume for that time of day helps.

### Does a successful test mean price must rally?

No. It shifts the odds by suggesting supply is absent, but no signal is certain. Confirmation by a strong up bar, and invalidation below the test low, keep the trade defined.

### Can tests appear in downtrends?

Bars with test anatomy appear everywhere, but without a background of strength they carry little meaning. Context, as summarized by a [strength/weakness background](https://www.luxalgo.com/library/concept/strength-weakness-background/), is most of the signal.

### Is there a bearish equivalent?

Yes. VSA reads a low-volume push up into prior demand, often called no demand or an upthrust variant, as the mirror-image question asked of buyers.

## Implementations in the Library

- VSA Test Bar (LuxAlgo): https://www.luxalgo.com/library/indicator/vsa-test-bar/

## Related concepts

- Volume Spread Analysis: https://www.luxalgo.com/library/concept/volume-spread-analysis/
- No-demand / No-supply Bars: https://www.luxalgo.com/library/concept/no-demand-no-supply-bars/
- Stopping Volume: https://www.luxalgo.com/library/concept/stopping-volume/
- Climactic Action: https://www.luxalgo.com/library/concept/climactic-action/
- Strength/weakness Background: https://www.luxalgo.com/library/concept/strength-weakness-background/

---

Source: https://www.luxalgo.com/library/concept/vsa-test-bar/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/