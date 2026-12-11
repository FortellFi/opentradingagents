**Windowed FIR Smoothing** is the definitive clean build of windowed FIR smoothing: a moving average whose weights come from a chosen window profile, normalized to sum to one. Hann tapers to zero at both edges, Hamming leaves the edges a small residual weight, Triangular ramps to the middle, and Rectangular weights every bar equally, exactly the simple moving average. Symmetric FIR weights delay everything equally, so the cost is a known constant of (N - 1) / 2 bars, and the dashboard states it outright.

## How to Trade the Windowed FIR Smoothing?

- **Slope as trend**: the line rising or falling is the regime read of the smoother, with slope-turn alerts at each flip.
- **Price crossings**: the source crossing the FIR Average reads exactly like a moving-average cross; optional markers, alerts either way.
- **Fast/slow pair**: with the second average shown, the fill tracks which line is on top, a two-average momentum gauge with cross alerts.

The Delay-Aligned Reference re-plots the primary average shifted back by its delay, so the shifted line lands on the price movement it preserved, a benchmark for judging faster, overshoot-prone filters.

## Windowed FIR Smoothing Settings

- **Source** (default close): series being smoothed.
- **Window** (default Hann): the weight profile; Hamming, Triangular and Rectangular (SMA) are alternatives.
- **Length** (default 21): bars N in the window. Pick it with the (N - 1) / 2 bar delay in mind.
- **Show Second Average** (default off) and **Second Length** (default 50): the slower half of the fast/slow pair.
- **Show Dashboard** (default on), **Position** (default Top Right), **Size** (default Small): the window, length and delay readout.
- Style toggles: **Slope Trend Coloring** and **Fill Between Averages** (on by default); **Delay-Aligned Reference** and **Price Crossing Markers** (off by default).

## Frequently Asked Questions

### How does this differ from a ZLEMA?

They make opposite bargains with lag. A [ZLEMA](/library/indicator/zlema/) extrapolates recent change to cancel delay, buying speed with overshoot; a symmetric FIR window accepts a fixed, exactly known delay and never overshoots what the data did.

### Which window should I pick?

Hann is the default for its clean taper; Hamming keeps a touch of edge weight; Triangular sits between; Rectangular reproduces the SMA. At typical lengths the differences are subtle. Compare profiles on the same length rather than hunting magic numbers.

### What is the Second Average for?

Published designs difference two windowed averages and read the gap as momentum. The fill shows which is on top and the cross alerts fire on sign changes. Set the second length longer so the pair reads fast versus slow.