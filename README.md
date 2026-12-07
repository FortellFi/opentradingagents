# opentradingagents

**Try a trading idea without risking money. Claude builds it, tests it honestly, and shows
you what it would have done.**

Trading ideas are everywhere — moving average crossovers, breakouts, buying the dip. What is
hard is finding out whether one actually works before you fund an account. This does that
part: you pick an idea, Claude writes it, tests it with real fees included, and puts it on a
live dashboard where you can watch it decide.

**It will not make you money.** Most of these ideas lose after costs, and it tells you which
ones, with the numbers. Finding that out in thirty seconds instead of with your savings is
the point.

## Start

Open Claude Code — in your terminal or the Claude desktop app — and ask:

> **"Install the opentradingagents plugin from github.com/FortellFi/opentradingagents"**

Start a new conversation, then say:

> **"I just installed this. What can I do?"**

It asks a few short questions, picks an idea that suits your answers, tests it, and opens a
dashboard. No account, no keys, no money.

## Then just talk to it

> *"What trading ideas do you have?"*
> *"Try the breakout one on Bitcoin and Ethereum."*
> *"Anything happening right now?"*
> *"Does this still work once fees are included?"*
> *"Stop watching that one."*

Everything runs on your own computer. Watching is free and always will be.

## If you decide to trade for real

That part is deliberately slow.

- **Your exchange keys never go into the chat.** You enter them in the dashboard; they are
  stored in your computer's keychain. Claude never sees them.
- **Nothing trades until you say so**, on a strategy you chose, on an exchange you connected.
- **You set the most you are willing to lose** before anything can place an order. There is
  no default — it will not let you skip the question.
- **Every trade gets a stop-loss placed at the exchange**, so it is protected even if this
  software stops running.
- **One button stops everything** and closes what it opened.

You can start on a paper account, where fills are simulated but the mistakes are free.

## The ideas

`strategies/` holds 62 trading ideas written in plain English — what each one does, when it
works, and **when it fails**. Some are there to correct a popular claim rather than to be
traded. None of them has any code until you pick one; Claude writes that part.

Bring your own too: describe it in a sentence, or paste a TradingView script, and ask Claude
to build it.

## Disclaimer

Research and education software, not financial advice. Backtests are hypothetical and past
results do not predict future returns. You are responsible for your own trading, for your
broker's or prop firm's terms, and for your local regulations.

---

Python 3.9+, no dependencies. Developers and coding agents: see [AGENTS.md](AGENTS.md).
Apache-2.0.
