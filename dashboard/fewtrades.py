"""Why so few trades? A report-only funnel for a backtest.

A strategy can make far fewer trades than the pass rules want, and the tool only says
"too few". The honest next move is not to loosen a random filter until it trades more --
that is curve fitting, and every change is a new try that counts in the luck check. The
honest next move is to SEE where the candles went: how many the rules were never asked
about (warm-up and the final bar), how many were spent inside a trade, how many were flat
and held, and of the entry signals that did come, how many became a trade and how many were
refused and why.

This module counts exactly that, so every number adds up to the candle count. It is NOT an
optimiser and it NEVER changes the verdict, the pass rules or the number of tries counted,
and it records no extra run. It sits beside the result like the checks in ``edge.py`` and
``nearby.py``.

How it counts, without re-simulating the engine or perturbing the recorded run:

* The position state at each bar is reconstructed from the run's own trade list (a trade
  holds a position from its entry bar up to, but not including, its exit bar), so we know for
  every bar whether the strategy was asked while flat or while already in a trade.
* ``generate`` is then replayed over the same bars with the same windows and the same
  position argument the engine used. Strategy ``signal.py`` functions are pure (the repo
  requires it), so the signals are identical to the recorded run; nothing is re-run through
  the trading engine, so results are untouched.
* An entry signal (one raised while flat) became a trade when a trade opened on the next bar
  (matched by timestamp, the engine's own record); otherwise it was refused. The refusal
  reason -- no stop, the open gapped through the stop, the open already at or past the
  target, or a zero size -- is read with the very same tests ``backtest.open_`` uses. A
  short raised while ``allow_short`` is off is counted on its own, since the engine turns it
  into a flat (no trade, no skip).

For a flat hold, WHERE in the strategy's own code the hold was decided is found two ways,
preferring the one the strategy itself offers:

* If every hold carries a non-empty ``reason`` (the loader keeps it, see
  ``spec.normalize_signal``), holds are grouped by that reason -- the strategy's own words.
* Otherwise a trace function, limited to the strategy's own folder and restored even on an
  exception, records which ``return`` line ended each ``generate`` call (the outermost
  strategy frame only, so a helper in another file never confuses it), and holds are grouped
  by that line, shown with its source and the nearest enclosing ``if`` condition.
* A strategy that decides in ONE place -- a single ``return`` at the end, or a one-line
  ``return x if y else z`` -- is reported honestly as deciding in one place; the conditions
  are never guessed apart.

Pure standard library (``ast``, ``os``, ``sys``), Python 3.9+.
"""
import ast
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

from .data import timeframe_ms


# --------------------------------------------------------------------- reading the code

def _parse_generate(path: Path) -> Optional[dict]:
    """Parse ``signal.py`` and map each ``return`` in ``generate`` (not in a nested helper
    def) to its source line and nearest enclosing ``if``. Returns None if it cannot be read
    or there is no ``generate`` -- the caller then falls back to a plain count with no sites.
    """
    try:
        src = path.read_text()
        tree = ast.parse(src)
    except Exception:  # noqa: BLE001 - an unreadable file is data, not a crash
        return None
    gen = next((n for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "generate"),
               None)
    if gen is None:
        return None
    returns: List[dict] = []

    def body_stmts(node):
        """The statement lists directly under ``node``, as (statements, is_else) pairs."""
        if isinstance(node, ast.If):
            yield node.body, False
            yield node.orelse, True
        elif isinstance(node, ast.Try):
            yield node.body, False
            for h in node.handlers:
                yield h.body, False
            yield node.orelse, False
            yield node.finalbody, False
        else:                                            # FunctionDef, For, While, With, ...
            yield getattr(node, "body", []), False

    def walk(node, cur_if, cur_branch):
        for stmts, is_else in body_stmts(node):
            branch = "else" if is_else else ("then" if isinstance(node, ast.If) else cur_branch)
            enclosing = node if isinstance(node, ast.If) else cur_if
            for st in stmts:
                if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue                             # a helper def inside generate: skip it
                if isinstance(st, ast.Return):
                    returns.append({"node": st, "if": enclosing, "branch": branch})
                if isinstance(st, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With,
                                   ast.AsyncWith, ast.Try)):
                    walk(st, enclosing, branch)

    walk(gen, None, None)

    def seg(node):
        try:
            return ast.get_source_segment(src, node)
        except Exception:  # noqa: BLE001
            return None

    sites = []
    for r in returns:
        node = r["node"]
        cond = None
        if r["if"] is not None:
            test = seg(r["if"].test)
            if test:
                cond = ("if " + test) if r["branch"] != "else" else ("else of if " + test)
        line_src = (seg(node) or "").strip()
        sites.append({
            "line": node.lineno,
            "end_line": getattr(node, "end_lineno", node.lineno),
            "source": line_src,
            "condition": cond,
        })
    return {"one_place": len(returns) <= 1, "return_count": len(returns), "sites": sites}


def _locate(parsed: Optional[dict], lineno: Optional[int]) -> Optional[dict]:
    """The return site whose span covers ``lineno``; the tightest when several do."""
    if not parsed or lineno is None:
        return None
    hits = [s for s in parsed["sites"] if s["line"] <= lineno <= s["end_line"]]
    if not hits:
        return None
    return min(hits, key=lambda s: s["end_line"] - s["line"])


# --------------------------------------------------------------------- the trace

class _Tracer:
    """Records the ``return`` line of the outermost strategy frame of each call. Scoped to the
    strategy folder, so helpers elsewhere are never traced; restored by the caller in a
    finally. The outermost-only rule means a helper defined in the same file does not confuse
    it either."""

    def __init__(self, strat_dir: str):
        self._dir = strat_dir + os.sep
        self.entry = None
        self.line: Optional[int] = None

    def _local(self, frame, event, arg):
        if event == "return" and frame is self.entry:
            self.line = frame.f_lineno
            self.entry = None
        return self._local

    def __call__(self, frame, event, arg):
        if event == "call" and self.entry is None:
            try:
                real = os.path.realpath(frame.f_code.co_filename)
            except Exception:  # noqa: BLE001
                return None
            if real.startswith(self._dir):
                self.entry = frame
                return self._local
        return None


# --------------------------------------------------------------------- position from trades

def _position_by_bar(candles: List[dict], trades: List[dict]) -> List[Optional[str]]:
    """The side held at each bar's close (the engine's step-4 state), reconstructed from the
    trade list: a trade holds from its entry bar up to but not including its exit bar, so a
    trade stopped out on its own entry bar never shows as held."""
    idx = {c["ts"]: i for i, c in enumerate(candles)}
    out: List[Optional[str]] = [None] * len(candles)
    for t in trades:
        ei = idx.get(t.get("entry_ts"))
        xi = idx.get(t.get("exit_ts"))
        if ei is None or xi is None:
            continue
        for i in range(ei, xi):
            out[i] = t.get("side")
    return out


# --------------------------------------------------------------------- the analysis

def analyze(strategy, candles: List[dict], trades: List[dict], skipped_entries: int,
            params: Optional[dict] = None, slippage_bps: float = 0.0, entry_gate=None) -> dict:
    """Count where the candles went for one market. ``entry_gate`` is the run's own event pause, so
    an entry it held is counted as held, not as refused for its size. ``trades`` and ``skipped_entries`` are
    the run's own outputs (never recomputed), so this never changes the result. Returns the
    ``why_few`` block. Every count adds up to ``len(candles)``; ``checks`` records that it
    does."""
    total = len(candles)
    trades = list(trades or [])
    allow_short = bool(strategy.risk.get("allow_short", True))
    slip = slippage_bps / 10_000.0
    lookback = strategy.lookback
    warm = min(lookback, 50)
    pos_by_bar = _position_by_bar(candles, trades)
    opened_ts = {t.get("entry_ts") for t in trades}

    parsed = _parse_generate(strategy.path / "signal.py")

    in_trade = flat_hold = entry = 0
    became = no_stop = stop_gap = at_target = size_zero = short_blocked = paused = 0
    bar_ms = timeframe_ms(strategy.timeframe)
    holds: List[dict] = []          # {reason, line, bar}

    # Pass 1: replay generate over the same windows with the same position the engine used, and
    # count. No trace yet: the common groupings (by the strategy's own reason, or a one-place
    # strategy) need no line numbers, so the costly trace is paid only when nothing else can
    # name where a hold was decided.
    for i in range(total):
        if not (i < total - 1 and i + 1 >= warm):
            continue                                    # warm-up, or the final bar: not asked
        window = candles[max(0, i + 1 - lookback): i + 1]
        position = pos_by_bar[i] or "flat"
        sig = strategy.generate(window, position, params)
        if position != "flat":
            in_trade += 1
            continue
        action = sig.get("action")
        if action not in ("long", "short"):              # "flat" while holding nothing does nothing
            flat_hold += 1
            holds.append({"reason": (sig.get("reason") or "").strip(), "line": None, "bar": i})
            continue
        # an entry signal: raised while flat, action long or short
        entry += 1
        if action == "short" and not allow_short:
            short_blocked += 1
            continue
        nxt = candles[i + 1]
        if nxt["ts"] in opened_ts:
            became += 1
            continue
        if entry_gate is not None and entry_gate(candles[i]["ts"] + bar_ms):
            paused += 1
            continue
        stop, target = sig.get("stop"), sig.get("target")
        if stop is None:
            no_stop += 1
            continue
        d = 1 if action == "long" else -1
        fill = nxt["open"] * (1 + d * slip)              # the exact tests backtest.open_ uses
        if (stop - fill) * d >= 0:
            stop_gap += 1
        elif target is not None and (target - nxt["open"]) * d <= 0:
            at_target += 1
        else:
            size_zero += 1

    # Pass 2, only when code-line grouping is the only option left: re-run generate on the hold
    # bars alone, under a trace scoped to the strategy folder, to learn which return line ended
    # each. Restored even on an exception, so coverage or a debugger is left as it was.
    need_trace = bool(holds) and not all(h["reason"] for h in holds) \
        and not (parsed and parsed["one_place"])
    if need_trace:
        tracer = _Tracer(os.path.realpath(str(strategy.path)))
        old_trace = sys.gettrace()
        sys.settrace(tracer)
        try:
            for h in holds:
                i = h["bar"]
                window = candles[max(0, i + 1 - lookback): i + 1]
                position = pos_by_bar[i] or "flat"
                tracer.line = None
                tracer.entry = None
                strategy.generate(window, position, params)
                h["line"] = tracer.line
        finally:
            sys.settrace(old_trace)

    asked = in_trade + flat_hold + entry
    not_asked = total - asked
    warmup = max(0, not_asked - 1)                       # the last bar is never asked
    refused = no_stop + stop_gap + at_target + size_zero

    hold_places, holds_by = _hold_places(holds, parsed, flat_hold)

    checks = {
        "candles_sum_ok": not_asked + in_trade + flat_hold + entry == total,
        "entry_sum_ok": became + refused + short_blocked + paused == entry,
        # the run's own skipped_entries is these flat refusals plus any refused flip (a signal
        # raised while in a trade that tried to flip and could not open); never less than ours.
        "skipped_consistent": skipped_entries >= refused,
    }
    flip_refused = max(0, skipped_entries - refused)

    out = {
        "candles": total,
        "not_asked": not_asked,
        "warmup_bars": warmup,
        "last_candle": 1,
        "in_trade": in_trade,
        "flat_asked": flat_hold + entry,
        "flat_hold": flat_hold,
        "entry_signals": entry,
        "became_trade": became,
        "refused": {"no_stop": no_stop, "stop_gap": stop_gap, "at_target": at_target, "size_zero": size_zero},
        "refused_total": refused,
        "short_not_allowed": short_blocked,
        **({"event_pause": paused} if paused else {}),
        "skipped_entries": skipped_entries,
        "refused_flips": flip_refused,
        "holds_by": holds_by,
        "hold_places": hold_places,
        "trades": len(trades),
        "checks": checks,
    }
    out["says"] = _says(out)
    return out


def _hold_places(holds: List[dict], parsed: Optional[dict], flat_hold: int):
    """Group the flat holds. Prefer the strategy's own ``reason`` when every hold carries one;
    else a one-place strategy is reported honestly; else group by the return line, with its
    source and nearest enclosing condition. Each place carries count and share of all holds."""
    if not holds:
        return [], "none"
    all_reasoned = all(h["reason"] for h in holds)
    one_place = bool(parsed and parsed["one_place"])

    def finalize(groups, label):
        places = []
        for g in groups:
            g["count"] = g.pop("_count")
            g["share"] = round(g["count"] / flat_hold, 4) if flat_hold else 0.0
            places.append(g)
        places.sort(key=lambda p: (-p["count"], p.get("where") or p.get("reason") or ""))
        return places, label

    if all_reasoned:
        by: Dict[str, dict] = {}
        for h in holds:
            r = re.sub(r"[-+]?\d+(?:[.,]\d+)*", "#", h["reason"])   # "rsi 43.2" and "rsi 51" are one place
            by.setdefault(r, {"reason": r, "_count": 0})["_count"] += 1
        return finalize(list(by.values()), "reason")

    if one_place:
        src = parsed["sites"][0]["source"] if parsed and parsed["sites"] else None
        return ([{"where": "one place", "source": src, "condition": None,
                  "count": len(holds), "share": 1.0,
                  "note": "this strategy decides in one place, so the code cannot tell the "
                          "conditions apart"}], "one_place")

    by: Dict[str, dict] = {}
    for h in holds:
        site = _locate(parsed, h["line"])
        if site is None:
            key = "unknown"
            cell = {"where": "unknown", "source": None, "condition": None}
        else:
            key = "L%d" % site["line"]
            # A hold outside every ``if`` is the end of the rules: none of them matched.
            cell = {"where": ("line %d" % site["line"]) if site["condition"] else "no entry rule matched",
                    "source": site["source"], "condition": site["condition"], "line": site["line"]}
        g = by.setdefault(key, {**cell, "_count": 0})
        g["_count"] += 1
    return finalize(list(by.values()), "code")


def _place_label(p: dict) -> str:
    """The shortest honest name for a place, for the one-line summary."""
    if p.get("reason"):
        return "`%s`" % p["reason"]
    if p.get("condition"):
        return "`%s`" % p["condition"]
    return p.get("where") or "one place"


NEXT_STEP = ("To get more trades with the same rules, add markets (--universe) or history (--bars). "
             "A changed rule is a new try in the luck check.")


def _signals_sentence(signals: int, became: int, refused: Dict[str, int], shorts: int,
                      paused: int = 0) -> str:
    """What became of the entry signals, with the reason for each one that was refused."""
    if not signals:
        return "No entry signal came."
    if became == signals:
        return f"{signals:,} entry signal{'s' if signals != 1 else ''} came and all became trades."
    why = [f"{n:,} {words}" for n, words in (
        (refused["stop_gap"], "because the price opened past the stop"),
        (refused["at_target"], "because the price opened at or past the target"), (refused["no_stop"], "without a stop"),
        (refused["size_zero"], "with a size of zero"), (shorts, "short, which is switched off"),
        (paused, "held by your event pause")) if n]
    return f"{signals:,} entry signals came: {became:,} became trades, the rest were refused ({'; '.join(why)})."


def _says(o: dict) -> str:
    """Plain sentences for a non-developer: what was counted and one honest next step. It never
    tells the user to loosen a filter."""
    parts = [f"{o['flat_asked']:,} of {o['candles']:,} candles were free to enter; {o['in_trade']:,} were spent "
             f"in a trade and {o['not_asked']:,} are warm-up."]
    if o["flat_hold"] and o["holds_by"] == "one_place":
        parts.append(f"{o['flat_hold']:,} held back, but this strategy decides in one place, so the code cannot "
                     f"say which condition did it.")
    elif o["flat_hold"]:
        parts.append(f"{o['flat_hold']:,} held back: "
                     + ", ".join(f"{p['count']:,} at {_place_label(p)}" for p in o["hold_places"][:3]) + ".")
    parts.append(_signals_sentence(o["entry_signals"], o["became_trade"], o["refused"], o["short_not_allowed"],
                                   o.get("event_pause", 0)))
    return " ".join(parts + [NEXT_STEP])


# --------------------------------------------------------------------- pooled

def analyze_pooled(strategy, candles_by_symbol: Dict[str, List[dict]], trades: List[dict],
                   skipped_entries_total: int = 0, params: Optional[dict] = None,
                   slippage_bps: float = 0.0) -> dict:
    """Sum the funnel over every market of a pooled run. ``trades`` is the pooled trade list,
    each trade tagged with its ``symbol``. The pooled run does not expose each market's own
    ``skipped_entries``, so per-market reconciliation is left off and the run's pooled total is
    carried through unchanged. Markets that produced no entry signal are named."""
    per_symbol = {}
    totals = {k: 0 for k in ("candles", "not_asked", "warmup_bars", "in_trade", "flat_hold",
                             "entry_signals", "became_trade", "short_not_allowed",
                             "refused_total", "trades")}
    refused_totals = {"no_stop": 0, "stop_gap": 0, "at_target": 0, "size_zero": 0}
    no_signal_markets = []
    sums_ok = True
    for sym, candles in candles_by_symbol.items():
        sym_trades = [t for t in trades if t.get("symbol") == sym]
        one = analyze(strategy, candles, sym_trades, 0, params=params, slippage_bps=slippage_bps)
        per_symbol[sym] = {k: one[k] for k in ("candles", "entry_signals", "became_trade",
                                               "flat_hold", "in_trade", "not_asked")}
        for k in totals:
            totals[k] += one.get(k, 0)
        for k in refused_totals:
            refused_totals[k] += one["refused"][k]
        sums_ok = sums_ok and one["checks"]["candles_sum_ok"] and one["checks"]["entry_sum_ok"]
        if not one["entry_signals"]:
            no_signal_markets.append(sym)
    totals["last_candle"] = len(candles_by_symbol)
    totals["skipped_entries"] = skipped_entries_total
    out = {
        "pooled": True,
        "markets": len(candles_by_symbol),
        "no_signal_markets": sorted(no_signal_markets),
        "refused": refused_totals,
        "per_symbol": per_symbol,
        "holds_by": "pooled",
        "hold_places": [],
        "checks": {"candles_sum_ok": sums_ok, "pooled": True},
        **totals,
        "flat_asked": totals["flat_hold"] + totals["entry_signals"],
    }
    none = (" No entry signal at all on " + ", ".join(out["no_signal_markets"]) + "."
            if out["no_signal_markets"] else "")
    out["says"] = (f"Over {out['markets']} markets, {out['flat_asked']:,} of {out['candles']:,} candles were free to "
                   f"enter. " + _signals_sentence(out["entry_signals"], out["became_trade"], refused_totals,
                                                  out["short_not_allowed"]) + none + " " + NEXT_STEP)
    return out
