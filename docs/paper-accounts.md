# Paper accounts under a rule set

Several strategies on one paper account that has a profit target, loss limits, leverage caps and fees.
It answers two questions before any money is involved:

- **Replay**: had I started this account on many past dates, how often would it have passed or failed?
- **Forward**: started now, how does it do on prices nobody has seen yet?

Nothing here sends an order. The code has no path to a venue, and a test checks that.

## A rule set

One YAML file. `dashboard/paper_rules/example-evaluation.yaml` is a made-up example to copy. Your own files
go in `~/.opentradingagents/paper-account/rules/`, and `paper-account rules` lists what is found.

| Key | What it is |
|---|---|
| `start_balance`, `profit_target_pct` | The account passes at start x (1 + target) |
| `max_loss: {pct, kind}` | `static` counts from the start balance. `trailing` follows the highest equity and stops at the start balance, unless `trail_stops_at_start: false` |
| `daily_loss: {pct, base, reset_utc}` | A share of the day's start balance (or `day_start_equity`), or `null` for none |
| `on_equity` | `true`: open trades count toward the limits. `false`: closed trades only |
| `target_on: balance` | The target counts closed trades only, after the cost of closing |
| `best_day_pct` | No pass while the best day is more than this share of all profitable days |
| `leverage: {classes, markets}` | The most notional per dollar of margin, by class (`crypto`, `equity`, `index`, `commodity`, `fx`), then by market |
| `fee_bps`, `fees: {classes, markets}` | The fee per fill, and the classes or markets with another one |
| `slippage_bps` | A number, or `venue` for the usual figure of the price source |
| `funding` | Charge funding when the price source has a history of it |
| `min_order_usd`, `price_source`, `unprefixed_class`, `sources`, `notes` | Smallest order, where prices come from, the class of a name without a prefix, and your own notes |

A market with a prefix needs quotes: `"xyz:GOLD": 10`. An unknown key or a wrong value is refused with the reason.

## One account

```
opentradingagents paper-account rules
opentradingagents paper-account replay --rules example-evaluation --strategies sample-trend:ZEPHUSDT atr-breakout:NODEUSDT --risk-pct 0.5 1 --save first-look
opentradingagents paper-account start  --rules example-evaluation --strategies sample-trend:ZEPHUSDT atr-breakout:NODEUSDT --risk-pct 0.5 --name account-2
opentradingagents paper-account status account-2
opentradingagents paper-account stop account-2
```

- Each strategy runs a locked copy of its version, and the rules, the risk and the default exits are saved with the
  account. A later edit changes nothing in it.
- The strategies share the balance, the margin and the most open positions. An entry that does not fit is made
  smaller or skipped, and counted.
- While the dashboard runs, it plays each running account again after its candles close. The What if page shows them.

### How a candle is judged

Inside a candle the order of prices is unknown, so every choice is the worse one for the account:

- a stop and a target in one candle: the stop;
- a loss limit and a target in one candle: the limit;
- the worst price of every open trade is taken at the same time, and one touch of a limit ends the account;
- the target counts at candle closes only.

Fills, stops, time limits, trailing stops and costs are the backtest's own rules, compared trade by trade in a test.
One difference: a signal for the side already held changes nothing, as in the live engine.

## Many accounts: a paper test

`paper-group` runs one solo account per strategy and market, for tens or hundreds of strategies, all under one rule set.

```
opentradingagents paper-group plan --name spring-test --rules example-evaluation
opentradingagents paper-group start --plan FILE
opentradingagents paper-group refresh spring-test --loop
opentradingagents paper-group status spring-test --sort mean_r
```

- `plan` picks the markets by a fixed rule, written in the plan, and lists every strategy it left out with the reason. It
  reads the market list and prices from Hyperliquid, one request after another.
- `start` begins at the next 00:00 UTC. `--past-days N` checks it on past data instead, and is labelled so everywhere.
- `refresh --loop` is a low-priority process of its own. The dashboard only reads its files, on the Desk's Paper step.
- The rule for a good label is saved at the start with a digest: 30 trade days, a mean result above zero, a deflated
  Sharpe test of 95% that counts every strategy tried, and a family that holds up. Edit it later and there are no labels.
- A label switches nothing on.

A `manifest.json` in the strategies folder may say which strategies are variations of one idea:
`[{"name": "atr-breakout-v2", "family": "atr-breakout"}]`.

## How far to trust it

- **Past data flatters strategies picked on it.** A replay is a check of the sizing and the rules, not proof of an edge.
- **Start dates overlap.** 56 starts, one a week, are not 56 tries. The overlap is printed.
- **Some pass by luck.** A replay shows the pass chance beside the same trades with no edge. A paper test shows how many
  accounts would pass with no edge. Replays and past checks count as tries in the test plan.
- **Candles, not ticks.** A real account can survive a candle that ends this one. It can also slip more.
- Not simulated: liquidation, position size limits other than margin, and an order book.
- A strategy that reads open interest opens nothing here, and the notes say so.
