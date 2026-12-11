**Coral Trend** is the definitive clean build of the Coral Trend filter: six identical one-pole exponential smoothing stages run in series, then recombined with weights built from one lag-compensation constant so much of the stacked lag cancels out. What remains is a deliberately unhurried curve that rounds through turns instead of chattering, painted in its bullish shade while climbing and its bearish shade while sinking. The color, standing in for slope, is the entire signal.

## How to Trade the Coral Trend?

- **Color flip**: the line's slope turning up or down is the trend call; both directions carry alerts, with optional dot markers at the flip.
- **Pullback to the line**: the gradient fill makes stretch from the curve visible, so a return toward a still-rising line reads as a trend-joining spot rather than a change of regime.
- **Price cross**: crossings of the line itself fire separate bullish and bearish alerts for traders who want an earlier, noisier trigger.
- **Clustered flips**: several color changes stacked close together warn of a range: the filter has nothing to grip.

## Coral Trend Settings

- **Source** (default close): the series fed through all six smoothing stages.
- **Smoothing Period** (default 21): sets the single pole shared by the cascade. Longer periods give a rounder line with fewer, later color flips; shorter ones flip earlier but more often.
- **Constant D** (default 0.4): the lag-compensation weight. Higher values make the line livelier but overshoot around sharp turns; at 0 the compensation switches off and the output collapses to the bare triple-smoothed stage.
- Style inputs set the rising, falling and flat colors, line width, the price gradient fill and the optional flip markers.

## Frequently Asked Questions

### How does the Coral Trend compare to T3?

They are close relatives. [T3](/library/indicator/t3/) uses the same design trick (cascaded exponential stages recombined through polynomial weights of one constant), while Coral chains six stages and presents its output as slope color rather than a line to cross.

### Which settings should I start with?

The defaults, a 21-period cascade with Constant D at 0.4, sit where popular versions of the filter ship, though implementations disagree, so treat any pair as a starting point. Lengthen the period or lower D on noisy charts and accept later flips as the price of the calm.

### Why did the line overshoot at a sharp turn?

Overshoot is the cost of lag compensation: the same recombination weights that claw back lag let the curve swing past price briefly when direction snaps. Lowering Constant D reduces the effect in exchange for a slower, later-turning line.