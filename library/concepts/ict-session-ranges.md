# ICT Session Ranges

Also known as: CBDR, Asian range, flout.
A Smart Money Concepts / ICT reference entry (Time components (→ time-seasonality)) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are ICT Session Ranges?

ICT session ranges are fixed evening windows, clocked in New York time, whose highs and lows become measuring tools for the following trading day. The two core ranges are the Central Bank Dealers Range (CBDR), drawn from 2:00 pm to 8:00 pm New York time, and the Asian range, drawn in ICT's usage from 8:00 pm to midnight. When the CBDR is too tall to be useful there is a fallback, the flout: a wider composite window spanning the New York afternoon consolidation through midnight, effectively CBDR and Asian range together, with boundaries that vary between write-ups. These are quiet, thin-participation hours, and the framework treats their consolidation as the baseline the next day's expansion is measured from.

The classic application projects the range's height in [standard deviations](https://www.luxalgo.com/library/concept/standard-deviation-projections/) (meaning simple multiples of the range here, not statistical deviations) above and below its boundaries, commonly one to four, to frame where the next day's high or low might form around the London open. CBDR projections are conventionally measured on candle bodies rather than wicks, and the method is taught as conditional: tight ranges project cleanly, while wide ones degrade the tool; community write-ups often cite roughly 40 pips or less on major forex pairs as the workable ceiling. The ranges also double as [session liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) references, the Asian range's extremes being a favorite marker for London's first stop run.

## How to mark ICT session ranges

These are rule-drawn boxes rather than judgment calls; the work is in getting the clock and the measurement convention right.

1. Set the chart to New York time. All of the windows are defined against the New York clock (through daylight-saving changes), so UTC or exchange-time charts will place them wrongly.
2. Box the CBDR from 2:00 pm to 8:00 pm New York time, conventionally using candle bodies (the open–close extremes) rather than wicks.
3. Box the Asian range from 8:00 pm to midnight New York time; write-ups differ on bodies versus wicks here, so pick one convention and keep it.
4. Project the deviations: replicate each box's height above its high and below its low (one, two, three, four units) and watch how the next day's price interacts with those levels, particularly around London.

## How it's calculated

Fixed New York-time session windows whose highs and lows are projected in range multiples to frame the next day's anticipated extremes.

```
1. Set the chart to New York time; every window below is defined in ET.
2. CBDR: mark the highest high H_s and lowest low L_s printed between 14:00 and 20:00 ET.
3. Asian range: mark H_s and L_s between 20:00 and 00:00 ET.
4. Flout: mark H_s and L_s over the combined afternoon-through-Asia window, commonly 15:00 to 00:00 ET.
5. R = H_s - L_s for the chosen window.
6. Upper_k = H_s + k × R, for k = 1, 2, 3, 4.
7. Lower_k = L_s - k × R, for k = 1, 2, 3, 4.
8. Read the projected levels as candidate bounds for the high or low of the following London and New York sessions.

  H_s: highest high inside the chosen session window
  L_s: lowest low inside the chosen session window
  R: session range height
  k: projection multiple (commonly 1 to 4)
  Upper_k: k-th projection above the range high
  Lower_k: k-th projection below the range low
  ET: New York local time, daylight saving aware
```

ICT guidance treats a compact CBDR, roughly 40 pips or less on forex majors, as the best projection base; when it is wide, the Asian range or the flout is used instead.

The k × R offsets are called standard deviations in ICT material but are plain range multiples, not statistical deviations.

Window boundaries vary slightly across ICT lectures, and daylight saving shifts them relative to other time zones.

## How traders use it

- To frame the next day's extremes: the projected deviations act as candidate zones for the daily high or low, watched most closely in the hours around the London open after a quiet overnight consolidation.
- As a manipulation reference: an early London run through one side of the Asian range is a classic candidate for the [Judas swing](https://www.luxalgo.com/library/concept/judas-swing/), the false leg of the day's [accumulation–manipulation–distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) sequence, with the true expansion expected the other way.
- As a go/no-go filter: a tight CBDR marks the coiled conditions the projection method wants; a bloated CBDR says switch to the flout or leave the tool alone that day.
- As timing confluence: deviation tags carry more weight inside [killzones](https://www.luxalgo.com/library/concept/killzones/) than in dead hours, so a second- or third-deviation touch during the London window is the version of the setup traders actually wait for.

## ICT session ranges vs. related concepts

- **Killzones** (https://www.luxalgo.com/library/concept/killzones/): Killzones answer when to trade: the London and New York windows where setups are taken. Session ranges answer what to measure: evening consolidations whose projected deviations supply levels for those killzone trades to aim at or react from.
- **Trading Sessions** (https://www.luxalgo.com/library/concept/trading-sessions/): Generic session tools box the full Asian, London, and New York sessions wherever they fall. ICT's Asian range is deliberately narrower (a fixed 8:00 pm–midnight New York window), so an 'Asian range' from a generic tool and an ICT one often disagree on the same chart.
- **Opening Range & ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): An opening range is measured after the day begins and traded as a breakout box. ICT session ranges are measured overnight, before the day in question, and are projected as deviation targets rather than traded as a breakout.

## FAQ

### What time is the CBDR in ICT?

The Central Bank Dealers Range runs from 2:00 pm to 8:00 pm New York time and is conventionally measured on candle bodies rather than wicks. The window follows the New York clock through daylight-saving changes, so charts left on UTC or exchange time will draw it in the wrong place. The Asian range follows it, from 8:00 pm to midnight.

### What is the flout in ICT?

The flout is the fallback range for days when the CBDR is too wide to project cleanly. It is a broader composite window covering the New York afternoon consolidation through midnight, effectively the CBDR and Asian range combined, though its exact boundaries vary between write-ups. Its height is projected in deviations exactly the way the CBDR's is.

### Do CBDR and Asian range projections really mark the daily high or low?

Sometimes, and that is the honest answer. The teaching is that after a quiet, small overnight range the next day's extreme often forms within a few projected deviations, but this is a framing device, not a prediction. Wide ranges, scheduled news, and strongly trending markets routinely trade through every level, which is why the method includes its own stand-aside conditions.

## Related concepts

- Killzones: https://www.luxalgo.com/library/concept/killzones/
- ICT Macros: https://www.luxalgo.com/library/concept/ict-macros/
- ICT Time Anchors: https://www.luxalgo.com/library/concept/ict-time-anchors/
- Quarterly Theory: https://www.luxalgo.com/library/concept/quarterly-theory/

---

Source: https://www.luxalgo.com/library/concept/ict-session-ranges/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/