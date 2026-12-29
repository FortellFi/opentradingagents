# Strategy weights

Off by default. When it is on, a live strategy's risk per trade follows how that strategy has really
done, slowly and within bounds. This page states the rule, then a test of whether it helps.

## The rule

* **Evidence.** The closed live trades of one row: the same strategy, market, connection and account,
  opened under the version the row runs now. Trades of an earlier version, another account or another
  connection never count. Paper and backtests never count.
* **In R.** Each result is its profit or loss over the risk at entry, held to -3R..+3R, so the size a
  weight sets never feeds back into the measure and one lucky fill cannot carry it.
* **Shrunk.** `shrunk = (n * row average + 20 * group average) / (n + 20)`. The group is every live
  row, measured the same way; with fewer than 20 trades in it, the prior is 0R.
* **Nothing before 20 trades.** With about 1R of spread per trade, the error of an average of 20 trades
  is about 0.22R: still large beside the edges that matter (0.1R to 0.3R).
* **Target.** `1 + shrunk / 0.5`, between the floor (50%) and 100%. -0.1R shrunk gives 80%; -0.25R or
  worse gives the floor. Above 100% (to at most 150%) only if the user allows it on the page, with a
  confirm, and never past a hard limit.
* **Slow.** Once a day at 00:00 UTC, at most 10 points, only when the target is 5 points or more away,
  never on a day the row holds a trade. Each move is journalled as `weight_moved`.
* **Your own cap.** A row can be held at or under a number of yours, whatever its results say.
* **New entries only.** Every hard limit applies after the weight. A size under the venue's minimum is
  refused, never rounded up.
* **With trade size while losing on too.** Both apply, the weight first: 80% of $94 is $75.20, and half of
  that is $37.60. `bigger` never lifts a trade over its weight: a strategy at 100% or less stays there, and
  only one you let go above 100% can be raised by both, up to every hard limit.

Example: the usual risk is $10. A strategy has 32 live trades of this version averaging -0.20R and
the group averages +0.05R. Shrunk is (32 x -0.20 + 20 x 0.05) / 52 = -0.10R, so the target is 79%.
From 100% it takes two daily updates to reach 80%, where it stays (79% is less than 5 points away), and
a new trade then risks $8.

## Does it help?

`python tools/weights_sim.py` plays the rule on made-up trades with a known edge: 300 runs of 180 days,
six strategies trading about 0.7 times a day each, wins of 1.5R, losses of 1R, $10 at risk per trade.
"Pass" is the share of runs that make $150 before losing $100. "Lower" is every strategy at the
average weight the rule ended up using, so it shows what is only less risk.

| Case | Usual: profit $ / worst drop $ / pass | With weights | Lower, same average | Good trades shrunk |
|---|---|---|---|---|
| All equal, +0.05R | +257 / 260 / 54% | +242 / 247 / 54% (average 95%) | +251 / 243 / 57% | 36% |
| One +0.30R, five -0.10R | -211 / 445 / 25% | -147 / 371 / 26% (average 87%) | -173 / 381 / 25% | 15% |
| One -0.30R, five +0.10R | +179 / 282 / 48% | +235 / 245 / 50% (average 92%) | +173 / 258 / 48% | 31% |
| One fades +0.30R to -0.30R, five +0.05R | +164 / 298 / 64% | +162 / 282 / 65% (average 95%) | +163 / 281 / 66% | 32% |
| All poor, -0.05R | -299 / 496 / 21% | -268 / 445 / 20% (average 88%) | -250 / 426 / 20% | none are good |

What it says:

* With equal strategies it costs a little: about one good trade in three is made smaller by bad luck.
* It helps when some strategies are truly poor and others are not, and then by more than only risking
  less. Switching the poor one off helps far more: at -0.30R a trade it loses about $3 on each of its
  roughly 120 trades.
* It does not catch an edge that fades. 20 trades and 10 points a day are too slow for that, by design.
* It hardly changes the chance to pass.

So it is a slow safety net, not an edge. Leave it off unless several strategies run live with uneven
records and you want weak ones to risk less while you decide whether to switch them off.
