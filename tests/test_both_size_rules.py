"""Strategy weights and trade size while losing on at the same time (weights.py, size_rule.py): the weight
first, the loss rule on what it left, and never a bigger trade than either allows on its own, unless the user
let weights go above 100%.

The usual risk below is $94: 1% of an account of 10,000 that lost 600, which is 60% of its loss limit of 1,000.
Made-up data only: a demo-exchange fake connection, a sample-trend strategy."""
import itertools
import json

import pytest

from dashboard import risk, size_rule, size_steps, state, trader, weights
from dashboard.adapters import fake
from test_weights import AUTO, CONN, RISK, put_trades, sig, size, switch_on, t  # noqa: F401 (t: fixture)

HALF = {**RISK, "risk_per_trade_pct": 0.5}      # $47 usual, so that a bigger trade is not held at the $100 maximum
KEY = f"{CONN}:BTCUSDT"


def lose(usd):
    fake.BOOK["balance"] = 10_000 - usd


def losing(mode, size_pct=None):
    steps = [{"from_pct": 50.0, "size_pct": float(size_pct)}] if size_pct else None
    size_rule.set_rule({"mode": mode, "steps": steps}, source="dashboard", page=True, confirm_bigger=True)


def cap(pct):
    """Weights on, with this strategy held at ``pct`` by the user (100: no cap, and no trades to move it)."""
    switch_on()
    if pct < 100:
        weights.set_setting({"cap": {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN, "pct": pct}},
                            source="dashboard", page=True)


def left(t, strategy_risk=RISK):
    """The risk the two rules leave to a new entry, before the size is rounded down, and its reasons."""
    t._refresh_config()
    o = t._size(sig(), {"connection": CONN}, strategy_risk)
    recs = o.get(size_steps.KEY) or []
    return (recs[-1]["risk_usd"] if recs else None), size_steps.note(o), o


def test_both_apply_the_weight_first(t):
    lose(600)
    cap(80)
    assert left(t)[0] == pytest.approx(75.2)
    losing("smaller")
    usd, says, o = left(t)
    assert usd == pytest.approx(37.6) and o["qty"] == pytest.approx(0.062)       # 37.6 over a 600 stop, rounded down
    assert says.startswith("Strategy weight 80%") and "at most $75.20 instead of $94.00" in says
    assert says.endswith("Then: Size while losing (smaller): 60% of your total loss limit is used. "
                         "This trade risks at most $37.60 instead of $75.20.")
    weights.set_setting({"on": False}, source="dashboard", page=True)
    assert left(t)[0] == pytest.approx(47)


def test_one_rule_alone_and_none_give_the_order_they_gave_before_the_other_existed(t, monkeypatch):
    lose(600)
    text = lambda: json.dumps(size(t), sort_keys=True, default=str)   # noqa: E731
    off = text()
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ())
    assert text() == off
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ("_strategy_weight",))
    cap(80)
    weight_only = text()
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ("_strategy_weight", "_size_while_losing"))
    assert text() == weight_only != off
    weights.set_setting({"on": False}, source="dashboard", page=True)
    losing("smaller")
    both = text()
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ("_size_while_losing",))
    assert text() == both != off


@pytest.mark.parametrize("pct", [100, 80, 25])
def test_bigger_never_lifts_a_trade_over_its_weight(t, pct):
    lose(600)
    losing("bigger")
    assert left(t, HALF)[0] == pytest.approx(70.5)       # alone: 150% of $47
    cap(pct)
    usd, says, _ = left(t, HALF)
    assert usd == pytest.approx(47 * pct / 100)
    assert "its strategy weight leaves no room for more" in says


def test_only_a_weight_above_100_lets_both_raise_a_trade_and_every_hard_limit_still_binds(t):
    lose(600)
    put_trades([2.0] * 25)
    switch_on(max_pct=120)                               # the user's own step, with its tick
    assert left(t, HALF)[0] == pytest.approx(56.4)
    losing("smaller")
    assert left(t, HALF)[0] == pytest.approx(28.2)
    losing("bigger")
    usd, _, o = left(t, HALF)
    assert usd == pytest.approx(84.6) and risk.check(o, t._ctx(CONN), t.cfg) == []
    usd, says, o = left(t)                               # from the full $94 it stops at the max risk per trade
    assert usd == 100 and "held at your max risk per trade" in says and o["risk_usd"] <= 100


def test_a_size_never_rises_because_both_are_on(t):
    """Every pair: together never more than the smaller of the two alone, and never more than the usual size."""
    for lost, (mode, pct), w in itertools.product(
            (0, 600, 950), (("smaller", 50), ("smaller", 95), ("bigger", 105), ("bigger", 200)), (100, 80, 25)):
        lose(lost)
        weights.set_setting({"on": False}, source="dashboard", page=True)
        losing("same")
        usual = size(t)["qty"]
        losing(mode, pct)
        alone_loss = size(t)["qty"]
        losing("same")
        cap(w)
        alone_weight = size(t)["qty"]
        losing(mode, pct)
        both = size(t)["qty"]
        assert both <= min(alone_loss, alone_weight) + 1e-9 and both <= usual + 1e-9, (lost, mode, pct, w)
        weights.set_setting({"remove_cap": {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN}},
                            source="dashboard", page=True)


def test_what_cannot_be_read_takes_the_smallest_of_each(t):
    lose(600)
    for f in (weights.FILE, size_rule.FILE):
        (state.home() / f).write_text("{")
    assert left(t)[0] == pytest.approx(94 * 0.5 * 0.5)   # the floor, then smaller as shipped
    losing("bigger")
    assert left(t)[0] == pytest.approx(94 * 0.5)         # a weight nobody can read holds bigger too


def test_a_waiting_approval_is_priced_from_the_usual_size_each_time_never_twice(t):
    lose(600)
    cap(80)
    losing("smaller")
    a = t.handle_signal(sig(), {"connection": CONN, "mode": "ask"}, RISK)
    quotes = [t.approval_quote(a) for _ in range(3)]
    assert {q["qty"] for q in quotes} == {a["order"]["qty"]} == {0.062}
    assert "Strategy weight 80%" in quotes[0]["size_note"] and "Size while losing" in quotes[0]["size_note"]
    ev = t.decide(a["id"], True)
    assert ev["event"] == "opened" and ev["qty"] == pytest.approx(0.062)
    assert t.positions()[KEY]["size_note"] == ev["size_note"]


def test_an_exit_and_the_close_of_a_reversal_are_the_whole_position(t):
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["qty"] == pytest.approx(0.166)             # the usual size: both off, nothing lost
    cap(25)
    losing("smaller")
    lose(600)
    s = sig("short", stop=60_600.0, target=58_800.0)
    out = t.handle_signal(s, AUTO, RISK)
    closed = [e for e in map(json.loads, (state.home() / trader.JOURNAL).read_text().splitlines())
              if e["event"] == "closed"][-1]
    assert closed["qty"] == ev["qty"] and "size_note" not in closed       # all of it, in one close
    # the other side is a new entry like any other: 94 x 25% x 50% = 11.75 over 600
    assert out["event"] == "opened" and out["side"] == "short" and out["qty"] == pytest.approx(0.019)
    out = t.handle_signal({**sig("flat"), "id": "exit"}, AUTO, RISK)
    assert out["event"] == "closed" and out["qty"] == pytest.approx(0.019) and t.positions() == {}


def test_the_page_says_that_bigger_is_held_by_the_weights(t):
    lose(600)
    losing("bigger")
    now = lambda: size_rule.now_for(t.floors())[CONN]     # noqa: E731
    assert now()["size_pct"] == 150 and "held_by_weight" not in now()
    switch_on()
    assert now()["held_by_weight"] is True and "stays at its weight" in now()["says"]


def test_changing_one_never_changes_the_other(t, capsys):
    from dashboard import cli
    cap(80)
    losing("smaller")
    before = weights.load()["setting"], size_rule.load()["rule"]
    cli.main(["size-rule", "--step", "40:40"])
    assert weights.load()["setting"] == before[0]
    cli.main(["weights", "--floor", "40"])
    assert size_rule.load()["rule"]["steps"] == [{"from_pct": 40.0, "size_pct": 40.0}]
    capsys.readouterr()
    cli.main(["limits"])
    out = json.loads(capsys.readouterr().out)
    assert out["strategy_weights"]["on"] and out["size_while_losing"]["mode"] == "smaller"
