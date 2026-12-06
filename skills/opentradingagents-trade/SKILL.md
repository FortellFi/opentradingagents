---
name: opentradingagents-trade
description: Trading opentradingagents strategy signals on an exchange (crypto futures via CCXT, a Fortell evaluation, or a local broker adapter). Use when the user wants to connect an exchange or broker, trade a strategy with real or paper money, set up trading on Fortell, Binance, Bybit or OKX, run a strategy on a prop evaluation, trade signals automatically or with approval, check positions or trades, set risk limits, or stop all trading.
---

# Trading opentradingagents signals

Trading is set up and controlled **in the opentradingagents dashboard**, not in this chat.

Answer by the three rules in the opentradingagents skill: never name a file, never end
with nothing running, do the work rather than listing commands. Setting up trading takes
minutes and several answers from the user - put the strategy on the dashboard to watch
first, so they have something real on screen while the rest is decided.

## Before anything trades: whose numbers are these?

Ask these **one at a time, waiting for each answer**, before switching any strategy on.
Never carry an answer over from a default, from the strategy's author, or from another
account. Risk appetite belongs to the person, not to the tool or the strategy.

1. **Which connection**, if more than one - and say whether it is real money or practice,
   in those words.
2. **The floor**: how much they are willing to lose on this account in total. Trading
   cannot be switched on without it (`limits.max_total_loss_usd`); the dashboard asks for
   it while connecting.
3. **How much per trade.** Read the balance first (`$CLI trading`) and propose a number
   from it. The strategy's `risk:` is a suggestion from its author about someone else's
   money.
4. **Ask me or auto.** Default to ask.

Check `limits_are_default` in `$CLI trading`: while it is true nobody has ever chosen the
hard limits, which ship at $100 a trade, $5,000 a position and $300 a day - sized for
nobody, and often larger than the whole balance. Treat it as a blocker, not a detail.

Apply the answers instead of leaving them in the chat:

```
$CLI limits --set max_risk_per_trade_usd=1 --set max_daily_loss_usd=2 --set max_open_positions=1
```

Then read back what you are about to do in two sentences and wait for a yes.
You explain, guide and report; the user connects and decides in the dashboard.

`CLI="python3 <this skill's base directory>/../../bin/opentradingagents"`

## Never handle API keys

- Never ask for, read, store or repeat API keys, secrets or passphrases.
- If the user pastes a key into the chat: do not use it. Tell them plainly that it has
  now been exposed, that they should **delete that key at the exchange and create a new
  one**, and enter the new one only in the dashboard.
- Keys entered in the dashboard go to the macOS Keychain (or an owner-only private file on
  other systems) on their own computer. opentradingagents and Claude never see them.

## Connecting an exchange: guide the user to the dashboard

1. Make sure the dashboard is running: `$CLI dashboard --open` (in the background).
2. Tell them: open the **Trading** tab, then **Connect exchange**. On first use it installs
   exchange support (CCXT, one time, about a minute).
3. Explain, in plain words, before they create keys at their exchange:
   - Start on **testnet** (fake money). Binance, Bybit and OKX all have one.
   - Create a **trade-only** key with **withdrawals disabled**; restrict it to their IP if
     the exchange allows it.
   - Leverage **1x** and **isolated** margin are the defaults. Futures can lose more than
     spot: higher leverage brings the liquidation price closer.
4. Brokers CCXT does not cover: a local adapter. Copy `dashboard/adapters/TEMPLATE.py` to
   `~/.opentradingagents/adapters/<name>.py` and implement it (you may help write the code, but the
   keys still go only into the dashboard).

## Turning trading on or off for a strategy

The user can do it in the dashboard (active strategy → Trading), or ask you:

```
$CLI trade <strategy> --symbol BTCUSDT --mode off          # always fine: reduces risk
$CLI trade <strategy> --symbol BTCUSDT --mode ask [--connection <name>]
$CLI trade <strategy> --symbol BTCUSDT --mode auto --confirm-auto [--connection <name>]
```

- Only change modes when the user asks. Never switch anything on by yourself.
- **Auto needs an explicit yes in the chat first.** Before running it, tell the user which
  exchange it is and whether it is **real money or testnet/demo** (see `$CLI trading`),
  that orders will be placed without asking, and the risk limits that apply. Only after they
  confirm, run it with `--confirm-auto`.
- The strategy must be active, and an exchange must already be connected in the dashboard.
- A running dashboard shows the change within a couple of seconds, and the activity log
  records that it came from Claude.

| Mode | What happens on a signal |
|---|---|
| Off (default) | Nothing is traded. |
| Ask me | Every entry waits for Approve / Skip in the dashboard (with a notification). It expires with the signal. |
| Auto | Entries are placed immediately. |

Exits of positions opentradingagents opened are always placed immediately, and every position gets
its stop-loss **on the exchange** the moment it opens (if the exchange refuses the stop, the
position is closed at once). Hard limits from `~/.opentradingagents/config.yaml` apply to every order:
risk per trade, max position size, max open positions, max daily loss, orders per hour,
allowed symbols.

## AI filter (Claude reviews each entry)

With the AI filter on, every ENTRY signal of that strategy is reviewed by Claude before it is
traded: one news search, unusual move size, upcoming events, market-wide moves. The answer is
approve, half size or veto, with a one-sentence reason. Exits are never reviewed. Each review
runs on the user's own Claude login (Sonnet by default), takes about 5-20 seconds and costs
roughly $0.02-0.04. If Claude cannot answer, the trade is skipped (config `ai_filter.on_failure`).

```
$CLI trade <strategy> --symbol BTCUSDT --mode ask --ai-filter on    # or off
$CLI ai-review <strategy> --symbol BTCUSDT --side long              # dry run now, places no order
```

Before switching it on, tell the user the cost and that it is an experiment: the dashboard
shows whether vetoed signals would have lost (the filter helped) or won (it hurt). On fast
strategies (1m) it can mean dozens of reviews a day per market.

## Reporting (read-only commands you may run)

```
$CLI trading      # connections (never keys), open positions, pending approvals, recent activity
```

Explain positions and the activity log in plain words: what opened, what closed with what
result, what was rejected and why.

## Stopping everything

If the user wants to stop, or anything looks wrong:
```
$CLI kill         # skips pending approvals and closes every position opentradingagents opened
$CLI unkill       # allow trading again
```
The dashboard has the same switch ("Stop all trading").

Backtests and signals are not promises. Trading futures can lose real money quickly; say so
when the user moves from testnet to a live connection.

## Evidence before claims

Say nothing about money you have not just read from `$CLI trading` or the journal in this
message. "I placed it", "it should be closed", "it is probably filled" are not results.
If a command failed or you could not check, say exactly that instead.

## Prices come from the exchange you trade on

A `stop` is an absolute price, so the venue that has to fill it is the venue whose candles
the strategy should be reading. Once a strategy is set to trade on a connection whose
exchange also publishes candles (Fortell today), opentradingagents switches that strategy's data
to it automatically — the dashboard card shows "prices from <source>".

A strategy that pins `data:` in strategy.md keeps it, because the author chose it, but the
card then warns that prices and orders come from different venues. Tell the user plainly:
the backtest describes one market and the orders go to another, so the stop and target may
sit at levels the trading venue never printed.

## The floor

Before anything can trade, the user has to decide **the most they are willing to lose on
that account in total** (`limits.max_total_loss_usd`). There is no default: switching a
strategy to `ask` or `auto` is refused until it is set, because a number nobody chose is
not a decision. The dashboard asks for it while connecting the exchange, which is the only
moment the account's size is known.

It is counted from the account's balance when the connection was added. After a deposit or
a withdrawal it must be re-measured, or a withdrawal reads as a loss.

Some exchanges have a floor of their own — a prop-firm drawdown rail, a margin line — and
the adapter reports what is left of it. An entry risking more than that remaining room is
refused with the reason, so opentradingagents stops before the exchange does.
