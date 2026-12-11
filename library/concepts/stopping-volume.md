# Stopping Volume

A Volume & Order Flow concept (VSA (volume spread analysis)) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Stopping Volume?

Stopping volume is a volume spread analysis term, from the Wyckoff-derived tradition Tom Williams systematized, for the moment heavy volume halts a decline. After a sustained markdown, one or a few bars print clearly abnormal volume while the close finishes well off the low, often mid-range or higher, and downside progress stalls. The reading is that panic selling from the public is being absorbed in size by larger buyers, so supply is being stopped rather than extended.

The vocabulary has a traceable history. Richard Wyckoff taught tape readers in the early twentieth century to weigh price progress against the volume spent achieving it, and the accumulation schematics his tradition produced already contain this event. The British trader Tom Williams reworked that inheritance into volume spread analysis in The Undeclared Secrets That Drive the Stock Market (1993), later republished as Master the Markets, where stopping volume is a named bar condition, carried into the software built on the method.

The tell is the mismatch between huge effort and shrinking result, the general effort-versus-result principle applied at the end of a downmove. Stopping volume overlaps with climactic action, and in Wyckoff schematics it is the behavior expected around preliminary support and the selling climax. It is evidence of demand, not proof of reversal: classic practice waits for confirmation, typically a later test on low volume that fails to find fresh supply.

Judging abnormality is the measurement problem; [relative volume](https://www.luxalgo.com/library/concept/relative-volume/) is the standard yardstick: the candidate bar should dwarf its own recent baseline rather than clear some absolute threshold. Modern order-flow tools add corroboration the tape readers lacked: a [volume profile](https://www.luxalgo.com/library/concept/volume-profile/) across the low often shows a fresh [high-volume node](https://www.luxalgo.com/library/concept/high-low-volume-nodes/) where the absorption happened, and if that shelf becomes the developing [point of control](https://www.luxalgo.com/library/concept/point-of-control/), the auction found real two-sided business at the extreme rather than passing through.

## How to identify stopping volume on a chart

The pattern is a contextual read: the trend before, the volume anomaly, the close location, and what follows all matter.

1. Confirm an established downtrend: a sustained series of lower lows into the candidate area, not a shallow dip inside a range.
2. Find one or a few bars whose volume stands out sharply against the recent baseline; a relative-volume multiple makes this objective.
3. Check the close: despite a wide spread, the bar finishes mid-range or higher, showing selling was absorbed within the bar.
4. Watch the next several bars for stalled downside progress; enormous effort with no further result is the core of the signal.
5. Wait for the test: a revisit of the zone on clearly lower volume that holds is the classic confirmation; heavy volume returning warns the markdown may resume.

## How traders use it

- As a reversal alert: abnormal volume with closes off the lows after an extended decline shifts the bias from shorting continuation to watching for absorption, a higher low, and the start of a base.
- As a location filter: the signal carries more weight arriving into prior demand, a higher-timeframe level, a completed measured move, or the edge of an established [value area](https://www.luxalgo.com/library/concept/value-area/) than in the middle of a range, and it still fails often enough that stops matter.
- As a sequencing cue: after candidate stopping volume, VSA practice looks for a low-volume test of the same area; supply drying up on the retest is the confirmation, while heavy volume reappearing warns the markdown may resume.
- As a delta cross-check: [volume delta](https://www.luxalgo.com/library/concept/volume-delta/) shows whether aggressive selling was met passively; heavy total volume with delta flattening or flipping positive supports the absorption read.
- As an anchor point: an [anchored VWAP](https://www.luxalgo.com/library/concept/anchored-vwap/) from the stopping-volume bar tracks the absorption; price holding above it keeps the accumulation case alive, losing it argues the buyers are underwater.

## Stopping Volume vs related volume reads

- **Volume Spike** (https://www.luxalgo.com/library/concept/volume-spike/): A volume spike is the raw anomaly: any bar far above baseline, direction-agnostic and context-free. Stopping volume is one specific interpretation: the spike must arrive after a markdown, close off the lows, and be followed by stalled progress. A spike closing hard on its low reads the opposite way, as continuation. Every stopping-volume event is a spike; few spikes qualify.
- **Volume Delta** (https://www.luxalgo.com/library/concept/volume-delta/): Delta splits each bar's volume into buy-aggressor and sell-aggressor portions. Stopping volume infers absorption from price and total volume alone, as Wyckoff-era readers had to; delta tests the hypothesis directly, showing whether heavy selling was met by passive bids.
- **Volume Divergence** (https://www.luxalgo.com/library/concept/volume-divergence/): Volume divergence is gradual: successive new lows on shrinking volume, implying supply exhaustion over many swings. Stopping volume is a single loud event where supply is met all at once. Both are reversal evidence; one whispers, the other shouts.

## FAQ

### What does stopping volume look like on a chart?

An established downtrend, then one or a few bars with volume that stands out sharply against recent bars, closes finishing mid-range or higher, and follow-through that stalls. The intrabar spread may be wide, but the market refuses to extend lower afterward. There is no fixed threshold; the abnormality is judged relative to surrounding bars.

### Is stopping volume the same as a selling climax?

They overlap but are not identical. A selling climax is the terminal panic event in a Wyckoff schematic, and it usually exhibits stopping volume. Stopping volume is the broader behavior of supply being absorbed in size and can appear without a full climax. Either way, practitioners wait for a low-volume test before trusting the turn.

### Who coined the term stopping volume?

It comes from the volume spread analysis vocabulary Tom Williams built in the 1990s on Richard Wyckoff's earlier teaching about effort, result, and absorption. Wyckoff and his successors described the behavior without using this exact label; Williams' books and the VSA software derived from them fixed the modern name.

### Does stopping volume work on forex charts?

With a caveat: spot forex has no centralized volume, so platforms show tick volume, the count of price changes. VSA practitioners argue tick volume tracks activity closely enough and apply the method to forex routinely, but the evidence is looser than on stocks or futures with real traded volume.

### What is the low-volume test that confirms stopping volume?

A later dip into the zone where the heavy volume printed, on clearly reduced volume, that fails to break down. If the big buyer absorbed the available supply, a revisit should find little left to sell. A quiet, holding test is the classic entry trigger; heavy volume on the retest means supply remains.

### Can stopping volume appear in an uptrend?

The mirrored event exists at tops: abnormal volume halting an advance, with closes falling well off the highs, called a buying climax or topping-out volume in the same tradition. The mechanics are symmetric, demand absorbed by supply, and the confirmation logic mirrors too: an upside test on low volume.

## Implementations in the Library

- Stopping Volume (LuxAlgo): https://www.luxalgo.com/library/indicator/stopping-volume/

## Related concepts

- Volume Spread Analysis: https://www.luxalgo.com/library/concept/volume-spread-analysis/
- No-demand / No-supply Bars: https://www.luxalgo.com/library/concept/no-demand-no-supply-bars/
- Climactic Action: https://www.luxalgo.com/library/concept/climactic-action/
- VSA Test Bar: https://www.luxalgo.com/library/concept/vsa-test-bar/
- Strength/weakness Background: https://www.luxalgo.com/library/concept/strength-weakness-background/

---

Source: https://www.luxalgo.com/library/concept/stopping-volume/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/