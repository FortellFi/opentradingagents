**Support Resistance Classification** doesn't just draw levels: it grades them. Working across a preset lookback window, it derives support and resistance levels from higher-timeframe references and assigns each a rank starting at 1 based on how few times price has closed through it, with the lower numbers marking the stronger levels. The output is a shortlist you can prioritize at a glance. This is the fixed-lookback, non-VR build: it deliberately omits visible-range functionality because the two techniques cannot share one script.

## How to Trade the Support Resistance Classification?

- **Rank 1 is the anchor**: the strongest classified levels are the first candidates for anticipated reactions and reversals.
- **Carry HTF levels down**: identify long-term levels from higher-timeframe data, then trade around them on your execution timeframe.
- **Swings span the whole line**: whichever value/line option is active, swing levels are always checked for breaks across the full lookback.
- **Non-broken swings count**: unbroken swing points feed the calculation, sharpening the forward-looking value of the levels.

## Support Resistance Classification Settings

- **Lookback**: how many bars back from the current bar the calculation covers.
- **Fade**: hides a level after a chosen number of breaks.
- **Value / line**: 'line' counts breaks against the latest level extended across the lookback; 'value' counts them against the reference's own value on each bar (SMA, upper/lower band) or only within the current higher-timeframe period (Fibonacci pivot point levels, previous high/low). Swings always use the whole line.
- **Left/Right & Show**: swing pivot detection, always on the chart timeframe, with optional pivot display.
- **N°, TYPE, LENGTH, MULT, HTF**: per-set choices of reference, calculation length, deviation multiplier, and higher timeframe; up to five values (swings excepted) can be displayed for verification.

## Frequently Asked Questions

### Why do lower numbers mean stronger levels?

The classification scores each level over the lookback window, and levels that price has closed through the fewest times earn ranks closer to 1, suggesting a stronger future price response. Read the scale like a leaderboard.

### When should I use the VR version instead?

[Support Resistance Classification (VR)](/library/indicator/support-resistance-classification-vr/) runs the same grading over the visible chart range and recalculates as you scroll, which suits exploratory work. This build fixes the window with its Lookback setting: steadier levels, independent of the current view.

### Is the indicator free?

Yes, it's available at no cost in the LuxAlgo Library, and this page can open it directly in Quant, our coding agent, if you want to compare value configurations across history. You can also copy the source code from this page and run it anywhere Pine Script® runs.