"""Strategy weights by real results (dashboard/weights.py): off is today's order byte for byte,
nothing moves before 20 trades, at most 10 points a day, only live trades of the version in use
count, every hard limit still binds, and only the user raises risk.

Made-up data only: a demo-exchange fake connection, a sample-trend strategy, invented trades."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from dashboard import accounts, adapters, cli, risk, signals, size_steps, state, trader, versions, weights
from dashboard.adapters import fake

DAY = weights.DAY
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 10.0, "allow_short": True}
AUTO = {"connection": "demo-exchange", "mode": "auto"}
CONN = "demo-exchange"


def _clock(monkeypatch, seconds_into_day):
    """The clock at this time of a fixed UTC day, still ticking. The weight moves at each midnight UTC,
    so how many updates lie in "2.5 days ago until now" depends on the time of day."""
    real, day = time.time, 1_800_000_000 // DAY * DAY
    shift = day + seconds_into_day - real()
    monkeypatch.setattr(time, "time", lambda: real() + shift)


@pytest.fixture
def evening(monkeypatch):
    """18:00 UTC: 2.5 days ago was 06:00, with two midnights since."""
    _clock(monkeypatch, 18 * 3600)


@pytest.fixture
def t(strat_home):
    state.set_limit("max_notional_usd", 100_000.0)
    state.set_limit("max_daily_loss_usd", 5_000.0)
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection(CONN, {"kind": "fake", "testnet": True, "leverage": 10}, {"api_key": "k", "secret": "s"})
    tr.add_connection("Account 2", {"kind": "fake", "testnet": True, "leverage": 10},
                      {"api_key": "k", "secret": "s"})
    _age(strat_home, 40 * DAY)
    live_row()
    live_row(conn="Account 2")
    return tr


def _age(home, seconds):
    p = home / trader.JOURNAL
    if p.exists():
        rows = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
        p.write_text("".join(json.dumps({**r, "at": r["at"] - seconds}) + "\n" for r in rows))


def live_row(strategy="sample-trend", symbol="BTCUSDT", conn=CONN, fp="fpA", since=None):
    since = int(since or time.time() - 40 * DAY)
    items = [d for d in state.read_json("deployments.json", [])
             if not (d["strategy"] == strategy and d["symbol"] == symbol and d.get("venue") == conn)]
    items.append({"strategy": strategy, "symbol": symbol, "mode": "live", "venue": conn, "account": None,
                  "approval": "auto", "since": since, "fingerprint": fp,
                  "versions": [{"fingerprint": fp, "from": since, "until": None, "origin": "test"}]})
    state.write_json("deployments.json", items)


def put_trades(rs, fp="fpA", conn=CONN, strategy="sample-trend", symbol="BTCUSDT", days_ago=30, account=None):
    """Closed live trades of 1R risk each (entry 100, stop 99, qty 1), one an hour."""
    acct = account or accounts.key_for(conn)
    t0 = int(time.time() - days_ago * DAY)
    lines = []
    for i, r in enumerate(rs):
        at = t0 + i * 3600
        base = {"connection": conn, "strategy": strategy, "symbol": symbol, "side": "long", "qty": 1.0,
                "entry": 100.0, "account": acct}
        lines.append({"at": at, "event": "opened", **base, "stop": 99.0, "initial_stop": 99.0,
                      **({"fingerprint": fp} if fp else {})})
        lines.append({"at": at + 1800, "event": "closed", **base, "pnl": float(r), "exit": 100.0 + r})
    with open(state.home() / trader.JOURNAL, "a") as f:
        f.write("".join(json.dumps(x) + "\n" for x in lines))


def switch_on(days_ago=10, **kw):
    """The user switches it on, on the page, ``days_ago`` days back."""
    return weights.set_setting({"on": True, **kw}, source="dashboard", page=True,
                               confirm_above=kw.get("max_pct", 100) > 100, now=time.time() - days_ago * DAY)


def sig(action="long", stop=59_400.0, target=61_200.0, fp="fpA"):
    bar_ts = (int(time.time()) - 30) * 1000
    s = signals.make("sample-trend", "0.1.0", "BTCUSDT", 60_000, "1m", bar_ts, action, 60_000.0, stop, target, "test")
    if fp:
        s["fingerprint"] = fp
    return s


def size(t, conn=CONN, fp="fpA"):
    t._refresh_config()
    return t._size(sig(fp=fp), {"connection": conn}, RISK)


def rec(order):
    """The weight's record on the order, or None when it changed nothing."""
    return next(iter(order.get(size_steps.KEY) or []), None)


BAD = [-1.0] * 25
CAP = {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN, "pct": 30}
LONG_BODY = ("return {'action': 'long', 'stop': candles[-1]['close'] * 0.98, "
             "'target': candles[-1]['close'] * 1.03}")


def _candles(n=400, start=90_000.0, tf_ms=3_600_000):
    """Recent made-up bars, so the practice run's signal is not expired."""
    import math
    base = (int(time.time() * 1000) // tf_ms - n) * tf_ms
    out, p = [], start
    for i in range(n):
        c = p + 200 * math.sin(i / 15.0) + 40
        out.append({"ts": base + i * tf_ms, "open": p, "high": max(p, c) + 5, "low": min(p, c) - 5,
                    "close": c, "volume": 1.0})
        p = c
    return out


# ---------------------------------------------------------------- the rule itself (pure)

def _own(rs, start=0.0):
    return [{"open_at": start + i * 3600, "close_at": start + i * 3600 + 1800, "r": r} for i, r in enumerate(rs)]


def test_small_samples_do_not_move():
    own = _own([-1.0] * 19)
    res = weights.replay(own, [(t["close_at"], t["r"]) for t in own], 0, 30 * DAY)
    assert res["weight"] == 1.0 and res["moves"] == []


def test_from_20_trades_it_moves_at_most_10_points_a_day_and_stops_at_the_floor():
    own = _own([-1.0] * 20)
    grp = [(t["close_at"], t["r"]) for t in own]
    assert weights.replay(own, grp, 0, 1 * DAY)["weight"] == 0.9
    assert weights.replay(own, grp, 0, 2 * DAY)["weight"] == 0.8
    assert weights.replay(own, grp, 0, 30 * DAY)["weight"] == 0.5   # the floor, never under it
    moves = weights.replay(own, grp, 0, 30 * DAY)["moves"]
    assert len(moves) == 5 and all(m["from"] - m["to"] <= 0.1 + 1e-9 for m in moves)
    assert len({m["at"] // DAY for m in moves}) == 5   # one a day at most


def test_shrinking_toward_the_group_and_the_deadband():
    # 20 trades of -0.1R against a group at 0: shrunk -0.05R, target 90%: one step, then still
    own = _own([-0.1] * 20)
    res = weights.replay(own, [(t["close_at"], t["r"]) for t in own] + [(0, 0.0)] * 200, 0, 30 * DAY)
    assert res["weight"] == 0.9 and len(res["moves"]) == 1
    # a target 4 points away never moves it (no flicker)
    tgt, shrunk = weights.target_for(20, -0.04, 0.0, 0.5, 1.0)
    assert tgt == pytest.approx(0.96) and weights.replay(_own([-0.04] * 20), [(0, 0.0)] * 200, 0, 30 * DAY)["weight"] == 1.0


def test_a_day_holding_a_trade_is_skipped():
    own = _own([-1.0] * 20) + [{"open_at": 20 * 3600, "close_at": None, "r": None}]
    res = weights.replay(own, [], 0, 10 * DAY)
    assert res["weight"] == 1.0 and res["held_days"] == 10


def test_one_big_win_is_held_to_3r():
    assert weights.clip(12.0) == 3.0 and weights.clip(-7.0) == -3.0


@pytest.mark.parametrize("rs,on_days,words", [
    ([-1.0] * 12, 10, "8 more live trades of this version"), ([-1.0] * 25, 1, "at most 10 points"),
    ([-1.0] * 25, 10, "is above -0.22R"), ([-0.13] * 100, 10, "is below -0.16R or above -0.10R"),
    ([1.0] * 25, 10, "is below -0.03R")])
def test_each_row_says_what_it_would_take_to_move(t, monkeypatch, rs, on_days, words):
    _clock(monkeypatch, 18 * 3600)
    live_row()
    put_trades(rs)
    switch_on(days_ago=on_days)
    r = weights.for_entry("sample-trend", "BTCUSDT", CONN, "fpA")
    assert words in r["needs"], r["needs"]


# ---------------------------------------------------------------- off is today's order

def test_off_is_byte_for_byte_the_order_without_the_feature(t, monkeypatch):
    put_trades(BAD)
    o = size(t)
    weights.set_setting({"on": False, "floor_pct": 40}, source="dashboard", page=True)   # a file, still off
    o2 = size(t)
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ())
    before = size(t)
    assert json.dumps(o, sort_keys=True) == json.dumps(before, sort_keys=True) == json.dumps(o2, sort_keys=True)
    assert size_steps.KEY not in o


def test_off_makes_no_extra_account_read_and_reads_no_trade_record(t, monkeypatch):
    put_trades(BAD)
    calls = []
    real = trader.Trader.account_state
    monkeypatch.setattr(trader.Trader, "account_state", lambda self, c, ad=None: calls.append(c) or real(self, c, ad=ad))
    monkeypatch.setattr(weights, "_journal_now", lambda: (_ for _ in ()).throw(AssertionError("read the record")))
    size(t)
    n_off = len(calls)
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ())
    calls.clear()
    size(t)
    assert n_off == len(calls)


def test_on_below_100_reads_no_account_either(t, monkeypatch):
    put_trades(BAD)
    switch_on()
    calls = []
    real = trader.Trader.account_state
    monkeypatch.setattr(trader.Trader, "account_state", lambda self, c, ad=None: calls.append(c) or real(self, c, ad=ad))
    o = size(t)
    with_weight = len(calls)
    calls.clear()
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ())
    size(t)
    assert rec(o)["size_pct"] == 50 and with_weight == len(calls)


# ---------------------------------------------------------------- on: the size and its sentence

@pytest.mark.usefixtures("evening")
def test_on_a_weak_strategy_risks_less_and_says_why(t):
    put_trades(BAD)
    switch_on(days_ago=2.5)   # two daily updates since: 100 -> 90 -> 80
    o = size(t)
    assert rec(o)["size_pct"] == 80 and rec(o)["risk_usd"] == 80
    assert o["qty"] == pytest.approx(80 / 600, abs=1e-3)
    assert "Strategy weight 80% (25 live trades" in rec(o)["says"] and "instead of $100.00" in rec(o)["says"]


@pytest.mark.parametrize("seconds_into_day, weight", [(DAY - 60, 0.8), (1, 0.7)])
def test_a_step_is_taken_at_midnight_utc_and_not_before(strat_home, monkeypatch, request, seconds_into_day, weight):
    """Switched on 2.5 days ago. A minute before midnight two updates lie between; a second after it
    there are three, today's own included."""
    _clock(monkeypatch, seconds_into_day)
    tr = request.getfixturevalue("t")
    put_trades(BAD)
    switch_on(days_ago=2.5)
    now = time.time()
    assert len(weights.cutoffs(now - 2.5 * DAY, now)) == round((1 - weight) / weights.STEP)
    assert rec(size(tr))["size_pct"] == weight * 100


def test_a_strategy_under_20_trades_is_untouched(t):
    put_trades([-1.0] * 19)
    switch_on()
    assert rec(size(t)) is None


def test_a_version_change_starts_again(t):
    put_trades(BAD, fp="fpA")
    switch_on()
    assert rec(size(t))["size_pct"] == 50
    live_row(fp="fpB", since=time.time() - 3600)
    assert rec(size(t, fp="fpB")) is None   # no trade of the new version: 100%


def test_trades_of_another_account_do_not_count(t):
    put_trades(BAD, account="an-earlier-account")
    switch_on()
    assert rec(size(t)) is None


def test_two_connections_are_weighted_apart(t):
    put_trades(BAD)
    switch_on()
    assert rec(size(t))["size_pct"] == 50
    assert rec(size(t, conn="Account 2")) is None


def test_paper_and_backtest_never_count(t):
    put_trades(BAD)
    with open(state.home() / "runs.jsonl", "a") as f:   # a strong backtest of the same strategy
        f.write(json.dumps({"strategy": "sample-trend", "symbols": ["BTCUSDT"], "fingerprint": "fpA",
                            "trades": [{"r": 2.0, "exit_ts": 1}] * 100}) + "\n")
    items = state.read_json("deployments.json", [])
    state.write_json("deployments.json", items + [{**items[0], "mode": "paper", "venue": None}])
    switch_on()
    assert rec(size(t))["size_pct"] == 50
    assert all(r["connection"] for r in weights.view()["rows"])   # a paper row is not a weights row


def test_under_the_venue_minimum_it_is_refused_never_rounded_up(t):
    fake.BOOK["min_qty"] = 0.1
    put_trades(BAD)
    switch_on()   # 50%: $50 / 600 = 0.083, under 0.1; the usual 0.166 places
    o = size(t)
    assert o["qty"] == 0 and rec(o)["below_minimum"]
    assert any("never rounded up" in p for p in risk.check(o, t._ctx(CONN), t.cfg))
    assert t.handle_signal(sig(), AUTO, RISK)["event"] == "rejected" and fake.BOOK["orders"] == []


# ---------------------------------------------------------------- every order path

@pytest.mark.usefixtures("evening")
def test_auto_ask_quote_and_retry_all_get_the_weight(t):
    put_trades(BAD)
    switch_on(days_ago=2.5)
    a = t.handle_signal(sig(), {"connection": CONN, "mode": "ask"}, RISK)
    assert rec(a["order"])["size_pct"] == 80
    q = t.approval_quote(a)
    assert q["qty"] == pytest.approx(0.133, abs=1e-3) and "Strategy weight 80%" in q["size_note"]
    ev = t.decide(a["id"], True)
    assert ev["event"] == "opened" and ev["qty"] == pytest.approx(0.133, abs=1e-3)
    assert "Strategy weight 80%" in ev["size_note"]
    assert t.positions()[f"{CONN}:BTCUSDT"]["size_note"] == ev["size_note"]


@pytest.mark.usefixtures("evening")
def test_the_retry_after_a_missed_fill_is_weighted_too(t):
    put_trades(BAD)
    switch_on(days_ago=2.5)
    fake.BOOK["fill_slippage_pct"] = 5.0
    calls = []
    real = trader.Trader._size

    def spy(self, *a, **k):
        o = real(self, *a, **k)
        calls.append(o)
        return o
    trader.Trader._size = spy
    try:
        t.handle_signal(sig(), AUTO, RISK)
    finally:
        trader.Trader._size = real
    assert len(calls) >= 2 and all(rec(c)["risk_usd"] == 80 for c in calls)


def test_practice_run_shows_the_weight(strategy_factory, strat_home):
    from dashboard import practice
    strategy_factory(name="sample-trend", lookback=50, body=LONG_BODY,
                     risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True})
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    tr = trader.Trader(state.load_config())
    tr.add_connection(CONN, {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    _age(strat_home, 40 * DAY)
    live_row(symbol="SAMPLEUSDT", fp=None)
    put_trades(BAD, symbol="SAMPLEUSDT", fp=None)
    switch_on()
    # the practice signal carries the strategy files' version; an unlocked row counts no trade
    res = practice.run("sample-trend", "SAMPLEUSDT", CONN, state.load_config(), tr, candles=candles)
    assert res["order"] and "size_note" not in res["order"]
    usual = res["order"]["risk_usd"]
    fp, _, _ = versions.current("sample-trend")
    live_row(symbol="SAMPLEUSDT", fp=fp)
    put_trades(BAD, symbol="SAMPLEUSDT", fp=fp)
    res = practice.run("sample-trend", "SAMPLEUSDT", CONN, state.load_config(), tr, candles=candles)
    o = res["order"]
    assert "Strategy weight 50%" in o["size_note"] and 0 < o["risk_usd"] <= usual / 2 + 0.05
    assert weights._load_state()[0]["rows"] == {}   # a practice run stores nothing


def test_exits_and_open_positions_are_untouched(t, monkeypatch):
    ev = t.handle_signal(sig(), AUTO, RISK)
    opened = dict(t.positions()[f"{CONN}:BTCUSDT"])
    put_trades(BAD)
    switch_on()
    assert t.positions()[f"{CONN}:BTCUSDT"] == opened
    monkeypatch.setattr(trader.Trader, "_strategy_weight",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("an exit reached the weight")))
    out = t.handle_signal(sig("flat"), AUTO, RISK)
    assert out["event"] == "closed" and out["qty"] == ev["qty"]


# ---------------------------------------------------------------- above 100%: every cap binds

def test_above_100_only_with_the_confirm_and_never_past_a_hard_limit(t):
    put_trades([2.0] * 25)
    with pytest.raises(ValueError, match="explicit confirm"):
        weights.set_setting({"on": True, "max_pct": 150}, source="dashboard", page=True)
    switch_on(max_pct=150)
    state.set_limit("max_risk_per_trade_usd", 130.0)
    o = size(t)   # usual min($100, $130) = $100; 150% is $150; the per-trade max holds it at $130
    assert rec(o)["size_pct"] == 150 and rec(o)["risk_usd"] == 130
    assert "held at your max risk per trade" in rec(o)["says"] and o["risk_usd"] <= 130
    assert risk.check(o, t._ctx(CONN), t.cfg) == []
    state.set_limit("max_open_risk_usd", 110.0)
    o = size(t)
    assert o["risk_usd"] <= 110 and risk.check(o, t._ctx(CONN), t.cfg) == []


def test_by_default_a_strong_strategy_stays_at_100(t):
    put_trades([2.0] * 25)
    switch_on()
    assert rec(size(t)) is None


# ---------------------------------------------------------------- who may change it

def agent(change, **kw):
    return weights.set_setting(change, source="cli", page=False, **kw)


def test_an_agent_may_switch_it_on_and_lower_things(t):
    put_trades(BAD)
    agent({"on": True})
    agent({"floor_pct": 40})
    agent({"cap": {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN, "pct": 60}})
    st = weights.status()
    assert st["on"] and st["floor_pct"] == 40 and st["caps"] == {f"sample-trend|BTCUSDT|{CONN}": 60.0}


@pytest.mark.parametrize("change", [
    {"floor_pct": 60}, {"max_pct": 120}, {"remove_cap": {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN}},
    {"cap": {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN, "pct": 90}},
])
def test_an_agent_cannot_raise_risk(t, change):
    switch_on(cap={"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN, "pct": 70})
    before = (state.home() / weights.FILE).read_text()
    with pytest.raises(ValueError, match="dashboard page"):
        agent(change, confirm_above=True)
    assert (state.home() / weights.FILE).read_text() == before


def test_an_agent_cannot_switch_off_while_a_strategy_is_under_100(t):
    put_trades(BAD)
    switch_on()
    with pytest.raises(ValueError, match="switching it off puts every strategy back"):
        agent({"on": False})
    assert weights.status()["on"] is True


def test_while_off_no_number_can_be_raised_and_stored_for_later(t):
    """Off, raise a number, switch on again. Each step is refused or harmless."""
    put_trades(BAD)
    switch_on(floor_pct=40, cap={"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN, "pct": 60})
    weights.set_setting({"on": False}, source="dashboard", page=True)
    for change in ({"floor_pct": 90}, {"max_pct": 150}, {"max_pct": 101},
                   {"remove_cap": {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN}},
                   {"cap": {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN, "pct": 100}}):
        with pytest.raises(ValueError, match="dashboard page"):
            agent(change, confirm_above=True)
    agent({"on": True})
    st = weights.status()
    assert st["floor_pct"] == 40 and st["max_pct"] == 100 and st["caps"]


def test_the_confirm_cannot_be_skipped_by_storing_above_100_while_off(t):
    weights.set_setting({"on": False, "max_pct": 150}, source="dashboard", page=True)   # stored, not in force
    with pytest.raises(ValueError, match="explicit confirm"):
        weights.set_setting({"on": True}, source="dashboard", page=True)
    with pytest.raises(ValueError, match="dashboard page"):
        agent({"on": True}, confirm_above=True)   # an agent may never store or use above 100%
    assert weights.status()["on"] is False
    weights.set_setting({"on": True}, source="dashboard", page=True, confirm_above=True)
    assert weights.status()["on"] is True
    weights.set_setting({"max_pct": 140}, source="dashboard", page=True)   # already in force: lower needs none


@pytest.mark.usefixtures("evening")
def test_switching_off_and_on_again_neither_raises_a_weight_nor_skips_a_step(t):
    put_trades(BAD)
    switch_on(days_ago=2.5)
    t.handle_signal(sig(), AUTO, RISK)   # 80% stored
    t.handle_signal(sig("flat"), AUTO, RISK)
    weights.set_setting({"on": False}, source="dashboard", page=True)
    weights.set_setting({"on": True}, source="dashboard", page=True)
    assert rec(size(t))["size_pct"] == 80   # not back at 100%
    # the next daily step comes as if it had never been switched off
    nxt = time.time() + DAY
    r = weights.for_entry("sample-trend", "BTCUSDT", CONN, "fpA", now=nxt)
    assert r["weight"] == 0.7


def test_an_unreadable_setting_refuses_agent_changes_and_never_raises_risk(t):
    put_trades(BAD)
    switch_on()
    t.handle_signal(sig(), AUTO, RISK)   # a live entry stores the 50% it reached
    (state.home() / weights.FILE).write_text("{not json")
    with pytest.raises(ValueError, match="cannot be read"):
        agent({"on": True})
    o = size(t)
    assert rec(o)["size_pct"] == 50 and rec(o)["fallback"] is True
    assert "last stored weight" in rec(o)["says"]


def test_a_setting_mended_on_the_page_starts_from_the_caps_on_record(t):
    switch_on(cap=CAP)
    (state.home() / weights.FILE).write_text("{not json")
    weights.set_setting({"on": True}, source="dashboard", page=True)
    assert weights.status()["caps"] == {f"sample-trend|BTCUSDT|{CONN}": 30.0} and weights.status()["problem"] is None


def test_a_weight_nobody_can_work_out_places_nothing(t, monkeypatch):
    switch_on()
    monkeypatch.setattr(weights, "all_rows", lambda *a, **k: (_ for _ in ()).throw(KeyError("x")))
    with pytest.raises(adapters.AdapterError, match="could not be worked out"):
        size(t)
    try:
        t.handle_signal(sig(), AUTO, RISK)
    except adapters.AdapterError:
        pass
    assert fake.BOOK["orders"] == [] and t.positions() == {}


def test_moves_that_cannot_be_stored_do_not_stop_the_entry_nor_change_its_size(t, monkeypatch):
    put_trades(BAD)
    switch_on()
    monkeypatch.setattr(weights, "_store", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and "Strategy weight 50%" in ev["size_note"]


def test_above_100_with_an_account_that_cannot_be_read_is_the_usual_size(t):
    put_trades([2.0] * 25)
    switch_on(max_pct=150)
    state.set_limit("max_risk_per_trade_usd", 1000.0)
    assert rec(size(t))["risk_usd"] == 150
    conns = state.read_json(trader.CONNECTIONS, {})
    conns[CONN].pop("baseline_equity", None)
    state.write_json(trader.CONNECTIONS, conns)
    assert rec(size(t))["risk_usd"] == 100 and rec(size(t))["changed"] is False


def test_a_torn_trade_record_means_100_or_the_last_stored_whichever_is_smaller(t):
    put_trades(BAD)
    switch_on()
    t.handle_signal(sig(), AUTO, RISK)   # a live entry: 50% stored
    t.handle_signal(sig("flat"), AUTO, RISK)
    with open(state.home() / trader.JOURNAL, "a") as f:
        f.write('{"at": 1, "event": "clo\n')
    put_trades([3.0] * 60, days_ago=1)   # would lift it, but the record cannot be trusted now
    o = size(t)
    assert rec(o)["size_pct"] == 50 and "cannot be read" in rec(o)["says"]


@pytest.mark.usefixtures("evening")
def test_a_live_entry_journals_each_move_and_a_quote_stores_nothing(t):
    put_trades(BAD)
    switch_on(days_ago=2.5)
    t.approval_quote({"signal": sig(), "connection": CONN, "strategy_risk": RISK, "order": {}})
    assert weights._load_state()[0]["rows"] == {}
    t.handle_signal(sig(), AUTO, RISK)
    moved = [e for e in trader.journal(100) if e["event"] == "weight_moved"]
    assert [m["new_pct"] for m in moved][::-1] == [90.0, 80.0] and "moved from 100% to 90%" in moved[-1]["says"]
    stored = json.loads((state.home() / weights.STATE_FILE).read_text())["rows"]
    assert stored[f"sample-trend|BTCUSDT|{CONN}"]["weight"] == 0.8


@pytest.mark.usefixtures("evening")
def test_a_setting_change_takes_over_from_where_each_row_is(t):
    put_trades(BAD)
    switch_on(days_ago=2.5)
    agent({"floor_pct": 25})   # lower: from 80%, at most 10 points a day from here
    assert rec(size(t))["size_pct"] == 80


# ---------------------------------------------------------------- the API and the command line

def test_the_route_only_tightens_without_the_page(api, strat_home):
    code, res = api("/api/weights")
    assert code == 200 and res["weights"]["on"] is False and res["rows"] == [] and res["says"]
    code, res = api("/api/weights", {"on": True, "max_pct": 150, "confirm_above": True}, page=False)
    assert code == 403 and "dashboard page" in res["error"]
    code, res = api("/api/weights", {"on": True}, page=False)
    assert code == 200 and res["weights"]["on"] is True and res["weights"]["set_by"] == "script"
    for body in ({"on": False}, {"floor_pct": 60}, {"max_pct": 150}):
        assert api("/api/weights", body, page=False)[0] == 403
    for confirm in (None, "true", 1):   # only a real true counts
        code, res = api("/api/weights", {"max_pct": 150, "confirm_above": confirm})
        assert code == 400 and "explicit confirm" in res["error"]
    code, res = api("/api/weights", {"max_pct": 150, "confirm_above": True})
    assert code == 200 and res["weights"]["chosen_by_you"] is True and res["weights"]["warning"]
    code, res = api("/api/weights", {"cap": {"strategy": "sample-trend"}})
    assert code == 400 and "names the strategy, the symbol and the connection" in res["error"]


def test_the_command_line_shows_each_row_with_what_it_needs(t, capsys):
    put_trades([-1.0] * 12)
    cli.main(["weights", "--on"])
    out = json.loads(capsys.readouterr().out)
    assert out["weights"]["on"] is True and out["saved"] is True and out["says"].startswith("On:")
    row = next(r for r in out["rows"] if r["connection"] == CONN)
    assert row["trades"] == 12 and row["weight_pct"] == 100 and "8 more live trades" in row["needs"]
    cli.main(["weights", "--cap", "60", "--strategy", "sample-trend", "--symbol", "btcusdt", "--connection", CONN])
    capsys.readouterr()
    cli.main(["weights", "--strategy", "sample-trend", "--connection", CONN])
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert len(rows) == 1 and rows[0]["weight_pct"] == 60 and rows[0]["held_by"] == "your cap"


@pytest.mark.parametrize("args,words", [
    (["--max", "150"], "dashboard page"), (["--off"], "dashboard page"), (["--on", "--off"], "not both"),
    (["--cap", "60"], "--strategy NAME"), (["--floor", "10"], "must be 25 to 100"),
    (["--cap", "nan", "--strategy", "a", "--symbol", "B", "--connection", "c"], "a cap must be 25 to 100"),
    (["--remove-cap", "--strategy", "sample-trend", "--symbol", "BTCUSDT", "--connection", CONN], "dashboard page")])
def test_a_refused_command_names_the_next_step_and_writes_nothing(t, capsys, args, words):
    switch_on(cap=CAP)
    before = (state.home() / weights.FILE).read_text()
    with pytest.raises(SystemExit):
        cli.main(["weights", *args])
    assert words in json.loads(capsys.readouterr().out)["error"]
    assert (state.home() / weights.FILE).read_text() == before


def test_the_limits_output_shows_the_setting(strat_home, capsys):
    cli.main(["limits"])
    assert json.loads(capsys.readouterr().out)["strategy_weights"]["is_default"] is True


# ---------------------------------------------------------------- tables: every branch, every caller



def _branch(name, cap):
    """Set up one branch of the weight; returns the fingerprint the entry carries."""
    fp = "fpA"
    if name == "unknown version":
        live_row(fp=None)
        put_trades(BAD, fp=None)
        fp = None
    elif name == "new account":
        put_trades(BAD, account="an-earlier-account")
    else:
        put_trades(BAD)
    switch_on(**({"cap": CAP} if cap else {}))
    weights.all_rows(save=True)   # what a live entry stores
    if name == "torn record":
        with open(state.home() / trader.JOURNAL, "a") as f:
            f.write('{"at": 1, "event": "clo\n')
        put_trades([3.0] * 60, days_ago=1)
    if name in ("setting unreadable", "setting and state unreadable"):
        (state.home() / weights.FILE).write_text("{not json")
    if name == "setting and state unreadable":
        (state.home() / weights.STATE_FILE).write_text("{not json")
    return fp


@pytest.mark.parametrize("name,plain", [("readable", 0.5), ("torn record", 0.5), ("unknown version", 1.0),
                                        ("new account", 1.0), ("setting unreadable", 0.5),
                                        ("setting and state unreadable", 0.25)])
@pytest.mark.parametrize("cap", [False, True])
def test_every_branch_while_on_ends_under_the_cap_and_the_maximum(t, name, plain, cap):
    fp = _branch(name, cap)
    r = weights.for_entry("sample-trend", "BTCUSDT", CONN, fp)
    # with nothing readable the cap is not known: the lowest floor (25%), which is under any cap
    want = min(plain, 0.30) if cap and name != "setting and state unreadable" else plain
    assert r["weight"] == pytest.approx(want) and r["weight"] <= 1.0
    if name not in ("readable", "unknown version", "new account"):
        assert r["fallback"] is True and r["says"]


@pytest.mark.parametrize("cap", [False, True])
def test_off_is_the_usual_size_with_or_without_a_cap(t, cap):
    put_trades(BAD)
    switch_on(**({"cap": CAP} if cap else {}))
    weights.set_setting({"on": False}, source="dashboard", page=True)
    assert weights.for_entry("sample-trend", "BTCUSDT", CONN, "fpA") is None
    assert rec(size(t)) is None


ROW = {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN}


@pytest.mark.parametrize("change,agent_ok", [
    ({"on": False}, False),
    ({"floor_pct": 60}, False), ({"floor_pct": 40}, True),
    ({"max_pct": 120}, False), ({"max_pct": 100}, True),
    ({"cap": {**ROW, "pct": 70}}, False), ({"cap": {**ROW, "pct": 50}}, True),
    ({"remove_cap": ROW}, False),
    ({"cap": {"strategy": "other", "symbol": "ETHUSDT", "connection": CONN, "pct": 80}}, True),
])
@pytest.mark.parametrize("caller", ["page", "agent"])
def test_who_may_change_what_while_on(t, change, agent_ok, caller):
    switch_on(cap={**ROW, "pct": 60})
    page = caller == "page"
    if page or agent_ok:
        weights.set_setting(change, source="dashboard" if page else "cli", page=page, confirm_above=page)
    else:
        with pytest.raises(ValueError, match="dashboard page"):
            weights.set_setting(change, source="cli", page=False, confirm_above=True)


@pytest.mark.parametrize("change,agent_ok", [
    ({"on": True}, True), ({"on": True, "floor_pct": 40}, True), ({"on": True, "floor_pct": 60}, False),
    ({"on": True, "max_pct": 120}, False), ({"floor_pct": 60}, False), ({"remove_cap": ROW}, False),
    ({"cap": {**ROW, "pct": 70}}, False), ({"cap": {**ROW, "pct": 50}}, True),
])
@pytest.mark.parametrize("caller", ["page", "agent"])
def test_who_may_change_what_while_off(t, change, agent_ok, caller):
    switch_on(cap={**ROW, "pct": 60})
    weights.set_setting({"on": False}, source="dashboard", page=True)
    page = caller == "page"
    if page or agent_ok:
        weights.set_setting(change, source="dashboard" if page else "cli", page=page, confirm_above=page)
    else:
        with pytest.raises(ValueError, match="dashboard page"):
            weights.set_setting(change, source="cli", page=False, confirm_above=True)


# ---------------------------------------------------------------- two at once

ROW = {"strategy": "sample-trend", "symbol": "BTCUSDT", "connection": CONN}
KEY = weights.row_key("sample-trend", "BTCUSDT", CONN)


def _while(monkeypatch, name, then):
    """``then`` runs in another thread during the first call of ``weights.<name>``: after the setting was
    read and before anything is written."""
    real, other = getattr(weights, name), []

    def slow(*a, **k):
        out = real(*a, **k)
        if not other:
            other.append(threading.Thread(target=then))
            other[0].start()
            other[0].join(0.5)
        return out
    monkeypatch.setattr(weights, name, slow)
    return other


@pytest.mark.parametrize("agent, user, want", [
    # stricter than what the agent read, looser than what the user chose in between: the user's stands
    ({"floor_pct": 40.0}, {"floor_pct": 25.0}, {"floor_pct": 25.0, "caps": {}}),
    ({"cap": {**ROW, "pct": 80}}, {"cap": {**ROW, "pct": 30}}, {"caps": {KEY: 30.0}}),
    # two that tighten different things: neither is lost
    ({"cap": {**ROW, "pct": 60}}, {"floor_pct": 25.0}, {"floor_pct": 25.0, "caps": {KEY: 60.0}})])
def test_an_agents_save_never_puts_back_what_the_user_just_tightened(t, monkeypatch, agent, user, want):
    switch_on()
    other = _while(monkeypatch, "loosening_reason",
                   lambda: weights.set_setting(user, source="dashboard", page=True))
    weights.set_setting(agent, source="agent")
    other[0].join()
    ld = weights.load()
    assert {k: ld["setting"][k] for k in want} == want and ld["set_by"] == "dashboard"
    stored = weights._load_state()[0]                   # what stands when the setting cannot be read
    assert {k: stored[k] for k in want} == want


def test_an_entry_never_stores_older_caps_over_the_ones_the_user_just_lowered(t, monkeypatch):
    switch_on()
    put_trades([-0.5] * 25)
    other = _while(monkeypatch, "compute",
                   lambda: weights.set_setting({"cap": {**ROW, "pct": 30}}, source="dashboard", page=True))
    weights.keep(t.positions().values())                 # what an entry does first
    other[0].join()
    stored = weights._load_state()[0]
    assert stored["caps"] == {KEY: 30.0} and KEY in stored["rows"]
    moves = [r for r in trader._journal_rows()[0] if r["event"] == "weight_moved" and r["connection"] == CONN]
    assert len({(r["old_pct"], r["new_pct"]) for r in moves}) == len(moves) > 0     # no move said twice


@pytest.mark.parametrize("holder", ["thread", "program"])
def test_an_entry_never_waits_for_who_holds_the_lock(t, holder):
    switch_on()
    put_trades([-0.5] * 25)
    if holder == "thread":
        held = state.exclusive(weights.FILE)
    else:                    # another program: its own open file, not this process's lock
        fcntl = pytest.importorskip("fcntl")
        held = open(state.home() / (weights.FILE + ".lock"), "a")
        fcntl.flock(held, fcntl.LOCK_EX)
    before = weights._load_state()[0]
    with ThreadPoolExecutor(1) as pool, held:
        ev = pool.submit(t.handle_signal, sig(), {"connection": CONN, "mode": "auto"}, RISK).result(timeout=5)
        assert ev["event"] == "opened" and weights._load_state()[0] == before     # weighted, and nothing stored now
    w = weights.all_rows()[KEY]["weight"]
    assert w == pytest.approx(0.5) and "50%" in ev["size_note"]
    weights.keep(())                                     # free again: the next entry stores it
    assert weights._load_state()[0]["rows"][KEY]["weight"] == w
