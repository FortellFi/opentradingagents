"""The seam for the user's own size settings (dashboard/size_steps.py, Trader.SIZE_STEPS): they apply
in the written order, each on what the one before left, and none can pass a hard limit.

Made-up data only: a demo-exchange fake connection, a sample-trend strategy, made-up steps."""
import json
import time

import pytest

from dashboard import adapters, risk, signals, size_steps, state, trader
from dashboard.adapters import fake

CONN = "demo-exchange"
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 10.0, "allow_short": True}
AUTO = {"connection": CONN, "mode": "auto"}


@pytest.fixture
def t(strat_home):
    state.set_limit("max_notional_usd", 100_000.0)
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection(CONN, {"kind": "fake", "testnet": True, "leverage": 10}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long"):
    bar_ts = (int(time.time()) - 30) * 1000
    return signals.make("sample-trend", "0.1.0", "BTCUSDT", 60_000, "1m", bar_ts, action, 60_000.0,
                        59_400.0, 61_200.0, "test")


def step(name, share):
    """A made-up setting that hands on ``share`` of the risk it is given (None: changes nothing)."""
    def run(self, risk_usd, **_):
        if share is None:
            return None
        out = risk_usd * share
        return {"name": name, "risk_usd": out, "changed": out != risk_usd, "says": f"{name}: ${out:,.2f}."}
    return run


def use(monkeypatch, *steps):
    for i, s in enumerate(steps):
        monkeypatch.setattr(trader.Trader, f"_step{i}", s, raising=False)
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", tuple(f"_step{i}" for i in range(len(steps))))


def size(t):
    t._refresh_config()
    return t._size(sig(), {"connection": CONN}, RISK)


def same(a, b):
    drop = ("timeframe",)
    return json.dumps({k: v for k, v in a.items() if k not in drop}, sort_keys=True, default=str) == \
        json.dumps({k: v for k, v in b.items() if k not in drop}, sort_keys=True, default=str)


def test_every_setting_off_gives_the_order_made_with_no_step_at_all(t, monkeypatch):
    shipped = size(t)                       # what this version ships: every setting off
    use(monkeypatch)
    none = size(t)
    use(monkeypatch, step("A", None), step("B", None))
    quiet = size(t)
    assert same(shipped, none) and same(quiet, none)
    assert size_steps.KEY not in shipped and shipped["qty"] == pytest.approx(0.166)   # $100 over $600


def test_steps_apply_in_the_written_order_each_on_what_is_left(t, monkeypatch):
    use(monkeypatch, step("First", 0.8), step("Second", 0.5))
    o = size(t)
    assert [r["name"] for r in o[size_steps.KEY]] == ["First", "Second"]
    assert [r["risk_usd"] for r in o[size_steps.KEY]] == [80, 40]
    assert o["qty"] == pytest.approx(0.066) and o["risk_usd"] <= 40
    assert size_steps.note(o) == "First: $80.00. Then: Second: $40.00."


def test_the_shipped_steps_are_all_listed_a_strategy_weight_before_size_while_losing():
    """Each setting may be there without the other. With both, the weight comes first, and a step that
    exists is never left out of the list (a merge that kept only one line would do that)."""
    order = [n for n in ("_strategy_weight", "_size_while_losing") if hasattr(trader.Trader, n)]
    assert order and list(trader.Trader.SIZE_STEPS) == order


def test_no_step_can_pass_a_hard_limit(t, monkeypatch):
    use(monkeypatch, step("Too much", 5.0), step("More", 5.0))
    o = size(t)
    assert o["risk_usd"] <= 100   # max_risk_per_trade_usd
    assert risk.check(o, t._ctx(CONN), t.cfg) == []


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, None, "50"])
def test_a_step_that_gives_no_amount_places_nothing(t, monkeypatch, bad):
    use(monkeypatch, lambda self, r, **k: {"name": "Broken", "risk_usd": bad, "says": "x"})
    with pytest.raises(adapters.AdapterError, match="nothing is placed"):
        size(t)
    try:
        t.handle_signal(sig(), AUTO, RISK)
    except adapters.AdapterError:
        pass
    assert fake.BOOK["orders"] == [] and t.positions() == {}


def test_under_the_venue_minimum_it_is_refused_never_rounded_up(t, monkeypatch):
    fake.BOOK["min_qty"] = 0.1
    use(monkeypatch, step("A", 0.5))   # usual 0.166 places as 0.1; half of it is 0.083
    o = size(t)
    assert o["qty"] == 0
    assert any("A made this trade smaller" in p and "never rounded up" in p for p in risk.check(o, t._ctx(CONN), t.cfg))
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and fake.BOOK["orders"] == []


def test_the_reason_is_kept_on_the_position_and_in_the_journal(t, monkeypatch):
    use(monkeypatch, step("A", 0.5))
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and ev["size_note"] == "A: $50.00."
    assert t.positions()[f"{CONN}:BTCUSDT"]["size_note"] == ev["size_note"]


def test_an_exit_reaches_no_step(t, monkeypatch):
    ev = t.handle_signal(sig(), AUTO, RISK)
    use(monkeypatch, lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("an exit was sized")))
    out = t.handle_signal(sig("flat"), AUTO, RISK)
    assert out["event"] == "closed" and out["qty"] == ev["qty"] and "size_note" not in ev
