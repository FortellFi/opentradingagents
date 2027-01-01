"""One goal, set in one place: how much to make on an account, beside what can still be lost there.

The kind of goal and its words stay in the profile (``state.profile``). Here is only the number that was
missing: how many dollars to make, per account (``goals.json``, by the account key of ``accounts.py``). What
can be lost is never typed twice: it is the account's own loss limit, the tightest one in force, and the
exchange's own when the dashboard's last read of the account showed it nearer.

Before any account is connected the amount waits in the profile (``state.AMOUNT``), and the total loss limit is the room. The first
account connected takes it over as its own (``take_over``), unless it has one.

No amount set (``make_usd`` None) means "grow": there is no line to reach, only growth against the drop.

Everything is read from stored files. Nothing here calls an exchange, changes a limit or places an order.
"""
import math
import time
from typing import Any, Dict, List, Optional

from . import accounts, deployments, risk, state

FILE = "goals.json"
MAX_USD = 1e9
CONNECTIONS = "connections.json"     # trader.CONNECTIONS, without loading the trader for it


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def usd(x: float) -> str:
    return ("-" if x < 0 else "") + (f"${abs(x):,.0f}" if float(x).is_integer() else f"${abs(x):,.2f}")


def _load() -> Dict:
    """The file as it is, or ValueError: an amount that cannot be read is never replaced by a guess."""
    try:
        d = state.read_json(FILE, {})
        targets = d.get("targets", {})
        if not isinstance(targets, dict) or any(not isinstance(t, dict) for t in targets.values()):
            raise ValueError("not a list of goals")
    except (ValueError, OSError, AttributeError) as e:
        raise ValueError(f"{FILE} cannot be read ({type(e).__name__}). Repair or remove it, then set the goal again") from None
    return {"targets": targets}


def read() -> Dict:
    """The kind and words of the goal, and every amount set. ``error`` when the amounts cannot be read."""
    p = state.profile()
    out = {"kind": p.get("goal_kind"), "text": p.get("goal") or "", "targets": {}}
    try:
        for key, t in _load()["targets"].items():
            if _num(t.get("make_usd")):
                out["targets"][key] = {k: t.get(k) for k in ("make_usd", "set_at", "by")}
    except ValueError as e:
        out["error"] = str(e)
    return out


def amount(v: Any) -> float:
    """An amount to make, checked, or ValueError."""
    n = _num(v)
    if n is None or not 0 < n <= MAX_USD:
        raise ValueError("how much to make must be an amount in dollars above 0, or empty to just grow")
    if not round(n, 2):
        raise ValueError("how much to make must be at least one cent")
    return round(n, 2)


def connected() -> bool:
    return bool(_connections())


def take_over(connection: str, source: str) -> None:
    """Hand the amount that waits in the profile to the first account connected, once it is known which account that is. An account
    that has a target keeps its own, and the waiting one is let go. Nothing waits: nothing happens."""
    if _num(state.profile().get(state.AMOUNT)) is None:
        return
    with state.exclusive(FILE):
        waits, conns = _num(state.profile().get(state.AMOUNT)), _connections()
        if waits is None or connection != min(sorted(conns), key=lambda n: (conns[n] or {}).get("added_at") or 0, default=None):
            return
        key = accounts.key_for(connection)
        if not key:
            return              # its account was not read yet: asked again after the next good read
        if not _num((_load()["targets"].get(key) or {}).get("make_usd")):
            set_target(connection, waits, source)
        state.set_goal_amount(None)


def set_target(connection: str, make_usd: Any, source: str) -> Dict:
    """How much to make on the account ``connection`` trades now, in dollars since it started. None takes the
    amount away: the goal is then to grow. Returns ``for_account``."""
    if connection not in _connections():
        raise ValueError(f"no connection called {str(connection)[:60]!r}")
    if make_usd is not None:
        make_usd = amount(make_usd)
    key = accounts.key_for(connection)
    if not key:
        raise ValueError(f"the account on {connection} has not been read yet. Open the dashboard and try again in a minute")
    with state.exclusive(FILE):
        d = _load()
        if make_usd is None:
            d["targets"].pop(key, None)
        else:
            d["targets"][key] = {"make_usd": make_usd, "set_at": int(time.time()), "by": str(source)[:40]}
        state.write_json(FILE, d)
    state.journal("goal_set", source=str(source)[:40], connection=connection, account=key, make_usd=make_usd)
    return for_account(connection)


def _connections() -> Dict[str, Dict]:
    c = state.read_json(CONNECTIONS, {})
    return c if isinstance(c, dict) else {}


def trading_connection() -> Optional[str]:
    """The connection that trades: the one with the most live strategies switched on, else the only or first
    one there is (a real account before a test one). None without a connection."""
    conns = _connections()
    live: Dict[str, int] = {}
    for row in deployments.summary():
        for v in row["trading_on"]:
            if v in conns:
                live[v] = live.get(v, 0) + 1
    if live:
        return max(sorted(live), key=lambda n: live[n])
    return min(sorted(conns), key=lambda n: bool((conns[n] or {}).get("testnet")), default=None)


def for_account(connection: Optional[str] = None, live: Optional[Dict] = None) -> Dict:
    """Goal, loss room and size of one account (None: the one that trades), from stored files.

    ``live``: what a caller read just now, ``{"equity_usd", "loss_room_usd"}`` (the cached summary of
    ``live_accounts``); without it the last balance ``accounts.json`` kept, whose time is ``as_of``, and
    only the person's own limits. Without any balance ``made_usd`` is None and the whole room is taken as left, which ``says`` tells."""
    name = connection or trading_connection()
    conn = _connections().get(name) if name else None
    if connection and conn is None:
        raise ValueError(f"no connection called {str(connection)[:60]!r}")
    lim = state.load_config()["limits"]
    out: Dict[str, Any] = {"connection": name, "account": None, "label": None, "make_usd": None, "lose_usd": None,
                           "made_usd": None, "left_to_make": None, "left_to_lose": None, "as_of": None,
                           "risk_usd": _num(lim.get("max_risk_per_trade_usd")), "max_open": lim.get("max_open_positions"),
                           "max_daily_loss_usd": _num(lim.get("max_daily_loss_usd")), "lose_from": None}
    rec = accounts.load(strict=False)
    acct: Dict = {}
    if name:
        lim = risk.with_account_floor(risk.with_account_floor(lim, conn.get("max_total_loss_usd")), accounts.floor_for(name))
        out["account"] = accounts.key_for(name)
        acct = rec["accounts"].get(out["account"]) or {}
        out["label"] = acct.get("label")
    floor = _num(lim.get("max_total_loss_usd"))
    out["lose_usd"], out["lose_from"] = (abs(floor), "your loss limit") if floor else (None, None)
    error = None
    try:
        out["make_usd"] = _num((_load()["targets"].get(out["account"]) or {}).get("make_usd")) if out["account"] else \
            _num(state.profile().get(state.AMOUNT))        # no account yet: the amount that waits for one
    except ValueError as e:
        error = str(e)

    # measured from where the loss limit is measured from (the trader's baseline), so the two agree
    start = (_num(conn.get("baseline_equity")) if conn else None) or _num(acct.get("start_equity"))
    equity, room = _num((live or {}).get("equity_usd")), _num((live or {}).get("loss_room_usd"))
    if equity is None:
        equity, out["as_of"] = _num(acct.get("last_equity")), (rec["connections"].get(name) or {}).get("last_read_at")
    if start and equity is not None:
        out["made_usd"] = round(equity - start, 2)
    made = out["made_usd"] or 0.0
    if out["lose_usd"] is not None:
        out["left_to_lose"] = round(max(0.0, out["lose_usd"] + made), 2)
    if room is not None and (out["left_to_lose"] is None or room < out["left_to_lose"]):
        out["left_to_lose"] = round(max(0.0, room), 2)
        whole = round(max(room - made, room), 2)
        if out["lose_usd"] is None or whole < out["lose_usd"]:
            out["lose_usd"] = whole
        out["lose_from"] = "the exchange's own limit"
    if out["make_usd"] is not None:
        out["left_to_make"] = round(max(0.0, out["make_usd"] - made), 2)
    if error:
        out["error"] = error
    out["says"] = _says(out)
    return out


def from_the_start(goal: Dict) -> Dict:
    """The same account as on its first day: all of its loss limit and all of its goal still ahead. A new idea is
    judged on this, since it needs months on paper first, and an account near its limit would turn every idea away
    for a reason that is not about the idea. What is really left stays in ``left_now``. It lets nothing trade: a
    real order is still held to what the account has left."""
    whole = goal.get("lose_usd")
    if whole is None or goal.get("left_to_lose") is None or "left_now" in goal:
        return goal
    return {**goal, "left_now": goal["left_to_lose"], "left_to_lose": whole, "made_usd": 0.0, "left_to_make": goal.get("make_usd")}


def _says(g: Dict) -> str:
    if not g["connection"] and g["make_usd"] is not None:
        lose = f" and to stop after losing {usd(g['lose_usd'])}" if g["lose_usd"] is not None else ", and no loss limit is set yet"
        return f"No account is connected yet. The goal is to make {usd(g['make_usd'])}{lose}."
    if not g["connection"]:
        return "No account is connected yet, so ideas are judged on growth against the drop."
    bits: List[str] = []
    who = g["label"] or g["connection"]
    if g["make_usd"] is None:
        bits.append(f"{who}: no amount to make is set, so the goal is to grow.")
    elif not g["left_to_make"]:
        bits.append(f"{who}: the goal of {usd(g['make_usd'])} is reached.")
    else:
        bits.append(f"{who}: make {usd(g['make_usd'])}, {usd(g['left_to_make'])} still to go.")
    if g["left_to_lose"] is None:
        bits.append("It has no loss limit yet, so the risk of losing the room cannot be judged.")
    else:
        bits.append(f"It can still lose {usd(g['left_to_lose'])} of {usd(g['lose_usd'])} ({g['lose_from']}).")
    if g["made_usd"] is None:
        bits.append("Its balance has not been read yet, so nothing made or lost so far is counted.")
    if g.get("error"):
        bits.append(g["error"] + ".")
    return " ".join(bits)
