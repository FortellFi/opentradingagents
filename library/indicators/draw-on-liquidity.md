**Draw on Liquidity** keeps a live inventory of the untapped pools price could be reaching for and commits to one answer. Each pool is scored by tier weight over ATR distance, and the best score on the structure-bias side becomes the working draw, tagged DOL and pulled toward by a magnet gradient. That is the draw on liquidity read made explicit: target first, entries second.

## How to Trade the Draw on Liquidity?

- **DOL tag**: the working draw, emphasized with a wider solid line at its level.
- **Structure alignment**: the dashboard reports the bias and whether the draw aligns with it.
- **Draw reached**: price trading into the pool purges it and the read re-anchors to the next objective; both events carry alerts.
- **Draw flips**: the draw switching sides is a bias-grade change, alerted in both directions.

Tier weights follow the [SMC/ICT](/library/family/smc-ict/) hierarchy: weekly 4, daily 3, session and equal extremes 2, gaps 1.5, swings 1.

## Draw on Liquidity Settings

- **Pool toggles** (all default enabled): Prior Week High/Low, Prior Day High/Low, Session Highs/Lows, Equal Highs/Lows, Swing Highs/Lows and Unfilled Gaps.
- **Swing Detection Length** (default 10): swing confirmation width for pool registration.
- **Equal Level Tolerance** (default 0.1): ATR-multiple distance for merging swings into an equal highs/lows pool.
- **Minimum Gap Height** (default 0.5): ignores imbalances shorter than this ATR multiple.
- **Maximum Pool Age** (default 500): drops stale minor pools after this many bars.
- **Sessions**: Asia 1800-0300, London 0300-0930, New York 0930-1600 (all enabled), clocked on the Sessions Timezone (default America/New_York).
- **Structure Length** (default 50): swing length of the bias read.
- **Show Dashboard** (default enabled); Draw Gradient, Draw Tag and Pool Labels default on, Keep Swept Pools and Draw History Path off.

## Frequently Asked Questions

### How is the working draw actually chosen?

Tier weight divided by distance in ATR units: the nearest compelling pool wins, and higher-timeframe pools punch above their distance. The bias side is preferred, with a fallback to the other side when it holds no pools.

### How does this differ from Internal vs External Range Liquidity?

[Internal vs External Range Liquidity](/library/indicator/internal-vs-external-range-liquidity/) classifies where liquidity sits relative to the working range; this build ranks the whole inventory into one actionable target.

### Do the levels repaint?

Not from future data. Prior day and week pools come from completed periods, session extremes post after the window closes, and swing pools confirm Swing Detection Length bars after the pivot. Pools may also merge or age out: when a new swing merges into an existing pool, that pool's whole line, back to its first swing, moves to the outermost of the merged swings, and swept pools are removed unless Keep Swept Pools is on.