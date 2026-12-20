---
name: "Prop Firm Risk Limits: How to Pass an Evaluation"
author: sandeshbsuvarna
family: risk-exits
description: How to size trades to pass a prop firm evaluation. Risk per trade is set from the drawdown limit, not the account size, so a small edge survives long enough to reach the target.
licence: CC-BY-4.0
verified: false
---

# Prop Firm Risk Limits: How to Pass an Evaluation

A prop firm evaluation is a race between two lines: a profit target above you and a maximum
loss below you. Your strategy decides which way you drift. Your **risk per trade** decides
whether luck ends the race before that drift shows.

This is a sizing method, not a strategy. It gives no entries or exits, and it cannot turn a
losing strategy into a winning one.

## Size from the drawdown, not the account

The maximum loss is your real account size, so count **losses of room** before anything else.
An evaluation of $100k with a maximum loss of $4k is, for sizing, a $4k account.

```
losses of room = loss room left / risk per trade
```

**Eight to ten losses** is a common middle ground, which means risking 1/8 to 1/10 of the loss
room. Use the **room left today**, not the room on day one.

## What size does to the chance of passing

Risking less per trade raises the chance of passing, and makes it slower.

Simulated chance to pass when the target is 1.5 times the drawdown, for a strategy that wins
55% of the time and makes as much on a win as it loses on a loss:

- 1/20 of the drawdown per trade: 98% static, 91% end-of-day trailing, 91% per-trade trailing
- 1/10: 87% static, 69% end-of-day trailing, 66% per-trade trailing
- 1/8: 81% static, 61% end-of-day trailing, 59% per-trade trailing
- 1/4: 64% static, 49% end-of-day trailing, 44% per-trade trailing
- 1/2: 52% static, 46% end-of-day trailing, 39% per-trade trailing

With end-of-day trailing, a typical pass took 242 trades at 1/20, 85 at 1/10, 58 at 1/8,
16 at 1/4 and 5 at 1/2.

- **Smaller is safer but slower.** Doubling the size cuts the trades needed, and the chance of passing falls with it.
- **The drawdown type matters as much as the size.** A static limit stays put. A trailing one follows your best balance up, so giving back profit uses up the room.
- **A further target is harder.** At 1/10 risk with end-of-day trailing, moving the target from 1.5 to 2 times the drawdown lowers 69% to 60%.

## With no edge, size cannot save you

A strategy with no edge mostly fails at every size. The same test with a win rate of 50%,
end-of-day trailing, passes 25% of the time at 1/10 risk and 35% at 1/2. Bigger
bets look better here only because there is no edge to protect: it is a coin toss either way. It also means that **passing once does not prove a strategy works**.

## Checks before you start

Confirm the edge, then check that no single day can break a rule.

- **Measure the edge first.** Use win rate and average result per trade, after costs, over as many trades as you can get. If the average is zero or negative, stop.
- **Worst day:** trades per day x risk must stay under the daily loss limit, if there is one.
- **Best day:** trades per day x a typical win must stay under the consistency cap, if there is one.
- **Positions open together:** add up their risk. Markets that move together can all hit their stops at once, so treat them as one larger trade.
- **Read how the limit is measured.** Some firms count open losses, or trail on open profit. Both are stricter than the test above.
- **Check for a deadline.** Without one, time is free and smaller size costs only patience.

## Setting it in opentradingagents

These ideas map onto the hard limits every order is checked against.

- Risk per trade: `limits.max_risk_per_trade_usd`
- Worst day: `limits.max_daily_loss_usd`
- Positions open together: `limits.max_open_positions`
- Stop before the firm does: `limits.max_total_loss_usd`, set just under the loss room

A strategy's own `risk_per_trade_pct` applies too, and the smaller of the two wins. Raising
the dollar limit alone may change nothing.

## When it fails

Real trading is less tidy than the simulation, so treat these chances as optimistic.

- **Uneven payoffs.** Trend strategies often lose most trades and live off a few big wins. Losing streaks are longer than in this test, so the real chance of passing is lower.
- **Clustered losses.** The simulation treats trades as independent. Real losses bunch up when the market changes.
- **Costs.** Fees and slippage are not included. At small sizes they can eat a thin edge.

**Method:** 100,000 simulated evaluations per cell, fixed risk, independent trades, 1:1 payoff,
three trades a day, at most 1,500 trades, no costs. Results are hypothetical and not
investment advice.

**Credit:** prompted by "How to Beat Prop Firms Using Math" by @El3mentss (propfirmmonitor.com).
The text and the simulations here are independent.
