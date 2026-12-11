**Evening Star** is the definitive clean build of the evening star, the three-candle top that marks an advance rolling over. Each candle is sized against the average real body of the preceding bars, so “long” and “small” adapt to the chart. Completed patterns are shaded and labeled (Evening Doji Star when the star prints as a doji), with dashed trigger and stop levels.

## How to Trade the Evening Star?

- **Pattern label**: long bullish candle, small star at or above its close, long bearish candle closing at least 50% into the first body. A warning, not an automatic short.
- **Trigger break**: price trading below the trigger level (the third candle's low by default) confirms the setup and fires its own alert.
- **Stop at the star's high**: a move above the star invalidates the pattern and is alerted separately.

Context filters do the heavy lifting: by default the first candle must close above a 50-bar SMA, keeping detections out of mid-range chop.

## Evening Star Settings

- **Body Average Length** (default 14): bars in the average real body.
- **Long Body Multiplier** (default 1.0) and **Small Body Multiplier** (default 0.5): minimum outer bodies and maximum star body versus that average.
- **Minimum Penetration %** (default 50): required depth of the third close into the first body.
- **Require Star Body Gap** (default off): enforces the classic gap placement.
- **Doji Body % of Range** (default 5): at or below this share of the star's range, the label upgrades.
- **Merged Shooting Star Check** (default off): the merged three-candle bar must show a dominant upper rejection.
- **Uptrend Filter** (default on, **SMA Length** 50), **Overbought Filter** (default off, **RSI Length** 14, **Level** 70), **Volume Filter** (default off, **SMA Length** 20).
- **Trigger & Stop Levels** (default on), **Trigger Level** (default Third Candle Low), **Levels Extension** (default 10); **Pattern Labels** and **Pattern Highlight** (both on) cover the drawings.

## Frequently Asked Questions

### How is the Evening Star different from the Morning Star?
They are mirrors. The evening star caps an advance and resolves with a bearish drive back into the first candle's body, while the [Morning Star](/library/indicator/morning-star/) prints after a decline and resolves upward.

### Does the star have to gap above the first candle?
Not by default. True gaps are rare in around-the-clock markets, so a star at or above the first candle's close qualifies. Enable Require Star Body Gap for the classical placement.

### What do the trigger and stop levels represent?
The trigger is the entry reference: the third candle's low by default, or its close for immediate entries. The stop sits at the star's high. Alerts fire when either breaks.