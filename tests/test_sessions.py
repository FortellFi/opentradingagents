"""Market hours of stocks that trade around the clock: the hours themselves, the ATR that leaves
closed candles out, the cost of a stop at the US open, and the line beside an open trade."""
import datetime as dt
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import (backtest, dashboard, data, indicators, inputs, paper, pooled, random_entry, sessions, spec,
                       state)
from dashboard.providers import hyperliquid, phoenix

H = 3_600_000
UTC = dt.timezone.utc


def ms(text):
    return int(dt.datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp() * 1000)


def et(text):
    return sessions._utc_ms("America/New_York", dt.datetime.fromisoformat(text))


US = sessions.for_market("phoenix", "NVDA")


# ---------------------------------------------------------------- the hours

#: Every date Phoenix's own us_equities_extended calendar lists apart (read 2026-12-27), as the ET
#: hours with outside prices on that date.
PHOENIX_DATES = {
    "2026-06-18": [(0, 20)], "2026-06-19": [], "2026-07-02": [(0, 20)], "2026-07-03": [], "2026-09-06": [],
    "2026-09-07": [(20, 24)], "2026-11-25": [(0, 20)], "2026-11-26": [(20, 24)], "2026-11-27": [(0, 13)],
    "2026-12-24": [(0, 13)], "2026-12-25": [],
    # and its weekly hours, on plain dates
    "2026-10-17": [], "2026-10-18": [(20, 24)], "2026-10-19": [(0, 24)], "2026-10-23": [(0, 20)],
}


@pytest.mark.parametrize("day,open_", sorted(PHOENIX_DATES.items()))
def test_the_one_rule_gives_every_date_phoenix_lists(day, open_):
    for h in range(24):
        a = et(f"{day}T{h:02d}:00")
        assert US.open_share(a, a + H) == (1.0 if any(lo <= h < hi for lo, hi in open_) else 0.0), h


def test_daylight_saving_moves_the_open_in_utc():
    assert US.day(dt.date(2026, 10, 30))[1] == ms("2026-10-30T13:30")   # summer time
    assert US.day(dt.date(2026, 11, 2))[1] == ms("2026-11-02T14:30")    # winter time, the Monday after
    # the weekend of the switch is an hour longer, and all of it is closed
    assert US.open_share(ms("2026-10-31T00:00"), ms("2026-11-02T01:00")) == 0.0


def test_a_computer_without_zone_data_gives_the_same_us_hours(monkeypatch):
    days = [dt.date(y, 1, 2) + dt.timedelta(days=i) for y in range(2025, 2030) for i in range(363)]
    want = [US.day(d) for d in days]
    monkeypatch.setitem(__import__("sys").modules, "zoneinfo", None)   # its import now fails
    cal = sessions.Calendar(sessions.us_stocks(("20:00", "20:00")))
    assert [cal.day(d) for d in days] == want
    with pytest.raises(ImportError):                                   # another zone is refused, not guessed
        sessions.Calendar({"id": "demo", "timezone": "Asia/Tokyo", "cash": ["09:00", "15:30"]})


def test_every_listed_holiday_is_a_weekday_and_no_early_close_is_a_holiday():
    d = json.loads(sessions.US_FILE.read_text())
    assert all(dt.date.fromisoformat(x).weekday() < 5 for x in [*d["holidays"], *d["early_close"]])
    assert not set(d["holidays"]) & set(d["early_close"])
    for y in range(2025, 2030):   # ten a year; New Year's Day 2028 is a Saturday, 2025 had one more
        assert sum(k.startswith(str(y)) for k in d["holidays"]) == {2025: 11, 2028: 9}.get(y, 10)


@pytest.mark.parametrize("source,symbol,has", [
    ("phoenix", "MSFT", True), ("fortell", "SPY", True), ("tradexyz", "AAPL", True), ("tradexyz", "xyz:AAPL", True),
    ("phoenix", "BTC", False), ("phoenix", "BTCUSDT", False), ("phoenix", "HYPE", False), ("phoenix", "GOLD", False),
    ("phoenix", "EURUSD", False), ("tradexyz", "SP500", False), ("tradexyz", "GOLD", False),
    ("hyperliquid", "AAPL", False), ("binance", "BTCUSDT", False), ("yahoo", "AAPL", False),
    ("csv:x.csv", "AAPL", False), ("nope", "AAPL", False), (None, "AAPL", False)])
def test_only_a_market_whose_source_knows_its_hours_has_a_calendar(source, symbol, has):
    assert (sessions.for_market(source, symbol) is not None) == has


def test_trade_xyz_markets_keep_their_own_start_of_outside_prices():
    day = dt.date(2026, 10, 20)
    start = lambda s: sessions.Calendar(hyperliquid.calendar(s, "xyz")).day(day)[0]   # noqa: E731
    assert start("NVDA") == et("2026-10-19T20:05")
    assert start("SOXL") == et("2026-10-19T21:15")
    assert start("KRE") == et("2026-10-20T04:00")


def test_a_source_of_your_own_can_state_its_hours():
    d = state.home() / "data"
    d.mkdir(parents=True, exist_ok=True)
    (d / "demo-exchange.py").write_text(
        "def candles(symbol, timeframe, bars):\n    return []\n"
        "def calendar(symbol):\n"
        "    if symbol == 'ZEPH':\n"
        "        return {'id': 'demo', 'name': 'Demo market', 'timezone': 'Asia/Tokyo', 'cash': ['09:00', '15:30']}\n"
        "    if symbol == 'NODE':\n        return {'id': 'broken'}\n")
    cal = sessions.for_market("demo-exchange", "ZEPH")
    assert cal.day(dt.date(2026, 10, 20))[1] == ms("2026-10-20T00:00")
    assert cal.open_share(ms("2026-10-20T00:00"), ms("2026-10-20T01:00")) == 1.0
    assert cal.open_share(ms("2026-10-20T07:00"), ms("2026-10-20T08:00")) == 0.0
    assert sessions.for_market("demo-exchange", "NODE") is None      # unusable hours are no hours
    assert sessions.for_market("demo-exchange", "ORBT") is None


def test_a_stock_phoenix_lists_later_is_learned_once_a_day(monkeypatch):
    asked = []

    def answer(url):
        asked.append(url)
        return [{"symbol": "ZEPH", "metadata": {"calendar": {"id": "us_equities_extended"}}},
                {"symbol": "NODE", "metadata": {"calendar": None}}, {"symbol": "BTC", "metadata": {}}]
    monkeypatch.setattr(phoenix, "_fetch", answer)
    phoenix.learn_stocks("BTCUSDT")
    phoenix.learn_stocks("MSFT")
    assert not asked                      # a known kind of market asks nothing
    assert phoenix.calendar("ZEPH") is None
    phoenix.learn_stocks("ZEPH")
    phoenix.learn_stocks("NODE")          # answered today already
    assert len(asked) == 1 and phoenix.calendar("ZEPH") and phoenix.calendar("NODE") is None


# ---------------------------------------------------------------- the ATR

def candles(n, t0, tf=4 * H, wide=1.0):
    out, px = [], 100.0
    for i in range(n):
        ts = t0 + i * tf
        size = wide * (1.0 + (i % 5) / 5) if US.open_share(ts, ts + tf) >= 0.5 else 0.05
        new = px + (size / 2 if i % 2 else -size / 2)
        out.append({"ts": ts, "open": px, "high": max(px, new) + size / 4, "low": min(px, new) - size / 4,
                    "close": new, "volume": 1.0})
        px = new
    return out


def with_hours(source, symbol, c, tf="4h"):
    class S:
        name, timeframe, inputs = "sample-trend", tf, ["market_open"]
    return inputs.attach(S, source, symbol, c)


T0 = ms("2026-10-01T00:00")


def test_a_weekend_no_longer_shrinks_the_atr():
    c, rep = with_hours("phoenix", "NVDA", candles(200, T0))
    plain, active = indicators.atr(c), indicators.atr_active(c)
    monday = next(i for i, x in enumerate(c) if x["ts"] == ms("2026-10-19T00:00")) - 1   # Sunday's last candle
    friday = next(i for i, x in enumerate(c) if x["ts"] == ms("2026-10-16T20:00"))
    assert plain[monday] < 0.6 * plain[friday]
    assert active[monday] == active[friday]          # it stays what it was at the last open candle
    assert rep["market_open"]["closed_bars"] == sum(x["market_open"] < 0.5 for x in c) > 0


def test_the_reopening_jump_counts_once_and_in_full():
    c, _ = with_hours("phoenix", "NVDA", candles(200, T0))
    i = next(i for i, x in enumerate(c) if x["ts"] == ms("2026-10-19T00:00"))
    before = indicators.atr_active(c)[i - 1]
    c[i] = {**c[i], "open": 110.0, "high": 111.0, "low": 109.0, "close": 110.0}
    tr = 111.0 - c[i - 1]["close"]                   # from Sunday's last price, not Friday's
    assert indicators.atr_active(c)[i] == pytest.approx((before * 13 + tr) / 14)


@pytest.mark.parametrize("source,symbol", [("binance", "BTCUSDT"), ("phoenix", "BTC"), ("phoenix", "GOLD"),
                                           ("yahoo", "AAPL"), ("hyperliquid", "AAPL")])
def test_a_market_with_no_hours_gets_the_very_same_atr(source, symbol):
    raw = candles(200, T0)
    c, rep = with_hours(source, symbol, raw)
    assert {x["market_open"] for x in c} == {1.0}
    assert indicators.atr_active(c) == indicators.atr(raw) == indicators.atr_active(raw)
    assert "every candle counts as open" in rep["market_open"]["says"]


def test_no_candle_sees_a_later_one():
    c, _ = with_hours("phoenix", "NVDA", candles(200, T0))
    full = indicators.atr_active(c)
    for n in range(20, 200, 7):
        cut, _ = with_hours("phoenix", "NVDA", candles(200, T0)[:n])
        assert indicators.atr_active(cut) == full[:n]


def test_the_atr_waits_for_enough_open_candles():
    c, _ = with_hours("phoenix", "NVDA", candles(40, ms("2026-10-17T04:00")))   # starts in a weekend
    got = indicators.atr_active(c)
    first = next(i for i, v in enumerate(got) if v is not None)
    assert sum(x["market_open"] >= 0.5 for x in c[1:first + 1]) == 14


@pytest.fixture
def strat(tmp_path, monkeypatch):
    def make(code, name="sample-trend", timeframe="1h", market="TESTUSDT", front=""):
        folder = tmp_path / "strategies" / name
        folder.mkdir(parents=True)
        (folder / "strategy.md").write_text(f"---\nname: {name}\nmarkets: [{market}]\ntimeframe: {timeframe}\n"
                                            f"lookback: 50\n{front}---\n\nA throwaway strategy for the tests.\n")
        (folder / "signal.py").write_text(code)
        monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
        return spec.load_strategy(folder)
    return make


ACTIVE = '''
from dashboard.indicators import atr_active
def generate(candles, params, position):
    a = atr_active(candles, 14)[-1]
    if a is None or position != "flat":
        return {"action": "hold"}
    return {"action": "long", "stop": candles[-1]["close"] - 2 * a, "target": None, "reason": "x"}
'''


def test_a_strategy_that_forgets_the_input_is_told(strat):
    s = strat(ACTIVE)
    assert any("market_open" in w for w in s.warnings)
    s = strat(ACTIVE, "sample-hours", front="inputs: [market_open]\n")
    assert not s.warnings


def test_the_input_never_holds_a_trade_back_and_needs_no_source(strat):
    s = strat(ACTIVE, "sample-hours", "4h", front="inputs: [market_open]\n")
    for src in ("phoenix", "binance", "csv:x.csv"):
        inputs.require(s, src)
        c, _ = inputs.attach(s, src, "NVDA", candles(120, T0))
        assert s.generate(c)["action"] == "long"


# ---------------------------------------------------------------- a stop at the US open

FLAT = (100, 100.5, 99.5, 100)


def bars(rows, last_ts, step=H):
    t0 = last_ts - (len(rows) - 1) * step
    return [{"ts": t0 + i * step, "open": o, "high": h, "low": l, "close": c, "volume": 1}
            for i, (o, h, l, c) in enumerate(rows)]


class Script:
    def __init__(self, plan, tf="1h", exits=None):
        self.plan, self.name, self.version, self.params = plan, "sample-trend", "0", {}
        self.timeframe, self.lookback, self.is_universe, self.inputs = tf, 50, False, []
        self.exits = exits
        self.risk = {"risk_per_trade_pct": 1.0, "max_leverage": 100.0, "allow_short": True}

    def generate(self, w, position="flat", params=None):
        return self.plan.get(w[-1]["ts"]) or {"action": "hold", "stop": None, "target": None, "reason": ""}


OPEN_BAR = ms("2026-11-10T14:00")       # 09:00 to 10:00 in New York: the open is inside it


def stopped(last, side="long", at=OPEN_BAR, rule="cfg", source="phoenix", symbol="NVDA", exits=None, **kw):
    """A trade opened four candles before ``at`` with its stop 2 away, and ``last`` as the candle at ``at``."""
    c = bars([FLAT] * 60 + [last] + [FLAT], at + H)
    stop = 98.0 if side == "long" else 102.0
    s = Script({c[55]["ts"]: {"action": side, "stop": stop, "target": None, "reason": ""}}, exits=exits)
    if rule == "cfg":
        rule = sessions.open_stop(state.load_config(), source, symbol, "1h")
    return backtest.run(s, c, open_stop=rule, oos_fraction=0.0, wf_blocks=0, **kw)


DEEP = (100, 100.5, 95.0, 96.0)


def test_a_stop_hit_at_the_us_open_loses_a_quarter_r_more():
    r = stopped(DEEP)
    t = r["trades"][0]
    assert t["exit"] == 97.5 and t["r"] == pytest.approx(-1.25) and t["exit_reason"] == "stop"
    o = r["costs"]["open_stop"]
    assert (o["extra_r"], o["stops"], o["market"]) == (0.25, 1, "US market")
    assert o["usd"] == pytest.approx(25.0) == t["open_stop_usd"]
    assert r["equity_curve"][-1][1] == pytest.approx(10_000 - 125)     # and the account paid it


def test_a_short_pays_it_the_other_way():
    r = stopped((100, 105.0, 99.5, 104.0), side="short")
    assert r["trades"][0]["exit"] == 102.5 and r["trades"][0]["r"] == pytest.approx(-1.25)


def test_the_candles_own_worst_price_is_the_limit():
    r = stopped((100, 100.5, 97.8, 99.0))        # the candle only reached 97.8, so no fill was worse
    assert r["trades"][0]["exit"] == 97.8


def test_a_gap_the_candles_show_is_used_instead_of_the_flat_number():
    r = stopped((96, 96.5, 95.0, 96.0))          # opened beyond the stop: the fill is that open
    assert r["trades"][0]["exit"] == 96 and r["costs"]["open_stop"]["stops"] == 0
    # finer candles start exactly at the open, so their own open price shows the jump
    rule = sessions.open_stop(state.load_config(), "phoenix", "NVDA", "5m")
    assert not any(rule["covers"](ms("2026-11-10T14:30") + i * 300_000) for i in range(-3, 4))


@pytest.mark.parametrize("at", ["2026-11-10T15:00", "2026-11-10T13:00", "2026-11-14T14:00", "2026-11-26T14:00"])
def test_a_stop_at_any_other_hour_or_day_pays_nothing(at):
    r = stopped(DEEP, at=ms(at))
    assert r["trades"][0]["exit"] == 98.0 and r["costs"]["open_stop"]["usd"] == 0


def test_slippage_and_fee_come_on_top():
    r, off = stopped(DEEP, slippage_bps=10, fee_bps=10), stopped(DEEP, slippage_bps=10, fee_bps=10, rule=None)
    t = r["trades"][0]
    assert t["exit"] == pytest.approx((98.0 - 0.25 * (100.1 - 98.0)) * 0.999)
    assert off["trades"][0]["pnl"] - t["pnl"] == pytest.approx(t["open_stop_usd"], rel=0.002)


def test_a_trade_that_is_not_stopped_pays_nothing():
    r = stopped((100, 100.5, 99.5, 100))
    assert r["costs"]["open_stop"]["usd"] == 0 and "open_stop_usd" not in r["trades"][0]


def test_the_held_back_part_pays_it_too():
    c = bars([FLAT] * 140 + [DEEP] + [FLAT], OPEN_BAR + H)
    s = Script({c[135]["ts"]: {"action": "long", "stop": 98.0, "target": None, "reason": ""}})
    rule = sessions.open_stop(state.load_config(), "phoenix", "NVDA", "1h")
    kw = dict(wf_blocks=0, holdout_fraction=0.4)
    with_, without = backtest.run(s, c, open_stop=rule, **kw), backtest.run(s, c, **kw)
    assert without["holdout"]["return_pct"] - with_["holdout"]["return_pct"] == pytest.approx(0.25)


@pytest.mark.parametrize("source,symbol", [("phoenix", "BTC"), ("phoenix", "GOLD"), ("binance", "BTCUSDT"),
                                           ("yahoo", "NVDA"), ("csv:x.csv", "NVDA")])
def test_markets_with_no_hours_are_byte_identical(source, symbol):
    rule = sessions.open_stop(state.load_config(), source, symbol, "1h")
    assert rule is None
    a, b = stopped(DEEP, rule=rule), stopped(DEEP, rule=None)
    assert json.dumps(a, default=str) == json.dumps(b, default=str)
    assert "open_stop" not in json.dumps(a, default=str)


def test_daily_candles_are_left_alone():
    assert sessions.open_stop(state.load_config(), "phoenix", "NVDA", "1d") is None


@pytest.mark.parametrize("v,want", [(None, 0), (False, 0), ("off", 0), (0, 0), (True, 0.25), ("on", 0.25), ("0.4", 0.4)])
def test_the_setting_has_an_off(v, want):
    cfg = {"execution": {"open_stop_extra_r": v}}
    assert sessions.open_stop(cfg, "phoenix", "NVDA", "1h")["extra_r"] == want


@pytest.mark.parametrize("v", [-1, "nan", "inf", 9, "much"])
def test_a_wrong_setting_is_refused(v):
    with pytest.raises(ValueError):
        sessions.open_stop_r(v)


def test_off_is_said_on_the_result():
    rule = sessions.open_stop({"execution": {"open_stop_extra_r": 0}}, "phoenix", "NVDA", "1h")
    r = stopped(DEEP, rule=rule)
    assert r["trades"][0]["exit"] == 98.0 and "off" in r["costs"]["open_stop"]["says"]


def test_an_older_run_in_such_a_market_is_marked():
    runs = [{"symbols": ["NVDA"], "data_source": "phoenix", "timeframe": "4h", "costs": {"fee_bps": 5}},
            {"symbols": ["NVDA"], "data_source": "phoenix", "timeframe": "4h", "costs": {"open_stop": {"extra_r": 0.25}}},
            {"symbols": ["BTC"], "data_source": "phoenix", "timeframe": "4h", "costs": {"fee_bps": 5}},
            {"symbols": ["NVDA"], "data_source": "phoenix", "timeframe": None, "costs": {"fee_bps": 5}}]
    sessions.mark_older_runs(runs)
    assert [bool(r.get("open_stop_missing")) for r in runs] == [True, False, False, False]


def test_a_pooled_run_charges_only_its_stocks():
    c = bars([FLAT] * 60 + [DEEP] + [FLAT], OPEN_BAR + H)
    s = Script({c[55]["ts"]: {"action": "long", "stop": 98.0, "target": None, "reason": ""}})
    rule = sessions.open_stop(state.load_config(), "phoenix", "NVDA", "1h")
    r = pooled.run_pooled(s, {"NVDA": c, "BTC": c}, open_stop_by_symbol={"NVDA": rule})
    assert r["costs"]["open_stop"]["stops"] == 1 and r["costs"]["open_stop"]["usd"] == pytest.approx(12.5)
    assert "open_stop" not in pooled.run_pooled(s, {"NVDA": c, "BTC": c})["costs"]


def test_the_random_entry_baseline_pays_the_same():
    c = bars([FLAT] * 60 + [DEEP] + [FLAT], OPEN_BAR + H)
    rule = sessions.open_stop(state.load_config(), "phoenix", "NVDA", "1h")
    kw = dict(risk={"risk_per_trade_pct": 1.0, "max_leverage": 100.0}, fee=0.0, slip=0.0)
    sim = lambda o: random_entry._simulate_trade(c, 56, "long", 0.02, 6, 10_000.0, open_stop=o, **kw)   # noqa: E731
    assert sim(None) == pytest.approx(-100) and sim(rule) == pytest.approx(-125)


def test_the_command_charges_it_and_a_flag_turns_it_off(strat, capsys, monkeypatch, tmp_path):
    from dashboard import cli
    code = ('def generate(c, p, position):\n'
            f'    if c[-1]["ts"] == {OPEN_BAR - 5 * H}:\n'
            '        return {"action": "long", "stop": 98.0, "target": None, "reason": "x"}\n'
            '    return {"action": "hold"}\n')
    strat(code, market="NVDA", front="data: phoenix\n")
    c = bars([FLAT] * 60 + [DEEP] + [FLAT], OPEN_BAR + H)
    monkeypatch.setattr(data, "load", lambda *a, **k: c)
    out = []
    for extra in ([], ["--open-stop-cost", "off"]):
        cli.main(["backtest", "sample-trend", "--symbol", "NVDA", *extra])
        out.append(json.loads(capsys.readouterr().out))
    assert out[0]["costs"]["open_stop"]["stops"] == 1 and out[0]["costs"]["open_stop"]["usd"] > 0
    assert any("US market open" in s for s in out[0]["says"])
    assert out[1]["costs"]["open_stop"]["extra_r"] == 0
    kept = state.read_runs("sample-trend")
    assert [r["costs"]["open_stop"]["extra_r"] for r in kept] == [0.25, 0]


def test_a_test_plan_keeps_it_and_notices_another_number(strat, capsys, monkeypatch):
    from dashboard import cli, testplan
    strat(ACTIVE, market="NVDA", front="data: phoenix\ninputs: [market_open]\n")
    monkeypatch.setattr(data, "load", lambda *a, **k: candles(200, T0, H))

    def run(*args):
        cli.main(list(args))
        return json.loads(capsys.readouterr().out)
    run("test-plan", "lock", "sample-trend", "--why", "the open moves", "--wrong-if", "it loses 5%")
    assert testplan.read()[-1]["terms"]["costs"]["NVDA"]["open_stop_r"] == 0.25
    assert run("backtest", "sample-trend", "--plan")["test_plan"]["state"] == "planned"
    with pytest.raises(SystemExit):
        cli.main(["backtest", "sample-trend", "--plan", "--open-stop-cost", "off"])
    assert "--open-stop-cost is not what plan" in "".join(capsys.readouterr())
    got = run("backtest", "sample-trend", "--open-stop-cost", "off")["test_plan"]
    assert any("stop at the US open" in x for x in got["differs"])


def test_a_plan_from_before_this_cost_is_not_held_against_a_run(strat):
    from dashboard import testplan
    s = strat(ACTIVE, front="inputs: [market_open]\n")
    now = {"markets": ["NVDA"], "costs": {"NVDA": {"fee_bps": 5, "open_stop_r": 0.25}}, "exits": {}, "rules": {}}
    from dashboard import fingerprint
    plan = {"problem": None, "fingerprint": fingerprint.of(s), "tries": {}, "params": {},
            "terms": {**now, "markets": [["NVDA"]], "costs": {"NVDA": {"fee_bps": 5}}}}
    assert testplan.differences(plan, s, {**now, "markets": [["NVDA"]]}, {}) == []


def test_the_nearby_check_and_random_entries_pay_the_same_cost(strat, capsys, monkeypatch):
    from dashboard import cli
    seen = []
    real = backtest.run
    monkeypatch.setattr(backtest, "run", lambda *a, **k: seen.append(k.get("open_stop")) or real(*a, **k))
    strat(ACTIVE, market="NVDA", front="data: phoenix\ninputs: [market_open]\nparams:\n  width: 2\n")
    up = [{**c, **{k: c[k] + i * 0.5 for k in ("open", "high", "low", "close")}} for i, c in enumerate(candles(400, T0, H))]
    monkeypatch.setattr(data, "load", lambda *a, **k: up)
    cli.main(["backtest", "sample-trend", "--nearby", "--random-entry", "5", "--no-record"])
    out = json.loads(capsys.readouterr().out)
    assert len(seen) > 1 and all(r and r["extra_r"] == 0.25 for r in seen)
    assert out["random_entry"]["costs"]["open_stop_extra_r"] == 0.25


# ---------------------------------------------------------------- paper

def _paper(strat, monkeypatch, symbol="NVDA"):
    from dashboard import deployments
    code = ('def generate(c, p, position):\n'
            f'    if c[-1]["ts"] == {OPEN_BAR - 5 * H}:\n'
            '        return {"action": "long", "stop": 98.0, "target": None, "reason": "x"}\n'
            '    return {"action": "hold"}\n')
    s = strat(code, market=symbol, front="data: phoenix\n")
    row = deployments.send_to_paper(s.name, symbol)
    items = deployments.load()
    items[0]["since"] = (OPEN_BAR - 20 * H) // 1000
    deployments._save(items)
    c = bars([FLAT] * 100 + [DEEP] + [FLAT] * 40, OPEN_BAR + 40 * H)
    return s, row, lambda: paper.track(s.name, symbol, state.load_config(), candles=c, with_trades=True)


def test_a_new_paper_run_charges_it_and_keeps_the_number_it_started_with(strat, monkeypatch):
    s, row, track = _paper(strat, monkeypatch)
    assert row["open_stop_extra_r"] == 0.25
    t = track()
    assert t["costs"]["open_stop"]["stops"] == 1 and t["closed"][0]["r"] < -1.24
    cfg = state.load_config()
    cfg["execution"]["open_stop_extra_r"] = 0
    monkeypatch.setattr(state, "load_config", lambda: cfg)
    assert track()["costs"]["open_stop"]["extra_r"] == 0.25


def test_a_paper_run_from_before_is_never_recosted(strat, monkeypatch):
    from dashboard import deployments
    s, _, track = _paper(strat, monkeypatch)
    items = deployments.load()
    items[0].pop("open_stop_extra_r")
    deployments._save(items)
    t = track()
    assert t["closed"][0].get("open_stop_usd") is None and "started before" in t["costs"]["open_stop"]["says"]


def test_a_crypto_paper_row_is_exactly_what_it_was(strat, monkeypatch):
    _, row, track = _paper(strat, monkeypatch, symbol="BTCUSDT")
    assert "open_stop_extra_r" not in row and "open_stop" not in track()["costs"]


# ---------------------------------------------------------------- the views beside live trading

@pytest.fixture
def offline(monkeypatch):
    import urllib.request

    def no(*a, **k):
        raise AssertionError("no network in this test")
    monkeypatch.setattr(urllib.request, "urlopen", no)


def _card(strat, symbol, cfg=None):
    code = ('def generate(c, p, position):\n'
            f'    if c[-1]["ts"] == {OPEN_BAR - 5 * H}:\n'
            '        return {"action": "long", "stop": 98.0, "target": None, "reason": "x"}\n'
            '    return {"action": "hold"}\n')
    s = strat(code, market=symbol, front="data: phoenix\n")
    c = bars([FLAT] * 60 + [DEEP] + [FLAT], OPEN_BAR + H)
    return s, c, dashboard.evaluate(s, symbol, c, cfg or state.load_config(), log=False, source="phoenix")[0]


def test_the_strategy_card_charges_it_and_moves_no_signal(strat, offline):
    cfg = state.load_config()
    s, c, item = _card(strat, "NVDA", cfg)
    assert item["costs"]["open_stop"]["stops"] == 1 and item["trades"][0]["r"] < -1.24
    cfg["execution"]["open_stop_extra_r"] = 0
    off = dashboard.evaluate(s, "NVDA", c, cfg, log=False, source="phoenix")[0]
    assert item["trades"][0]["r"] - off["trades"][0]["r"] == pytest.approx(-0.25, abs=0.01)
    for k in ("state", "signal", "pending", "open_trade", "fresh_signal"):
        assert off[k] == item[k]
    assert [(t["entry_ts"], t["exit_ts"], t["exit_reason"]) for t in off["trades"]] == \
        [(t["entry_ts"], t["exit_ts"], t["exit_reason"]) for t in item["trades"]]


def test_an_unreadable_setting_never_stops_the_card(strat, offline):
    cfg = state.load_config()
    cfg["execution"]["open_stop_extra_r"] = "lots"
    _, _, item = _card(strat, "NVDA", cfg)
    assert item["costs"]["open_stop"]["extra_r"] == 0.25 and "cannot be read" in item["costs"]["open_stop"]["from"]


def test_the_crypto_card_is_unchanged(strat, offline, monkeypatch):
    s, c, item = _card(strat, "BTCUSDT")
    monkeypatch.setattr(sessions, "open_stop_shown", lambda *a: None)
    again = dashboard.evaluate(s, "BTCUSDT", c, state.load_config(), log=False, source="phoenix")[0]
    assert "open_stop" not in item["costs"] and json.dumps(item, default=str) == json.dumps(again, default=str)


@pytest.mark.parametrize("symbol,r", [("NVDA", -1.25), ("BTCUSDT", -1.0)])
def test_live_vs_backtest_charges_the_backtest_side(strat, offline, symbol, r):
    from dashboard import live_check
    s, c, _ = _card(strat, symbol)
    state.write_json("connections.json", {"demo": {"kind": "fortell"}})
    cfg = state.load_config()
    cfg["execution"].update(fee_bps=0.0001, slippage_bps=0.0001)
    bar = OPEN_BAR - 5 * H
    log = [{"event": "opened", "at": (bar + H) // 1000 + 5, "connection": "demo", "strategy": s.name, "symbol": symbol,
            "side": "long", "entry": 100.0, "stop": 98.0, "qty": 1.0, "expected_price": 100.0,
            "signal": f"{s.name}:{symbol}:{bar}:enter_long", "order_id": "a"},
           {"event": "closed", "at": OPEN_BAR // 1000 + 1900, "connection": "demo", "strategy": s.name, "symbol": symbol,
            "side": "long", "entry": 100.0, "exit": 97.0, "qty": 1.0, "pnl": -3.0, "reason": "stop", "open_order_id": "a",
            "signal": f"{s.name}:{symbol}:{bar}:enter_long"}]
    rep = live_check.report(cfg, s.name, symbol, "demo", candles_for=lambda *a: c, trade_log=log, deploy_log=[],
                            signal_log=[], positions={}, now=OPEN_BAR // 1000 + 7200)
    pair = rep["pairs"][0]
    assert pair["matched"][0]["backtest"]["r"] == pytest.approx(r, abs=0.01), pair.get("error")
    assert ("open_stop" in pair["costs"]) == (symbol == "NVDA")
    if symbol == "NVDA":
        assert pair["costs"]["open_stop"]["stops"] == 1 and pair["matched"][0]["backtest"]["open_stop_usd"] > 0


def _refused(symbol):
    bar = OPEN_BAR - 5 * H
    sig = {"strategy": "sample-trend", "symbol": symbol, "timeframe": "1h", "bar_ts": bar, "price": 100.0,
           "action": "long", "stop": 98.0, "target": None, "reason": "x", "logged_at": bar // 1000}
    rej = {"event": "rejected", "at": bar // 1000 + 60, "signal": f"sample-trend:{symbol}:{bar}:enter_long",
           "connection": "demo", "strategy": "sample-trend", "symbol": symbol,
           "reasons": ["3 positions are already open (your max is 3)"]}
    home = state.home()
    home.mkdir(parents=True, exist_ok=True)
    (home / "signals.jsonl").write_text(json.dumps(sig) + "\n")
    (home / "trades.jsonl").write_text(json.dumps(rej) + "\n")


def test_what_if_charges_new_outcomes_and_only_marks_a_saved_one(strat, offline):
    from dashboard import whatif
    _, c, _ = _card(strat, "NVDA")
    _refused("NVDA")
    cfg = state.load_config()
    now = OPEN_BAR // 1000 + 7200
    whatif.refresh(cfg=cfg, now=now, fetch=lambda *a: c, pause=0)
    rep = whatif.build(cfg=cfg, now=now)
    row = next(iter(whatif.read_cache(state.home()).values()))
    assert row["ended"] == "stop" and row["r"] < -1.24 and row["open_stop"]["r"] == pytest.approx(0.25, abs=0.01)
    assert (rep["open_stop"]["stops"], rep["open_stop"]["not_charged"]) == (1, 0)
    # the same outcome as an older version saved it: final, so kept, and said
    old = {k: v for k, v in row.items() if k != "open_stop"}
    old["r"] = -1.0
    whatif.write_cache(state.home(), {k: old for k in whatif.read_cache(state.home())})
    whatif.refresh(cfg=cfg, now=now, fetch=lambda *a: c, pause=0)
    assert next(iter(whatif.read_cache(state.home()).values())) == old
    rep = whatif.build(cfg=cfg, now=now)
    assert rep["open_stop"]["not_charged"] == 1 and "kept as it was" in rep["open_stop"]["says"]
    assert '"open_stop_missing": true' in json.dumps(rep)


def test_what_if_on_crypto_is_unchanged(strat, offline):
    from dashboard import whatif
    _, c, _ = _card(strat, "BTCUSDT")
    _refused("BTCUSDT")
    whatif.refresh(cfg=state.load_config(), now=OPEN_BAR // 1000 + 7200, fetch=lambda *a: c, pause=0)
    rep = whatif.build(cfg=state.load_config(), now=OPEN_BAR // 1000 + 7200)
    assert "open_stop" not in json.dumps(rep) and "open_stop" not in json.dumps(whatif.read_cache(state.home()))


def test_what_was_held_back_is_charged_at_the_setting_now(strat, offline):
    s, c, _ = _card(strat, "NVDA")
    long = bars([FLAT] * 100 + [DEEP] + [FLAT] * 40, OPEN_BAR + 40 * H)
    t = paper.track(s.name, "NVDA", state.load_config(), candles=long, since=(OPEN_BAR - 20 * H) // 1000, with_trades=True)
    assert t["costs"]["open_stop"]["stops"] == 1 and t["closed"][0]["r"] < -1.24


# ---------------------------------------------------------------- the line beside a trade

@pytest.mark.parametrize("at,want", [
    ("2026-12-27T15:00", dict(open=False, opens_at=ms("2026-12-28T14:30"), holiday=None)),        # a Sunday
    ("2026-12-28T15:00", dict(open=True, opens_at=None, closes_at=ms("2026-12-28T21:00"), early_close=False)),
    ("2026-12-28T21:00", dict(open=False, opens_at=ms("2026-12-29T14:30"))),                       # the close itself
    ("2026-12-24T15:00", dict(open=True, closes_at=ms("2026-12-24T18:00"), early_close=True)),
    ("2026-12-24T19:00", dict(open=False, opens_at=ms("2026-12-28T14:30"), holiday="Christmas")),
    ("2026-11-26T15:00", dict(open=False, opens_at=ms("2026-11-27T14:30"), holiday="Thanksgiving", early_close=True)),
])
def test_now_and_next(at, want):
    got = sessions.now(US, ms(at))
    assert {k: got[k] for k in want} == want


def test_past_the_holiday_list_nothing_is_claimed():
    assert sessions.now(US, ms("2029-12-31T23:00")) is None
    assert sessions.now(None) is None


def test_the_command_line_says_it_in_the_computers_own_time(monkeypatch):
    import time
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    time.tzset()
    try:
        row = sessions.for_position(["phoenix"], "NVDA", ms("2026-12-27T15:00"))
        assert row["says"] == "US market opens Mon 8:00 PM" and row["opens_utc"] == "2026-12-28T14:30Z"
        assert sessions.for_position(["phoenix"], "NVDA", ms("2026-12-24T19:00"))["says"] == \
            "US market closed for Christmas, opens Mon 8:00 PM"
        assert sessions.for_position(["phoenix"], "NVDA", ms("2026-12-24T15:00"))["says"] == \
            "US market open now, closes early Thu 11:30 PM"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_only_trades_in_a_market_with_hours_carry_them():
    state.write_json("connections.json", {"demo": {"kind": "fortell"}, "other": {"kind": "binance"}})
    ps = [{"connection": "demo", "symbol": "NVDA"}, {"connection": "demo", "symbol": "BTC"},
          {"connection": "other", "symbol": "NVDA"}, {"connection": "gone", "symbol": "NVDA", "strategy": "none"}]
    dashboard.add_market_hours(state.load_config(), ps)
    assert ["market_hours" in p for p in ps] == [True, False, False, False]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not here")
def test_the_page_says_the_same_and_turns_at_the_bell():
    util = Path(dashboard.STATIC, "util.js").as_uri()
    rows = [sessions.now(US, ms(t)) for t in ("2026-12-27T15:00", "2026-12-24T19:00", "2026-12-24T15:00")]
    js = f"""import {{marketHoursText as t, marketHoursLine as l}} from "{util}";
      const r = {json.dumps(rows)}, at = [{ms("2026-12-27T15:00")}, {ms("2026-12-24T19:00")}, {ms("2026-12-24T15:00")}];
      console.log(JSON.stringify([...r.map((x, i) => t(x, at[i])), t(r[0], {ms("2026-12-28T14:31")}),
        t(r[0], {ms("2026-12-28T21:01")}), t(null), l(undefined), t({{}})]));"""
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True,
                         env={**__import__("os").environ, "TZ": "Asia/Kolkata"}).stdout
    assert json.loads(out) == ["US market opens Mon 8:00 PM", "US market closed for Christmas, opens Mon 8:00 PM",
                               "US market open now, closes early Thu 11:30 PM", "US market open now, closes Tue 2:30 AM",
                               "US market closed", "", "", ""]
