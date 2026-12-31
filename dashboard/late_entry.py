"""If you enter late: how much of a strategy's result is left when its entry comes later than the test assumes?

A backtest enters at the open of the candle right after the signal. A real entry comes later: the candle has to be read,
the order sent, sometimes a person asked. This runs the same test again with the entry late and puts the two side by side,
as "$ for each $1 risked":

* **5 and 15 minutes late**, at the price small candles of the same source show at that minute, over the part of the test
  those candles cover;
* **one full candle late**, over the whole test.

**The very same trades.** The test is run once as it is (``on_time``). Then each of its trades is entered again, late, from
the same signal (``entered_late``), and the averages compare those trades only. A run of its own with late entries would take
other trades after the first one that ended differently, and the difference would be mostly chance.

**As live would do it late.** The stop and the target stay the signal's own prices. The size is worked out from the price at
that moment and never grows past the size on time, so an entry close to the stop risks less than $1. An entry live would
refuse at that price (past the stop or the target, most of the way to the stop, or run away: ``signals.setup_invalid``, the
check the trader itself uses) is not taken and counts as $0: the trade that ran away without you is part of what being late
costs. So is one the strategy already wants to leave. Costs, exits and funding are those of the test, by the same engine.
Whether live would enter this late at all is said beside each row (``live_rule``: a signal ends with the next candle).

**The answer** for each row: *keeps most of it*, *loses about half*, *gone* or *cannot tell* (``answer``). It is given only when
the result on time is clear of luck, there are ``MIN_SEPARATE`` separate trades, and the neighbouring answer can be
ruled out. How often it is right on made-up markets: ``tools/entry_check.py`` and ``tools/entry_check.json``.

It measures only. It is never recorded as a run and never counted as a try, and no verdict, rule, trade or size reads it.
"""
import json
import math
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import backtest, data, pooled, ratelimit, signals, state

FILE = "late_entry.json"
CANDLE = "candle"
MINUTES = (5, 15)
#: Small candles read at most, the newest ones: about 70 days of 5 minutes, 200 days of 15.
SMALL_BARS = 20_000
#: Small candles that must be there between the late entry and the end of its candle.
COVERED = 0.9
#: What is left of the result: from MOST on it keeps most of it, under GONE it is gone, in between about half.
MOST, GONE = 0.70, 0.25
#: And the results must rule out that this much is left: at most for "keeps most", at least for "gone".
NOT_MOST, NOT_GONE = 0.50, 0.40
#: The average must be this many of its own uncertainties above zero, and there must be this many separate trades: with fewer the
#: uncertainty itself is a guess.
Z_FIRST, MIN_SEPARATE = 1.5, 30
WEEK_MS = 7 * 86_400_000
MAX_SECONDS = 120.0
MEASURES_ONLY = "This only measures. It changes no verdict, no trade and no setting, and it is not counted as a try."
WORDS = {"keeps_most": "Keeps most of it", "half": "Loses about half", "gone": "Gone: it depends on perfect timing",
         "cannot_tell": "Cannot tell"}
_HOLD = {"action": "hold", "stop": None, "target": None, "reason": ""}
_OUT = {"action": "flat", "stop": None, "target": None, "reason": ""}
WANTED_OUT = "the strategy already wanted to leave"


class OutOfTime(RuntimeError):
    """The time for this check was used up."""


class _As:
    """The strategy as the engine sees it, with ``generate`` replaced."""

    def __init__(self, s: Any, generate: Callable):
        self._s, self.generate = s, generate

    def __getattr__(self, name: str) -> Any:
        return getattr(self._s, name)


def _run(s: Any, generate: Callable, candles: List[dict], engine: Dict, deadline: Optional[float]) -> List[Dict]:
    def timed(window, position="flat", params=None):
        if deadline is not None and time.monotonic() > deadline:
            raise OutOfTime("the time for this check was used up")
        return generate(window, position, params)
    return backtest.run(_As(s, timed), candles, **{**engine, "wf_blocks": 0, "oos_fraction": 0.0})["trades"]


# ================================================================== the trades, on time and late

def on_time(s: Any, candles: List[dict], engine: Dict, deadline: Optional[float] = None) -> List[Dict]:
    """The trades of the test as it is, each with the signal that opened it and the place of that signal's candle. A trade
    still open at the end has no result and is left out."""
    seen: Dict[int, Dict] = {}

    def generate(window, position, params):
        sig = s.generate(window, position, params)
        if sig["action"] in ("long", "short"):
            seen[window[-1]["ts"]] = sig
        return sig
    at = {c["ts"]: i for i, c in enumerate(candles)}
    out = []
    for t in _run(s, generate, candles, engine, deadline):
        if t["exit_reason"] != "end":
            i = at[t["entry_ts"]] - 1
            out.append({"i": i, "side": t["side"], "signal": seen[candles[i]["ts"]], "entry_ts": t["entry_ts"], "entry": t["entry"],
                        "r": t["r"]})
    return out


def _size(risk: Dict, dist: float, fill: float) -> float:
    """Size for each $1 of the account, as the engine works it out."""
    return min(risk["risk_per_trade_pct"] / 100 / dist, risk["max_leverage"] / fill)


def _against_plan(s: Any, was: Dict, now: Dict) -> float:
    """A late trade's result for each $1 its entry on time risked: the size never grows past the one on time."""
    stop = was["signal"]["stop"]
    d0, d1 = abs(was["entry"] - stop), abs(now["entry"] - stop)
    q0, q1 = _size(s.risk, d0, was["entry"]), _size(s.risk, d1, now["entry"])
    return now["r"] * min(q0, q1) * d1 / (q0 * d0)


def _rest_of(bar: dict, minutes: int, small: Dict[int, dict], step: int, bar_ms: int) -> Optional[dict]:
    """``bar`` as it was from ``minutes`` after its open on, so nothing before the entry counts. None: not enough small candles."""
    start, end = bar["ts"] + minutes * 60_000, bar["ts"] + bar_ms
    span = [small[t] for t in range(start, end, step) if t in small]
    if start not in small or len(span) < COVERED * (end - start) / step:
        return None
    return {**bar, "open": span[0]["open"], "high": max(bar["close"], *(c["high"] for c in span)),
            "low": min(bar["close"], *(c["low"] for c in span))}


def entered_late(s: Any, candles: List[dict], engine: Dict, trades: List[Dict], late: Any, execution: Dict,
                 small: Sequence[dict] = (), deadline: Optional[float] = None) -> List[Optional[Dict]]:
    """Every trade of ``on_time`` again, entered ``late``: ``CANDLE``, or a number of minutes (0 is on time). One row for each, in
    the same order: ``{"r"}``, with ``why`` when it was not taken (then ``r`` is 0), or None when it cannot be measured (no small
    candles there, or it was still open at the end).

    Trades that stand in each other's way, because the one before now lasts longer, go through the engine in another round."""
    bar_ms, shift = data.timeframe_ms(s.timeframe), 1 if late == CANDLE else 0
    look = {c["ts"]: c for c in small}
    step = min((b["ts"] - a["ts"] for a, b in zip(small, small[1:])), default=0)
    at = {c["ts"]: i for i, c in enumerate(candles)}
    engine = {**engine, "entry_gate": None}       # the test's own holds are in its trades already
    out: List[Optional[Dict]] = [None] * len(trades)
    left = [k for k, t in enumerate(trades) if t["i"] + shift < len(candles) - 1]
    while left:
        plan = {trades[k]["i"] + shift: k for k in left}
        bars, sent, settled = list(candles), {}, set()

        def generate(window, position, params):
            i = at[window[-1]["ts"]]
            seen = candles[max(0, i + 1 - s.lookback):i + 1]       # the strategy never sees a cut candle
            if position != "flat":
                return _HOLD if s.generate(seen, position, params)["action"] in ("hold", position) else _OUT
            if i not in plan:
                return _HOLD
            k = plan[i]
            settled.add(k)
            was, bar = trades[k], candles[i + 1]
            if late and late != CANDLE:
                bar = _rest_of(bar, int(late), look, step, bar_ms)
                if bar is None:
                    return _HOLD
            sig, ref = was["signal"], candles[was["i"]]["close"]
            why = signals.setup_invalid({"action": f"enter_{was['side']}", "ref_price": ref, "stop": sig["stop"], "target": sig["target"]},
                                        bar["open"], execution) if late else None
            if why is None and late == CANDLE and s.generate(seen, was["side"], params)["action"] not in ("hold", was["side"]):
                why = WANTED_OUT
            out[k] = {"r": 0.0, "why": why or "the price was past its stop or target"}
            if why:
                return _HOLD
            bars[i + 1] = bar            # nothing is open, so no other trade sees this candle before the engine reads it
            sent[bar["ts"]] = k
            return {**sig, "action": was["side"]}
        for t in _run(s, generate, bars, engine, deadline):
            k = sent[t["entry_ts"]]
            out[k] = None if t["exit_reason"] == "end" else {"r": _against_plan(s, trades[k], t)}
        left = [k for k in left if k not in settled]
    return out


# ================================================================== the answer

def per_dollar(r: float) -> str:
    """An average in R in plain words: what comes back for each dollar risked."""
    return f"{'-' if r < -0.004 else '+'}${abs(r):.2f} for each $1 risked"


def mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def spread(values: Sequence[Dict]) -> float:
    """How far the average of ``values`` (rows with ``r`` and ``entry_ts``) could be off (one standard error). Trades entered in the
    same week count as one group, in whatever market, so ten coins that fell together are not ten proofs."""
    n = len(values)
    if n < 2:
        return float("inf")
    avg = mean([v["r"] for v in values])
    weeks: Dict[int, float] = {}
    for v in values:
        w = v["entry_ts"] // WEEK_MS
        weeks[w] = weeks.get(w, 0.0) + v["r"] - avg
    k = len(weeks)
    return math.sqrt(sum(x * x for x in weeks.values()) * k / (k - 1)) / n if k > 1 else float("inf")


def sure(values: Sequence[Dict], z: float) -> bool:
    """Whether the average of ``values`` (rows with ``r`` and ``entry_ts``) is above zero by ``z`` of its own uncertainties, where trades of one
    week count together (``spread``). With few weeks more is asked, as Student's t does."""
    avg, se = mean([v["r"] for v in values]), spread(values)
    free = len({v["entry_ts"] // WEEK_MS for v in values}) - 1
    if free < 3 or not math.isfinite(se):
        return False
    return avg > (z + (z ** 3 + z) / (4 * free) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * free * free)) * se


def _less(pairs: Sequence[Dict], share: float) -> List[Dict]:
    """What is left beyond ``share`` of the result on time, trade by trade."""
    return [{"r": p["late"] - share * p["r"], "entry_ts": p["entry_ts"]} for p in pairs]


def _minus(rows: Sequence[Dict]) -> List[Dict]:
    return [{**x, "r": -x["r"]} for x in rows]


def answer(pairs: Sequence[Dict], separate: float) -> Dict:
    """What being late does to these trades, each with ``r`` (on time), ``late`` and ``entry_ts``. Pure."""
    z = Z_FIRST
    on, late = (mean([p[k] for p in pairs]) for k in ("r", "late"))
    enough = separate >= MIN_SEPARATE
    clear = bool(enough and sure(pairs, z))
    left = late / on if clear else None
    said, why = "cannot_tell", None
    if not enough:
        why = f"only {int(separate)} separate trade{'' if int(separate) == 1 else 's'}, {MIN_SEPARATE} are needed"
    elif not clear:
        why = "on time it makes nothing that is clear of luck, so there is nothing to lose by being late"
    elif left >= MOST and sure(_less(pairs, NOT_MOST), z):
        said = "keeps_most"
    elif left < GONE and sure(_minus(_less(pairs, NOT_GONE)), z):
        said = "gone"
    elif GONE <= left < MOST and sure(_less(pairs, 0.0), z) and sure(_minus(_less(pairs, 1.0)), z):
        said = "half"
    else:
        why = "the results are too uneven to say how much is left"
    return {"on_time": round(on, 4), "late": round(late, 4), "left_pct": None if left is None else round(left * 100),
            "trades": len(pairs), "separate": round(separate), "enough": enough, "verdict": said, "word": WORDS[said], "why": why}


def live_rule(late: Any) -> Dict:
    """Whether live would send an entry this late at all, by its own rules."""
    if late == CANDLE:
        return {"live": "skips", "live_says": "Live would skip an entry this late: a signal ends with the next candle."}
    return {"live": "enters", "live_says": "Live still enters this late, when the price has not run away."}


def _label(late: Any) -> str:
    return "One candle late" if late == CANDLE else f"{late} minutes late"


def _row_says(row: Dict) -> str:
    if not row["trades"]:
        return f"{row['label']}: cannot tell, {row['why']}."
    both = f"{per_dollar(row['late'])}, against {per_dollar(row['on_time']).split(' for')[0]} on time"
    tail = {"keeps_most": f"It keeps most of it ({row['left_pct']}%).", "half": f"It loses about half ({row['left_pct']}% is left).",
            "gone": "It is gone: it depends on perfect timing."}.get(row["verdict"], f"Cannot tell: {row['why']}.")
    return f"{row['label']}: {both}. {tail}"


def _separate(pairs: Sequence[Dict], candles: Dict[str, List[dict]]) -> float:
    """Trades in markets that move together are partly one trade told several times, so they count as fewer (``pooled``)."""
    used = {p["symbol"] for p in pairs}
    return len(pairs) * min(1.0, pooled._n_eff({m: candles[m] for m in used})["n_eff"] / len(used)) if len(used) > 1 else float(len(pairs))


def _in_a_row(why: str) -> str:
    """One word for a reason with its own prices in it, so equal reasons are counted together."""
    for words, short in (("past the stop", "the price was past the stop"), ("reached the target", "the target was already reached"),
                         ("way to the stop", "most of the way to the stop"), ("chasing", "the price had run away")):
        if words in why:
            return short
    return why


# ================================================================== small candles

def small_candles(source: str, symbol: str, minutes: int, since: int, until: int, wanted: Callable[[int], int],
                  now: Optional[float] = None) -> Tuple[List[dict], Optional[str]]:
    """The candles of ``minutes`` of the same source between ``since`` and ``until`` (ms), or none and why. ``wanted(from)`` says how many
    trades start after ``from``: nothing is read for a part with too few to tell."""
    tf, step, now_ms = f"{minutes}m", minutes * 60_000, int((now or time.time()) * 1000)
    since = max(since, now_ms - SMALL_BARS * step)
    n = wanted(since) if since < until else 0
    if n < MIN_SEPARATE:
        return [], f"only {n} trades in the time {minutes}-minute candles can cover"
    if source == "-" or ratelimit.blocked_until(source):
        return [], f"{minutes}-minute candles cannot be read now"
    try:
        got = data.load(source, symbol, tf, (now_ms - since) // step + 2)
    except Exception:  # noqa: BLE001 - many sources have no small candles: that is an answer
        return [], f"this price source has no {minutes}-minute candles"
    got = [c for c in got if since <= c["ts"] < until]
    if len(got) < 2 or min(b["ts"] - a["ts"] for a, b in zip(got, got[1:])) != step:      # a file ignores what was asked for
        return [], f"this price source has no {minutes}-minute candles"
    return got, None


# ================================================================== the check

def check(s: Any, markets: Dict[str, Dict], cfg: Dict, source: str, max_seconds: float = MAX_SECONDS,
          small: Callable = small_candles) -> Dict:
    """The whole check. ``markets``: for each symbol its ``candles`` and ``engine``, the arguments the test gave to ``backtest.run``."""
    deadline, bar_ms = time.monotonic() + max_seconds, data.timeframe_ms(s.timeframe)
    execution = cfg.get("execution") or {}
    candles = {m: x["candles"] for m, x in markets.items()}
    trades = {m: on_time(s, x["candles"], x["engine"], deadline) for m, x in markets.items()}
    rows = []
    for late in [CANDLE, *(m for m in MINUTES if m * 60_000 < bar_ms)]:
        pairs: List[Dict] = []
        skipped: Counter = Counter()
        why, first, last = None, None, None
        for sym, x in markets.items():
            mine, fine = trades[sym], []
            since, until = x["candles"][0]["ts"], x["candles"][-1]["ts"] + bar_ms
            if late != CANDLE:
                fine, no = small(source, sym, late, since, until, lambda frm: sum(t["entry_ts"] >= frm for t in mine))
                if not fine:
                    why = why or no
                    continue
                since = fine[0]["ts"]
                mine = [t for t in mine if t["entry_ts"] >= since]
            got = entered_late(s, x["candles"], x["engine"], mine, late, execution, fine, deadline)
            first, last = min(first or since, since), max(last or until, until)
            for t, g in zip(mine, got):
                if g:
                    pairs.append({"symbol": sym, "entry_ts": t["entry_ts"], "r": t["r"], "late": g["r"]})
                    if g.get("why"):
                        skipped[_in_a_row(g["why"])] += 1
        row = {"key": late if late == CANDLE else f"{late}m", "label": _label(late), **answer(pairs, _separate(pairs, candles) if pairs else 0)}
        if not pairs:
            row.update(on_time=None, late=None, why=why or "the test has no finished trade")
        row.update(from_ts=first, to_ts=last, not_taken=sum(skipped.values()), not_taken_why=[list(p) for p in skipped.most_common()],
                   **live_rule(late))
        rows.append({**row, "says": _row_says(row)})
    whole = rows[0]
    said = [r for r in rows if r["trades"]] or rows[:1]
    return {"strategy": s.name, "symbols": list(markets), "timeframe": s.timeframe, "source": source, "at": int(time.time()),
            "from_ts": min(c[0]["ts"] for c in candles.values()), "to_ts": max(c[-1]["ts"] for c in candles.values()) + bar_ms,
            "counted_as_try": False, "rows": rows, "enough": whole["enough"], "verdict": whole["verdict"], "word": whole["word"],
            "says": " ".join(f"{r['says']}" for r in said), "note": MEASURES_ONLY}


def for_strategy(name: str, symbol: str, cfg: Optional[Dict] = None, max_seconds: float = MAX_SECONDS) -> Dict:
    """The check on a strategy's main recorded run on ``symbol``, kept for the page. Raises ValueError with the plain reason when there is
    no run to repeat."""
    from . import sceptic, spec
    s, symbol, cfg = spec.get(name), str(symbol).upper(), cfg if cfg is not None else state.load_config()
    run, why = sceptic.main_run(state.read_runs(s.name), symbol, s.timeframe)
    if run is None:
        raise ValueError(f"no test of {name} to repeat: {why}. Run a backtest with costs on {symbol} first")
    got, why = sceptic.rerun_setup(s, run, cfg, symbol)
    if got is None:
        raise ValueError(f"the test of {name} on {symbol} cannot be repeated: {why}")
    try:
        out = check(s, {symbol: got}, cfg, got["source"], max_seconds)
    except OutOfTime:
        raise ValueError(f"it took longer than {max_seconds:g} seconds. Give it more with --max-seconds") from None
    out.update(symbol=symbol, run=run.get("n"), fingerprint=sceptic.files_fingerprint(s))
    with state.exclusive(FILE):
        kept = _saved()
        kept[f"{name}|{symbol}"] = out
        state.write_json(FILE, kept)
    return out


def _saved() -> Dict:
    try:
        got = state.read_json(FILE, {})
    except (ValueError, OSError):
        got = {}
    return got if isinstance(got, dict) else {}


def saved(name: str, symbol: str) -> Optional[Dict]:
    """The last check of this strategy and market, from the file alone. ``stale``: the files or the main run are others since."""
    from . import sceptic, spec
    symbol = str(symbol).upper()
    got = _saved().get(f"{name}|{symbol}")
    if not isinstance(got, dict):
        return None
    try:
        s = spec.get(name)
        run, _ = sceptic.main_run(state.read_runs(name), symbol, s.timeframe)
        same = got.get("fingerprint") == sceptic.files_fingerprint(s) and got.get("run") == (run or {}).get("n")
    except (ValueError, OSError):
        same = False
    return {**got, "stale": not same}


_ONE = threading.Lock()
_CHILD = "import os, sys; getattr(os, 'nice', int)(10); from dashboard import cli; cli.main(sys.argv[1:])"


def in_child(name: str, symbol: str, seconds: float = 300.0) -> None:
    """``for_strategy`` for the page: the ``late-entry`` command in a process of its own, at low priority, so a long check never
    holds up the dashboard. One at a time, however many pages ask. Raises ValueError with the plain reason."""
    with _ONE:
        try:
            p = subprocess.run([sys.executable, "-c", _CHILD, "late-entry", name, "--symbol", symbol], cwd=str(Path(__file__).resolve().parent.parent),
                               env={**os.environ, "OPENTRADINGAGENTS_HOME": str(state.home())}, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               timeout=seconds)
        except subprocess.TimeoutExpired:
            raise ValueError(f"it took longer than {seconds / 60:.0f} minutes") from None
    if p.returncode:
        try:
            why = json.loads(p.stdout)["error"]
        except (ValueError, KeyError, TypeError):
            why = "the check gave no result"
        raise ValueError(why)
