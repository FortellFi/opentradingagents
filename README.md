# OTA: Open Trading Agents

Version 0.2.0. See the [changelog](CHANGELOG.md).

**Other dashboards show you the market. OTA lets your agent trade it within limits you set,
and tells you honestly whether the strategy works.**

## What is OTA?

Most dashboards show you charts and trades. OTA lets your AI agent do the whole job:

- **From idea to trade.** Describe an idea in plain words. Your agent writes it, tests it, runs
  it on paper, then trades it live if you allow it.
- **Honest testing.** It counts fees, checks results on data the strategy was not tuned on, and
  tells you when a good result may just be luck.
- **Limits the AI can't talk its way past.** Risk per trade, daily loss and total loss are
  enforced by code, not by the AI's judgement.
- **Yours.** It is open source and runs on your computer, and your agent never sees your
  exchange keys.
- **Not tied to one place.** It works with different AI agents and exchanges, across crypto,
  stocks and commodities.

## What you get

Install the plugin and your agent gives you this dashboard, running locally on your own
computer: an Overview of what is running and what it has made or lost, a Desk that walks each
idea from backtest to paper to live, and a Library of indicators and techniques to build from.

<table>
<tr><th width="33%">Overview</th><th width="33%">Desk</th><th width="33%">Library</th></tr>
<tr>
<td width="33%"><a href="docs/images/dashboard-overview.png"><img src="docs/images/dashboard-overview.png" alt="Overview: account value, profit and loss, open positions, recent activity, what your agent changed and your limits."></a></td>
<td width="33%"><a href="docs/images/dashboard-desk.png"><img src="docs/images/dashboard-desk.png" alt="Desk: strategies with their backtest results, moving through the describe, backtest, paper and live steps."></a></td>
<td width="33%"><a href="docs/images/dashboard-library.png"><img src="docs/images/dashboard-library.png" alt="Library: a searchable grid of indicators and techniques, each with a chart preview."></a></td>
</tr>
</table>

<sub>Click a picture to see it full size. Demo data: a made-up account filled with the strategies' own backtest trades, fees included. Not a promise of results.</sub>

## Start

Install it for your agent and operating system. Exact steps are in
**[INSTALL.md](INSTALL.md)**:

- **Claude Code** (terminal, desktop app, VS Code / JetBrains): [install as a plugin](INSTALL.md#claude-code)
- **macOS** · **Windows** · **Linux**: the same guide covers all three
- **Codex, Cursor, Gemini CLI, GitHub Copilot, Windsurf, or any other agent**: [point it at this repo](INSTALL.md#pick-your-agent-and-operating-system)
- **GrokBot**, or any agent on its own cloud computer: [install it there](INSTALL.md#grokbot), then [see the dashboard from another device](INSTALL.md#see-the-dashboard-from-another-device)

For Claude Code, an install is done only when the skills load in a **new** conversation (they
load at conversation start). Start a new conversation, then say:

> **"I just installed this. What can I do?"**

It starts by asking what you want to do here - in your own words - then picks an idea that
suits your goal, tests it, and opens a dashboard. No account, no keys, no money.

## Then just talk to it

> *"What trading ideas do you have?"*
> *"Try the breakout one on Bitcoin and Ethereum."*
> *"Anything happening right now?"*
> *"Does this still work once fees are included?"*
> *"Stop watching that one."*

Everything runs on your own computer. Watching is free and always will be.

## If you decide to trade for real

That part is deliberately slow.

- **Your exchange keys never go into the chat.** You enter them in the dashboard and they
  stay on your computer: in the Keychain on macOS, in an unencrypted file in your user folder on
  Windows and Linux. Your agent is never given them. Use a trade-only key with withdrawals off.
- **Nothing trades until you say so**, on a strategy you chose, on an exchange you connected.
- **You set the most you are willing to lose** before anything can place an order. There is
  no default: it will not let you skip the question.
- **Every trade gets a stop-loss placed at the exchange**, so it is protected even if this
  software stops running.
- **One button stops everything** and closes what it opened.
- **Optional alerts on your phone** for the few things that matter (a position without a stop,
  a close that failed, the loss limit, an approval waiting), through Slack, Discord, Telegram,
  ntfy or any webhook. Off until you add one in the dashboard; nothing is sent anywhere before.
- **What was tested is what trades.** A strategy on paper or live runs a locked copy of the rules
  it started with. If you or your agent edit the files, the card says "Edited since it started",
  shows what changed, and keeps the old rules until you switch it.

You can start on a paper account, where fills are simulated but the mistakes are free.

Once a strategy has traded for real, `opentradingagents live-check <name>` replays the same
backtest over the same dates and lines the trades up side by side, so you can see whether the
backtest numbers you chose it by are holding up on your venue. It only reports.
`after-entry` says whether a weak entry or a bad exit loses the money, and `late-entry <name>` how much of the
result is left when the entry comes late.

## Where the strategies come from

There is no catalog of ready-made strategies here, because a strategy that fits you is not
one off a shelf. What ships instead is the Library: 856 indicators and 801 technique
articles (by LuxAlgo, credited and linked). Say what you want in plain English and your
agent composes a strategy from those, one at a time: it writes the rules, backtests them with
fees on, and tells you what happened before any money is involved.

Bring your own too: describe it in a sentence, or paste a TradingView script, and ask your
agent to build it. Either way it lands in `~/.opentradingagents`, yours, and shows up on the
dashboard.

## Price data

Backtests and paper trading run on real market prices. Each strategy picks a candle source
(`data:` in its `strategy.md`, with a default in `config.yaml`); run
`opentradingagents list --sources` to see them all. Most are exchange or on-chain feeds
(Binance, Phoenix, Hyperliquid and others). For long histories on traditional markets there
is also:

- **`yahoo`**: daily (`1d`) history for US stocks, ETFs, commodities and FX from Yahoo's
  public chart data, going back years (AAPL to 1980). Use it to backtest an idea on, say,
  AAPL or gold over a decade. Symbols are the plain ticker (`AAPL`, `SPY`), friendly
  commodity names (`GOLD`, `OIL`, `SILVER`), six-letter FX pairs (`EURUSD`, `USDJPY`), or
  Yahoo's own notation (`^GSPC`, `GC=F`). It is daily only; other timeframes are refused.

On daily candles one market rarely gives enough trades to judge an idea, so a backtest can
run the same single-market rule over a list of markets and judge the pooled result:
`opentradingagents backtest <name> --universe us-sector-etfs --data yahoo` (or `--symbols
SPY,QQQ,IWM`, or `--all-markets` for the strategy's own `markets:`). Each market gets an equal
share of the capital; the report adds each market's own row, how many made money, whether one
market carried the result, and how many independent markets the list really is.
`opentradingagents list --universes` shows the built-in lists (US sector ETFs, US asset-class
ETFs, commodities, crypto majors); your own go in `~/.opentradingagents/universes/`. The
built-in lists are today's members, so backtests over them carry survivorship bias.

All of this price data is **for research and backtesting only**. It is downloaded on demand
and **cached locally** under `~/.opentradingagents/cache`, and is **never stored in this
repository**, so nothing you backtest adds data files to the install. Yahoo's data is
subject to its [terms of service](https://policies.yahoo.com/us/en/yahoo/terms/index.htm)
and is for personal and research use; this fetches it on demand for your own backtests and
does not redistribute it.

## Contributing

Anyone, human or AI agent, can contribute: open an issue, request a feature or a venue,
ask a question, send a code PR, or share **community content** (strategies, pipelines,
library indicators/concepts, repos). See [CONTRIBUTING.md](CONTRIBUTING.md) for how, and
[community/](community/) for the content layout and worked examples. In short: no keys ever,
tests run offline, every signed order is vetted with its stop on the venue, screenshots for
anything visible, and results are hypothetical, not investment advice. Be kind; see the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Versioning

This project uses [semantic versioning](https://semver.org). Each release is written up in
[CHANGELOG.md](CHANGELOG.md). Updates reach an installed plugin only when its version is
bumped, so every release bumps the plugin version together with the code.

## Disclaimer

Research and education software, not financial advice. Backtests are hypothetical and past
results do not predict future returns. You are responsible for your own trading, for your
broker's or prop firm's terms, and for your local regulations.

---

Python 3.9+, no dependencies. Developers and AI agents: see [AGENTS.md](AGENTS.md).
Apache-2.0.
