# Continuation

A Trend concept (Trend events) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Continuation?

Continuation is the resolution of a pause in the direction of the prevailing trend: an impulse leg runs, price digests through a pullback, flag, or range, and the next leg then breaks out the same way the last one pointed. The term covers both the event (the resumption itself) and the family of patterns that tend to precede it, such as [flags](https://www.luxalgo.com/library/concept/bull-bear-flag/), pennants, and triangles, where contracting range and thinning volume mark a rest rather than a fight.

The working assumption behind continuation trading is that trends persist more often than they reverse at any given pause, so the burden of proof sits on reversal. That assumption fails regularly in practice: pauses do become tops and bottoms, which is why continuation setups are judged by whether trend structure survives the pause (shallow retracement, prior swing intact) rather than by the pattern's shape alone.

Grading a pause is mostly three measurements. Depth: retracements holding in the shallow third-to-half of the prior leg keep the trend's sponsorship story intact, while deeper give-backs erode it. Structure: the prior swing point surviving is the line between digestion and damage. Participation: volume draining through the pause and expanding on the trendward break is the classic signature, and its inverse, heavy churn inside the pause, hints the rest is actually a fight. Time belongs on the list too: healthy pauses are brief relative to the legs around them, and a consolidation that drags on longer than the impulse that created it is spending the trend's energy rather than storing it.

Formal treatments of the idea exist at every level of rigor: classical pattern work grades the shapes, short-term studies in the TASC tradition define continuation and reversal events mechanically so they can be tested, and Library tools from AlgoAlpha's continuation-signal engine to pattern classifiers automate the detection. The playbook framing is the useful one: continuation is stage three of the [breakout, pullback, continuation](https://www.luxalgo.com/library/concept/breakout-pullback-continuation/) sequence, which makes it less a pattern to hunt than a decision point every trend repeatedly serves up, where the trader's job is to grade the pause and act only when the resolution confirms.

## How to identify a continuation setup

The sequence is trend, pause, grade, resolve; each stage has a check.

1. Establish the trend first, by structure or by a [regime read](https://www.luxalgo.com/library/concept/trend-regime-label/): without a prevailing direction there is nothing to continue.
2. Locate the pause: a pullback, flag, triangle or tight range following an impulse leg.
3. Grade its depth against the prior leg: retracements in the shallow third-to-half favor continuation, and the prior swing point must survive.
4. Check participation: volume contracting through the pause fits digestion; expansion against the trend inside the pause is a warning.
5. Act on the resolution: entry as the pause breaks trendward, per the [breakout](https://www.luxalgo.com/library/concept/breakout/) grammar, with the stop beyond the pause's far extreme, and stand down if the break arrives counter-trend instead.

## How traders use it

- As the third stage of the [breakout, pullback, continuation](https://www.luxalgo.com/library/concept/breakout-pullback-continuation/) sequence: entries are taken as the pause resolves trendward, with stops beyond the pause's extreme.
- As a bias check: while a pullback holds above the prior swing and volume contracts, traders keep working the trend side and treat counter-trend signals as suspect.
- As an add-on point for existing winners, committing more size only after the trend proves it is resuming.
- With dynamic references: pauses that terminate at a rising [EMA](https://www.luxalgo.com/library/concept/ema/) or other moving baseline convert the continuation entry into a repeatable pullback-to-average play, the same grade applied at a moving level.
- Regime-gated: systematic versions only enable continuation logic while a trend classifier agrees, since the setup's core premise, that pauses resolve trendward, is precisely what stops being true in ranges.

## Continuation vs related resolutions

- **Reversal** (https://www.luxalgo.com/library/concept/reversal/): The competing resolution of every pause. Continuation keeps the prior swing intact and resolves trendward; reversal breaks structure and resolves against it. The disciplined framing puts the burden of proof on reversal while conceding that pauses become tops and bottoms regularly.
- **Breakout** (https://www.luxalgo.com/library/concept/breakout/): Continuation resolves through a breakout, but not every breakout is continuation: breaks from multi-month bases start trends rather than extend them. The distinction matters for expectations, since continuation breaks inherit an existing trend's sponsorship while fresh breaks must recruit theirs.
- **Bull/Bear Flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): The flag is the most literal continuation pattern: a brief countertrend drift between parallel boundaries after a sharp leg. Continuation is the broader event the flag serves; flags, pennants, triangles and simple pullbacks are alternative shapes for the same pause-and-resume mechanics.

## FAQ

### How do you tell continuation from reversal while the pause is forming?

You cannot know in advance; you can only weigh evidence. Shallow retracements, an intact prior swing, contracting volume during the pause, and expansion in the trend direction on resolution all favor continuation. A deep retracement, a broken swing, or heavy counter-trend volume shifts the case toward [reversal](https://www.luxalgo.com/library/concept/reversal/). Certainty only arrives after the pause resolves.

### What are the most common continuation patterns?

Flags and pennants after a strong leg, triangles contracting inside a trend, tight ranges or inside-bar clusters, and pullbacks to prior breakout areas or a rising moving average. What they share is the mechanism: a temporary balance forming within an imbalance. An orderly, shallow pause makes the stronger continuation case, but no pattern shape guarantees resolution in the trend direction.

### What retracement depth still favors continuation?

Convention puts the healthy zone in the shallow third to half of the prior leg: enough give-back to reset short-term positioning, not enough to threaten the structure. Beyond half, the case weakens with every tick, and a retracement that approaches the leg's origin has converted the question from continuation to survival. The percentages are heuristics; the prior swing point is the line that actually decides.

### How does volume behave around genuine continuation?

The textbook signature is contraction through the pause, participation draining as disagreement narrows, then expansion as the trendward break recruits fresh commitment. The inverse patterns are the warnings: heavy volume inside the pause suggests a fight rather than a rest, and a resolution attempt on silent volume lacks the sponsorship that separates resumption from drift. On venues with poor volume data, range behaves as the stand-in.

### How long should a continuation pause last?

Brief relative to the legs around it. Flags and pennants classically resolve within a number of bars comparable to a fraction of the pole that produced them, and pauses that stretch far past that proportion leak energy: participants lose interest, stops accumulate on both sides, and the eventual break carries less inherited momentum. Time is the quiet variable in the grade, and drift past the pattern's natural life is itself evidence.

### Is continuation the same as consolidation?

Consolidation is the pause; continuation is one of its two possible resolutions. The vocabulary matters because the pause itself is direction-neutral while it forms: the same tight range reads as continuation once it breaks trendward and as distribution or accumulation once it breaks against. Trading the label before the resolution is guessing; the disciplined versions of the play price the grade, then let the break decide.

## Implementations in the Library

- Continuation (LuxAlgo): https://www.luxalgo.com/library/indicator/continuation/
- Valid BOS Pullback (LuxAlgo): https://www.luxalgo.com/library/indicator/valid-bos-pullback/

## Related concepts

- Breakout: https://www.luxalgo.com/library/concept/breakout/
- Reversal: https://www.luxalgo.com/library/concept/reversal/
- Retest: https://www.luxalgo.com/library/concept/retest/
- Trend Exhaustion: https://www.luxalgo.com/library/concept/trend-exhaustion/
- Pullback: https://www.luxalgo.com/library/concept/pullback/
- Trend Acceleration/inflection: https://www.luxalgo.com/library/concept/trend-acceleration-inflection/
- Climactic Moves: https://www.luxalgo.com/library/concept/climactic-moves/

---

Source: https://www.luxalgo.com/library/concept/continuation/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/