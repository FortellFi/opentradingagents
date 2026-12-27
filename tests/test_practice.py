"""A practice run shows the exact order the real account would place for a strategy's next
signal, and every check it goes through, and sends NOTHING. These tests prove both: that it
changes nothing (a failing fake adapter, and the home folder byte for byte), and that its
order and checks are the same engine a live entry uses, so the two cannot drift.
"""
import math

import pytest

from dashboard import markets, practice, risk, secrets, signals, state, trader
from dashboard.adapters import fake
from dashboard.adapters.fake import FakeAdapter

LONG_BODY = ("return {'action': 'long', 'stop': candles[-1]['close'] * 0.98, "
             "'target': candles[-1]['close'] * 1.03}")


def _candles(n=400, start=90_000.0, tf_ms=3_600_000):
    import time as _t
    base = (int(_t.time() * 1000) // tf_ms - n) * tf_ms   # recent bars, so a built signal is not expired
    out, p = [], start
    for i in range(n):
        o = p
        c = o + 200 * math.sin(i / 15.0) + 40
        out.append({"ts": base + i * tf_ms, "open": o, "high": max(o, c) + 5, "low": min(o, c) - 5,
                    "close": c, "volume": 1.0})
        p = c
    return out


@pytest.fixture
def strat(strategy_factory):
    """A long-only demo strategy that always wants in, so the current signal is a trade
    direction a practice run can size."""
    return strategy_factory(name="sample-trend", lookback=50, body=LONG_BODY,
                            risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True})


@pytest.fixture
def setup(strat, strat_home):
    """A trader with one fake connection, priced at the last candle's close so the signal is
    valid at the price now. Returns (trader, candles, connection name)."""
    state.set_limit("max_total_loss_usd", 1000.0)
    state.set_limit("max_risk_per_trade_usd", 100.0)
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    fake.BOOK["markets"] = {"SAMPLEUSDT": {"base": "SAMPLE", "quote": "USDT", "kind": "perp",
                                           "min_notional": 10.0, "lot": 0.001, "tick": 0.01}}
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr, candles, "demo-exchange"


def run(tr, candles, conn="demo-exchange", symbol="SAMPLEUSDT"):
    return practice.run("sample-trend", symbol, conn, state.load_config(), tr, candles=candles)


# ----------------------------------------------------------------- it is ready

def test_a_valid_signal_is_ready_and_shows_the_order(setup):
    tr, candles, conn = setup
    res = run(tr, candles)
    assert res["verdict"] == "ready", res["says"]
    o = res["order"]
    assert o["side"] == "long" and o["qty"] > 0
    assert res["if_stopped"]["loss_usd"] == o["risk_usd"]
    assert "Not tested" in res["not_tested"]
    ids = {c["id"]: c for c in res["checks"]}
    assert ids["account"]["ok"] is True and ids["kill_switch"]["ok"] is True
    assert ids["size"]["ok"] is True and ids["risk_per_trade"]["ok"] is True


# ----------------------------------------------------------------- it sends nothing

def _home_bytes(home):
    out = {}
    for p in sorted(home.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(home))] = p.read_bytes()
    return out


def test_a_practice_run_sends_nothing_and_changes_no_state(setup, strat_home):
    tr, candles, conn = setup
    before = _home_bytes(strat_home)
    res = run(tr, candles)
    assert res["verdict"] == "ready"
    # nothing at the venue: the fake exchange booked no order and holds no position
    assert fake.BOOK["orders"] == [] and fake.BOOK["positions"] == {}
    assert tr.positions() == {} and tr.approvals() == []
    # the home folder is byte-for-byte what it was (no journal row, no deployment, no baseline)
    assert _home_bytes(strat_home) == before


class _FailOnWrite(FakeAdapter):
    """A fake exchange whose every write method fails the test if it is ever reached."""
    def open(self, *a, **k): raise AssertionError("practice run reached adapter.open")
    def close(self, *a, **k): raise AssertionError("practice run reached adapter.close")
    def cleanup(self, *a, **k): raise AssertionError("practice run reached adapter.cleanup")
    def move_stop(self, *a, **k): raise AssertionError("practice run reached adapter.move_stop")


def test_the_read_only_adapter_blocks_every_write(setup, monkeypatch):
    tr, candles, conn = setup
    monkeypatch.setitem(tr._adapters, conn, _FailOnWrite(tr.connections()[conn], {}))
    res = run(tr, candles)   # would raise AssertionError if any write were attempted
    assert res["verdict"] in ("ready", "would be refused")
    ro = practice.ReadOnlyAdapter(tr._adapters[conn])
    for m in ("open", "close", "cleanup", "move_stop"):
        with pytest.raises(practice.PracticeWriteBlocked):
            getattr(ro, m)
    assert ro.price("SAMPLEUSDT") == fake.BOOK["prices"]["SAMPLEUSDT"]   # reads still work


# ----------------------------------------------------------------- it matches the engine

def test_the_practice_order_equals_what_the_engine_hands_to_open(setup):
    """Same signal, price and account: the order a practice run sizes is byte-for-byte the
    order the engine hands to open() for a real entry. They share _size, so they cannot drift."""
    tr, candles, conn = setup
    picked, _ = practice._pick_signal(__import__("dashboard.spec", fromlist=["get"]).get("sample-trend"),
                                      "SAMPLEUSDT", state.load_config(), candles)
    s = __import__("dashboard.spec", fromlist=["get"]).get("sample-trend")
    v1 = signals.make(s.name, s.version, "SAMPLEUSDT",
                      __import__("dashboard.data", fromlist=["timeframe_ms"]).timeframe_ms(s.timeframe),
                      s.timeframe, int(picked["bar_ts"]), picked["action"], float(picked["price"]),
                      picked["stop"], picked["target"], "x")
    ro = practice.ReadOnlyAdapter(tr.adapter(conn))
    practice_order = tr._size(v1, {"connection": conn}, s.risk, ad=ro)
    captured = {}
    orig = tr._open
    tr._open = lambda sig, settings, order, strategy_risk=None, cap_qty=None, timing=None: (
        captured.setdefault("order", order), {"event": "opened"})[1]
    try:
        tr.handle_signal(v1, {"connection": conn, "mode": "auto"}, s.risk)
    finally:
        tr._open = orig
    assert captured["order"] == practice_order


# ----------------------------------------------------------------- each check, failing alone

def test_kill_switch_on_refuses(setup):
    tr, candles, conn = setup
    tr.kill(True, source="user")
    res = run(tr, candles)
    assert res["verdict"] == "would be refused"
    assert {c["id"]: c["ok"] for c in res["checks"]}["kill_switch"] is False


def test_a_limit_reached_refuses_and_says_which(setup):
    tr, candles, conn = setup
    state.set_limit("max_open_positions", 1)
    tr._save_positions({f"{conn}:OTHERUSDT": {"connection": conn, "symbol": "OTHERUSDT",
                                              "side": "long", "qty": 0.01, "entry": 100.0,
                                              "stop": 99.0, "strategy": "x"}})
    res = run(tr, candles)
    assert res["verdict"] == "would be refused"
    op = {c["id"]: c for c in res["checks"]}["open_positions"]
    assert op["ok"] is False and "already open" in op["says"]


def test_short_is_refused_when_the_strategy_is_long_only(strategy_factory, strat_home):
    strategy_factory(name="sample-trend", lookback=50,
                     body="return {'action': 'short', 'stop': candles[-1]['close'] * 1.02}",
                     risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": False})
    state.set_limit("max_total_loss_usd", 1000.0)
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    res = run(tr, candles)
    assert res["verdict"] == "would be refused"
    assert res["order"] is None
    assert {c["id"]: c["ok"] for c in res["checks"]}["allow_short"] is False


def test_a_signal_past_its_stop_is_an_example_not_an_order(strategy_factory, strat_home):
    strategy_factory(name="sample-trend", lookback=50,
                     body="return {'action': 'long', 'stop': candles[-1]['close'] * 1.02, "
                          "'target': candles[-1]['close'] * 1.05}",
                     risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True})
    state.set_limit("max_total_loss_usd", 1000.0)
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    res = run(tr, candles)
    assert res["verdict"] == "would be refused"
    assert "no longer valid at the price now" in res["says"]
    assert {c["id"]: c for c in res["checks"]}["setup"]["ok"] is False
    assert res["order"] is not None   # the example order is still shown


def _v1_for(tr, conn, candles, name="sample-trend", symbol="SAMPLEUSDT"):
    s = __import__("dashboard.spec", fromlist=["get"]).get(name)
    ro = practice.ReadOnlyAdapter(tr.adapter(conn))
    picked, _ = practice._pick_signal(s, symbol, state.load_config(), candles)
    tf = __import__("dashboard.data", fromlist=["timeframe_ms"]).timeframe_ms(s.timeframe)
    v1 = signals.make(s.name, s.version, symbol, tf, s.timeframe, int(picked["bar_ts"]),
                      picked["action"], float(picked["price"]), picked["stop"], picked["target"], "x")
    return s, ro, v1


def test_too_small_fix_names_the_per_trade_limit_and_applying_it_passes(setup):
    """When the per-trade risk LIMIT is what holds the size below the venue minimum, the fix
    names that in plain words (never the raw setting name), and raising it to the suggested risk
    really does let the order through."""
    tr, candles, conn = setup
    state.set_limit("max_risk_per_trade_usd", 0.05)   # the per-trade limit now binds the size
    res = run(tr, candles)
    assert res["verdict"] == "would be refused"
    size = {c["id"]: c for c in res["checks"]}["size"]
    assert size["ok"] is False
    s, ro, v1 = _v1_for(tr, conn, candles)
    order = tr._size(v1, {"connection": conn}, s.risk, ad=ro)
    b = practice._size_binding(order, s.risk, state.load_config()["limits"])
    assert b["binding"] == "per_trade_limit"
    assert "per-trade risk limit" in b["fix"] and "max_risk_per_trade_usd" not in b["fix"]
    # apply the advice: raise the per-trade limit to the suggested risk; the order then places
    state.set_limit("max_risk_per_trade_usd", b["risk_needed_usd"])
    tr._refresh_config()
    again = tr._size(v1, {"connection": conn}, s.risk, ad=ro)
    assert again["qty"] > 0
    assert risk.check(again, tr.practice_ctx(conn, ro), state.load_config()) == []


def test_too_small_fix_names_the_strategy_risk_when_that_is_what_binds(strategy_factory, strat_home):
    """When the STRATEGY's own risk per trade is the smallest ceiling (the per-trade limit is far
    higher), the fix names the strategy's risk, not the limit -- raising the limit would change
    nothing. Applying the advice (a bigger strategy risk) places the order."""
    state.set_limit("max_total_loss_usd", 1000.0)
    state.set_limit("max_risk_per_trade_usd", 100.0)       # the limit is NOT what binds
    strategy_factory(name="small-risk", lookback=50, body=LONG_BODY,
                     risk={"risk_per_trade_pct": 0.01, "max_leverage": 5.0, "allow_short": True})
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    fake.BOOK["markets"] = {"SAMPLEUSDT": {"base": "SAMPLE", "quote": "USDT", "kind": "perp",
                                           "min_notional": 10.0, "lot": 0.001, "tick": 0.01}}
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    res = practice.run("small-risk", "SAMPLEUSDT", "demo-exchange", state.load_config(), tr, candles=candles)
    assert res["verdict"] == "would be refused"
    size = {c["id"]: c for c in res["checks"]}["size"]
    assert size["ok"] is False
    s, ro, v1 = _v1_for(tr, "demo-exchange", candles, name="small-risk")
    order = tr._size(v1, {"connection": "demo-exchange"}, s.risk, ad=ro)
    b = practice._size_binding(order, s.risk, state.load_config()["limits"])
    assert b["binding"] == "strategy_risk"
    assert "strategy's risk per trade" in b["fix"]
    assert "max_risk_per_trade_usd" not in b["fix"] and "risk_per_trade_pct" not in b["fix"]
    # apply the advice: a bigger strategy risk per trade (not the limit). The order then places.
    bigger = {**s.risk, "risk_per_trade_pct": 1.0}
    again = tr._size(v1, {"connection": "demo-exchange"}, bigger, ad=ro)
    assert again["qty"] > 0
    assert risk.check(again, tr.practice_ctx("demo-exchange", ro), state.load_config()) == []


def test_a_venue_error_never_leaks_a_key(setup, monkeypatch):
    """A venue can echo a key in its error text. Every string a practice run returns is redacted
    with that connection's stored values, so a made-up key appears nowhere in the answer."""
    import json as _json
    tr, candles, conn = setup
    KEY = "ZZTOPSECRET0000999"

    from dashboard.adapters import AdapterError

    class _KeyLeak(FakeAdapter):
        def __init__(self, c, s):
            super().__init__(c, s)
            self.secret = {"api_key": KEY, "secret": KEY + "B"}
        def price(self, symbol): raise AdapterError(f"venue 500: apiKey={KEY} rejected")
        def balance(self, symbol): raise AdapterError(f"venue 500: apiKey={KEY} rejected")
    monkeypatch.setitem(tr._adapters, conn, _KeyLeak(tr.connections()[conn], {}))
    res = run(tr, candles)
    assert res["verdict"] == "could not check"
    assert KEY not in _json.dumps(res, default=str)       # nowhere in the CLI / route JSON
    assert practice._secret_values(tr, conn) and KEY in practice._secret_values(tr, conn)


def test_clean_error_redacts_strips_and_caps():
    red = practice.clean_error("boom KEY=ABCDEFGHIJ\x00\nmore " + "x" * 400, ["ABCDEFGHIJ"])
    assert "ABCDEFGHIJ" not in red and "[hidden]" in red
    assert "\x00" not in red and "\n" not in red
    assert len(red) <= 300


def test_an_unreadable_account_is_could_not_check(setup, monkeypatch):
    tr, candles, conn = setup

    class _NoBalance(FakeAdapter):
        def balance(self, symbol):
            from dashboard.adapters import AdapterError
            raise AdapterError("the account could not be read")
    monkeypatch.setitem(tr._adapters, conn, _NoBalance(tr.connections()[conn], {}))
    res = run(tr, candles)
    assert res["verdict"] == "could not check"


# ----------------------------------------------------------------- connections

def test_no_connection_points_to_connecting_one(strat, strat_home):
    state.set_limit("max_total_loss_usd", 1000.0)
    tr = trader.Trader(state.load_config())
    res = practice.run("sample-trend", "SAMPLEUSDT", None, state.load_config(), tr, candles=_candles())
    assert res["verdict"] == "could not check"
    assert "connect" in res["next"].lower()


def test_two_connections_need_a_choice(setup):
    tr, candles, conn = setup
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    tr.add_connection("demo-eval", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    with pytest.raises(practice.PracticeUsage):
        practice.run("sample-trend", "SAMPLEUSDT", None, state.load_config(), tr, candles=candles)
    # naming one is accepted
    res = practice.run("sample-trend", "SAMPLEUSDT", "demo-eval", state.load_config(), tr, candles=candles)
    assert res["connection"] == "demo-eval"


# ----------------------------------------------------------------- no signal

def test_no_signal_runs_the_account_checks_and_invents_no_order(strategy_factory, strat_home):
    strategy_factory(name="sample-trend", lookback=50, body="return {'action': 'hold'}")
    state.set_limit("max_total_loss_usd", 1000.0)
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    res = run(tr, candles)
    assert res["verdict"] == "could not check"
    assert res["order"] is None
    assert {c["id"] for c in res["checks"]} >= {"account", "kill_switch"}


# ----------------------------------------------------------------- ranking strategy

def test_ranking_strategy_is_not_available_yet(strategy_factory, strat_home):
    strategy_factory(name="ranker", lookback=50, mode="algo",
                     extra_front="universe:\n  kind: dynamic\n  source: top\n",
                     body="return {'action': 'hold'}")
    state.set_limit("max_total_loss_usd", 1000.0)
    tr = trader.Trader(state.load_config())
    res = practice.run("ranker", "SAMPLEUSDT", None, state.load_config(), tr, candles=_candles())
    assert res["verdict"] == "could not check"
    assert "ranking" in res["says"].lower()


# ----------------------------------------------------------------- paper gate (soft)

def test_paper_not_finished_is_a_soft_warning_not_a_refusal(setup, monkeypatch):
    tr, candles, conn = setup
    monkeypatch.setattr(practice, "_paper_readiness", lambda *a, **k: {
        "ready": False, "says": "Not yet - needs 7 more days.", "days": 9, "days_need": 21,
        "trades": 6, "trades_need": 10})
    res = run(tr, candles)
    assert res["verdict"] == "ready"           # paper is soft: the order would still go through
    paper_ck = {c["id"]: c for c in res["checks"]}["paper"]
    assert paper_ck["ok"] is None and paper_ck.get("soft")
    # the row and the says name what is really missing, not "day 9 of 21"
    assert paper_ck["says"] == "Paper needs 12 more days and needs 4 more trades"
    assert "paper is not finished (needs 12 more days, needs 4 more trades)" in res["says"]
    assert "not yet known whether it makes money" in res["says"]
    # the banner leads with the same amber answer
    assert res["banner"] == {"tone": "warn", "text": "This trade would go through, but paper is not finished"}
    assert res["paper"] == {"on_paper": True, "readable": True, "ready": False, "days": 9,
                            "days_need": 21, "trades": 6, "trades_need": 10,
                            "return_pct": None, "profit_need": None,
                            "says": "Not yet - needs 7 more days."}


# ----------------------------------------------- rows come from facts, not absent refusals (1)

def test_build_checks_with_no_order_never_false_ticks():
    """With no order there is no risk.check output; a row must still come from the fact behind
    it, never from 'no matching refusal'. The kill switch is ON, so it must read as failed, the
    unmeasured loss as unknown, and the order-only rows must not appear at all."""
    cfg = {"limits": {"max_total_loss_usd": 500.0, "max_open_positions": 3,
                      "max_risk_per_trade_usd": 5.0, "max_notional_usd": 5000.0}}
    ctx = {"kill": True, "open_positions": 0, "account_loss": None, "venue_loss_room": None}
    rows = practice._build_checks(None, ctx, cfg, [], 1000.0, None, None, None, {"risk_per_trade_pct": 1.0})
    ids = {r["id"]: r for r in rows}
    assert ids["kill_switch"]["ok"] is False               # kill is ON: never a tick
    assert ids["total_loss"]["ok"] is None and ids["total_loss"]["soft"]   # loss unmeasured: unknown
    assert "risk_per_trade" not in ids                     # no order: not evaluated
    assert "pauses" not in ids and "size" not in ids and "open_positions" not in ids


def test_total_loss_unknown_does_not_force_could_not_check(setup, monkeypatch):
    """A real entry still places when the baseline is not known, so an unmeasured total loss is a
    soft warning: it must not drag a ready verdict down to could-not-check."""
    tr, candles, conn = setup
    monkeypatch.setattr(tr, "account_state",
                        lambda c, ad=None: {"equity": 1000.0, "account_loss": None, "venue_loss_room": None})
    res = run(tr, candles)
    ids = {c["id"]: c for c in res["checks"]}
    assert ids["total_loss"]["ok"] is None and ids["total_loss"]["soft"]
    assert res["verdict"] == "ready"


# --------------------------------------------------------- the verdict respects every row (2)

def test_verdict_from_rows_counts_false_and_unknown():
    ok = practice._ck("account", True, "ok")
    assert practice._verdict_from_rows([ok, practice._ck("news", False, "needed")]) == "would be refused"
    assert practice._verdict_from_rows([ok, practice._ck("paper", None, "", soft=True)]) == "ready"
    assert practice._verdict_from_rows([practice._ck("account", None, "no answer")]) == "could not check"


def test_a_failed_news_check_is_a_refusal_row(setup):
    rows = practice._build_checks(
        None, {"kill": False, "open_positions": 0, "account_loss": 0.0, "venue_loss_room": None},
        {"limits": {"max_total_loss_usd": 500.0, "max_open_positions": 3}},
        [], 1000.0, {"ok": False, "says": "record a news check"}, None, None, {})
    ids = {r["id"]: r for r in rows}
    assert ids["news"]["ok"] is False
    assert practice._verdict_from_rows(rows) == "would be refused"


# ---------------------------------------- a position already on the market (3), shared with engine

def _put_position(side, strategy="sample-trend"):
    state.write_json("positions.json", {"demo-exchange:SAMPLEUSDT": {
        "strategy": strategy, "side": side, "qty": 0.01, "connection": "demo-exchange",
        "entry": 100.0, "stop": None}})


def test_another_strategy_holding_the_market_is_refused(setup):
    tr, candles, conn = setup
    _put_position("long", strategy="other-strat")
    res = run(tr, candles)
    assert res["verdict"] == "would be refused" and res["order"] is None
    assert "already has a position from other-strat" in res["says"]
    assert {c["id"]: c for c in res["checks"]}["held"]["ok"] is False


def test_same_side_already_held_places_nothing(setup):
    tr, candles, conn = setup
    _put_position("long", strategy="sample-trend")
    res = run(tr, candles)
    assert res["verdict"] == "would be refused" and res["order"] is None
    assert "already hold" in res["says"].lower()
    assert {c["id"]: c for c in res["checks"]}["held"]["ok"] is False


def test_opposite_side_would_close_first_then_enter(setup):
    tr, candles, conn = setup
    _put_position("short", strategy="sample-trend")
    res = run(tr, candles)
    assert res["order"] is not None                     # a flip: it would close, then enter
    held = {c["id"]: c for c in res["checks"]}["held"]
    assert held["ok"] is True and "close it first" in held["says"]


def test_entry_conflict_is_shared_with_the_engine(setup):
    """The practice run uses the very method handle_signal uses, so their words cannot drift."""
    tr, candles, conn = setup
    _put_position("long", strategy="other-strat")
    kind, msg = tr.entry_conflict("demo-exchange", "SAMPLEUSDT", "sample-trend", "long")
    assert kind == "other" and "already has a position from other-strat" in msg


# --------------------------------------------------------------------- signal age (5)

def test_signal_age_uses_the_bar_close_not_now(setup):
    tr, _, conn = setup
    shift = 5 * 86_400 * 1000
    old = [{**c, "ts": c["ts"] - shift} for c in _candles()]   # same prices, five days earlier
    res = run(tr, old)
    assert res["signal"]["age"] != "just now" and "days ago" in res["signal"]["age"]
    assert res["signal"]["fresh"] is False
    # an old signal opens nothing now, so the answer never says "this trade"
    assert "nothing would be placed until the next one" in res["says"]
    assert res["banner"]["text"].startswith("A trade like this would go through")
    assert "only enters when a signal is new" in res["signal_line"]


def test_a_strategy_never_on_paper_is_not_called_unfinished(setup):
    tr, candles, conn = setup
    res = run(tr, candles)
    assert res["paper"]["on_paper"] is False
    assert res["banner"] == {"tone": "warn", "text": "This trade would go through, but it has not been on paper"}


# --------------------------------------------------------------------- costs round trip (6)

def test_costs_are_the_round_trip(setup):
    tr, candles, conn = setup
    res = run(tr, candles)
    f, o = res["fees"], res["order"]
    assert "round_trip_usd" in f and "entry_cost_usd" not in f
    bps = (f["fee_bps"] or 0) + (f["slippage_bps"] or 0)
    assert abs(f["round_trip_usd"] - round(o["notional_usd"] * bps / 10_000 * 2, 2)) < 0.01


# ------------------------------------------------- paper readiness from the deployments (7)

def test_paper_not_deployed_reads_as_not_on_paper(setup):
    tr, candles, conn = setup
    r = practice._paper_readiness("sample-trend", "SAMPLEUSDT", state.load_config())
    assert r["on_paper"] is False and r["readable"] is True
    res = run(tr, candles)
    paper_ck = {c["id"]: c for c in res["checks"]}["paper"]
    assert paper_ck["ok"] is None and paper_ck["soft"] and "Not on paper" in paper_ck["says"]


def test_paper_track_unreadable_is_told_apart_from_not_on_paper(setup, monkeypatch):
    tr, candles, conn = setup
    from dashboard import deployments, paper as paper_mod
    monkeypatch.setattr(deployments, "for_strategy", lambda *a, **k: [{"mode": "paper"}])
    monkeypatch.setattr(paper_mod, "check_ready", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("source down")))
    r = practice._paper_readiness("sample-trend", "SAMPLEUSDT", state.load_config())
    assert r["on_paper"] is True and r["readable"] is False


# ------------------------------------- an unexpected error is a finished run, not a crash (8)

def test_a_non_adapter_error_in_sizing_is_could_not_check(setup, monkeypatch):
    tr, candles, conn = setup
    monkeypatch.setattr(tr, "_size", lambda *a, **k: (_ for _ in ()).throw(KeyError("boom")))
    res = run(tr, candles)
    assert res["verdict"] == "could not check"


def test_a_write_block_is_never_swallowed(setup, monkeypatch):
    tr, candles, conn = setup
    monkeypatch.setattr(tr, "_size", lambda *a, **k: (_ for _ in ()).throw(practice.PracticeWriteBlocked("leak")))
    with pytest.raises(practice.PracticeWriteBlocked):
        run(tr, candles)


# ------------------------------------- the busy mark is freed only when the thread ends (9)

def test_run_practice_frees_busy_only_when_the_thread_ends(setup, monkeypatch):
    import threading
    import time as _t
    from dashboard import dashboard as dash
    from dashboard import practice as pr_mod
    tr, candles, conn = setup
    started, release = threading.Event(), threading.Event()

    def slow(*a, **k):
        started.set()
        release.wait(3)
        return {"verdict": "ready"}

    monkeypatch.setattr(pr_mod, "run", slow)   # _run_practice does `from . import practice`, same module
    monkeypatch.setattr(dash, "PRACTICE_TIME_LIMIT", 0.15)
    key = ("demo-exchange", "sample-trend", "SAMPLEUSDT")
    dash._practice_busy.discard(key)
    dash._practice_last.pop(key, None)
    with pytest.raises(TimeoutError):
        dash._run_practice("sample-trend", "SAMPLEUSDT", None, state.load_config(), tr)  # resolves to the one connection
    assert started.wait(1)
    assert key in dash._practice_busy          # still running: the pair stays busy, no pile-up
    release.set()
    for _ in range(40):
        if key not in dash._practice_busy:
            break
        _t.sleep(0.05)
    assert key not in dash._practice_busy       # freed when the thread actually ended


# --------------------------------- allowed reads trimmed, keys merged into account (10, 13)

def test_allowed_reads_are_only_what_the_path_calls():
    assert practice.ALLOWED_READS == frozenset(
        {"price", "balance", "free_margin", "max_notional", "round_qty", "market", "loss_room",
         "liquidation_terms"})


def test_account_and_keys_are_one_row(setup):
    tr, candles, conn = setup
    res = run(tr, candles)
    ids = {c["id"]: c for c in res["checks"]}
    assert "keys" not in ids
    assert ids["account"]["ok"] is True and "keys work for reading" in ids["account"]["says"]


# ------------------------------------- the one-line answer leads every state (round 4) --------

def test_ready_banner_is_green_only_when_paper_is_ready(setup, monkeypatch):
    tr, candles, conn = setup
    monkeypatch.setattr(practice, "_paper_readiness", lambda *a, **k: {
        "on_paper": True, "readable": True, "ready": True, "days": 34, "days_need": 30,
        "trades": 22, "trades_need": 20, "return_pct": 4.1, "profit_need": 0.0})
    res = run(tr, candles)
    assert res["verdict"] == "ready"
    assert res["banner"] == {"tone": "ok", "text": "This trade would go through"}
    assert res["signal_line"] and "signal" in res["signal_line"]


def test_banner_names_paper_is_losing_when_days_and_trades_are_met(setup, monkeypatch):
    tr, candles, conn = setup
    monkeypatch.setattr(practice, "_paper_readiness", lambda *a, **k: {
        "on_paper": True, "readable": True, "ready": False, "days": 31, "days_need": 30,
        "trades": 24, "trades_need": 20, "return_pct": -0.4, "profit_need": 0.0})
    res = run(tr, candles)
    assert res["verdict"] == "ready"
    assert res["banner"]["tone"] == "warn"
    assert res["banner"]["text"] == "This trade would go through, but paper is losing"
    paper_ck = {c["id"]: c for c in res["checks"]}["paper"]
    assert paper_ck["says"] == "Paper is down 0.4%, needs 0% or better"


def _run_body(strategy_factory, name, body, risk=None):
    """A trader on one fake connection with a made-up strategy, and its practice result."""
    state.set_limit("max_total_loss_usd", 1000.0)
    state.set_limit("max_risk_per_trade_usd", 100.0)
    r = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
    r.update(risk or {})
    strategy_factory(name=name, lookback=50, body=body, risk=r)
    candles = _candles()
    fake.reset(balance=1000.0, prices={"SAMPLEUSDT": candles[-1]["close"]})
    fake.BOOK["markets"] = {"SAMPLEUSDT": {"base": "SAMPLE", "quote": "USDT", "kind": "perp",
                                           "min_notional": 10.0, "lot": 0.001, "tick": 0.01}}
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo-exchange", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return practice.run(name, "SAMPLEUSDT", "demo-exchange", state.load_config(), tr, candles=candles)


def test_nosignal_banner_is_grey_and_has_no_signal_line(strategy_factory, strat_home):
    res = _run_body(strategy_factory, "banner-hold", "return {'action': 'hold'}")
    assert res["verdict"] == "could not check"
    assert res["banner"] == {"tone": "muted", "text": "No signal yet, so there is no order to check"}
    assert res["signal_line"] is None


def test_refused_banner_is_amber(strategy_factory, strat_home):
    body = "return {'action': 'short', 'stop': candles[-1]['close'] * 1.02}"
    res = _run_body(strategy_factory, "banner-short", body, risk={"allow_short": False})
    assert res["verdict"] == "would be refused"
    assert res["banner"] == {"tone": "warn", "text": "This trade would be refused"}


def test_money_in_the_risk_row_is_two_decimals(setup):
    tr, candles, conn = setup
    res = run(tr, candles)
    rpt = {c["id"]: c for c in res["checks"]}.get("risk_per_trade")
    assert rpt and "of $100.00 a trade)" in rpt["says"] and "of $100.0 " not in rpt["says"]
