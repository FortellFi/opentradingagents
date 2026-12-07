# opentradingagents

**A catalog of trading ideas your agent turns into working strategies, with a live dashboard
and hard risk limits. For people new to algo trading.**

The ideas are public knowledge - breakouts, mean reversion, trend following. What is hard is
everything after picking one: writing it, testing it honestly with fees on, watching it
decide in real time, and placing orders without losing the account to a bug. That is what
this does. You ask in plain words; Claude writes the strategy and runs everything.

**It is not a source of edge.** Most of these ideas lose money after costs, and the catalog
says so for each one, with the evidence. Finding that out in thirty seconds instead of with
real money is most of the value here. Trading on an exchange is optional, off by default,
and never switched on by the agent.

```
 strategies/<name>/        live dashboard                     optional: your exchange
 strategy.md (idea) ──►    Active · Signal feed ──────► opentradingagents.signal/v1 ──► CCXT connector
                           live prices over WebSocket          Off / Ask me / Auto      (or your local adapter)
                           signal at every candle close        hard risk limits         stop-loss on the exchange
```

- **Nothing to install.** Runs on the `python3` that ships with macOS and Linux, no packages.
- **Live, but only what you pick.** Activate a strategy on a market and it decides the moment
  each candle closes (1m to 1d alike) - streamed where the venue has a WebSocket, polled
  where it does not.
- **Rule-based and reproducible.** `signal.py` is a pure function, so the backtest and the
  live dashboard make the same decision on the same candles.
- **A standard signal.** Every decision is a `opentradingagents.signal/v1` object, so anything can
  consume it: the dashboard, your own tools, or the built-in trader.
- **Safe trading, if you want it.** Keys only in the dashboard (stored in your OS keychain),
  testnet first, 1x isolated by default, stop-loss on the exchange, hard limits, kill switch.
- **Honest backtests.** Next-bar fills, stop-first when a bar touches both stop and target,
  and a separate untuned (out-of-sample) section. Fees and slippage are off by default and
  the agent is told to turn them on before quoting you a number - they usually decide it.

## Get started (no coding, no terminal)

Open Claude Code — in your terminal, or the Claude desktop app — and ask for it in words:

> **"Install the opentradingagents plugin from github.com/FortellFi/opentradingagents"**

Claude adds it and installs it for you. Start a new session, then say:

> **"I just installed this. What can I do?"**

It asks a few short questions — have you traded before, how often you expect to trade, where
you plan to trade — then picks a trading idea that fits, writes it, backtests it with real
fees included, and puts it live on a dashboard. Watching costs nothing: no keys, no money,
simulated fills.

From there, just talk to it:

- *"Watch donchian-breakout on BTC, ETH and SOL"*
- *"Any signals right now?"* · *"How's it doing?"*
- *"Which of these ideas actually holds up with fees on?"*
- *"I want to trade this for real"* — it walks you through connecting an exchange, and asks
  what you are willing to lose before anything can place an order.

<details>
<summary>Prefer to type the commands yourself?</summary>

```
/plugin marketplace add FortellFi/opentradingagents
/plugin install opentradingagents@opentradingagents
```

</details>

Nothing to install: it runs on the `python3` that ships with macOS and Linux and needs no
packages. Market data comes from public Binance candles, so no API key is needed. Your data
stays on your machine in `~/.opentradingagents`.

## Trading the signals (optional)

opentradingagents defines a standard signal (`opentradingagents.signal/v1`) and an adapter standard, and
ships one thin connector built on [CCXT](https://github.com/ccxt/ccxt): USDT perpetual
futures on ~60 exchanges, with testnets on Binance, Bybit, OKX and others. CCXT is
installed on your machine the first time you connect; it is not part of this repo.

1. In the dashboard, open **Trading → Connect exchange**. **Your keys go only there,
   never into Claude.** They are stored in your OS keychain on your computer.
2. Start on **testnet** with a **trade-only key, withdrawals disabled**.
3. On an active strategy choose **Off / Ask me / Auto**. Every position gets its stop-loss
   on the exchange immediately; if the exchange refuses the stop, the position is closed.
4. Hard limits (risk per trade, position size, open positions, daily loss, orders per hour,
   allowed symbols) and a **Stop all trading** kill switch apply to everything.

**AI filter (optional):** switch it on per strategy and Claude reviews every entry before it
is traded (news, unusual moves, upcoming events), answering approve, half size or veto. It runs
on your own Claude Code login (Sonnet by default, about $0.02-0.04 and 5-20 seconds per
review, skipped if Claude can't answer), and the dashboard scores it: did the vetoed signals
go on to lose (it helped) or win (it hurt)?

Broker not covered by CCXT? Copy `dashboard/adapters/TEMPLATE.py` to
`~/.opentradingagents/adapters/<name>.py`, implement it, and it appears in the dashboard.

## For developers

```bash
git clone https://github.com/FortellFi/opentradingagents && cd opentradingagents
python3 bin/opentradingagents list                    # works straight from the clone
python3 bin/opentradingagents dashboard --open
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest -q
```

Codex and other agents: `AGENTS.md` points them to the skills in `skills/`.

## The ideas

`strategies/` holds **62 trading ideas** as markdown - trend, mean reversion, levels,
volatility, volume, seasonality - each with what it does, when it works, **when it fails**,
and what the research actually found. Some entries exist to correct a popular claim: fair
value gaps fill at 83.4% against 83.5% for random price levels, so the file says so.

```
opentradingagents list        # every idea; "built": false means nobody has written it yet
```

An idea has no code until someone picks it. Ask Claude for one and it writes the strategy,
validates it, backtests it with costs, and puts it on the dashboard.

## Add your own

```
strategies/my-idea/
  strategy.md     # frontmatter (name, timeframe, markets, data...) then the idea in words
  signal.py       # written by the agent: generate(candles, params, position) -> {"action", "stop", "target", "reason"}
  SKILL.md        # optional: review guide for the AI filter
```

`signal.py` and `backtest.json` are generated per user and are not committed - the repo
ships ideas, not code.

Ask your agent to "write a opentradingagents strategy that..." or "port this Pine script to opentradingagents".
The `opentradingagents-new-strategy` and `opentradingagents-port-strategy` skills cover the details. Every pull request runs
`opentradingagents validate`, the tests and a backtest in CI.

## Commands (what Claude runs for you)

| command | what it does |
|---|---|
| `opentradingagents list` / `show` / `validate` | browse the ideas and check them |
| `opentradingagents list --sources` | where candles can come from |
| `opentradingagents profile` | what onboarding learned about you |
| `opentradingagents limits [--set k=v]` | the hard limits, and whether anyone chose them |
| `opentradingagents market <symbol> [--connection]` | what a symbol is on a venue |
| `opentradingagents backtest <name> [--symbol] [--param k=v] [--write]` | backtest with costs and an out-of-sample split |
| `opentradingagents signal <name> --symbol X` | current signal, no orders |
| `opentradingagents trading` / `kill` / `unkill` | trading status (no keys), stop or resume all trading |
| `opentradingagents activate <name> --symbol X` / `deactivate` / `active` | choose which strategies are watched live |
| `opentradingagents scan` | evaluate every active pair now |
| `opentradingagents dashboard [--open]` | live dashboard at http://127.0.0.1:8765 |

## Disclaimer

This is software for research and education, not financial advice. Backtests are hypothetical
and past results do not predict future returns. You are responsible for your own trading,
for following your broker's or prop firm's terms, and for local regulations.

Licensed under Apache-2.0. Strategies may carry their own license in `strategy.md`.
