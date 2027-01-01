"""Stand-ins for the other parts of Auto ideas (goals, brief, judge, picking, memory, trials): small, in memory,
with the shapes the parts promise each other. ``install`` puts them where auto_ideas looks for them, and ``without``
takes parts away. The judge's work is done in this process then, so a test can say what it answers."""
import copy
import sys
import time
import types

import dashboard
from dashboard import auto_draft
from dashboard.goals import from_the_start

DAY = 86_400
NAMES = ("goals", "idea_judge", "idea_brief", "idea_park", "blocks", "idea_pick", "idea_memory", "idea_trial")
GOAL = {"connection": "demo-exchange", "account": "k1", "label": "Account 2", "make_usd": 500.0, "lose_usd": 100.0, "made_usd": 0.0,
        "left_to_make": 500.0, "left_to_lose": 100.0, "risk_usd": 5.0, "max_open": 3, "says": "Make $500 before losing $100."}
JUDGED = {"state": "candidate", "cause": None, "measures": [{"key": "avg_r", "label": "Average", "got": 0.12, "needed": "above 0", "ok": True}],
          "info": [], "avg_r": 0.12, "avg_r_low": 0.03, "cost_r": 0.08, "gross_r": 0.2, "drop_r": 6.0, "drop_usd": 31.0, "trades": 120,
          "independent_trades": 96, "markets": {}, "separate_markets": 2, "goal": {"no_edge": 0.37, "now": 0.38, "with_idea": 0.44, "months": 4,
                                                                                  "says": "44 in 100"}, "luck": {"one_in": 12, "says": "1 in 12"}}
CARDS = [{"id": "who-must-sell", "kind": "reason", "name": "Forced sellers", "line": "Some must sell at any price.", "helpers": []},
         {"id": "calm-range", "kind": "state", "name": "Calm range", "line": "The range is tight.", "helpers": ["highest", "lowest"]},
         {"id": "atr-band", "kind": "tool", "name": "ATR band", "line": "Marks the edge of the range.", "helpers": ["atr_active"]},
         {"id": "sma-line", "kind": "tool", "name": "Average line", "line": "The average price.", "helpers": ["sma"]},
         {"id": "time-stop", "kind": "exit", "name": "Time stop", "line": "Leaves after some candles.", "helpers": []}]
LESSONS = [{"id": "l1", "text": "Range fades on crypto 4h usually fail on costs.", "state": "hint", "proof": "8 tests", "about": "x",
            "source": "test", "muted": False, "by": "app"}]


class Parts:
    """What the stand-ins answer, and what they were told."""

    def __init__(self):
        self.goal, self.judged, self.sealed = copy.deepcopy(GOAL), copy.deepcopy(JUDGED), copy.deepcopy(JUDGED)
        self.direction = {"family": "pullback", "kind": "crypto", "hold": "days", "reason": "who-must-sell", "timeframe": "4h"}
        self.parked_directions, self.after = [], {"ok": True, "why": "", "change": None}
        self.symbols = ["BTCUSDT", "ETHUSDT"]
        self.running, self.data, self.cards, self.lessons = [], ["funding"], copy.deepcopy(CARDS), copy.deepcopy(LESSONS)
        self.trades, self.alike = [], None
        self.events, self.park, self.opened, self.trials, self.asked, self.moved, self.calls = [], [], [], {}, [], [], []

    # ---- the modules
    def modules(self):
        p = self

        def fit(direction, brief):
            return {"ok": True, "why": "", "change": None}

        def test(name, markets, source, timeframe, bars, goal, running, sealed=False, cut=None):
            p.asked.append({"name": name, "markets": list(markets), "source": source, "timeframe": timeframe, "bars": bars, "goal": goal,
                            "running": running, "sealed": sealed, "cut": cut})
            return {"trades": p.trades, "sealed": sealed}

        def from_run(name, run, bars, cut):
            p.asked.append({"name": name, "markets": list(run["symbols"]), "source": run["data_source"], "timeframe": run["timeframe"], "bars": bars,
                            "goal": None, "running": [], "sealed": False, "cut": cut, "run": run["n"]})
            return {"trades": p.trades, "sealed": False}

        def open_sealed(name, plan_id):
            if name in [o[0] for o in p.opened]:
                raise ValueError("opened before")
            p.opened.append((name, plan_id))
            return {"sealed_from": None}

        def choose(who, mine, brief, records, fit, seed):
            p.calls.append(("choose", who, mine, sorted({m["kind"] for m in brief["markets"]}), seed))
            return {"direction": p.direction, "why": "Little tried, and it fits.", "seed": seed, "from": who, "considered": 4,
                    "parked": p.parked_directions}

        def start(name, markets, judged):
            p.trials[name] = {"state": "trial", "trades": 0, "need": 30, "ends_at": 2_000_000_000, "says": "On trial on paper."}
            return p.trials[name]

        def cards(direction, mine, records, seed):
            p.calls.append(("cards", direction))
            return p.cards

        def for_prompt(direction, limit=8, learn_from=None):
            p.calls.append(("lessons", learn_from))
            return p.lessons
        market = {"kind": "crypto", "long_source": "testsrc", "history_days": 900, "timeframes": ["4h", "1d"], "short": True,
                  "min_order_usd": 10.0, "cost_pct": 0.11}
        return {
            "goals": {"from_the_start": from_the_start, "for_account": lambda connection=None: {**p.goal, **({"connection": connection} if connection else {})},
                      "set_target": lambda connection, usd, source: p.goal.update(connection=connection, make_usd=usd) or dict(p.goal),
                      "read": lambda: {"kind": "trade", "text": "", "targets": {}}},
            "idea_judge": {"sealed_from": lambda now=None: (int((now or time.time()) // DAY) - 183) * DAY * 1000, "test": test, "from_run": from_run,
                           "judge": lambda tested, goal, running: copy.deepcopy(p.sealed if tested["sealed"] else p.judged),
                           "open_sealed": open_sealed},
            "idea_brief": {"build": lambda connection=None, fresh=False: {
                "at": 1, "goal": dict(p.goal), "venue": {"name": "Hidden venue", "source": "testsrc", "fee_bps": 4, "slippage_bps": 2,
                                                         "min_order_usd": 10}, "markets": [{"symbol": s, **market} for s in p.symbols],
                "data": p.data, "running": p.running, "says": ["Hidden label has $4321.50."]},
                "measure_history": lambda brief, symbols, timeframe, hold="days": p.calls.append(("measure", list(symbols))), "learn_venue":
                lambda connection, told: p.calls.append(("venue", connection, told)), "fit": fit, "fit_after": lambda judged, brief: p.after,
                "nothing_fits": lambda brief, tried=None: "Nothing fits this account now; the cheapest change is to allow stocks."},
            "idea_park": {"park": lambda item, brief=None: p.park.append(item), "parked": lambda: p.park, "recheck": lambda brief: [],
                          "replay": lambda: [], "forward": lambda: {"rows": [], "says": "No parked idea has code to follow."}},
            "blocks": {"load": lambda kind=None: p.cards, "search": lambda q, kind, limit: [
                c for c in p.cards if q.lower() in c["name"].lower() and kind in (None, c["kind"])][:limit]},
            "idea_pick": {"choose": choose, "cards": cards, "families_for": lambda s: "trend"},
            "idea_memory": {"record": p.events.append, "records": lambda: [e for e in p.events], "lessons": lambda: p.lessons,
                            "for_prompt": for_prompt, "progress": lambda: {"avoidable": None}, "gather": lambda: p.calls.append(("gather",)),
                            "edit": lambda i, text: p.calls.append(("edit", i, text)), "delete": lambda i: p.calls.append(("delete", i)),
                            "mute": lambda i, on=True: p.calls.append(("mute", i, on))},
            "idea_trial": {"start": start, "status": lambda name: p.trials.get(name) or {"state": None, "says": "No paper trial yet."},
                           "tick": lambda: p.moved}}


def put(monkeypatch, name, mod):
    """One module in place of the real one, or with None as if it were not there."""
    monkeypatch.setitem(sys.modules, f"dashboard.{name}", mod)
    if mod is None:
        monkeypatch.delattr(dashboard, name, raising=False)
    else:
        monkeypatch.setattr(dashboard, name, mod, raising=False)


def install(monkeypatch, parts=None, only=NAMES):
    """Put the stand-ins in place; those not in ``only`` are missing. The judge works in this process."""
    p = parts or Parts()
    for name, fns in p.modules().items():
        mod = None
        if name in only:
            mod = types.ModuleType(f"dashboard.{name}")
            mod.__dict__.update(fns)
        put(monkeypatch, name, mod)

    def part(what, body, stop=None, seconds=0):
        if what == "alike" and p.alike is not None:
            return {"alike": p.alike.pop(0) if p.alike else None}
        try:
            return auto_draft.finite(auto_draft.do_part(what, body))
        except Exception as e:  # noqa: BLE001 - as the child says it
            return {"error": str(e)}
    monkeypatch.setattr(auto_draft, "part", part)
    return p
