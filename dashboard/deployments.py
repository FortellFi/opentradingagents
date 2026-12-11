"""Where a strategy is running: on pretend money, on real money, or both at once.

A deployment is one strategy on one market at one venue, in one of two modes::

    {"strategy": "donchian-breakout", "symbol": "BTCUSDT", "mode": "paper",
     "venue": null, "account": null, "since": 0}
    {"strategy": "donchian-breakout", "symbol": "BTCUSDT", "mode": "live",
     "venue": "fortell", "account": "Eval-01", "approval": "ask", "since": 0}

Paper needs no venue: it is simulated here, on the same live prices, so it costs nothing
and needs no exchange account.

**Going live adds a deployment, it never replaces the paper one.** That is the load-bearing
rule of the whole product. Paper keeps running underneath live forever, as a control group,
and the three tracks together say something no single one can:

* live behind paper      -> this venue is expensive: fees, slippage, latency, partial fills
* both behind the backtest -> the edge itself is decaying

Those need different fixes, and nothing can tell them apart without a paper run continuing
alongside. So there is no "stop paper": the way out of a strategy is to discard it.
"""
import time
from typing import Dict, List, Optional

from . import state

FILE = "deployments.json"
MODES = ("paper", "live")


def load() -> List[Dict]:
    return state.read_json(FILE, [])


def _save(items: List[Dict]) -> None:
    state.write_json(FILE, items)


def _same(a: Dict, b: Dict) -> bool:
    return all(a.get(k) == b.get(k) for k in ("strategy", "symbol", "mode", "venue", "account"))


def for_strategy(strategy: str, symbol: Optional[str] = None) -> List[Dict]:
    return [d for d in load()
            if d["strategy"] == strategy and (symbol is None or d["symbol"] == symbol.upper())]


def send_to_paper(strategy: str, symbol: str) -> Dict:
    """Start forward-testing on live prices with pretend money. Nothing to connect, nothing
    at risk, so this asks the user for nothing.

    This is also what starts the strategy being watched: a paper deployment nobody is
    watching computes no signals, so it would be a deployment in name only. Watching and
    papering are the same act, which is why ``activate`` is being folded into this."""
    from . import dashboard as dash, spec
    s = spec.get(strategy)                      # validates the name
    if not s.built:
        raise ValueError(f"{strategy} is an idea with no code yet, so there is nothing to run. "
                         f"Ask Claude to write it first.")
    symbol = symbol.upper()
    want = {"strategy": strategy, "symbol": symbol, "mode": "paper", "venue": None, "account": None}
    items = load()
    found = next((d for d in items if _same(d, want)), None)
    if found:
        return found
    entry = {**want, "since": int(time.time())}
    items.append(entry)
    _save(items)
    dash.activate(strategy, symbol)
    state.journal("deployment", event_kind="paper", strategy=strategy, symbol=symbol)
    return entry


def go_live(strategy: str, symbol: str, venue: str, account: Optional[str] = None,
            approval: str = "ask") -> Dict:
    """Trade this strategy with real money on one venue, leaving paper running underneath.

    Every gate here already guards the trading engine; they are repeated at this door so a
    strategy cannot reach a venue through it that it could not reach through the engine."""
    from . import dashboard as dash, trader
    symbol = symbol.upper()
    if approval not in trader.MODES or approval == "off":
        raise ValueError(f"approval must be one of: {', '.join(m for m in trader.MODES if m != 'off')}")
    if not for_strategy(strategy, symbol):
        raise ValueError(f"{strategy} has not been forward-tested on {symbol} yet. Send it to paper "
                         f"first and let it run; real money is not the place to find out.")
    conns = trader.Trader.__new__(trader.Trader).connections()
    if venue not in conns:
        raise ValueError(f"{venue!r} is not connected. Connect it in the dashboard first"
                         + (f" (connected: {', '.join(conns)})" if conns else ""))
    if state.load_config()["limits"].get("max_total_loss_usd") is None:
        raise ValueError("decide how much you are willing to lose on this account in total before "
                         "trading. Everything stops and positions close once it is reached.")
    want = {"strategy": strategy, "symbol": symbol, "mode": "live", "venue": venue,
            "account": account}
    items = load()
    found = next((d for d in items if _same(d, want)), None)
    if found:
        found["approval"] = approval
    else:
        found = {**want, "approval": approval, "since": int(time.time())}
        items.append(found)
    _save(items)
    # The engine still reads its orders from the active set, so the door and the mechanism
    # stay in step. Collapsing the two is the next change, not this one.
    dash.set_trade_settings(strategy, symbol, venue, approval, source="promote")
    state.journal("deployment", event_kind="live", strategy=strategy, symbol=symbol,
                  venue=venue, account=account, approval=approval,
                  testnet=conns[venue].get("testnet"))
    return found


def stop_live(strategy: str, symbol: str, venue: Optional[str] = None) -> List[Dict]:
    """Stop trading real money. Paper carries on, because that is what makes the next live
    run comparable to this one."""
    from . import dashboard as dash
    symbol = symbol.upper()
    items = load()
    gone = [d for d in items if d["strategy"] == strategy and d["symbol"] == symbol
            and d["mode"] == "live" and (venue is None or d["venue"] == venue)]
    if not gone:
        raise ValueError(f"{strategy} is not trading real money on {symbol}")
    _save([d for d in items if d not in gone])
    dash.set_trade_settings(strategy, symbol, None, "off", source="promote")
    for d in gone:
        state.journal("deployment", event_kind="stopped", strategy=strategy, symbol=symbol,
                      venue=d["venue"], account=d.get("account"))
    return gone


def discard(strategy: str, symbol: Optional[str] = None) -> List[Dict]:
    """The only way out. Paper has no stop of its own -- an idea that is not worth running is
    discarded, which says something, where a quietly paused one says nothing."""
    from . import dashboard as dash
    items = load()
    gone = for_strategy(strategy, symbol)
    if not gone:
        raise ValueError(f"{strategy} is not running"
                         + (f" on {symbol.upper()}" if symbol else ""))
    _save([d for d in items if d not in gone])
    for d in gone:
        if d["mode"] == "live":
            dash.set_trade_settings(strategy, d["symbol"], None, "off", source="promote")
    state.journal("deployment", event_kind="discarded", strategy=strategy,
                  symbol=symbol.upper() if symbol else None, count=len(gone))
    return gone


#: The four steps, in order. ``discarded`` is off to one side: an idea deliberately dropped,
#: which is worth saying out loud -- finding out cheaply that something does not work is
#: most of what this is for.
STAGES = ("describe", "backtest", "paper", "live")


def stages() -> List[Dict]:
    """Every strategy that exists, and which step it is on. Derived, not stored: a strategy
    is in the paper step because it has a paper deployment, not because a field says so, so
    the strip can never disagree with what is actually running."""
    from . import spec
    runs: Dict[str, List[dict]] = {}
    for r in state.read_runs():
        runs.setdefault(r["strategy"], []).append(r)
    live, paper = set(), set()
    for d in load():
        (live if d["mode"] == "live" else paper).add(d["strategy"])
    out = []
    for name, path in sorted(spec.discover().items()):
        s = spec.load_strategy(path)
        if name in live:
            stage = "live"
        elif name in paper:
            stage = "paper"
        elif name in runs:
            stage = "backtest"
        else:
            stage = "describe"
        mine = runs.get(name, [])
        latest = max(mine, key=lambda r: r["n"]) if mine else None
        out.append({
            "strategy": name, "stage": stage, "built": s.built,
            "description": s.description, "timeframe": s.timeframe, "markets": s.markets,
            "universe": s.universe.get("kind"),
            "runs": len(mine),
            "latest_run": {"n": latest["n"], "verdict": latest.get("verdict"),
                           "missed": latest.get("missed"), "says": latest.get("says"),
                           "metrics": latest.get("metrics")} if latest else None,
        })
    return out


def summary() -> List[Dict]:
    """One row per strategy and market, with its paper track and every live venue -- the
    shape step 3 and step 4 both read, so they cannot disagree about what is running."""
    out: Dict[tuple, Dict] = {}
    for d in load():
        row = out.setdefault((d["strategy"], d["symbol"]),
                             {"strategy": d["strategy"], "symbol": d["symbol"],
                              "paper": None, "live": []})
        if d["mode"] == "paper":
            row["paper"] = d
        else:
            row["live"].append(d)
    for row in out.values():
        row["stage"] = "live" if row["live"] else ("paper" if row["paper"] else "describe")
    return [out[k] for k in sorted(out)]
