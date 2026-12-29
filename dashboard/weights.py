"""Strategy weights by real results: a weak strategy risks less per trade, by its own live record.

Off by default. When the user switches it on, each live row (one strategy, market, connection,
account and version) starts at 100% of the usual risk per trade, and its weight then follows that
row's own closed live trades, slowly and within bounds:

* **Evidence.** Only closed live trades of that exact row, opened under the version it runs now. A
  trade of an earlier version, another account or another connection never counts, nor do paper and
  backtests.
* **In R.** Each trade is its profit or loss over the risk at entry, so the size a weight sets
  never feeds back into the measure, held to -3R..+3R, so one lucky fill cannot carry the average.
* **Shrunk.** The row's average is pulled toward the average of all live rows as if that were
  ``PRIOR_TRADES`` (20) trades of its own: ``shrunk = (n * row + 20 * group) / (n + 20)``. With
  under 20 trades in the whole group the prior is 0R.
* **Nothing before 20 trades.** The error of an average of 20 trades of about 1R spread is about
  0.22R, still large beside the edges that matter here: below that it is mostly luck.
* **Target.** ``1 + shrunk / 0.5``, between the floor (50% by default) and 100%: -0.1R gives 80%,
  -0.25R or worse the floor. A highest weight above 100% (at most 150%) is the user's own choice on
  the page, with a confirm, and every hard limit binds after it.
* **Slow.** Once a day at 00:00 UTC, at most 10 points, only when the target is 5 points or more
  away, never on a day the row holds a trade. Each move is journalled as ``weight_moved``.

A cap on one row is the user's or your agent's own number for it: the weight is
``min(worked out, cap, highest)``, in every branch, while the feature is on.

It is one step of ``size_steps.py``: new entries only, once per order. Exits, stops, targets and
open positions are never read or changed.

What cannot be read never raises a size: a damaged line in the trade record means 100% or the last
stored weight, whichever is smaller; a damaged setting means the stored weight, or the floor with
none stored, under the stored caps; with the stored state damaged too, the lowest floor (25%).

Who may change it: from the command line it may be switched on up to 100%, a number lowered and a
cap set or lowered. Switching it off, raising a number, and raising or removing a cap is the
user's own step on the dashboard page.

``weights.json`` holds the setting, ``weights_state.json`` each row's last weight and its moves. The
stored weight goes on across a switch off and on again, so that can neither raise a weight nor skip
a daily step.
"""
import json
import math
import time
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import state

NAME = "Strategy weight"
FILE = "weights.json"
STATE_FILE = "weights_state.json"
DAY = 86_400
UPDATE_HOUR_UTC = 0            # the daily move happens at this hour (00:00 UTC)
MIN_TRADES = 20                # counted trades before a row may move at all
PRIOR_TRADES = 20              # the group's average is worth this many of the row's own trades
R_CLIP = 3.0                   # each trade's R is held to -3R..+3R before averaging
SLOPE_R = 0.5                  # target = 1 + shrunk / 0.5: -0.25R shrunk reaches 50%
STEP = 0.10                    # at most 10 points a day
DEADBAND = 0.05                # no move while the target is under 5 points away
FLOOR_RANGE = (25.0, 100.0)    # % of the usual risk a weight may fall to
MAX_RANGE = (100.0, 150.0)     # % of the usual risk a weight may reach (above 100 only on the page)
DEFAULT = {"on": False, "floor_pct": 50.0, "max_pct": 100.0}
HISTORY_KEEP = 60              # moves remembered per row
USER_SOURCE = "dashboard"
PAGE_ONLY = "choosing that is the user's own step: do it on the dashboard page (Connections, Your limits)"
WARNING_ABOVE = ("Above 100% risks more than the usual amount on a strategy that may only have been "
                 "lucky. Every hard limit still applies.")
APPLIES = ("New entries only, for auto, ask and the practice run. Open positions, stops, targets and "
           "exits are never touched.")
RULE_WORDS = (f"Each live strategy starts at 100%. Its own live trades of the version it runs now, in R, "
              f"are averaged and pulled toward the group's average as if that were {PRIOR_TRADES} trades. "
              f"Nothing moves before {MIN_TRADES} trades. Then the weight moves at most "
              f"{STEP * 100:g} points a day, at {UPDATE_HOUR_UTC:02d}:00 UTC, never on a day the strategy "
              f"holds a trade.")


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _usd(x: float) -> str:
    return f"${x:,.2f}"


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


# ---------------------------------------------------------------- the rule (pure)

def clip(r: float) -> float:
    return max(-R_CLIP, min(R_CLIP, float(r)))


def _mean(xs: Sequence[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def target_for(n: int, mean_r: Optional[float], prior_r: float, floor: float, top: float) -> Tuple[float, Optional[float]]:
    """The weight the evidence points to, and the shrunk average (None below ``MIN_TRADES``)."""
    if n < MIN_TRADES or mean_r is None:
        return 1.0, None
    shrunk = (n * mean_r + PRIOR_TRADES * prior_r) / (n + PRIOR_TRADES)
    return max(floor, min(top, 1.0 + shrunk / SLOPE_R)), shrunk


def cutoffs(start_at: float, now: float) -> List[int]:
    """The daily update times after ``start_at`` up to and including ``now``."""
    first = (int(start_at) // DAY) * DAY + UPDATE_HOUR_UTC * 3600
    if first <= start_at:
        first += DAY
    return list(range(first, int(now) + 1, DAY))


def replay(own: Sequence[Dict], group: Sequence[Tuple[float, float]], start_at: float, now: float,
           floor: float = 0.5, top: float = 1.0, w0: float = 1.0) -> Dict:
    """The weight of one row at ``now``, played day by day from ``start_at`` (when the feature or
    the version started for it, whichever is later), from 100%.

    ``own``: the row's counted trades, ``{"open_at", "close_at", "r"}`` (``close_at`` None while
    open). ``group``: ``(close_at, r)`` of every row's counted trades, this row's included. Pure:
    the same record always gives the same weight."""
    own = list(own)
    closed = sorted((t for t in own if t["close_at"] is not None and t.get("r") is not None),
                    key=lambda t: t["close_at"])
    grp = sorted(g for g in group if g[1] is not None)
    w, hist, held_days = max(floor, min(top, float(w0))), [], 0
    i = j = 0
    s_own = s_grp = 0.0
    last = None
    for c in cutoffs(start_at, now):
        while i < len(closed) and closed[i]["close_at"] < c:
            s_own += clip(closed[i]["r"])
            i += 1
        while j < len(grp) and grp[j][0] < c:
            s_grp += clip(grp[j][1])
            j += 1
        if any(t["open_at"] < c and (t["close_at"] is None or t["close_at"] >= c) for t in own):
            held_days += 1
            continue
        prior = s_grp / j if j >= MIN_TRADES else 0.0
        mean = s_own / i if i else None
        tgt, shrunk = target_for(i, mean, prior, floor, top)
        last = {"at": c, "trades": i, "average_r": None if mean is None else round(mean, 4),
                "shrunk_r": None if shrunk is None else round(shrunk, 4), "prior_r": round(prior, 4),
                "target": round(tgt, 4)}
        diff = tgt - w
        if abs(diff) < DEADBAND - 1e-9:
            continue
        new = round(w + max(-STEP, min(STEP, diff)), 4)
        hist.append({**last, "from": w, "to": new})
        w = new
    return {"weight": w, "moves": hist, "last_look": last, "held_days": held_days,
            "through": (cutoffs(start_at, now) or [int(start_at)])[-1]}


# ---------------------------------------------------------------- the setting

def validate(setting) -> Dict:
    """A clean setting from ``{"on", "floor_pct", "max_pct"}`` (missing keys: the default). Raises
    ValueError with a plain sentence that names the next step."""
    if not isinstance(setting, dict):
        raise ValueError("the weights setting must be a mapping, e.g. {\"on\": true}")
    out = dict(DEFAULT)
    for k in ("on", "floor_pct", "max_pct"):
        if k in setting and setting[k] is not None:
            out[k] = setting[k]
    if not isinstance(out["on"], bool):
        raise ValueError(f"on must be true or false (got {out['on']!r})")
    for k, (lo, hi), words in (("floor_pct", FLOOR_RANGE, "the lowest weight"),
                               ("max_pct", MAX_RANGE, "the highest weight")):
        v = out[k]
        if not (_num(v) and lo <= v <= hi):
            raise ValueError(f"{k} ({words}, as a % of the usual risk per trade) must be {lo:g} to {hi:g} "
                             f"(got {v!r})")
        out[k] = float(v)
    caps = setting.get("caps") or {}
    if not isinstance(caps, dict):
        raise ValueError("caps must be a mapping of row to a % of the usual risk")
    clean = {}
    for key, pct in caps.items():
        if not (_num(pct) and FLOOR_RANGE[0] <= pct <= 100):
            raise ValueError(f"a cap must be {FLOOR_RANGE[0]:g} to 100 % of the usual risk (got {pct!r})")
        clean[str(key)] = float(pct)
    out["caps"] = clean
    on_at = setting.get("on_at")
    out["on_at"] = int(on_at) if _num(on_at) and out["on"] else None
    return out


def row_key(strategy: str, symbol: str, connection: str) -> str:
    return f"{strategy}|{(symbol or '').upper()}|{connection}"


def load() -> Dict:
    """The setting in force: ``{"setting", "is_default", "set_by", "set_at", "problem"}``. Never
    raises. No file: off, the default. A file that cannot be read: ``problem`` says so, and each row
    gets its last stored weight, or the floor with none stored."""
    p = state.home() / FILE
    base = {"setting": validate(DEFAULT), "is_default": True, "set_by": None, "set_at": None, "problem": None}
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text())
        setting = validate(raw)
    except Exception:  # noqa: BLE001 - a bad file never raises risk
        return {**base, "is_default": False,
                "problem": f"{FILE} cannot be read, so each strategy keeps its last stored weight, or gets the "
                           f"lowest weight when none is stored, until you set it again on the dashboard page "
                           f"(Connections, Your limits)"}
    return {"setting": setting, "is_default": False, "set_by": raw.get("set_by"), "set_at": raw.get("set_at"),
            "problem": None}


def _load_state() -> Tuple[Dict, Optional[str]]:
    """``{"rows", "caps", "floor_pct"}`` as last stored, and why it cannot be read (else None).
    The caps and the floor are kept here too, so a setting that cannot be read still has them."""
    p = state.home() / STATE_FILE
    if not p.exists():
        return {"rows": {}, "caps": {}}, None
    try:
        data = json.loads(p.read_text())
        if not (isinstance(data, dict) and isinstance(data.get("rows", {}), dict)
                and isinstance(data.get("caps", {}), dict)):
            raise ValueError("not a weights record")
        return {"rows": data.get("rows", {}), "caps": data.get("caps", {}),
                "floor_pct": data.get("floor_pct")}, None
    except Exception:  # noqa: BLE001
        return {"rows": {}, "caps": {}}, f"{STATE_FILE} cannot be read"


def _save_state(rows: Dict, setting: Dict) -> None:
    state.write_json(STATE_FILE, {"rows": rows, "caps": setting["caps"], "floor_pct": setting["floor_pct"]})


def describe(setting: Dict) -> str:
    if not setting["on"]:
        return "Off: every strategy risks the usual amount per trade."
    top = setting["max_pct"]
    above = (f" Strong ones may reach {top:g}% of the usual risk, never past a hard limit." if top > 100
             else " Nothing is ever risked above the usual amount: weak ones shrink, strong ones stay.")
    return (f"On: each live strategy's risk per trade follows its own live results, between "
            f"{setting['floor_pct']:g}% and {top:g}% of the usual risk.{above}")


def status(loaded: Optional[Dict] = None) -> Dict:
    """What the CLI, the page and the limits output show about the setting."""
    ld = loaded or load()
    st = ld["setting"]
    says = ld["problem"] or describe(st)
    return {"on": st["on"], "floor_pct": st["floor_pct"], "max_pct": st["max_pct"], "on_at": st["on_at"],
            "caps": st["caps"], "is_default": ld["is_default"],
            "chosen_by_you": ld.get("set_by") == USER_SOURCE,
            "set_by": ld.get("set_by"), "set_at": ld.get("set_at"), "problem": ld.get("problem"),
            "says": says, "rule": RULE_WORDS, "applies_to": APPLIES,
            "warning": WARNING_ABOVE if st["max_pct"] > 100 else None,
            "choices": {"floor_pct": list(FLOOR_RANGE), "max_pct": list(MAX_RANGE),
                        "cap_pct": [FLOOR_RANGE[0], 100.0], "defaults": DEFAULT},
            "constants": {"min_trades": MIN_TRADES, "prior_trades": PRIOR_TRADES, "r_clip": R_CLIP,
                          "slope_r": SLOPE_R, "step_pct": STEP * 100, "deadband_pct": DEADBAND * 100,
                          "update_hour_utc": UPDATE_HOUR_UTC}}


# ---------------------------------------------------------------- the evidence

def _version_from(row: Dict, fp: Optional[str]) -> int:
    for h in reversed(row.get("versions") or []):
        if h.get("fingerprint") == fp:
            return int(h.get("from") or 0)
    return int(row.get("locked_at") or row.get("since") or 0)


def trades_from(rows: Sequence[Dict], positions: Optional[Iterable[Dict]] = None) -> List[Dict]:
    """Every live round trip in the trade journal, with what identifies its row: ``strategy``,
    ``symbol``, ``connection``, ``account``, ``fingerprint`` (the version it opened under, None when
    not recorded), ``open_at``, ``close_at`` and ``r`` (None when its result or risk is unknown).
    Positions still open (``positions``, the trader's records) are added with ``close_at`` None."""
    from . import accounts, floor_odds
    try:
        acc = accounts.load(strict=True)
    except Exception:  # noqa: BLE001 - an account not known is never counted
        acc = None
    opens: List[Dict] = []
    out: List[Dict] = []
    ordered = sorted(rows, key=lambda e: (e.get("at", 0), 0 if e.get("event") == "opened" else 1))
    for e in ordered:
        ev = e.get("event")
        if ev == "opened":
            opens.append(e)
        elif ev == "closed":
            o = floor_odds._match_open(opens, e)
            if o is None:
                continue
            r = None
            stop = o.get("initial_stop", o.get("stop"))
            if _num(e.get("pnl")) and _num(o.get("entry")) and _num(stop) and _num(o.get("qty")):
                risk = abs(float(o["entry"]) - float(stop)) * float(o["qty"])
                if risk > 0:
                    r = float(e["pnl"]) / risk
            out.append({"strategy": o.get("strategy"), "symbol": (o.get("symbol") or "").upper(),
                        "connection": o.get("connection"),
                        "account": accounts.account_of(e, acc) if acc is not None else e.get("account"),
                        "fingerprint": o.get("fingerprint"), "open_at": float(o.get("at") or 0),
                        "close_at": float(e.get("at") or 0), "r": r})
    for p in positions or []:
        out.append({"strategy": p.get("strategy"), "symbol": (p.get("symbol") or "").upper(),
                    "connection": p.get("connection"), "account": p.get("account"),
                    "fingerprint": p.get("fingerprint"), "open_at": float(p.get("opened_at") or 0),
                    "close_at": None, "r": None, "open_now": True})
    return out


def _mine(t: Dict, r: Dict) -> bool:
    return (t["strategy"] == r["strategy"] and t["symbol"] == r["symbol"] and t["connection"] == r["connection"]
            and (t.get("open_now") or t["account"] == r["account"])
            and (t["fingerprint"] == r["fingerprint"] or (t.get("open_now") and not t["fingerprint"])))


def live_rows(fingerprints: Optional[Dict[str, str]] = None) -> List[Dict]:
    """Every live deployment as a weights row: strategy, market, connection, the account in use
    there now and the version it runs (``fingerprints`` may name another, by ``row_key``)."""
    from . import accounts, deployments
    out = []
    for d in deployments.load():
        if d.get("mode") != "live" or not d.get("venue"):
            continue
        key = row_key(d["strategy"], d["symbol"], d["venue"])
        fp = (fingerprints or {}).get(key) or d.get("fingerprint")
        out.append({"key": key, "strategy": d["strategy"], "symbol": (d["symbol"] or "").upper(),
                    "connection": d["venue"], "account": accounts.key_for(d["venue"]), "fingerprint": fp,
                    "version_from": _version_from(d, fp), "approval": d.get("approval")})
    return out


def _torn_after(torn: Sequence[Optional[int]], start: float) -> bool:
    return any(t is None or t >= start for t in torn or [])


def compute(journal_rows: Sequence[Dict], torn: Sequence[Optional[int]], positions: Iterable[Dict],
            rows: List[Dict], loaded: Optional[Dict] = None, stored: Optional[Dict] = None,
            stored_problem: Optional[str] = None, now: Optional[float] = None) -> Dict[str, Dict]:
    """Each row's weight now, by ``row_key``. Pure apart from what it is given. ``stored`` is the
    last saved state (``_load_state``), continued from where each row stopped.

    Every branch ends in one place: ``min(branch, cap, highest weight)``, so no branch can skip a
    cap. With the setting unreadable, the caps and the floor come from the stored state, and a row
    with no stored weight gets the floor; with the state unreadable too, the lowest floor any
    setting may have (25%), which is at or under any cap. Never 100%."""
    now = float(now if now is not None else time.time())
    ld = loaded or load()
    readable = not ld["problem"]
    st = ld["setting"]
    stored = stored or {"rows": {}, "caps": {}}
    kept_rows = stored.get("rows") or {}
    if readable:
        caps, floor, top = st["caps"], st["floor_pct"] / 100, st["max_pct"] / 100
    else:
        caps = stored.get("caps") or {}
        floor = (stored["floor_pct"] if _num(stored.get("floor_pct")) else DEFAULT["floor_pct"]) / 100
        top = 1.0
    all_trades = trades_from(journal_rows, positions)
    counted = {r["key"]: [t for t in all_trades if _mine(t, r)] for r in rows}
    group = [(t["close_at"], t["r"]) for ts in counted.values() for t in ts
             if t["close_at"] is not None and t["r"] is not None]
    out: Dict[str, Dict] = {}
    for r in rows:
        key = r["key"]
        prev = kept_rows.get(key) or {}
        # the stored weight goes on across a switch off and on again, so switching it off and on
        # can neither raise a weight nor skip a daily step; a new version or account starts again
        same = (prev.get("fingerprint") == r["fingerprint"] and prev.get("account") == r["account"]
                and _num(prev.get("weight")))
        own = counted[key]
        closed = [t for t in own if t["close_at"] is not None and t["r"] is not None]
        row = {"key": key, "strategy": r["strategy"], "symbol": r["symbol"], "connection": r["connection"],
               "account": r["account"], "fingerprint": r["fingerprint"],
               "version": (r["fingerprint"] or "")[:8] or None, "trades": len(closed),
               "average_r": round(sum(clip(t["r"]) for t in closed) / len(closed), 4) if closed else None,
               "holding_now": any(t["close_at"] is None for t in own), "cap_pct": caps.get(key),
               "floor": floor, "top": top, "target": None, "shrunk_r": None, "prior_r": None, "moves": [],
               "problem": stored_problem, "fallback": False}
        if readable and not st["on"]:
            out[key] = {**row, "weight": 1.0, "cap_pct": None, "says": "Off: the usual risk per trade."}
            continue
        # each branch gives its own weight; the cap and the highest weight come after, once
        why = None
        if not readable:
            kept = prev.get("weight")
            if stored_problem:   # neither can be read: the lowest floor any setting may have, under any cap
                w = FLOOR_RANGE[0] / 100
                why = f"{FILE} and {STATE_FILE} cannot be read, so the lowest floor ({_pct(w)})"
            elif not _num(kept):
                w, why = floor, f"{FILE} cannot be read and no weight is stored for it, so the floor ({_pct(floor)})"
            else:
                w, why = min(1.0, float(kept)), f"{FILE} cannot be read, so its last stored weight"
        elif r["fingerprint"] and _torn_after(torn, max(st["on_at"] or 0, r["version_from"])):
            w = min(1.0, float(prev["weight"])) if same else 1.0
            why = "a line of the trade record cannot be read, so 100% or its last stored weight, the smaller"
        elif not r["fingerprint"]:
            w, why = 1.0, "the version it runs is not known, so no trade counts"
        else:
            start = max(st["on_at"] or 0, r["version_from"])
            res = (replay(own, group, prev["through"], now, floor, top, w0=float(prev["weight"]))
                   if same and _num(prev.get("through")) else replay(own, group, start, now, floor, top))
            w = res["weight"]
            # where the evidence points now: what the next daily update would aim at
            g_now = [clip(x) for _, x in group]
            prior = sum(g_now) / len(g_now) if len(g_now) >= MIN_TRADES else 0.0
            tgt, shrunk = target_for(len(closed), None if not closed else
                                     sum(clip(t["r"]) for t in closed) / len(closed), prior, floor, top)
            row.update(replayed_weight=w, target=round(tgt, 4), prior_r=round(prior, 4),
                       shrunk_r=None if shrunk is None else round(shrunk, 4), through=res["through"],
                       moves=(((prev.get("moves") or []) if same else []) + res["moves"])[-HISTORY_KEEP:],
                       new_moves=res["moves"], held_days=res["held_days"], start_at=int(start),
                       next_update_at=int(res["through"] + DAY) if res["through"] >= start
                       else cutoffs(start, start + DAY)[0])
        cap = caps.get(key)
        final = min(w, top, cap / 100 if _num(cap) else w)
        row.update(weight=round(final, 4), held_by="your cap" if _num(cap) and cap / 100 < min(w, top) - 1e-9
                   else None, fallback=why is not None and not why.startswith("the version"))
        if why:
            if row["fallback"]:
                row["problem"] = why
            row["says"] = f"{why[0].upper()}{why[1:]}: {_pct(final)}" + (", held lower by a cap." if row["held_by"] else ".")
        else:
            row["needs"] = needs(row)
            row["says"] = row_says(row)
        out[key] = row
    return out


def _heading(r: Dict) -> bool:
    """Whether the next daily update would move it."""
    return r.get("target") is not None and abs(r["target"] - r["replayed_weight"]) >= DEADBAND - 1e-9


def needs(r: Dict) -> str:
    """What it would take for this row's weight to change, in plain words."""
    n = r.get("trades") or 0
    if n < MIN_TRADES:
        left = MIN_TRADES - n
        return f"{left} more live trade{'s' if left != 1 else ''} of this version before it can move."
    if _heading(r):
        return (f"The next step is at {UPDATE_HOUR_UTC:02d}:00 UTC, at most {STEP * 100:g} points, if it holds no "
                f"trade then.")
    w = r["replayed_weight"]
    bits = []
    if w > r["floor"] + 1e-9:
        bits.append(f"below {(w - DEADBAND - 1) * SLOPE_R:+.2f}R")
    if w < r["top"] - 1e-9:
        bits.append(f"above {(w + DEADBAND - 1) * SLOPE_R:+.2f}R")
    return f"It moves when its average, after shrinking, is {' or '.join(bits)}." if bits else "It cannot move."


def row_says(r: Dict) -> str:
    who = f"{r['strategy']} on {r['symbol']} ({r['connection']})"
    if r.get("trades", 0) < MIN_TRADES:
        return (f"{who}: {r['trades']} live trade{'s' if r['trades'] != 1 else ''} of this version, "
                f"{MIN_TRADES} needed before it can move: {_pct(r['weight'])}.")
    out = (f"{who}: {r['trades']} live trades average {r['average_r']:+.2f}R, {r['shrunk_r']:+.2f}R after "
           f"pulling toward the group's {r['prior_r']:+.2f}R: weight {_pct(r['weight'])}"
           if r.get("shrunk_r") is not None else f"{who}: weight {_pct(r['weight'])}")
    if _heading(r):
        out += f", heading to {_pct(r['target'])}"
    if r.get("held_by"):
        out += f", held at {_pct(r['weight'])} by {r['held_by']}"
    return out + "."


# ---------------------------------------------------------------- reading it for the engine

def _journal_now() -> Tuple[List[Dict], List[Optional[int]]]:
    from . import trader
    return trader._journal_rows()


def all_rows(positions: Iterable[Dict] = (), now: Optional[float] = None, save: bool = False,
             loaded: Optional[Dict] = None, fingerprints: Optional[Dict[str, str]] = None,
             extra: Optional[Dict] = None) -> Dict[str, Dict]:
    """Every live row's weight now (and ``extra``, a row that is not live: a practice run's).
    ``save`` stores it, each move journalled as ``weight_moved``."""
    ld = loaded or load()
    stored, sp = _load_state()
    jr, torn = _journal_now()
    rows = live_rows(fingerprints)
    if extra and all(r["key"] != extra["key"] for r in rows):
        rows.append(extra)
    out = compute(jr, torn, positions, rows, ld, stored, sp, now)
    if save:
        _store(out, stored, ld)
    return out


def _store(out: Dict[str, Dict], stored: Dict, ld: Dict) -> None:
    if ld["problem"] or not ld["setting"]["on"]:
        return
    from . import trader   # late: trader imports this module
    rows = dict(stored.get("rows") or {})
    for key, r in out.items():
        if "replayed_weight" not in r:   # a fallback or an unknown version: nothing new to keep
            continue
        rows[key] = {"fingerprint": r["fingerprint"], "account": r["account"], "on_at": ld["setting"]["on_at"],
                     "weight": r["replayed_weight"], "through": r["through"], "moves": r["moves"]}
        for m in r.get("new_moves") or []:
            trader._journal("weight_moved", strategy=r["strategy"], symbol=r["symbol"], connection=r["connection"],
                            version=r["version"], old_pct=round(m["from"] * 100, 1), new_pct=round(m["to"] * 100, 1),
                            trades=m["trades"], average_r=m["average_r"], shrunk_r=m["shrunk_r"],
                            prior_r=m["prior_r"], says=(
                                f"Strategy weight of {r['strategy']} on {r['symbol']} moved from {_pct(m['from'])} to "
                                f"{_pct(m['to'])}: {m['trades']} live trades average {m['average_r']:+.2f}R, "
                                f"{m['shrunk_r']:+.2f}R shrunk toward the group's {m['prior_r']:+.2f}R."))
    new = {"rows": rows, "caps": ld["setting"]["caps"], "floor_pct": ld["setting"]["floor_pct"]}
    if new != {k: stored.get(k) for k in new}:
        _save_state(rows, ld["setting"])


def keep(positions: Iterable[Dict] = (), now: Optional[float] = None) -> None:
    """Store every live row's weight and journal its moves. Called before a real entry, so a quote or
    a practice run writes nothing. Nothing is read beyond the setting while it is off.

    The stored state has one writer at a time, the same lock as a change of the setting, so an entry
    cannot put back caps the user just lowered. The entry never waits for it: while another holds it,
    nothing is stored now. The weight in use does not need it, and the next entry stores the moves."""
    ld = load()
    if not ld["setting"]["on"] or ld["problem"]:
        return
    with state.exclusive(FILE, wait=False) as mine:
        ld = load() if mine else None   # as it is under the lock
        if ld and ld["setting"]["on"] and not ld["problem"]:
            all_rows(positions, now=now, save=True, loaded=ld)


def for_entry(strategy: str, symbol: str, connection: str, fingerprint: Optional[str],
              positions: Iterable[Dict] = (), now: Optional[float] = None) -> Optional[Dict]:
    """The row's weight for one new entry, or None when the feature is off (nothing else is read).
    A strategy that is not a live row (a practice run, say) is weighted the same way from its own
    live trades, if any, and any cap on it. Writes nothing."""
    from . import accounts
    ld = load()
    if not ld["problem"] and not ld["setting"]["on"]:
        return None
    key = row_key(strategy, symbol, connection)
    extra = {"key": key, "strategy": strategy, "symbol": (symbol or "").upper(), "connection": connection,
             "account": accounts.key_for(connection), "fingerprint": fingerprint, "version_from": 0}
    return all_rows(positions, now=now, loaded=ld, fingerprints={key: fingerprint} if fingerprint else None,
                    extra=extra).get(key)


def apply(row: Dict, risk_usd: float, caps: Optional[Dict[str, float]] = None) -> Optional[Dict]:
    """The step's record for one new entry (``size_steps.run``), or None at 100%. ``risk_usd`` is the
    risk without the weight; ``caps`` are the hard ceilings a weight above 100% may not pass,
    ``{words: usd}``."""
    w = float(row["weight"])
    if abs(w - 1.0) <= 1e-9 and not row.get("fallback"):
        return None
    out, held = risk_usd * w, None
    if w > 1:
        for words, cap in (caps or {}).items():
            if cap < out:
                out, held = max(cap, risk_usd), words
    changed = abs(out - risk_usd) > 1e-9
    if row.get("fallback"):
        why = f" ({row['problem']})"
    elif row.get("held_by"):
        why = f" (held at {_pct(w)} by {row['held_by']})"
    elif row.get("shrunk_r") is not None:
        why = f" ({row['trades']} live trades, {row['shrunk_r']:+.2f}R after shrinking)"
    else:
        why = ""
    says = f"{NAME} {_pct(w)}{why}. "
    if changed:
        says += f"This trade risks at most {_usd(out)} instead of {_usd(risk_usd)}" + (f", held at {held}." if held else ".")
    else:
        says += f"This trade risks the usual {_usd(risk_usd)}" + (f": {held} leaves no room for more." if held else ".")
    return {"name": NAME, "size_pct": round(w * 100, 1), "from_usd": round(risk_usd, 2), "risk_usd": out,
            "changed": changed, "held_by": held, "trades": row.get("trades"), "shrunk_r": row.get("shrunk_r"),
            "version": row.get("version"), "fallback": bool(row.get("fallback")), "says": says}


# ---------------------------------------------------------------- changing it

def loosening_reason(old: Dict, new: Dict) -> Optional[str]:
    """None when ``new`` switches nothing off, raises no number and removes or raises no cap,
    whatever the on or off state; else the plain reason."""
    if old["on"] and not new["on"]:
        return "switching it off puts every strategy back to the usual risk"
    if new["floor_pct"] > old["floor_pct"] + 1e-9:
        return f"a lowest weight of {new['floor_pct']:g}% instead of {old['floor_pct']:g}% lets weak strategies risk more"
    if new["max_pct"] > old["max_pct"] + 1e-9:
        return f"a highest weight of {new['max_pct']:g}% instead of {old['max_pct']:g}% lets strategies risk more"
    for key, pct in old["caps"].items():
        where = key.replace("|", " ")
        if key not in new["caps"]:
            return f"removing the cap on {where} lets it risk more"
        if new["caps"][key] > pct + 1e-9:
            return f"capping {where} at {new['caps'][key]:g}% instead of {pct:g}% lets it risk more"
    return None


def merge(change: Dict, now: Optional[float] = None, loaded: Optional[Dict] = None) -> Dict:
    """The clean setting that ``change`` would give. ``change`` holds any of ``on``, ``floor_pct``,
    ``max_pct``, ``cap`` (``{"strategy", "symbol", "connection", "pct"}``) and ``remove_cap`` (the same
    without pct). Raises ValueError; writes nothing."""
    ld = loaded or load()
    old = ld["setting"]
    # a damaged setting: the caps on record are still in force, so a new setting starts from them
    merged = {**old, "caps": dict(_load_state()[0]["caps"] if ld["problem"] else old["caps"])}
    for k in ("on", "floor_pct", "max_pct"):
        if change.get(k) is not None:
            merged[k] = change[k]
    for what in ("cap", "remove_cap"):
        h = change.get(what)
        if h:
            if not isinstance(h, dict) or not all(isinstance(h.get(k), str) and h[k].strip()
                                                  for k in ("strategy", "symbol", "connection")):
                raise ValueError(f"a cap names the strategy, the symbol and the connection")
            key = row_key(h["strategy"], h["symbol"], h["connection"])
            if what == "remove_cap":
                merged["caps"].pop(key, None)
            else:
                merged["caps"][key] = h.get("pct")
    if merged["on"] is True and not old["on"]:
        merged["on_at"] = int(now if now is not None else time.time())
    return validate(merged)


def needs_page(new: Dict, loaded: Optional[Dict] = None) -> Optional[str]:
    """Why ``new`` (from ``merge``) is the user's own step on the page, or None when anyone may set it."""
    old = loaded or load()
    if old["problem"]:
        return f"the weights setting cannot be read, so a stricter one cannot be told from a looser one; {PAGE_ONLY}"
    if new["on"] and new["max_pct"] > 100:
        return f"a highest weight above 100% risks more than the usual amount; {PAGE_ONLY}"
    why = loosening_reason(old["setting"], new)
    return f"{why}; {PAGE_ONLY}" if why else None


def set_setting(change: Dict, source: str, page: bool = False, confirm_above: bool = False,
                positions: Iterable[Dict] = (), now: Optional[float] = None, tags: Optional[Dict] = None) -> Dict:
    """Change the setting (see ``merge``). ``page``: the user on the dashboard page, the only one who
    may raise risk. On with a highest weight above 100% that is not in force yet needs
    ``confirm_above`` too. Raises ValueError and writes nothing on a refusal. Read, judged and written
    as one step, so of two changes at once neither is lost and none is judged by an older setting. An
    entry never waits for it: ``load`` takes no lock, and see ``keep``. Journalled as ``weights_set``."""
    now = float(now if now is not None else time.time())
    from . import trader   # late: trader imports this module
    with state.exclusive(FILE):
        ld = load()
        old, new = ld["setting"], merge(change, now, ld)
        why = None if page else needs_page(new, ld)
        if why:
            raise ValueError(why)
        in_force = old["on"] and not ld["problem"] and old["max_pct"] >= new["max_pct"] - 1e-9
        if new["on"] and new["max_pct"] > 100 and not in_force and not confirm_above:
            raise ValueError(f"above 100% needs an explicit confirm (confirm_above). {WARNING_ABOVE}")
        # what each row has reached under the old setting is kept, so the new one takes over from there
        # and moves on only by its daily step
        if old["on"] and new["on"] and not ld["problem"]:
            all_rows(positions, now=now, save=True, loaded=ld)
        # the caps and the floor go into the stored state at once, so they stand when the setting later
        # cannot be read
        _save_state(_load_state()[0]["rows"], new)
        state.write_json(FILE, {**new, "set_by": source, "set_at": int(now)})
        keys = ("on", "floor_pct", "max_pct", "caps")
        trader._journal("weights_set", old={k: old[k] for k in keys}, new={k: new[k] for k in keys},
                        says=describe(new), **{**(tags or {}), "source": source})
    return status()


def view(positions: Iterable[Dict] = (), now: Optional[float] = None) -> Dict:
    """Everything the page and the command line show: the setting and every live row. Reads local
    files only; changes nothing."""
    ld = load()
    st = status(ld)
    rows = all_rows(positions, now=now, loaded=ld)
    listed = []
    for r in rows.values():
        listed.append({k: r.get(k) for k in (
            "strategy", "symbol", "connection", "account", "version", "trades", "average_r", "prior_r",
            "shrunk_r", "target", "weight", "cap_pct", "held_by", "holding_now", "needs", "says", "problem",
            "next_update_at", "fallback", "moves")} | {"weight_pct": round(r["weight"] * 100, 1),
                                         "target_pct": None if r.get("target") is None else round(r["target"] * 100, 1),
                                         "moves": (r.get("moves") or [])[-10:]})
    below = sum(1 for r in listed if r["weight"] < 1 - 1e-9)
    if not st["on"] and not ld["problem"]:
        says = st["says"]
    else:
        says = (f"{st['says']} {len(listed)} live strateg{'y' if len(listed) == 1 else 'ies'}, {below} under 100%."
                if listed else f"{st['says']} No live strategy yet.")
    return {"weights": st, "rows": listed, "says": says}
