"""Funding from the settled history of the venue a strategy trades on (dashboard/funding.py),
charged at every settlement held, and the user's own measured slippage (dashboard/slippage.py).
No network: readers are stubbed (conftest.no_funding_network) or rows are passed in."""
import json

import pytest

from dashboard import backtest, costs, funding, paper, pooled, random_entry, slippage, state
from dashboard.providers import binance_futures, hyperliquid, phoenix

HOUR = 3_600_000


def flat(n=120, tf_ms=HOUR, price=100.0):
    return [{"ts": i * tf_ms, "open": price, "high": price, "low": price, "close": price,
             "volume": 1.0} for i in range(n)]


def hourly(rate, n=200):
    """A settlement every hour from 1 h on, all at ``rate``."""
    return [(h * HOUR, rate) for h in range(1, n)]


def round_trip(strategy_factory, side, enter_bar, exit_bar, tf_ms=HOUR, extra="", name="t-strategy"):
    stop = "90.0" if side == "long" else "110.0"
    body = (f"t = candles[-1]['ts']\n    "
            f"if t == {enter_bar * tf_ms}: return {{'action': '{side}', 'stop': {stop}}}\n    "
            f"if t == {exit_bar * tf_ms}: return {{'action': 'flat'}}\n    "
            f"return {{'action': 'hold'}}")
    return strategy_factory(name=name, body=body, extra_front=extra)


# ---------------------------------------------------------------- the hand-worked example

def test_hand_worked_example(strategy_factory):
    """Signal at the close of bar 60 fills at the open of bar 61 (61 h); the flat signal at the
    close of bar 68 fills at the open of bar 69 (69 h). Held through the settlements at 62..69 h:
    8 of them. Size: 1% risk of 10,000 against a 10-point stop is 10 coins, 1,000 notional.
    8 x 0.01% x 1,000 = 0.80 paid."""
    s = round_trip(strategy_factory, "long", 60, 68)
    res = backtest.run(s, flat(), funding_events=hourly(0.0001))
    (t,) = res["trades"]
    assert t["qty"] == pytest.approx(10.0)
    assert t["funding_usd"] == pytest.approx(0.80)
    assert t["pnl"] == pytest.approx(-0.80)
    assert res["cost_usd"]["funding"] == pytest.approx(0.80)
    assert res["cost_usd"]["funding_settlements"] == 8


# ---------------------------------------------------------------- sign

def test_short_earns_and_a_negative_rate_mirrors(strategy_factory):
    s = round_trip(strategy_factory, "short", 60, 68)
    earn = backtest.run(s, flat(), funding_events=hourly(0.0001))["trades"][0]
    pay = backtest.run(s, flat(), funding_events=hourly(-0.0001))["trades"][0]
    assert earn["funding_usd"] == pytest.approx(-0.80)
    assert pay["funding_usd"] == pytest.approx(0.80)


# ---------------------------------------------------------------- period boundaries

def test_the_fill_open_is_not_paid_and_the_closing_open_is(strategy_factory):
    """Only one settlement, exactly at the entry open (61 h): not paid. Only one at the exit
    open (69 h): paid."""
    s = round_trip(strategy_factory, "long", 60, 68)
    at_entry = backtest.run(s, flat(), funding_events=[(61 * HOUR, 0.001)])["trades"][0]
    at_exit = backtest.run(s, flat(), funding_events=[(69 * HOUR, 0.001)])["trades"][0]
    after = backtest.run(s, flat(), funding_events=[(70 * HOUR, 0.001)])["trades"][0]
    assert at_entry["funding_usd"] == 0
    assert at_exit["funding_usd"] == pytest.approx(1.0)
    assert after["funding_usd"] == 0


def test_settlements_inside_a_bar_are_paid_once(strategy_factory):
    """4 h bars, hourly settlements: a trade held from the open of bar 61 to the open of bar 69
    holds 32 hours, so it pays 32 settlements, none twice."""
    tf = 4 * HOUR
    s = round_trip(strategy_factory, "long", 60, 68, tf_ms=tf, extra="timeframe: 4h\n")
    s.timeframe = "4h"
    res = backtest.run(s, flat(tf_ms=tf), funding_events=hourly(0.0001, n=600))
    assert res["cost_usd"]["funding_settlements"] == 32
    assert res["trades"][0]["funding_usd"] == pytest.approx(32 * 0.0001 * 1000)


def test_a_stop_inside_a_bar_pays_the_first_half_of_it(strategy_factory):
    """4 h bars. The low of bar 63 (252 h to 256 h) touches the stop, so it pays only the first
    half of that bar (253 h and 254 h), not 255 h."""
    tf = 4 * HOUR
    s = round_trip(strategy_factory, "long", 60, 90, tf_ms=tf)
    s.timeframe = "4h"
    bars = flat(n=120, tf_ms=tf)
    bars[63] = {**bars[63], "low": 89.0}
    ev = [(t, 0.0001) for t in range(245 * HOUR, 260 * HOUR, HOUR)]
    (t,) = backtest.run(s, bars, funding_events=ev)["trades"]
    assert t["exit_reason"] == "stop"
    # held from 244 h (open of bar 61) to 254 h (half way through bar 63): 245..254 h = 10
    assert t["funding_usd"] == pytest.approx(10 * 0.0001 * t["qty"] * 100)


# ---------------------------------------------------------------- holes, typical, look-ahead

def test_holes_take_the_last_known_rate_and_are_counted():
    rows = [(1 * HOUR, 0.001), (2 * HOUR, 0.002), (6 * HOUR, 0.003), (7 * HOUR, 0.004), (8 * HOUR, 0.005)]
    ev, counts = funding.schedule(rows, 0, 10 * HOUR, 1, 0.0001)
    assert ev == [(1 * HOUR, 0.001), (2 * HOUR, 0.002), (3 * HOUR, 0.002), (4 * HOUR, 0.002),
                  (5 * HOUR, 0.002), (6 * HOUR, 0.003), (7 * HOUR, 0.004), (8 * HOUR, 0.005),
                  (9 * HOUR, 0.005), (10 * HOUR, 0.005)]
    assert counts == {"from_history": 5, "filled": 5, "assumed": 0}


def test_before_the_history_starts_the_typical_rate_is_assumed():
    rows = [(5 * HOUR, 0.002), (6 * HOUR, 0.002)]
    ev, counts = funding.schedule(rows, 0, 6 * HOUR, 1, 0.0008)
    assert ev[:4] == [(h * HOUR, 0.0001) for h in range(1, 5)]   # 0.0008 per 8 h, a 1 h share
    assert counts == {"from_history": 2, "filled": 0, "assumed": 4}


def test_eight_hour_history_is_read_as_eight_hourly():
    rows = [(8 * HOUR * k, 0.0001) for k in range(1, 6)]
    ev, counts = funding.schedule(rows, 0, 40 * HOUR, 8, 0.0001)
    assert len(ev) == 5 and counts["filled"] == 0


def test_typical_rates_by_market():
    assert funding.typical_bps("BTCUSDT") == 1.0
    assert funding.typical_bps("MSFT") == 0.5
    assert funding.typical_bps("EURUSD") == 0.0


def test_no_rate_is_used_before_it_is_listed():
    p = funding.plan("phoenix", None, None, "SOLUSDT")
    rows = hourly(0.0001, n=20)
    info = funding.events_for(p, "SOLUSDT", 0, 19 * HOUR, now_ms=10 * HOUR + 30_000,
                              fetch={"phoenix": lambda s, a, b: rows})
    assert max(t for t, _ in info["events"]) <= 10 * HOUR - funding.PUBLISH_MARGIN_MS
    assert info["model"] == "history" and info["counts"]["from_history"] == 9


# ---------------------------------------------------------------- where the rates come from

def test_typed_wins_and_zero_stays_possible():
    assert funding.plan("phoenix", None, 3.0, "BTCUSDT")["model"] == "typed"
    z = funding.plan("phoenix", None, 0.0, "BTCUSDT")
    assert z["model"] == "none"
    info = funding.events_for(z, "BTCUSDT", 0, 10 * HOUR)
    assert info["events"] is None and "--funding-bps 0" in info["says"]


def test_each_venue_reads_its_own_history_or_names_a_proxy():
    assert funding.plan("fortell", None, None, "ETHUSDT")["history"] == "phoenix"
    assert funding.plan("binance", None, None, "ETHUSDT")["history"] == "binance"
    other = funding.plan("some-new-venue", None, None, "ETHUSDT")
    assert other["model"] == "proxy" and other["proxy"] == "binance"


def test_a_share_at_a_broker_nothing_is_known_about_pays_no_funding():
    p = funding.plan("my-broker", None, None, "MSFT")
    info = funding.events_for(p, "MSFT", 0, 8 * HOUR, now_ms=10 ** 13)
    assert info["events"] is None and "not known whether MSFT is a perpetual on my-broker" in info["says"]
    assert funding.plan("fortell", None, None, "MSFT")["model"] == "history"


def test_no_venue_with_spot_prices_charges_none_and_says_so():
    p = funding.plan(None, "yahoo", None, "MSFT")
    info = funding.events_for(p, "MSFT", 0, 10 * HOUR)
    assert info["events"] is None and "spot" in info["says"]


def test_no_venue_with_perp_prices_uses_that_perp_named_as_a_stand_in():
    p = funding.plan(None, "binance", None, "ETHUSDT")
    assert p["model"] == "proxy" and p["proxy"] == "binance"


def test_a_failed_venue_read_falls_back_to_binance_for_crypto():
    p = funding.plan("fortell", None, None, "ETHUSDT")

    def gone(*a):
        raise ValueError("Market not found")
    info = funding.events_for(p, "ETHUSDT", 0, 16 * HOUR, now_ms=10 ** 13,
                              fetch={"phoenix": gone, "binance": lambda s, a, b: [(8 * HOUR, 1e-4), (16 * HOUR, 1e-4)]})
    assert info["model"] == "proxy" and "Binance" in info["rate_source"]
    assert "not available" in info["says"]


def test_a_stock_with_no_history_gets_the_assumed_stock_rate():
    p = funding.plan("fortell", None, None, "MSFT")
    info = funding.events_for(p, "MSFT", 0, 8 * HOUR, now_ms=10 ** 13)
    assert info["model"] == "assumed" and info["counts"]["assumed"] == 8
    assert sum(v for _, v in info["events"]) == pytest.approx(0.5 / 10_000)
    assert "guess" in info["says"]


def test_reads_are_cached_and_only_the_missing_end_is_fetched():
    calls = []

    def fetch(sym, a, b):
        calls.append((a, b))
        return [(t, 1e-4) for t in range((a // HOUR + 1) * HOUR, b + 1, HOUR)]
    funding.read("phoenix", "SOL", 0, 10 * HOUR, fetch=fetch)
    funding.read("phoenix", "SOL", 0, 10 * HOUR, fetch=fetch)
    funding.read("phoenix", "SOL", 0, 20 * HOUR, fetch=fetch)
    assert calls == [(0, 10 * HOUR), (9 * HOUR, 20 * HOUR)]


# ---------------------------------------------------------------- providers

def test_phoenix_rows_are_hourly_percent_in_seconds():
    rows = phoenix.funding_rows({"rates": [{"timestamp": 1798290000, "fundingRatePercentage": "0.001166"},
                                           {"timestamp": "2026-12-26T12:00:00Z", "fundingRatePercentage": "-0.002"}]})
    assert rows[1] == (1798290000 * 1000, pytest.approx(0.00001166))
    assert rows[0] == (1798286400 * 1000, pytest.approx(-0.00002))
    with pytest.raises(ValueError):
        phoenix.funding_rows({"error": "Market not found"})


def test_binance_and_hyperliquid_settled_rows_are_as_paid():
    assert binance_futures.settled_rows([{"fundingTime": 8 * HOUR, "fundingRate": "0.0001"}]) == [(8 * HOUR, 0.0001)]
    assert hyperliquid.settled_rows([{"time": HOUR, "fundingRate": "0.0000125"}]) == [(HOUR, 0.0000125)]


# ---------------------------------------------------------------- the other engines

def test_pooled_charges_each_market_its_own_history(strategy_factory):
    s = round_trip(strategy_factory, "long", 60, 68)
    res = pooled.run_pooled(s, {"AUSDT": flat(), "BUSDT": flat()},
                            funding_by_symbol={"AUSDT": hourly(0.0001), "BUSDT": hourly(0.0002)})
    by = {t["symbol"]: t["funding_usd"] for t in res["trades"]}
    assert by["BUSDT"] == pytest.approx(2 * by["AUSDT"])
    assert res["cost_usd"]["funding"] == pytest.approx(by["AUSDT"] + by["BUSDT"], abs=0.01)


EQUAL = """
    def generate_universe(candles, params, positions):
        return {s: 0.5 for s in candles}
"""


def test_universe_legs_pay_settlements_between_opens(strategy_factory):
    """Both legs are bought at the open of bar 50 and held to the end: each pays every hourly
    settlement after that open on its own size, the long legs of a positive rate paying."""
    s = strategy_factory(name="u-two", extra=EQUAL, extra_front="universe:\n  kind: basket\n  symbols: [AAA, BBB]\n")
    c = {"AAA": flat(n=100), "BBB": flat(n=100)}
    free = backtest.run_universe(s, c)
    paid = backtest.run_universe(s, c, funding_by_symbol={"AAA": hourly(0.0001), "BBB": hourly(0.0002)})
    assert paid["funding_usd"] > 0
    assert paid["all"]["return_pct"] < free["all"]["return_pct"]
    assert paid["cost_usd"]["funding"] == pytest.approx(paid["funding_usd"], abs=0.01)


def test_random_entry_trades_pay_funding():
    candles = flat(n=200)
    trades = [{"side": "long", "entry": 100.0, "stop": 90.0, "entry_ts": 10 * HOUR, "exit_ts": 30 * HOUR,
               "pnl": 0.0, "qty": 10.0}]
    risk = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0}
    free = random_entry.baseline(trades, candles, risk, "1h", runs=5, seed=1)
    paid = random_entry.baseline(trades, candles, risk, "1h", runs=5, seed=1, funding_events=hourly(0.0001, 250))
    assert paid["random"]["return_pct"]["median"] < free["random"]["return_pct"]["median"]


# ---------------------------------------------------------------- stops slip on their own

def test_stop_slippage_is_charged_on_stops_only(strategy_factory):
    s = round_trip(strategy_factory, "long", 60, 90)
    bars = flat()
    bars[63] = {**bars[63], "low": 89.0}
    a = backtest.run(s, bars, slippage_bps=2)["trades"][0]
    b = backtest.run(s, bars, slippage_bps=2, stop_slippage_bps=20)["trades"][0]
    assert a["exit_reason"] == b["exit_reason"] == "stop"
    assert a["exit"] == pytest.approx(90 * (1 - 0.0002))
    assert b["exit"] == pytest.approx(90 * (1 - 0.002))
    on_signal = round_trip(strategy_factory, "long", 60, 68, name="t-signal")
    t = backtest.run(on_signal, flat(), slippage_bps=2, stop_slippage_bps=20)["trades"][0]
    assert t["exit_reason"] == "signal" and t["exit"] == pytest.approx(100 * (1 - 0.0002))


def test_cost_totals_add_up_to_what_the_trades_lost(strategy_factory):
    s = round_trip(strategy_factory, "long", 60, 68)
    res = backtest.run(s, flat(), fee_bps=5, slippage_bps=3, funding_events=hourly(0.0001))
    cu = res["cost_usd"]
    lost = -sum(t["pnl"] for t in res["trades"])   # flat prices: every cent lost is a cost
    assert cu["fee"] + cu["slippage"] + cu["funding"] == pytest.approx(lost, abs=0.02)
    assert cu["pct"]["funding"] == pytest.approx(cu["funding"] / 100, abs=0.001)


# ---------------------------------------------------------------- measured slippage

def _journal(rows):
    with open(state.home() / "trades.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def _opened(i, side="long", entry=100.1, expected=100.0, stop=95.0, target=115.0):
    return {"event": "opened", "connection": "acct", "strategy": "s", "symbol": "XUSDT", "side": side,
            "entry": entry, "expected_price": expected, "stop": stop, "initial_stop": stop,
            "target": target, "order_id": f"o{i}", "at": i}


def test_measured_slippage_signs_and_counts():
    rows = [_opened(1), _opened(2, side="short", entry=99.9),
            {"event": "closed", "connection": "acct", "strategy": "s", "symbol": "XUSDT", "side": "long",
             "exit": 94.9, "reason": "stop-loss hit at the exchange", "open_order_id": "o1", "at": 5},
            {"event": "closed", "connection": "acct", "strategy": "s", "symbol": "XUSDT", "side": "short",
             "exit": 80.0, "reason": "stop-loss hit at the exchange", "open_order_id": "o2", "at": 6}]
    m = slippage.measure(["acct"], rows)
    assert m["entries"]["count"] == 2 and m["entries"]["mean_bps"] == pytest.approx(10.0)
    assert m["stop_exits"]["count"] == 1 and m["stop_exits"]["mean_bps"] == pytest.approx(10.53, abs=0.01)
    assert m["left_out"] == 1    # 80 is nowhere near a 105 stop: not a stop fill


def test_measured_mean_replaces_the_default_only_from_enough_fills():
    few = slippage.measure(["acct"], [_opened(i) for i in range(slippage.ENOUGH - 1)])
    used = slippage.use(few, 2.0, "x")
    assert used["market_bps"] == 2.0 and "Fewer than" in used["says"]
    many = slippage.measure(["acct"], [_opened(i) for i in range(slippage.ENOUGH)])
    used = slippage.use(many, 2.0, "x")
    assert used["market_bps"] == pytest.approx(10.0) and used["from"] == "measured"
    assert used["stop_bps"] == used["market_bps"]   # no stop fills yet: stops like other fills


def test_charge_uses_measured_slippage_only_when_asked_and_typed_wins():
    state.write_json("connections.json", {"acct": {"kind": "fortell"}})
    _journal([_opened(i) for i in range(slippage.ENOUGH)])
    cfg = state.load_config()
    assert costs.charge(cfg, venue="fortell")["slippage_bps"] == 2.0           # paper, the card
    m = costs.charge(cfg, venue="fortell", measured=True)
    assert m["slippage_bps"] == pytest.approx(10.0)
    assert m["from"]["slippage_bps"] == "your measured fills on fortell" and "measured" in m["says"]
    typed = costs.charge(cfg, venue="fortell", measured=True, slippage_bps=1.0)
    assert typed["slippage_bps"] == 1.0


# ---------------------------------------------------------------- paper is never re-costed

def test_a_running_paper_row_is_not_recosted(strategy_factory, monkeypatch):
    from dashboard import deployments
    s = round_trip(strategy_factory, "long", 60, 68)
    deployments.send_to_paper(s.name, "TESTUSDT")
    items = deployments.load()   # a row that was already running before the full cost model
    for d in items:
        d.pop("costs_model", None)
    deployments._save(items)
    t = paper.track(s.name, "TESTUSDT", state.load_config(), candles=flat(n=300))
    assert t["costs"]["model"] == 1 and "not charged" in t["costs"]["funding"]["says"]


# ---------------------------------------------------------------- nothing private leaves

SECRET_CONN = "zz-private-desk-7731"


def test_no_connection_name_reaches_any_saved_printed_or_shared_output(strategy_factory, capsys, monkeypatch, tmp_path):
    """A connection with a distinctive name and enough recorded fills for its measured slippage to
    be used: the name, its account and its order ids appear in no output, and the shared report
    carries no fill count."""
    import sys
    from dashboard import cli
    from conftest import make_candles
    state.write_json("connections.json", {SECRET_CONN: {"kind": "fortell", "account_id": "acct-991"}})
    rows = []
    for i in range(slippage.ENOUGH + 3):
        rows.append({**_opened(i), "connection": SECRET_CONN, "account": "acct-991", "order_id": f"ord-{i}-q"})
    _journal(rows)
    p = tmp_path / "x.csv"
    p.write_text("ts,open,high,low,close,volume\n" + "\n".join(
        ",".join(str(c[k]) for k in ("ts", "open", "high", "low", "close", "volume")) for c in make_candles(300)))
    s = strategy_factory(body="return {'action': 'long', 'stop': candles[-1]['close'] * 0.97} "
                              "if len(candles) % 20 == 0 else ({'action': 'flat'} if len(candles) % 20 == 10 else {'action': 'hold'})")
    monkeypatch.setattr(sys, "argv", ["opentradingagents", "backtest", s.name, "--data", f"csv:{p}",
                                      "--venue", SECRET_CONN, "--write", "--trades"])
    cli.main()
    printed = capsys.readouterr().out
    res = json.loads(printed)
    assert res["costs"]["slippage_measured"]["from"] == "measured"     # the measurement was used
    saved = (state.home() / "runs.jsonl").read_text() if (state.home() / "runs.jsonl").exists() else ""
    saved += "".join(f.read_text() for f in state.home().rglob("runs*.jsonl"))
    written = (s.path / "backtest.json").read_text()
    journal = "".join(f.read_text() for f in state.home().glob("journal*.jsonl"))
    from dashboard import share
    report = share.render(share._run_fields(s, state.read_runs(s.name)[-1], state.load_config(), []),
                          s.name, "", "0")
    for out in (printed, saved, written, journal, report):
        for private in (SECRET_CONN, "acct-991", "ord-1-q"):
            assert private not in out
    shared = share._run_fields(s, state.read_runs(s.name)[-1], state.load_config(), [])
    assert "slippage_measured" not in shared["costs"]
    assert f"over {slippage.ENOUGH + 3}" not in json.dumps(shared) and f"over {slippage.ENOUGH + 3}" not in report
    assert "own fills" in shared["costs"]["says"]


def test_public_keeps_only_the_allowed_cost_fields():
    c = {"fee_bps": 1.0, "slippage_bps": 2.0, "connection": SECRET_CONN, "funding": {"model": "history",
         "events": [(1, 2)], "account": "a"}, "slippage_measured": {"market_bps": 3.0, "connections": [SECRET_CONN]}}
    out = costs.public(c)
    assert SECRET_CONN not in json.dumps(out) and "events" not in out["funding"] and "account" not in out["funding"]
    assert "slippage_measured" not in costs.public(c, shared=True)


# ---------------------------------------------------------------- paper rows from now on

def test_a_new_paper_row_charges_funding_and_a_running_one_does_not(strategy_factory):
    from dashboard import deployments
    s = round_trip(strategy_factory, "long", 60, 68, name="pp-new")
    row = deployments.send_to_paper(s.name, "TESTUSDT")
    assert row["costs_model"] == backtest.COSTS_MODEL
    t = paper.track(s.name, "TESTUSDT", state.load_config(), candles=flat(n=300))
    assert t["costs"]["model"] == backtest.COSTS_MODEL and t["costs"]["funding"]["model"] in ("assumed", "history", "proxy")
    # a row that was already running when this shipped: no costs_model on it
    items = deployments.load()
    for d in items:
        d.pop("costs_model", None)
    deployments._save(items)
    old = paper.track(s.name, "TESTUSDT", state.load_config(), candles=flat(n=300))
    assert old["costs"]["model"] == 1 and "not charged" in old["costs"]["funding"]["says"]


def test_stopping_and_starting_again_is_a_new_start(strategy_factory):
    from dashboard import deployments
    s = round_trip(strategy_factory, "long", 60, 68, name="pp-again")
    deployments.send_to_paper(s.name, "TESTUSDT")
    items = deployments.load()
    for d in items:
        d.pop("costs_model", None)
    deployments._save(items)
    assert "costs_model" not in deployments.send_to_paper(s.name, "TESTUSDT")   # still the same row
    deployments.discard(s.name, "TESTUSDT")
    assert deployments.send_to_paper(s.name, "TESTUSDT")["costs_model"] == backtest.COSTS_MODEL


def test_a_failed_refresh_keeps_the_cached_history():
    def ok(sym, a, b):
        return [(t, 1e-4) for t in range((a // HOUR + 1) * HOUR, b + 1, HOUR)]

    def down(sym, a, b):
        raise ValueError("rate limited")
    funding.read("phoenix", "ABC", 0, 10 * HOUR, fetch=ok)
    rows = funding.read("phoenix", "ABC", 0, 20 * HOUR, fetch=down)
    assert len(rows) == 10
    with pytest.raises(ValueError):
        funding.read("phoenix", "NEWONE", 0, 10 * HOUR, fetch=down)


def test_a_failed_read_is_not_tried_again_at_once(monkeypatch):
    calls = []

    def down(sym, a, b):
        calls.append(sym)
        raise ValueError("timed out")
    for _ in range(3):
        with pytest.raises(ValueError, match="timed out"):
            funding.read("phoenix", "ABC", 0, 10 * HOUR, fetch=down)
    assert len(calls) == 1
    monkeypatch.setattr(funding, "RETRY_S", 0.0)
    with pytest.raises(ValueError):
        funding.read("phoenix", "ABC", 0, 10 * HOUR, fetch=down)
    assert len(calls) == 2


def test_a_reply_that_makes_no_sense_and_a_broken_cache_never_stop_a_run():
    path = funding._cache_path("phoenix", "ABC")
    path.parent.mkdir(parents=True)
    path.write_text('{"rows": "?"}')

    def odd(sym, a, b):
        raise KeyError("fundingRate")
    p = funding.plan("fortell", None, None, "ABC")
    info = funding.events_for(p, "ABC", 0, 8 * HOUR, now_ms=10 ** 13, fetch={"phoenix": odd})
    assert info["model"] == "assumed" and "fundingRate" in info["errors"][0]


def test_a_full_disk_costs_a_second_read_and_never_the_run(monkeypatch):
    from pathlib import Path

    def full(self, *a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_text", full)
    rows = funding.read("phoenix", "ABC", 0, 3 * HOUR, fetch=lambda s, a, b: [(HOUR, 1e-4), (2 * HOUR, 1e-4)])
    assert len(rows) == 2


# ---------------------------------------------------------------- the engine, more cases

def test_a_universe_counts_every_settlement_of_a_bar(strategy_factory):
    """4 h bars and hourly rates: each leg pays four settlements a bar, not one."""
    s = strategy_factory(name="u-four", extra=EQUAL, extra_front="universe:\n  kind: basket\n  symbols: [AAA, BBB]\n")
    s.timeframe = "4h"
    c = {"AAA": flat(n=100, tf_ms=4 * HOUR), "BBB": flat(n=100, tf_ms=4 * HOUR)}
    res = backtest.run_universe(s, c, funding_by_symbol={"AAA": hourly(0.0001, 500), "BBB": []})
    (a,) = [t for t in res["trades"] if t["symbol"] == "AAA"]
    hours = (a["exit_ts"] - a["entry_ts"]) // HOUR + 3     # the last bar is held to just before its end
    assert res["cost_usd"]["funding_settlements"] == hours
    assert a["funding_usd"] == pytest.approx(hours * 0.0001 * a["qty"] * 100)
    assert all(t["funding_usd"] == 0 for t in res["trades"] if t["symbol"] == "BBB")


@pytest.mark.parametrize("flat_bps", [0, 10])
def test_a_held_out_part_pays_the_same_kinds_of_cost(strategy_factory, flat_bps):
    body = (f"t = candles[-1]['ts']\n    "
            f"if t in ({60 * HOUR}, {160 * HOUR}): return {{'action': 'long', 'stop': 90.0}}\n    "
            f"if t in ({68 * HOUR}, {168 * HOUR}): return {{'action': 'flat'}}\n    "
            f"return {{'action': 'hold'}}")
    s = strategy_factory(body=body)
    how = {"funding_bps": flat_bps} if flat_bps else {"funding_events": hourly(0.0001, 300)}
    free = backtest.run(s, flat(200), holdout_fraction=0.3)
    paid = backtest.run(s, flat(200), holdout_fraction=0.3, **how)
    assert free["holdout"]["return_pct"] == 0
    assert paid["holdout"]["return_pct"] < 0 and paid["funding_usd"] > 0


def test_a_flat_rate_is_paid_for_the_hours_held_across_a_hole(strategy_factory):
    s = round_trip(strategy_factory, "long", 60, 68)
    whole = flat()
    holed = [c for c in whole if not 63 * HOUR <= c["ts"] < 67 * HOUR]
    a = backtest.run(s, whole, funding_bps=10)["trades"][0]
    b = backtest.run(s, holed, funding_bps=10)["trades"][0]
    assert a["funding_usd"] == pytest.approx(b["funding_usd"]) and a["funding_usd"] == pytest.approx(1.0)


def test_zero_funding_and_no_stop_slippage_give_the_numbers_of_before(strategy_factory):
    s = round_trip(strategy_factory, "long", 60, 68)
    before = backtest.run(s, flat(), fee_bps=5, slippage_bps=2)
    z = funding.events_for(funding.plan("fortell", None, 0.0, "BTCUSDT"), "BTCUSDT", 0, 120 * HOUR)
    now = backtest.run(s, flat(), fee_bps=5, slippage_bps=2, funding_events=z["events"], stop_slippage_bps=2)
    assert now["trades"] == before["trades"] and now["all"] == before["all"]


# ---------------------------------------------------------------- slippage, more cases

def test_luck_a_testnet_an_estimate_and_a_broken_row_are_not_counted():
    better = slippage.measure(["acct"], [_opened(i, entry=99.9) for i in range(slippage.ENOUGH)])
    assert better["entries"]["mean_bps"] < 0 and slippage.use(better, 2.0, "x")["market_bps"] == 0.0
    state.write_json("connections.json", {"acct": {"kind": "fortell"}, "try": {"kind": "fortell", "testnet": True}})
    assert slippage.connections_on("fortell") == ["acct"]
    closed = {"event": "closed", "connection": "acct", "strategy": "s", "symbol": "XUSDT", "side": "long",
              "exit": 95.0, "reason": "stop-loss hit at the exchange", "open_order_id": "o1", "at": 5}
    assert slippage.measure(["acct"], [_opened(1), closed])["stop_exits"]["count"] == 1
    assert slippage.measure(["acct"], [_opened(1), {**closed, "estimated": True}])["stop_exits"]["count"] == 0
    _journal([_opened(1), {"event": "opened", "connection": "acct"}, [1], _opened(2, entry="n/a"),
              {"event": "closed", "connection": "acct"}])
    assert slippage.measure(["acct"])["entries"]["count"] == 1


# ---------------------------------------------------------------- the command, the card and a switch

def _csv(tmp_path):
    from conftest import make_candles
    p = tmp_path / "x.csv"
    p.write_text("ts,open,high,low,close,volume\n" + "\n".join(
        ",".join(str(c[k]) for k in ("ts", "open", "high", "low", "close", "volume")) for c in make_candles(300)))
    return f"csv:{p}"


FLIP = ("return {'action': 'long', 'stop': candles[-1]['close'] * 0.97} "
        "if len(candles) % 20 == 0 else ({'action': 'flat'} if len(candles) % 20 == 10 else {'action': 'hold'})")


def _backtest(capsys, monkeypatch, *argv):
    import sys
    from dashboard import cli
    monkeypatch.setattr(sys, "argv", ["opentradingagents", "backtest", *argv])
    cli.main()
    return json.loads(capsys.readouterr().out)


def test_the_command_charges_funding_says_so_and_zero_turns_it_off(strategy_factory, tmp_path, capsys, monkeypatch):
    s = strategy_factory(body=FLIP)
    src = _csv(tmp_path)
    a = _backtest(capsys, monkeypatch, s.name, "--data", src, "--venue", "fortell", "--symbol", "BTCUSDT")
    f = a["costs"]["funding"]
    assert f["model"] == "assumed" and f["assumed"] and f["says"] in a["warnings"]     # no network here
    assert a["costs"]["charged_usd"] == a["cost_usd"] and a["costs"]["model"] == backtest.COSTS_MODEL
    assert any("Over the run: fee $" in x for x in a["says"])
    z = _backtest(capsys, monkeypatch, s.name, "--data", src, "--venue", "fortell", "--symbol", "BTCUSDT",
                  "--funding-bps", "0", "--stop-slippage-bps", "0")
    assert z["cost_usd"]["funding"] == 0 and z["costs"]["funding"]["model"] == "none" and not z.get("warnings")
    assert z["costs"]["from"]["stop_slippage_bps"] == "--stop-slippage-bps" and z["costs"]["stop_slippage_bps"] == 0
    assert z["all"]["return_pct"] != a["all"]["return_pct"] or a["cost_usd"]["funding"] == 0
    saved = state.read_runs(s.name)[0]["costs"]
    assert saved["funding"]["says"] == f["says"] and "events" not in saved["funding"]


def test_a_pooled_run_names_every_source(strategy_factory, tmp_path, capsys, monkeypatch):
    s = strategy_factory(body=FLIP)
    one = _csv(tmp_path)[4:]
    for sym in ("AAAUSDT", "BBBUSDT"):
        (tmp_path / f"{sym}.csv").write_text(open(one).read())
    res = _backtest(capsys, monkeypatch, s.name, "--data", f"csv:{tmp_path}/{{symbol}}.csv", "--venue", "fortell",
                    "--symbols", "AAAUSDT,BBBUSDT", "--nearby")
    f = res["costs"]["funding"]
    assert f["model"] == "assumed" and f["counts"]["assumed"] > 0
    assert res["cost_usd"]["total"] == pytest.approx(sum(res["cost_usd"][k] for k in ("fee", "slippage", "funding")), abs=0.03)


def test_the_live_card_says_it_leaves_funding_out(strategy_factory):
    from dashboard import dashboard
    from conftest import make_candles
    s = strategy_factory(body=FLIP)
    item, _ = dashboard.evaluate(s, "BTCUSDT", make_candles(300), state.load_config(), log=False)
    assert item["costs"]["funding"]["model"] == "not charged" and item["costs"]["model"] == 1


def test_a_switched_version_starts_a_record_that_charges_every_cost():
    from dashboard import deployments
    assert deployments.paper_start(None, "ZEPHUSDT", 5) == {"since": 5, "costs_model": backtest.COSTS_MODEL}
    # a stock that trades 24/7 also starts with the cost of a stop at the US open as it is set now
    assert deployments.paper_start(None, "NVDA", 5)["open_stop_extra_r"] == 0.25


# ---------------------------------------------------------------- a test plan keeps the costs it was locked with

def test_a_plan_reads_measured_slippage_with_a_little_room_and_an_old_plan_is_not_moved():
    from dashboard import testplan
    now = testplan.cost_terms(costs.charge(state.load_config(), venue="fortell"))
    assert testplan._cost_differences(now, now) == [] and now["funding_bps"] is None
    m = {**now, "measured": True}
    assert testplan._cost_differences({**m, "slippage_bps": 2.6}, m) == []
    assert testplan._cost_differences({**m, "slippage_bps": 3.6}, m) == ["slippage bps 3.6, the plan says 2.0"]
    old = {"venue": "fortell", "fee_bps": now["fee_bps"], "slippage_bps": 2.0, "funding_bps": 0.0}   # before this
    assert testplan._cost_differences(now, old) == ["flat funding bps the venue's own, the plan says 0.0"]
    assert testplan._cost_differences({**now, "funding_bps": 0.0}, old) == []
