"""Trade size while losing (dashboard/size_rule.py): off by default and then the order is the same byte
for byte, smaller by the loss, bigger only by the user with a confirm, and every hard limit still binds.

Made-up data only: a demo-exchange fake connection, a sample-trend strategy."""
import json
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from dashboard import adapters, cli, practice, risk, signals, size_rule, size_steps, state, trader
from dashboard.adapters import fake

CONN = "demo-exchange"
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 10.0, "allow_short": True}
AUTO, ASK = {"connection": CONN, "mode": "auto"}, {"connection": CONN, "mode": "ask"}
FAKE_KEY = "sk-demo-0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d"


@pytest.fixture
def t(strat_home):
    # a total loss limit of $1000 (conftest); no cap on position size in the way
    state.set_limit("max_notional_usd", 100_000.0)
    state.set_limit("max_daily_loss_usd", 5_000.0)   # the losses below are set by hand, not traded
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection(CONN, {"kind": "fake", "testnet": True, "leverage": 10}, {"api_key": "k", "secret": "s"})
    return tr


def sig(action="long"):
    bar_ts = (int(time.time()) - 30) * 1000
    return signals.make("sample-trend", "0.1.0", "BTCUSDT", 60_000, "1m", bar_ts, action, 60_000.0,
                        59_400.0, 61_200.0, "test")


def lose(usd):
    """The account is now down ``usd`` from the balance it was added with (10,000)."""
    fake.BOOK["balance"] = 10_000 - usd


def size(t, conn=CONN):
    t._refresh_config()
    return t._size(sig(), {"connection": conn}, RISK)


def rec(order):
    """The rule's record on the order, or None when it changed nothing."""
    return next(iter(order.get(size_steps.KEY) or []), None)


def choose(mode, steps=None):
    """The user's own choice on the page."""
    return size_rule.set_rule({"mode": mode, "steps": steps}, source="dashboard", page=True, confirm_bigger=True)


def journal(home):
    return [json.loads(x) for x in (home / trader.JOURNAL).read_text().splitlines()]


# ---------------------------------------------------------------- off is today's order

def test_it_ships_off(strat_home, capsys):
    st = size_rule.status()
    assert st["mode"] == "same" and st["on"] is False and st["is_default"] is True and st["chosen_by_you"] is False
    assert st["says"].startswith("Off:")
    cli.main(["limits"])
    assert json.loads(capsys.readouterr().out)["size_while_losing"]["on"] is False
    assert not (strat_home / size_rule.FILE).exists()


@pytest.mark.parametrize("lost", [0, 400, 600, 900])
def test_off_is_byte_for_byte_the_order_without_the_rule(t, monkeypatch, lost):
    lose(lost)
    default = size(t)
    choose("same")
    chosen = size(t)
    monkeypatch.setattr(trader.Trader, "SIZE_STEPS", ())   # the engine without this feature
    before = size(t)
    text = [json.dumps(o, sort_keys=True) for o in (default, chosen, before)]
    assert text[0] == text[1] == text[2] and size_steps.KEY not in default


def test_off_reads_no_account(t, monkeypatch):
    lose(700)
    monkeypatch.setattr(trader.Trader, "account_state",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("read the account")))
    assert size(t)["qty"] > 0


# ---------------------------------------------------------------- smaller

def test_under_the_mark_the_order_is_exactly_the_usual_one(t):
    lose(400)   # 40% of the $1000 limit
    usual = size(t)
    choose("smaller")
    assert json.dumps(size(t), sort_keys=True) == json.dumps(usual, sort_keys=True)
    assert usual["qty"] == pytest.approx(0.16)   # $96 over a $600 stop distance


def test_past_the_mark_the_risk_is_halved_and_back_when_recovered(t):
    choose("smaller")
    lose(600)   # 60% used: 1% of 9,400 = $94 usual, $47 smaller
    o = size(t)
    assert o["qty"] == pytest.approx(0.078) and rec(o)["risk_usd"] == 47 and rec(o)["from_usd"] == 94
    assert rec(o)["says"] == ("Size while losing (smaller): 60% of your total loss limit is used. "
                              "This trade risks at most $47.00 instead of $94.00.")
    lose(500)   # exactly at the mark counts as reached
    assert rec(size(t))["changed"]
    lose(450)
    assert rec(size(t)) is None


def test_steps_follow_the_loss(t):
    choose("smaller", [{"from_pct": 50, "size_pct": 50}, {"from_pct": 75, "size_pct": 25}])
    lose(800)   # 1% of 9,200 = $92, a quarter is $23
    assert rec(size(t))["risk_usd"] == 23


def test_a_small_risk_is_not_rounded_before_the_order_is_sized(t):
    """$0.35 halved is $0.175. Rounded to cents first it would risk $0.18, more than the rule says."""
    state.set_limit("max_risk_per_trade_usd", 0.35)
    fake.BOOK["min_qty"] = 1e-9
    choose("smaller")
    lose(600)
    assert size(t)["qty"] * 600 == pytest.approx(0.175, abs=1e-5)


@pytest.mark.parametrize("held_by", ["notional", "leverage"])
def test_an_order_held_by_a_cap_on_its_value_is_halved_too(t, monkeypatch, held_by):
    """A 1x cap leaves $60 of the $94 risk. Half of $94 would still fill that cap and change nothing."""
    if held_by == "notional":
        state.set_limit("max_notional_usd", 6_000.0)
    else:
        monkeypatch.setitem(RISK, "max_leverage", 6_000 / 9_400)
    lose(600)
    assert size(t)["risk_usd"] == pytest.approx(60, abs=0.5)
    choose("smaller")
    o = size(t)
    assert o["risk_usd"] == pytest.approx(30, abs=0.6) and rec(o)["from_usd"] == 60
    choose("bigger")
    assert rec(size(t))["held_by"] == "your position size limits" and size(t)["risk_usd"] <= 60


def test_an_accounts_own_tighter_loss_limit_is_the_one_measured(t, monkeypatch):
    choose("smaller")
    lose(300)   # 30% of the shared $1000, 60% of this account's own $500
    assert rec(size(t)) is None
    monkeypatch.setattr(trader.accounts, "floor_for", lambda c: 500.0)
    assert rec(size(t))["used_pct"] == 60


def test_the_venue_room_counts_when_it_is_nearer(t, monkeypatch):
    monkeypatch.setattr(fake.FakeAdapter, "loss_room", lambda self: 300.0, raising=False)
    choose("smaller")
    lose(100)   # own limit: 10% used, but the venue allows only $300 more: 70% used
    assert rec(size(t))["used_pct"] == 70


def test_two_connections_are_measured_apart(t):
    choose("smaller")
    lose(600)
    t.add_connection("Account 2", {"kind": "fake", "testnet": True, "leverage": 10}, {"api_key": "k", "secret": "s"})
    assert rec(size(t))["risk_usd"] == 47 and rec(size(t, "Account 2")) is None   # nothing lost there


# ---------------------------------------------------------------- what cannot be read never raises a size

def forget_start(t):
    conns = state.read_json(trader.CONNECTIONS, {})
    conns[CONN].pop("baseline_equity", None)
    state.write_json(trader.CONNECTIONS, conns)


def test_a_loss_that_cannot_be_read_uses_the_smallest_size_and_never_the_bigger(t):
    choose("smaller", [{"from_pct": 50, "size_pct": 50}, {"from_pct": 75, "size_pct": 25}])
    forget_start(t)
    r = rec(size(t))
    assert r["risk_usd"] == 25 and "cannot be read right now" in r["says"]
    choose("bigger")
    r = rec(size(t))
    assert r["risk_usd"] == 100 and r["changed"] is False and "never the bigger one" in r["says"]


def test_the_entry_check_still_refuses_an_account_it_cannot_read(t):
    choose("smaller")
    forget_start(t)
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and fake.BOOK["orders"] == []


def test_every_entry_reads_the_account_now(t):
    """A loss since the last look counts at once: nothing kept from before is used."""
    choose("smaller")
    lose(400)
    assert rec(size(t)) is None
    lose(501)
    assert rec(size(t))["changed"]


def test_with_no_total_loss_limit_it_is_the_usual_size_and_the_check_refuses(t):
    choose("smaller")
    state.set_limit("max_total_loss_usd", None)
    lose(900)
    o = size(t)
    assert rec(o)["changed"] is False and "no total loss limit is set" in rec(o)["says"]
    assert any("no total loss limit" in p for p in risk.check(o, t._ctx(CONN), t.cfg))


@pytest.mark.parametrize("content", ["{not json", "[]", '{"mode": "sideways"}', "\x00", '{"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 500}]}'])
def test_a_damaged_file_means_smaller_not_off(t, strat_home, content):
    (strat_home / size_rule.FILE).write_text(content)
    ld = size_rule.load()
    assert ld["rule"]["mode"] == "smaller" and "cannot be read" in ld["problem"] and ld["is_default"] is False
    lose(600)
    assert rec(size(t))["risk_usd"] == 47
    with pytest.raises(ValueError, match="cannot be told from a looser one"):   # nothing to compare with: page only
        size_rule.set_rule({"mode": "smaller", "steps": [{"from_pct": 30, "size_pct": 20}]}, source="cli")
    assert choose("same")["problem"] is None


def test_a_key_in_the_venue_error_never_reaches_any_output(t, monkeypatch, strat_home, capsys):
    real = fake.FakeAdapter.balance

    def balance(self, symbol):
        if symbol == "":   # the account read the loss is measured from
            raise adapters.AdapterError(f"401 invalid api key {FAKE_KEY}")
        return real(self, symbol)
    monkeypatch.setattr(fake.FakeAdapter, "balance", balance)
    choose("smaller")
    o = size(t)
    assert rec(o)["risk_usd"] == 50 and FAKE_KEY not in json.dumps(o)
    q = t.approval_quote({"signal": sig(), "connection": CONN, "order": {"qty": 1.0}, "strategy_risk": RISK})
    assert "Size while losing" in q["size_note"] and FAKE_KEY not in json.dumps(q)
    floors = t.floors()
    monkeypatch.setattr(trader.Trader, "floors", lambda self: floors)
    cli.main(["size-rule", "--now"])
    out = capsys.readouterr().out
    assert FAKE_KEY not in out and json.loads(out)["now"][CONN]["size_pct"] == 50


# ---------------------------------------------------------------- bigger: confirm, warning, hard limits

def test_bigger_needs_the_confirm_and_warns(strat_home):
    with pytest.raises(ValueError, match="explicit confirm"):
        size_rule.set_rule({"mode": "bigger"}, source="dashboard", page=True)
    assert not (strat_home / size_rule.FILE).exists()
    assert "loss limit faster" in choose("bigger")["warning"]


def test_bigger_risks_more_only_past_its_mark(t):
    state.set_limit("max_risk_per_trade_usd", 1000.0)
    choose("bigger")
    lose(400)
    assert rec(size(t)) is None
    lose(600)
    assert rec(size(t))["risk_usd"] == 141   # $94 and half as much again


def test_bigger_never_passes_the_max_risk_per_trade(t):
    choose("bigger", [{"from_pct": 50, "size_pct": 200}])
    lose(600)   # $94 usual, twice is $188, the max is $100
    o = size(t)
    assert rec(o)["risk_usd"] == 100 and "held at your max risk per trade" in rec(o)["says"]
    assert risk.check(o, t._ctx(CONN), t.cfg) == []


def test_bigger_with_no_space_left_says_so(t):
    state.set_limit("max_risk_per_trade_usd", 90.0)
    choose("bigger")
    lose(600)
    r = rec(size(t))
    assert r["changed"] is False and r["risk_usd"] == 90 and "leaves no room for more" in r["says"]


def test_bigger_stays_inside_the_max_open_risk_and_the_room_left(t):
    state.set_limit("max_risk_per_trade_usd", 1000.0)
    state.set_limit("max_open_risk_usd", 120.0)
    choose("bigger", [{"from_pct": 50, "size_pct": 200}])
    lose(600)
    o = size(t)
    assert o["risk_usd"] <= 120 and "max open risk" in rec(o)["says"]
    assert risk.check(o, t._ctx(CONN), t.cfg) == []
    state.set_limit("max_open_risk_usd", None)
    lose(850)   # $150 left, with 20% allowed for stops that fill late: at most $125
    o = size(t)
    assert rec(o)["changed"] and o["risk_usd"] <= 125 and "room left before your loss limit" in rec(o)["says"]
    assert risk.check(o, t._ctx(CONN), t.cfg) == []


def test_every_bigger_order_the_usual_size_would_place_still_passes_the_check(t):
    """Sweep the loss: bigger never turns an order that would be placed into a refused one, and never
    risks more than the hard limits."""
    state.set_limit("max_risk_per_trade_usd", 150.0)
    fake.BOOK["min_qty"] = 1e-6
    for lost in range(0, 1000, 37):
        lose(lost)
        choose("same")
        ok = risk.check(size(t), t._ctx(CONN), t.cfg) == []
        choose("bigger", [{"from_pct": 5, "size_pct": 200}])
        o = size(t)
        assert o["risk_usd"] <= 150
        if ok:
            assert risk.check(o, t._ctx(CONN), t.cfg) == [], lost


def test_a_small_venue_room_alone_never_makes_a_trade_bigger(t, monkeypatch):
    monkeypatch.setattr(fake.FakeAdapter, "loss_room", lambda self: 400.0, raising=False)
    state.set_limit("max_risk_per_trade_usd", 1000.0)
    choose("bigger")   # nothing lost: a venue room of $400 is no reason to risk more
    assert rec(size(t)) is None


# ---------------------------------------------------------------- every order path

def test_smaller_under_the_venue_minimum_is_refused_never_rounded_up(t):
    choose("smaller")
    fake.BOOK["min_qty"] = 0.1
    lose(600)   # usual 0.156 places 0.1; smaller 0.078 places nothing
    assert any("Size while losing made this trade smaller" in p for p in risk.check(size(t), t._ctx(CONN), t.cfg))
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "rejected" and fake.BOOK["orders"] == []


def test_auto_places_the_smaller_size_and_records_why(t):
    choose("smaller")
    lose(600)
    ev = t.handle_signal(sig(), AUTO, RISK)
    assert ev["event"] == "opened" and ev["qty"] == pytest.approx(0.078) and "instead of $94.00" in ev["size_note"]
    assert t.positions()[f"{CONN}:BTCUSDT"]["size_note"] == ev["size_note"]


def test_ask_shows_the_real_size_and_sends_it(t):
    choose("smaller")
    lose(600)
    a = t.handle_signal(sig(), ASK, RISK)
    q = t.approval_quote(a)
    assert a["order"]["qty"] == q["qty"] == pytest.approx(0.078) and "Size while losing" in q["size_note"]
    ev = t.decide(a["id"], True)
    assert ev["event"] == "opened" and ev["qty"] == pytest.approx(0.078)


def test_a_try_after_a_missed_fill_is_sized_by_the_rule_too(t, monkeypatch):
    choose("smaller")
    lose(600)
    fake.BOOK["fill_slippage_pct"] = 5.0
    calls, real = [], trader.Trader._size
    monkeypatch.setattr(trader.Trader, "_size", lambda self, *a, **k: calls.append(real(self, *a, **k)) or calls[-1])
    t.handle_signal(sig(), AUTO, RISK)
    assert len(calls) >= 3 and all(rec(c)["risk_usd"] == 47 for c in calls)


def test_the_practice_run_shows_the_size_change(strategy_factory, strat_home):
    strategy_factory(name="sample-trend", lookback=50, body="return {'action': 'long', 'stop': candles[-1]['close'] "
                     "* 0.98, 'target': candles[-1]['close'] * 1.03}")
    state.set_limit("max_total_loss_usd", 100.0)
    hour, p, candles = 3_600_000, 90_000.0, []
    first = (int(time.time() * 1000) // hour - 400) * hour
    for i in range(400):
        c = p + 200 * math.sin(i / 15.0) + 40
        candles.append({"ts": first + i * hour, "open": p, "high": max(p, c) + 5, "low": min(p, c) - 5,
                        "close": c, "volume": 1.0})
        p = c
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    tr = trader.Trader(state.load_config())
    tr.add_connection(CONN, {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    fake.BOOK["balance"] = 940.0   # $60 of the $100 limit used
    run = lambda: practice.run("sample-trend", "SAMPLEUSDT", CONN, state.load_config(), tr, candles=candles)["order"]  # noqa: E731
    usual = run()
    choose("smaller")
    o = run()
    assert "size_note" not in usual and "Size while losing (smaller)" in o["size_note"]
    assert 0 < o["risk_usd"] <= usual["risk_usd"] / 2 + 0.05


def test_exits_and_open_positions_are_untouched(t):
    choose("smaller")
    ev = t.handle_signal(sig(), AUTO, RISK)
    opened = dict(t.positions()[f"{CONN}:BTCUSDT"])
    lose(700)
    assert t.positions()[f"{CONN}:BTCUSDT"] == opened and "size_note" not in opened
    out = t.handle_signal(sig("flat"), AUTO, RISK)
    assert out["event"] == "closed" and out["qty"] == ev["qty"]   # the whole position, as opened


# ---------------------------------------------------------------- who may change it

@pytest.mark.parametrize("rule,words", [
    ({"mode": "sideways"}, "mode must be one of"),
    ({"mode": "smaller", "steps": []}, "give 1 to 3 steps"),
    ({"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 50}] * 4}, "give 1 to 3 steps"),
    ({"mode": "smaller", "steps": [{"from_pct": 2, "size_pct": 50}]}, "from_pct"),
    ({"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 120}]}, "size_pct for smaller"),
    ({"mode": "smaller", "steps": [{"from_pct": float("nan"), "size_pct": 50}]}, "from_pct"),
    ({"mode": "smaller", "steps": [{"from_pct": True, "size_pct": 50}]}, "from_pct"),
    ({"mode": "bigger", "steps": [{"from_pct": 50, "size_pct": 80}]}, "size_pct for bigger"),
    ({"mode": "smaller", "steps": [{"from_pct": 60, "size_pct": 50}, {"from_pct": 40, "size_pct": 25}]}, "start later"),
    ({"mode": "smaller", "steps": [{"from_pct": 40, "size_pct": 25}, {"from_pct": 60, "size_pct": 50}]}, "may not risk more"),
])
def test_bad_rules_are_refused_in_plain_words(rule, words):
    with pytest.raises(ValueError, match=words):
        size_rule.validate(rule)


def test_your_agent_may_switch_on_smaller_and_make_it_stricter(strat_home, capsys):
    cli.main(["size-rule", "--mode", "smaller"])
    assert json.loads(capsys.readouterr().out)["size_while_losing"]["chosen_by_you"] is False
    cli.main(["size-rule", "--step", "50:50", "--step", "75:25"])
    assert len(json.loads(capsys.readouterr().out)["size_while_losing"]["steps"]) == 2
    ev = [e for e in journal(strat_home) if e["event"] == "size_rule_set"]
    assert len(ev) == 2 and ev[-1]["source"] != "dashboard" and ev[-1]["old"]["steps"] != ev[-1]["new"]["steps"]


@pytest.mark.parametrize("args", [["--mode", "same"], ["--mode", "bigger"], ["--step", "60:50"], ["--step", "50:75"]])
def test_your_agent_cannot_loosen_it(strat_home, capsys, args):
    choose("smaller")
    before = (strat_home / size_rule.FILE).read_text()
    with pytest.raises(SystemExit):
        cli.main(["size-rule", *args])
    err = json.loads(capsys.readouterr().out)["error"]
    assert "dashboard page (Connections, Your limits)" in err
    assert (strat_home / size_rule.FILE).read_text() == before


@pytest.mark.parametrize("args,words", [(["--step", "abc"], "FROM:SIZE"), (["--step", "50"], "FROM:SIZE"),
                                        (["--step", "50:50"], "add --mode smaller")])
def test_a_wrong_command_names_the_next_step(strat_home, capsys, args, words):
    with pytest.raises(SystemExit):
        cli.main(["size-rule", *args])
    assert words in json.loads(capsys.readouterr().out)["error"]


def test_from_bigger_your_agent_may_go_down(capsys):
    choose("bigger")
    cli.main(["size-rule", "--step", "50:120"])   # a smaller "bigger" risks less at every level
    assert json.loads(capsys.readouterr().out)["size_while_losing"]["steps"][0]["size_pct"] == 120
    cli.main(["size-rule", "--mode", "smaller"])
    assert json.loads(capsys.readouterr().out)["size_while_losing"]["mode"] == "smaller"


def test_the_route_only_tightens_without_the_page(api, strat_home):
    code, res = api("/api/size-rule", {"mode": "smaller"}, page=False)
    assert code == 200 and res["size_while_losing"]["set_by"] == "script"
    for body in ({"mode": "same"}, {"mode": "bigger", "confirm_bigger": True},
                 {"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 90}]}):
        code, res = api("/api/size-rule", body, page=False)
        assert code == 403 and "dashboard page" in res["error"]
    assert size_rule.load()["rule"]["mode"] == "smaller"
    for confirm in (None, False, "true", 1):   # only a real true counts
        code, res = api("/api/size-rule", {"mode": "bigger", "confirm_bigger": confirm})
        assert code == 400 and "explicit confirm" in res["error"]
    code, res = api("/api/size-rule", {"mode": "bigger", "confirm_bigger": True})
    assert code == 200 and res["size_while_losing"]["chosen_by_you"] is True
    code, res = api("/api/size-rule")
    assert code == 200 and res["size_while_losing"]["mode"] == "bigger" and res["now"] == {}
    code, res = api("/api/size-rule", {"mode": "sideways"})
    assert code == 400 and "mode must be one of" in res["error"]


def test_where_each_account_stands_asks_no_venue(t, monkeypatch):
    choose("smaller")
    lose(600)
    floors = t.floors()
    monkeypatch.setattr(trader.Trader, "adapter", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked a venue")))
    now = size_rule.now_for(floors)
    assert now[CONN]["used_pct"] == 60 and now[CONN]["size_pct"] == 50
    choose("same")
    assert size_rule.now_for(floors) == {}


# ---------------------------------------------------------------- two at once

def _while_judged(monkeypatch, mod, then):
    """``then`` runs in another thread while the first change is between its read and its write."""
    real, other = mod.loosening_reason, []

    def slow(old, new):
        why = real(old, new)
        if not other:
            other.append(threading.Thread(target=then))
            other[0].start()
            other[0].join(0.5)
        return why
    monkeypatch.setattr(mod, "loosening_reason", slow)
    return other


def test_an_agents_save_never_puts_back_a_looser_rule_than_the_user_just_chose(strat_home, monkeypatch):
    """The agent read "off" and saves smaller at 80%; the user chooses 25% in between."""
    user = [{"from_pct": 50.0, "size_pct": 25.0}]
    other = _while_judged(monkeypatch, size_rule, lambda: choose("smaller", user))
    size_rule.set_rule({"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 80}]}, source="agent")
    other[0].join()
    ld = size_rule.load()
    assert ld["rule"]["steps"] == user and ld["set_by"] == "dashboard"
    said = [r for r in journal(strat_home) if r["event"] == "size_rule_set"]
    assert [r["source"] for r in said] == ["agent", "dashboard"] and said[1]["old"] == said[0]["new"]


def test_an_entry_never_waits_for_a_change_of_the_rule(t):
    choose("smaller")
    lose(600)
    with ThreadPoolExecutor(1) as pool, state.exclusive(size_rule.FILE):
        assert pool.submit(size, t).result(timeout=5)["risk_usd"] == pytest.approx(rec(size(t))["risk_usd"], rel=0.01)
