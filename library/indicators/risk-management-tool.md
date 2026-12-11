**Risk Management Tool** handles the arithmetic that turns a trade idea into a survivable position: it derives position size from your account and chosen risk using fixed-fractional logic, plots stop-loss and take-profit levels, and displays profit and loss as the trade develops. Exits can be defined as a fixed price value, a percentage, one ATR from entry (the entered value sets the ATR period), or a rolling range, and entries can trigger from a cross with an external source rather than a hand-typed price.

The cross-based entry is the standout: feed it a volatility stop or similar line and the position takes its entry from the open of the bar after the crossing: no constant manual updates for trailing-style plans.

## How to Trade the Risk Management Tool?

- **Set direction and risk first**: choose Long or Short, then cap risk as a percentage of the account or a fixed amount. The tool sizes the position to match.
- **Anchor exits to volatility**: the ATR method places stops and targets one ATR from entry, the Range method uses a rolling range, and each has its own configurable period.
- **Automate the entry**: enable Entry From Cross to take the entry price from a crossing with your chosen source.
- **Think in risk units**: with the stop distance fixed, weighing target distance against it, the trade's R-multiple, keeps expectations honest.

Whatever risk figure you choose, keeping it a consistent fraction of capital is the discipline; sizing then adapts to every stop the market forces on you.

## Risk Management Tool Settings

- **Position Type**: trade direction, Long or Short.
- **Account Size**: total capital the sizing math works from.
- **Risk**: maximum risk per trade, as a percentage of the account or a fixed amount.
- **Entry Price**: manual entry level for the position.
- **Entry From Cross**: derive the entry from a cross with an external source instead.
- **Take Profit / Stop Loss**: target and loss thresholds, each set with a method (ATR, %, Price or Range); with ATR or Range, the entered value is used as the lookback period.

## Frequently Asked Questions

### What risk setting should I use?

The often-quoted guideline is about 2% of account size per trade. Treat it as a ceiling to adapt to your drawdown tolerance, not a hard rule. The Risk input accepts a percentage or a fixed amount.

### What should I check beyond position size?

Whether your risk fraction survives a losing streak. [Risk of Ruin](/library/indicator/risk-of-ruin/) estimates the odds that a given risk level eventually cripples an account, making it a natural companion to disciplined sizing.

### Do I need a plan to use the Risk Management Tool?

No. It is included free of charge in the LuxAlgo Library, for long and short positions alike. You can also copy the source code from this page and run it anywhere Pine Script® runs.