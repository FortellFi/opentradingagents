The **Gaussian Volume Profile** replaces the familiar jagged histogram with a fitted model. Over a chosen lookback it organizes traded volume by price like any volume profile, then fits a Sum of Gaussians to the distribution with Levenberg-Marquardt optimization. The output is a smooth volume density curve projected beside price, with every detected peak marked as a liquidity center.

## How to Trade the Gaussian Volume Profile?

- **Dashed peak lines**: each local maximum of the fitted curve marks a liquidity center, candidate support and resistance, color-coded to its Gaussian component.
- **Narrow, sharp peaks**: tightly concentrated agreement at one price, natural places to watch for rejections.
- **Wide, shallow components**: volume spread across a range, broader value areas better suited to rotation than to precision entries.
- **Clearing a dominant node**: supports a breakout read; pullbacks into prior high-density zones frame continuation entries.

Peaks are read from the fitted curve, at the bin center where it reaches a local maximum, so minor histogram noise is smoothed away. It shares a goal with kernel density estimation (turning discrete data into a smooth density) but works by refining a limited set of Gaussian components.

## Gaussian Volume Profile Settings

- **Lookback Window**: bars included in the distribution; larger windows capture structural value, smaller ones recent positioning.
- **Number of Bins**: vertical resolution, more detail at more computational cost.
- **Max Potential Peaks**: the maximum number of Gaussian components the model may fit.
- **Max Iterations**: optimizer refinement cycles; more sharpen the fit but run slower.
- **Initial Lambda**: the damping factor guiding early optimization steps.
- **Histogram Resolution / Highlight Window Range / Highlight Detected Peaks / Fit Color & Auto**: control projection length, lookback shading, peak lines, and curve coloring.

## Frequently Asked Questions

### How many peaks should I allow the model to fit?

Trending charts usually resolve cleanly with fewer components, while rotational or consolidating markets can justify more nodes. Start conservative and add components only when obvious clusters go unmarked.

### How does it compare to a node-detection profile?

The [Volume Profile with Node Detection](/library/indicator/volume-profile-with-node-detection/) works from the classic binned histogram and flags its notable nodes. This tool instead fits a continuous model first and derives its levels from the fitted peaks.

### How do I access the Gaussian Volume Profile?

The profile is free, no plan needed. Pull it onto your chart from this page and point it at any market with reliable volume data. You can also copy the source code from this page and run it anywhere Pine Script® runs.