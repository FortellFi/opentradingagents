---
name: opentradingagents-port-strategy
description: Convert an existing strategy (TradingView Pine Script, freqtrade, backtrader, Python, or a written description) into a opentradingagents strategy. Use when the user pastes or links a strategy from another platform.
---

# Porting a strategy into opentradingagents

## Read the script first, then ask only what you cannot read

Never ask what the script already tells you, and never guess what it does not. Read it
end to end, fill in everything you can, then ask the user about each gap below that
actually applies — **one question at a time, in plain words, and wait for the answer**.
Do not write `signal.py` until every applicable gap is closed. A silent guess here
produces a strategy that backtests fine and behaves differently with real money.

**The gaps worth asking about** (skip any the script answers):

1. **No stop-loss.** Most Pine scripts exit on the opposite signal and never set one.
   opentradingagents **requires a stop on every entry** — position size is derived from it, and an
   entry without one is refused by the risk gate. Ask what the stop should be: a multiple
   of ATR, a fixed %, the recent swing low/high, or the opposite signal only (in which
   case a wide safety stop is still needed, and say so).
2. **Fill timing.** If the script uses `process_orders_on_close` or fills on the signal
   bar, say plainly that here a signal on bar *i* fills at the **open of bar i+1**, and
   that results will differ. Ask whether to keep the rule as written or shift it.
3. **Pyramiding or partial exits.** Not supported: one position per strategy and market.
   If the script adds to winners or scales out, ask which single entry and exit to keep.
4. **Higher-timeframe calls.** `request.security()` on another timeframe has no
   equivalent; a strategy sees one timeframe. Ask whether to drop the filter or run the
   whole strategy on the higher timeframe.
5. **Which market and timeframe.** Pine scripts are tuned on one chart. Ask which symbol
   and timeframe they ran it on — that becomes `markets:` and `timeframe:`.
6. **Which numbers stay adjustable.** Ask which inputs belong in `params:` (so they can be
   swept in a backtest) and which are fixed parts of the idea.
7. **Where it came from.** Ask for the link and whether the script is public, for
   `source_url:` and `license:` (see below).

If the user does not know an answer, propose the sane default, name it as your choice,
and write it in strategy.md under "Decisions made while porting" so nothing is hidden.

## Then port it

1. **Check the license first.** Open-source Pine scripts are usually MPL-2.0; freqtrade
   strategies are often GPL-3.0; protected/invite-only scripts cannot be copied. Put the
   original license in `license:` and the link in `source_url:` in strategy.md. If the license is unclear
   or does not allow redistribution, re-implement the idea in your own words and code, and
   credit the source.
2. **Extract the rules** in plain language: entry long, entry short, exits, stop, target,
   filters, timeframe. Write them into strategy.md, below the frontmatter.
3. **Translate** to `signal.py` following the opentradingagents-new-strategy skill.
4. **Remove look-ahead and repainting**, the most common porting bugs:
   - Pine `security()` / `request.security()` with `lookahead_on`, or higher-timeframe data
     used before that bar closed.
   - Pine `strategy.entry` filling on the same bar's close: in opentradingagents, a signal on bar i
     fills at bar i+1's open.
   - freqtrade `shift(-1)` or anything indexing future rows.
   - Pivots/zigzag that confirm N bars later: only use them after confirmation.
5. **Map position logic.** Pine `strategy.exit(stop=, limit=)` becomes `stop`/`target`.
   Pyramiding and partial exits are not supported in v0; note this in strategy.md.
6. **Validate, then debug it** with the checklist in the opentradingagents-new-strategy skill
   (`trades: 0`, `skipped_entries`, suspiciously high win rate, out-of-sample collapse),
   then `opentradingagents backtest <name> --write`.
   Compare with the original platform's results if the user has them, and explain
   differences (costs, fill timing, data source).
