---
name: volume-climax-reversal
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  vol_mult: 4.0
  vol_period: 50
  range_mult: 2.0
  atr_period: 14
tags: [volume, mean-reversion, idea]
---

# Volume climax reversal

A single bar with volume four or more times its 50-bar average, a range over twice ATR, and
a close in the opposite third of that range is forced selling finishing: the participants who
had to get out are out. Go long on the next close that reclaims the climax bar's midpoint,
and exit on a move back to the prior swing high or after a fixed hold. The stop goes just
beyond the climax bar's low - the widest point of the panic - which is far away, so the
position is small by construction and the trade only pays as a 3R-or-better attempt.

**When it works:** capitulation at an established level, where the rejecting close shows the
move was absorbed rather than continued. Hit rate is under half but the payoff is large.

**When it fails:** climax volume frequently marks continuation, not exhaustion - the print is
initiative buying or selling pressing on, and the close-location filter is the only thing
separating the two, at a hard cost in sample size. In crypto the print is often one venue's
liquidation cascade, and venue volume is fragmented and partly wash-traded, so aggregate
across venues or you are reading a single exchange's artifact.

**Evidence:** The catalog reports a hit rate typically below 45% with 3R-plus payoffs, and
warns that climax volume often marks continuation and that in crypto you must aggregate
across venues or you are reading one exchange's liquidation print.
