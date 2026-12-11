# Elliott Wave Theory

Also known as: Elliott waves, the wave principle, Elliott wave analysis.
A Elliott & Harmonics concept (The theory) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Elliott Wave Theory?

Elliott Wave Theory is a branch of technical analysis built on the idea that crowd psychology moves markets in recognizable, repeating wave patterns. It was developed in the 1930s by Ralph Nelson Elliott, an American accountant who took up the study of decades of US stock market data after illness forced him to retire. He published The Wave Principle in 1938 with backing from investment counselor Charles J. Collins, wrote a series of Financial World articles in 1939, and expanded the ideas in Nature's Law (1946). After his death in 1948 the theory survived mainly through a small circle of followers, most visibly Hamilton Bolton of the Bank Credit Analyst, and it reached most modern traders through A.J. Frost and Robert Prechter's 1978 book Elliott Wave Principle.

The core model is a five-three cycle. Price advances in five waves in the direction of the larger trend, labeled 1 through 5, then corrects in three waves labeled A, B and C. The five-wave phase is a [motive wave](https://www.luxalgo.com/library/concept/motive-wave/), most often taking the stricter [impulse](https://www.luxalgo.com/library/concept/impulse/) form, and the three-wave phase is a [corrective wave](https://www.luxalgo.com/library/concept/corrective-wave/). Elliott's defining claim is that this structure is fractal: each wave subdivides into smaller waves of the same design, and every completed cycle becomes one leg of a larger one. He catalogued nine degrees of trend, from the Grand Supercycle spanning decades or more down to the Subminuette on very short intraday timeframes.

Wave counting is disciplined by a short list of [hard rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/) that can invalidate a count outright, most famously that wave 2 may never retrace beyond the start of wave 1, and by softer [guidelines](https://www.luxalgo.com/library/concept/elliott-guidelines/) such as alternation between corrections and channeling. Measurement comes from [Fib wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/): Elliott pointed out in Nature's Law that the cycle's wave counts (5 and 3, summing to 8, with deeper subdivisions of 34 and 144) are Fibonacci numbers, and modern analysts project wave targets with retracement and extension ratios such as 0.618 and 1.618.

Elliott Wave Theory is best treated as a framework for organizing price action, not a mechanical signal system. Its weaknesses are well documented: wave counts are subjective, several labelings can be valid at the same time, and counts are often revised after the fact, which invites hindsight bias. No broadly accepted statistical study has validated its forecasts, and its predictive record is contested even among technical analysts. Serious practitioners respond by treating counts as probabilistic scenarios with explicit invalidation levels rather than as predictions.

## How to identify Elliott waves on a chart

A wave count is a working hypothesis, not a fact, so the goal is to label one degree of trend cleanly and then let the rules confirm or kill the label. On a liquid market and a clean chart, the process looks like this.

1. Anchor the count at an obvious turning point: a major swing high or low where the prior trend clearly ended, on the timeframe you actually trade.
2. Look for five waves in the trend direction: three pushes (waves 1, 3 and 5) separated by two pullbacks (waves 2 and 4), with wave 3 often the strongest and longest push.
3. Check the hard rules: wave 2 must not retrace past the start of wave 1, wave 3 cannot be the shortest of the three pushes, and wave 4 must not enter wave 1's price range in a standard impulse.
4. After a completed five, expect a corrective phase against the trend, classically a three-wave A-B-C zigzag or flat, sometimes a triangle or a combination of simpler forms; the guideline of alternation says nearby corrections of the same degree, most reliably waves 2 and 4, tend to take contrasting forms.
5. Cross-check proportions with Fibonacci: commonly cited tendencies include wave 2 holding the 0.5 to 0.618 retracement of wave 1, and wave 3 running near 1.618 times wave 1. Treat these as tendencies, not requirements.
6. Write down the exact price that invalidates the count, keep at least one alternate labeling, and abandon the count the moment a rule breaks instead of defending it.

## How traders use it

- Mapping trend maturity: analysts place the current move inside a larger count to judge whether a trend is young (early in wave 3) or aging (wave 5), and adjust exposure accordingly.
- Timing entries on corrections: wave 2 and wave 4 pullbacks inside an impulse are the classic entry zones, usually located with the standard [harmonic and Fib ratio set](https://www.luxalgo.com/library/concept/harmonic-and-fib-ratio-set/).
- Placing objective stops: because the hard rules state exactly where a count dies, invalidation levels double as stop-loss levels, which is arguably the theory's most concrete practical feature.
- Projecting targets: Fibonacci extensions relate waves 3, 5 and C to earlier waves, and an equal-legged A-B-C is effectively the same measured move as the harmonic [ABCD](https://www.luxalgo.com/library/concept/abcd/) pattern.
- Automating and confirming counts: rules-based scripts such as LuxAlgo's Elliott Wave indicator attempt automatic labeling, while the Elliott Wave Oscillator, the difference between a 5- and a 35-period moving average, is used to flag the momentum peak analysts associate with wave 3.

## Elliott Wave Theory vs neighboring frameworks

- **Harmonic Patterns** (https://www.luxalgo.com/library/concept/harmonic-patterns/): Both lean heavily on Fibonacci ratios. Harmonic patterns descend from the pattern H.M. Gartley published in his 1935 book Profits in the Stock Market, with the defining Fibonacci ratios attached later by analysts such as Larry Pesavento; they are fixed five-point reversal shapes that complete in a defined zone. Elliott instead describes an open-ended trend cycle in which ratios are tendencies and the count evolves as new bars print.
- **ABCD** (https://www.luxalgo.com/library/concept/abcd/): The harmonic ABCD is a standalone measured-move pattern whose CD leg mirrors the AB leg. Elliott's A-B-C label looks similar on a chart but means something different: it marks the corrective phase inside a larger wave count, and its legs carry no equality requirement.
- **Fib Wave Relationships** (https://www.luxalgo.com/library/concept/fib-wave-relationships/): Less a rival than the theory's measurement layer. This concept collects the specific ratio tendencies, such as wave 2 retracing 0.5 to 0.618 of wave 1, that turn a qualitative wave count into concrete price zones for entries and targets.

## FAQ

### Who invented Elliott Wave Theory?

Ralph Nelson Elliott, an American accountant born in 1871, developed it in the 1930s from long histories of US stock prices. He published The Wave Principle in 1938 with support from Charles J. Collins and extended the work in Nature's Law in 1946, two years before his death. A.J. Frost and Robert Prechter's 1978 book revived it for modern traders.

### What are the three rules of Elliott Wave Theory?

In a standard impulse: wave 2 never retraces more than 100 percent of wave 1, wave 3 is never the shortest of waves 1, 3 and 5, and wave 4 never enters the price range of wave 1. Diagonal motive waves relax the overlap rule. The full list, with its exceptions, is covered under [Elliott hard rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/).

### Does Elliott Wave Theory actually work?

That is contested, and the honest answer is that it has not been proven either way. There is no widely accepted statistical validation of wave forecasts, celebrated calls sit alongside public misses, and critics note the pattern language is flexible enough to fit most charts in hindsight. Supporters argue its real value is structured scenarios with hard invalidation points, which is a risk-management benefit rather than a demonstrated predictive edge.

### Why do Elliott Wave analysts disagree on wave counts?

Because labeling is interpretive. The rules eliminate some counts, but several valid labelings usually remain, especially during corrections, where flats, triangles and combinations look alike while still in progress. Experienced practitioners hold a primary and an alternate count and let rule violations, not opinion, decide between them.

### How does Fibonacci fit into Elliott Wave analysis?

Elliott himself connected the cycle's wave counts to the Fibonacci sequence in Nature's Law. In day-to-day use, analysts relate wave lengths through retracements and extensions, for example wave 2 commonly holding 0.5 to 0.618 of wave 1 and wave 3 often projecting toward 1.618 times wave 1. These are observed tendencies, not laws.

### What markets and timeframes does Elliott Wave apply to?

Because the structure is claimed to be fractal, the same patterns are said to appear from intraday charts to century-scale indexes. Proponents find it most workable in liquid, crowd-driven markets such as major stock indexes, forex and large-cap crypto; thinly traded instruments tend to produce noisy, unreliable counts.

## Implementations in the Library

- Elliott Wave (LuxAlgo): https://www.luxalgo.com/library/indicator/elliott-wave/

---

Source: https://www.luxalgo.com/library/concept/elliott-wave-theory/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/