# Astro Cycles

Also known as: lunar cycles, Bradley siderograph — no robust evidence.
A Time, Sessions & Seasonality concept (Cycle analysis) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Astro Cycles?

Astro cycles is the umbrella term for market-timing methods based on astronomical or astrological calendars: lunar cycles (new and full moons), planetary aspects and alignments, eclipses, and composite planetary indices. The best known composite is the Bradley siderograph, constructed by Donald Bradley in the 1940s, which converts a weighted sum of planetary aspect angles into a curve whose turning points are proposed as candidate dates for market turns. Lunar approaches are simpler, typically claiming a bias such as stronger returns around new moons than full moons.

It must be said plainly: there is no robust statistical evidence that astro cycles predict markets. A handful of academic papers have reported small lunar correlations in some samples, but the effects are tiny, unstable across periods and markets, and consistent with the false positives expected when many calendars are tested against noisy return data. Planetary-aspect methods fare worse under scrutiny, and even dedicated practitioners of the siderograph caution that it marks potential turn dates without indicating direction, which makes the claim close to unfalsifiable. The multiple testing problem is acute here, since an unlimited supply of astronomical events can be fitted to any price history after the fact.

The concept persists anyway, and understanding why is useful. Astronomical calendars are precisely computable years in advance, which gives them an aura of objectivity, and they slot naturally into the broader tradition of fixed-date turn forecasting that includes [Gann time cycles](https://www.luxalgo.com/library/concept/gann-time-cycles-anniversaries/) and other [fixed-time cycle](https://www.luxalgo.com/library/concept/fixed-time-cycles/) methods. Confirmation bias does the rest: hits are remembered, misses are reinterpreted as inversions or minor turns.

## How traders use it

- Practitioners who use astro cycles typically treat the dates as a watchlist, not a signal: a siderograph turn date or a lunar phase marks a day to look for reversal evidence from price action, with no trade taken on the calendar alone.
- Lunar traders commonly frame the cycle as a sentiment rhythm, favoring longs in the new-moon half of the cycle and caution in the full-moon half. Published support for this is weak and sample-dependent.
- Some combine astro dates with conventional cycle work, checking whether a proposed astronomical turn coincides with counts from [Hurst cycle analysis](https://www.luxalgo.com/library/concept/hurst-cycle-analysis/) or with lunar-anchored frameworks like the [Delta phenomenon](https://www.luxalgo.com/library/concept/delta-phenomenon/). Agreement between two weak methods is still weak evidence.
- The defensible use is as a null-hypothesis exercise: testing an astro calendar with [randomization tests](https://www.luxalgo.com/library/concept/resampling-tests/) is an excellent way to learn how easily random date sets produce impressive-looking hit rates.
- Anyone evaluating a paid astro-timing service should demand a pre-registered, direction-specific forecast record. Retrospective chart annotations marking past turns carry no evidential weight.

## Astro Cycles vs Other Time-Based Methods

- **Gann time cycles and anniversaries** (https://www.luxalgo.com/library/concept/gann-time-cycles-anniversaries/): Gann's time work projects turns from past market dates and numeric intervals; astro cycles derive dates from astronomical positions. Both are fixed-date turn methods with weak formal evidence, but their calendars come from different sources.
- **Fixed-time cycles** (https://www.luxalgo.com/library/concept/fixed-time-cycles/): Fixed-time cycle analysis fits regular periodicities to price data itself; astro methods impose an external astronomical clock regardless of what the data shows.
- **Hurst cycle analysis** (https://www.luxalgo.com/library/concept/hurst-cycle-analysis/): Hurst analysis estimates nested cycles empirically from price with explicit averaging and envelopes. It is testable and data-driven in a way astrological calendars are not, even though its own forecasting record is debated.

## FAQ

### Is there any scientific evidence that moon phases affect markets?

A few papers have reported small return differences between new-moon and full-moon periods in some historical samples, but the effects are economically tiny, inconsistent across markets and decades, and well within what multiple testing of many calendars would produce by chance. No mechanism has been established.

### What is the Bradley siderograph?

A composite curve built by Donald Bradley in the 1940s from weighted planetary aspect angles. Its turning points are proposed as potential market turn dates, explicitly without direction. That directionless framing makes rigorous evaluation difficult, and controlled tests have not shown reliable predictive power.

### Why do some experienced traders still watch astro dates?

The calendars are precise and available far in advance, hits are memorable, and misses are easily rationalized. Some traders also value any shared focal dates around which volatility might self-organize, though evidence for that is anecdotal.

### How would I test an astro method properly?

Define the signal and direction in advance, apply it to out-of-sample data, and compare against randomized date sets of the same frequency. Most astro claims fail at the first step because they only mark dates, not direction.

## Implementations in the Library

- Astro Cycles (LuxAlgo): https://www.luxalgo.com/library/indicator/astro-cycles/
- Moon Phases Strategy (LuxAlgo): https://www.luxalgo.com/library/indicator/moon-phases-strategy/

## Related concepts

- Fixed Time Cycles: https://www.luxalgo.com/library/concept/fixed-time-cycles/
- Dominant-cycle Detection: https://www.luxalgo.com/library/concept/dominant-cycle-detection/
- Long-horizon Calendar Cycles: https://www.luxalgo.com/library/concept/long-horizon-calendar-cycles/
- Hurst Cycle Analysis: https://www.luxalgo.com/library/concept/hurst-cycle-analysis/
- Gann Time Cycles/anniversaries: https://www.luxalgo.com/library/concept/gann-time-cycles-anniversaries/
- Crypto Halving Cycle: https://www.luxalgo.com/library/concept/crypto-halving-cycle/
- Delta Phenomenon: https://www.luxalgo.com/library/concept/delta-phenomenon/

---

Source: https://www.luxalgo.com/library/concept/astro-cycles/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/