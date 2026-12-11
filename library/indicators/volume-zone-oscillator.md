**Volume Zone Oscillator** is the definitive clean build of Khalil and Steckler's bounded volume gauge. Per the Volume Zone Oscillator construction, each bar's full volume is credited to buyers on up closes and sellers on down closes, and a 14-period EMA of that signed series is divided by a 14-period EMA of total volume, times 100, bounding the reading between -100 and +100. The line prints bullish above zero and bearish below with a gradient fill, against the complete published level framework: regime boundaries at ±5, overbought/oversold at ±40, extremes at ±60.

## How to Trade the Volume Zone Oscillator?

- **VZO holding above the Bullish Regime level (+5)**: turnover concentrating on up closes, a buyer-controlled tape.
- **VZO holding below the Bearish Regime level (-5)**: sellers control the volume flow; between the two is neutral churn.
- **Visits beyond ±40**: stretched volume pressure that tends to fade in ranging markets. The fade back through the level has its own alerts.
- **Readings beyond ±60**: volume flow this one-sided is rarely sustained and often precedes exhaustion of the move that produced it.

Eight alert conditions cover regime starts, overbought/oversold entries, the fades back out, and both extremes.

## Volume Zone Oscillator Settings

- **Length** (default 14): EMA length for both signed and total volume; longer favors the regime-filter read, shorter makes overbought/oversold visits more frequent.
- **Bullish Regime** (default 5) and **Bearish Regime** (default -5): the boundaries around zero separating controlled tape from churn.
- **Overbought** (default 40) and **Oversold** (default -40): the stretch levels, most meaningful in ranges.
- **Extreme Overbought** (default 60) and **Extreme Oversold** (default -60): the exhaustion watch levels.
- Style inputs set the colors of the oscillator, regime lines, level lines, and zero line.

## Frequently Asked Questions

### How does VZO relate to the Price Zone Oscillator?

The [Price Zone Oscillator](/library/indicator/price-zone-oscillator/) applies the same signed-EMA ratio to closing price instead of volume. The two were introduced as companions. Reading them together asks whether price direction and volume concentration agree.

### Why is the oscillator pinned beyond an extreme?

A persistent trend keeps close-signed volume one-sided, and bounded oscillators can sit past their levels for long stretches. The ±40 read is a ranging-market tool; in trends, lean on the regime levels.

### What if my symbol has no volume data?

The build detects a chart with zero cumulative volume and displays a notice instead of a flat line. The oscillator requires a volume feed to mean anything.