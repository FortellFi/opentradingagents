---
name: opentradingagents
description: Trading strategies, live signals and a dashboard. Use when the user asks about trading signals, which strategies are working, what is signalling now, activating or watching a strategy on a market, signal or trade history, opening the opentradingagents dashboard, or backtesting a strategy.
---

# opentradingagents: strategies, signals and the dashboard

The user is usually not a developer. Do everything for them: run the commands yourself,
never ask them to open a terminal, and answer in plain language (no JSON, no jargon).

## Running opentradingagents

Everything is bundled with this plugin and needs only `python3` (built into macOS and most
Linux; on Windows install Python from python.org once). The CLI lives two folders above
this skill:

```
STRAT="python3 <this skill's base directory>/../../bin/strat"
```

Data, settings and history are kept in `~/.opentradingagents`.

## How it works

- **Library**: every strategy in opentradingagents. Nothing runs until the user picks one.
- **Active**: the strategy x market pairs the user switched on. Only these are watched,
  live, over one Binance WebSocket connection. A signal is computed the moment a candle
  closes (1m or 1d alike) and appears on the dashboard within about a second.

## "Show me the dashboard" / first use

Start the dashboard **in the background** (it keeps running and streams live data):

```
$STRAT dashboard --open
```

If it is already running, the same command just opens it in the browser
(http://127.0.0.1:8765). In the dashboard the user can browse the Library, see each
strategy's results, and press Activate. If nothing is active yet, suggest a strategy and
market from `$STRAT list` and offer to activate it.

## "Watch / activate X on BTC" and "stop watching X"

```
$STRAT activate <strategy> --symbol BTCUSDT
$STRAT deactivate <strategy> --symbol BTCUSDT
$STRAT active                      # what is being watched
```

Any Binance spot symbol works (BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT ...). A running
dashboard picks up the change within a couple of seconds; no restart needed.

## "Any signals?" / "What's happening?"

```
$STRAT scan            # evaluates every ACTIVE pair now: state, signal, open trade, recent signals
```

Summarise: which strategy, which market, long/short/exit, price, stop, target, and the
reason in one line each. If nothing fired, say so and mention what is currently in a trade.
If nothing is active, offer to activate something.

## "Which strategies work?" / "Tell me about X"

```
$STRAT list
$STRAT show <name>
$STRAT backtest <name> --symbol ETHUSDT
```

Explain results honestly: return, worst drawdown, win rate, number of trades, and the
"untuned period" (the most recent 30% of data, a fairer test). Backtests are hypothetical
and do not include fees or slippage, so real results would be lower. Never present them as a promise.

## Trading the signals

Signals are information only until the user connects a broker. If they want to trade,
use the `opentradingagents-trade` skill. Every signal is also simulated on the dashboard, so no broker is needed to follow results.

## Evidence before claims

Never state a result you have not just read from a command's output in this message.
A trading claim the user acts on is worse than no answer.

| Claim | What must be in front of you first | Not enough |
|---|---|---|
| "this strategy is profitable" | a `backtest` run you just did, quoting **out-of-sample** too, with fees and slippage set | the `return_pct` in `backtest.json` |
| "it is signalling / nothing is signalling" | `scan` output from now | the dashboard a few minutes ago |
| "it is trading" | `trading` output showing the connection and mode | "I set it to auto" |
| "the position is closed" | a `closed` entry in the journal with a fill price | "I sent the close" |
| "the stop is in place" | the `opened` entry's `stop_order_id` | the signal had a `stop` |

| Excuse | Reality |
|---|---|
| "the backtest only looks bad because of fees" | fees are real; report the number with fees |
| "raise leverage, it is only a test" | testnet habits become live habits; keep 1x |
| "it exits on the opposite signal, so it needs no stop" | every entry needs a stop; it sets the size |
| "it is only testnet, the limits do not matter" | the limits are what the user will rely on later |
| "one good backtest is enough" | one symbol, one window, chosen by the author |
