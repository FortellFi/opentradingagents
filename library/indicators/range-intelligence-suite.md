**Range Intelligence Suite** detects consolidation zones with ATR-based compression logic, then arms each one with a delta-coded volume profile, liquidity-sweep labels, and a live dashboard that scores breakout readiness. Rather than just boxing sideways price, it exposes who is winning inside the box before the range resolves.

## How to Trade the Range Intelligence Suite?

- **Range box + mid-line**: a dynamic box wraps the compression, gradient shading highlights the active range, and the mid-line marks equilibrium.
- **Delta-coded profile**: the right-aligned volume profile turns bullish when buy volume dominates (accumulation) and bearish when selling leads (distribution), a directional bias before the break.
- **Fakeout labels**: pokes beyond a range extreme that close back inside are tagged as sweeps, classic stop-runs that precede reversals or fuel the true breakout.
- **Dashboard**: State (Accumulation, Distribution, or Scanning Trend when no range is active), a Ready Score blending range duration with Net Delta intensity, and the running Range Net Delta.

A range triggers when the high-low span over the detection window compresses below ATR times the sensitivity, and it stays active until a candle closes outside its boundaries. Traders often treat the profile's Point of Control and high-volume nodes as support and resistance zones for the move that follows.

## Range Intelligence Suite Settings

- **Detection Length**: how far back the scan looks when identifying a range.
- **Range Sensitivity**: the ATR multiplier price must compress under. Lower values demand tighter consolidation.
- **Hide Overlapping Ranges**: keeps only the most relevant structure when ranges stack.
- **Show Volume Profile**, **Rows**, **Profile Max Width**: toggle the histogram and set its resolution and extension.
- **Show Point of Control (POC)**, **Highlight Liquidity Sweeps**: toggle the POC line and the fakeout labels.
- **Dashboard**, **Position**, **Size**: enable the panel, place it, and set its text size.

## Frequently Asked Questions

### What does the Ready Score measure?

It is a percentage combining how long the range has matured with the intensity of its Net Delta. Higher readings flag consolidations that are both established and one-sided, the conditions worth watching for expansion.

### What are the fakeout labels telling me?

They mark bars that pierce a boundary but close back inside: liquidity grabs rather than genuine breaks. For a dedicated tool tracking that behavior across all structure, see [Liquidity Sweeps](/library/indicator/liquidity-sweeps/).

### How do I access the Range Intelligence Suite?

It is free on the LuxAlgo Library, and its ATR-based logic adapts across stocks, crypto, forex, and futures. You can also copy the source code from this page and run it anywhere Pine Script® runs.