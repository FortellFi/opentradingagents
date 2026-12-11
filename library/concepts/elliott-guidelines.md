# Elliott Guidelines

Also known as: alternation, equality, channeling, wave personality.
A Elliott & Harmonics concept (Elliott grammar) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Elliott Guidelines?

Elliott guidelines are the tendencies of [Elliott Wave Theory](https://www.luxalgo.com/library/concept/elliott-wave-theory/), distinct from its three [hard rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/). Rules are binding; guidelines describe what waves usually do. The best known are alternation (waves 2 and 4 of an [impulse](https://www.luxalgo.com/library/concept/impulse/) tend to differ in form and depth, one sharp, one sideways) and equality (when wave 3 extends, waves 1 and 5 tend toward equal length or a 0.618 relationship).

Channeling and depth extend the set: a channel drawn through the ends of waves 2 and 4, with a parallel line touching the end of wave 3, projects where wave 5 may end, and fourth waves often terminate within the span of the previous fourth wave of one lesser degree. Wave personality rounds it out: each position has a typical character, with wave 3 usually the strongest, broadest move, wave 5 often narrower with fading momentum, and B waves within corrections prone to unconvincing rallies.

The distinction matters because rules eliminate counts while guidelines rank the survivors. A labeling that satisfies every rule but shows no alternation and a poor channel is still valid, just less preferred, so practitioners treat guidelines as accumulating evidence for one count over another.

The observations trace to Ralph Nelson Elliott's work in the 1930s and 1940s, and the rules-versus-guidelines framing was systematized by A.J. Frost and Robert Prechter in Elliott Wave Principle (1978), still the standard reference. The core set of alternation, equality, channeling, depth, and personality has been stable for decades, one reason wave software can encode and score it.

## How to check the guidelines against a chart count

Guidelines are applied to a count that already satisfies the hard rules; each check either strengthens or weakens the labeling.

1. Start from a rule-valid impulse count with clearly marked swing pivots for waves 1 through 5.
2. Compare waves 2 and 4 for alternation: one sharp and deep, the other sideways and shallow, ideally differing in duration and internal structure too.
3. Draw the channel through the ends of waves 2 and 4 and project the parallel from the end of wave 3; wave 5 ending near that line fits the channeling guideline.
4. Test equality: if wave 3 is extended, project wave 1's full length and 0.618 of it from the wave 4 extreme as the wave 5 target zone.
5. Check depth: locate the fourth wave of one lesser degree inside wave 3 and see whether wave 4 ended within its span.
6. Grade personality: momentum typically peaks in wave 3, while wave 5 often advances on fading momentum with oscillator divergence.

## How traders use it

- To arbitrate between counts: several labelings can satisfy the hard rules at once, and analysts prefer the one that also shows alternation, a clean channel, and wave personalities that match their positions.
- To project fifth-wave targets: when wave 3 is extended, equality suggests wave 5 near the length of wave 1 (or 0.618 of it) measured from the wave 4 extreme, refined with channel lines and [Fib wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/).
- To set expectations for the next correction: if wave 2 was sharp and deep, alternation argues for a shallower, sideways wave 4, often ending near the prior fourth wave of one lesser degree. These are tendencies; a guideline failing does not invalidate the count.
- To grade corrections in progress: alternation operates inside corrective structures too, so a simple first leg warns that a later leg may turn complex, shaping expectations for how a [corrective wave](https://www.luxalgo.com/library/concept/corrective-wave/) may evolve.
- To build target confluence: a channel line, an equality projection, and the prior fourth-wave span all pointing to one area define a zone treated much like a [potential reversal zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/) in harmonic work: a place to watch for terminal behavior, not a promise of reversal.

## Elliott Guidelines vs neighboring concepts

- **Elliott Hard Rules** (https://www.luxalgo.com/library/concept/elliott-hard-rules/): The three rules are absolute and falsifying: break one and the count dies. Guidelines are graded evidence: a count missing alternation or a clean channel survives, it just ranks below one that has them.
- **Fib Wave Relationships** (https://www.luxalgo.com/library/concept/fib-wave-relationships/): Ratio tendencies such as wave 3 reaching 1.618 of wave 1 are effectively the quantitative wing of the guidelines. The broader guideline set also covers form and behavior (alternation, channeling, personality) that ratios alone cannot express.
- **Elliott Wave Theory** (https://www.luxalgo.com/library/concept/elliott-wave-theory/): The theory is the full framework: wave forms, degrees, rules, and guidelines together. The guidelines are its probabilistic layer, the part that ranks competing rule-valid counts rather than defining what a wave is.

## FAQ

### What is the difference between Elliott Wave rules and guidelines?

Rules are absolute: wave 2 never retraces more than 100% of wave 1, wave 3 is never the shortest of waves 1, 3, and 5, and wave 4 does not overlap wave 1 (in the classic reading, with exceptions for diagonals). Breaking one invalidates the count. Guidelines such as alternation, equality, and channeling are tendencies: a count lacking them remains valid, just less probable.

### What is the guideline of alternation in Elliott Wave?

Alternation says corrective waves within the same impulse tend to differ: if wave 2 is sharp and deep, wave 4 is more likely to be shallow and sideways (a flat or triangle), and vice versa. It also appears inside corrections, where successive legs tend to alternate in complexity. It is a probabilistic tendency Elliott observed, not a requirement.

### What is the guideline of equality?

When one actionary wave extends, most often wave 3, the other two tend toward equality: wave 5 approximates wave 1's length, or 0.618 of it, commonly projected from the end of wave 4. It supplies fifth-wave price targets and is an observed tendency, not a requirement.

### How do you draw an Elliott channel?

Connect the ends of waves 2 and 4, then draw a parallel through the end of wave 3; wave 5 frequently terminates near that parallel. Before wave 4 completes, a provisional channel through the ends of waves 1 and 3, with the parallel at wave 2, helps estimate where wave 4 might land. Channels are redrawn as pivots finalize.

### Can a count that violates a guideline still be correct?

Yes. Guidelines are frequencies, not laws: markets print rule-valid impulses without alternation and fifth waves that never reach the channel line. Practitioners respond by lowering that count's rank and keeping alternatives alive; only a hard-rule break forces abandoning a labeling.

### What is wave personality?

Wave personality is the typical character of each wave position, described at length by Frost and Prechter: third waves strong and broad, fifth waves narrower with momentum divergence, second waves deep and pessimistic, fourth waves drawn-out and range-bound, B waves unconvincing. It helps match a candidate label to how the move behaved, complementing the structural definitions that separate a [motive wave](https://www.luxalgo.com/library/concept/motive-wave/) from a correction.

## Implementations in the Library

- Elliott Guidelines (LuxAlgo): https://www.luxalgo.com/library/indicator/elliott-guidelines/

## Related concepts

- Motive Wave: https://www.luxalgo.com/library/concept/motive-wave/
- Impulse: https://www.luxalgo.com/library/concept/impulse/
- Corrective Wave: https://www.luxalgo.com/library/concept/corrective-wave/
- Diagonals: https://www.luxalgo.com/library/concept/diagonals/
- Wave Extension: https://www.luxalgo.com/library/concept/wave-extension/
- Truncation: https://www.luxalgo.com/library/concept/truncation/
- Flat: https://www.luxalgo.com/library/concept/flat/
- Triangle: https://www.luxalgo.com/library/concept/triangle/
- Wave Degree Hierarchy: https://www.luxalgo.com/library/concept/wave-degree-hierarchy/
- Elliott Hard Rules: https://www.luxalgo.com/library/concept/elliott-hard-rules/

---

Source: https://www.luxalgo.com/library/concept/elliott-guidelines/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/