"""After the entry (dashboard/after_entry.py): where the price went from the fill, against any other moment."""
import json
import random

import pytest

from dashboard import after_entry as ae
from dashboard import backtest, cli, data, deployments, ratelimit, remote, state

H, DAY = 3_600_000, 86_400_000
T0 = 1_699_920_000_000 // DAY * DAY      # a Tuesday


def flat(n=400, price=100.0, t0=T0, step=H):
    return [{"ts": t0 + i * step, "open": price, "high": price, "low": price, "close": price, "volume": 1.0} for i in range(n)]


def put(candles, i, o, h, l, c):
    candles[i] = {**candles[i], "open": o, "high": h, "low": l, "close": c}


def entry(i, side="long", fill=100.0, stop=98.0, late=0, **more):
    return {"side": side, "at": T0 + i * H + late, "fill": fill, "stop": stop, **more}


def looked(e, candles, now=None, tf="1h", period=None):
    p = ae.Prices(candles, tf)
    return ae.look(e, p, period or (0, 0), now or candles[-1]["ts"] + p.bar)


# ---------------------------------------------------------------- one entry, worked out by hand

@pytest.mark.parametrize("side,sign", [("long", 1), ("short", -1)])
def test_a_candle_and_a_day_later_in_dollars_for_each_dollar_risked(side, sign):
    c = flat()
    put(c, 100, 100, 101.5, 99.5, 101)
    put(c, 123, 100, 104, 100, 103)
    got = looked(entry(100, side, stop=100 - 2 * sign), c)
    assert got["candle"]["move"] == 0.5 * sign and got["day"]["move"] == 1.5 * sign
    assert got["status"] == "ok"


def test_a_trade_that_closed_before_goes_on_counting():
    c = flat()
    put(c, 102, 100, 100, 98, 98)
    put(c, 123, 100, 106, 100, 106)
    got = looked(entry(100, exit=98.0, exit_at=T0 + 102 * H), c)
    assert got["day"]["move"] == 3.0 and got["result"] == -1.0
    assert got["best"] == 0.0 and got["worst"] == -1.0        # what came after the exit is not "at most"


def test_nothing_before_a_live_fill_counts():
    """The fill came 60 seconds into the candle, whose high and low may both lie before it."""
    c = flat()
    put(c, 100, 100, 110, 90, 101)
    put(c, 101, 101, 102, 100.5, 101)
    live = looked(entry(100, late=60_000, exit=101.0, exit_at=T0 + 102 * H), c)
    assert live["best"] == 1.0 and live["worst"] == 0.0 and live["candle"]["move"] == 0.5
    paper = looked(entry(100, exit=101.0, exit_at=T0 + 102 * H), c)
    assert paper["best"] == 5.0 and paper["worst"] == -5.0      # paper fills at the open: the whole candle is after it


def test_a_fill_in_the_middle_of_a_candle_waits_for_a_whole_one():
    c = flat()
    put(c, 100, 100, 101, 100, 101)
    put(c, 101, 101, 104, 101, 104)
    assert looked(entry(100, late=H // 2), c)["candle"]["move"] == 2.0


def test_the_candle_of_the_exit_counts_up_to_the_exit():
    c = flat()
    put(c, 105, 101, 120, 101, 119)
    got = looked(entry(100, exit=102.0, exit_at=T0 + 105 * H), c)
    assert got["best"] == 1.0
    assert looked(entry(100, exit=119.0, exit_at=T0 + 105 * H, whole_exit=True), c)["best"] == 10.0


@pytest.mark.parametrize("more,status", [({"stop": None}, "no_stop"), ({"stop": 100.0}, "no_stop"), ({"stop": 101.0}, "no_stop"),
                                         ({"fill": 105.0, "stop": 103.0}, "prices_differ")])
def test_what_cannot_be_measured_is_said(more, status):
    assert looked(entry(100, **more), flat())["status"] == status


def test_an_entry_older_than_the_prices_has_none_and_a_new_one_waits():
    c = flat()
    assert looked(entry(-5), c)["status"] == "no_prices"
    got = looked(entry(390), c)
    assert got["status"] == "waiting" and got["candle"]["move"] == 0.0 and got["day"] is None
    assert looked(entry(400, late=60_000), c, now=T0 + 400 * H + 90_000)["status"] == "waiting"


def test_a_hole_in_the_prices_is_no_price():
    c = [x for i, x in enumerate(flat()) if not 110 <= i < 180]
    got = looked(entry(100), c)
    assert got["candle"] and got["day"] == {}
    assert looked(entry(109, late=H + 60_000), c)["status"] == "no_prices"


def stock_hours(weeks=12):
    """Seven candles a day, Monday to Friday."""
    monday = T0 - 1 * DAY
    return [{"ts": monday + (w * 7 + d) * DAY + (14 + h) * H, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "volume": 1.0}
            for w in range(weeks) for d in range(5) for h in range(7)]


def test_a_closed_market_goes_on_at_its_next_candle():
    c = stock_hours()
    friday, monday = 5 * 35 + 4 * 7 + 3, 6 * 35
    assert (c[monday]["ts"] - c[friday]["ts"]) > 2 * DAY
    c[monday] = {**c[monday], "high": 103.0, "close": 103.0}
    got = looked({"side": "long", "at": c[friday]["ts"], "fill": 100.0, "stop": 98.0}, c)
    assert got["status"] == "ok" and got["day"]["move"] == 1.5


def test_candles_of_a_day_and_longer():
    day = flat(100, step=DAY)
    put(day, 50, 100, 104, 100, 104)
    got = looked({"side": "long", "at": day[50]["ts"], "fill": 100.0, "stop": 98.0}, day, tf="1d")
    assert got["candle"]["move"] == got["day"]["move"] == 2.0
    week = flat(60, step=7 * DAY)
    assert looked({"side": "long", "at": week[50]["ts"], "fill": 100.0, "stop": 98.0}, week, tf="1w")["day"] == {}


# ---------------------------------------------------------------- against any other moment

def rising(n=600, a_candle=0.001):
    c, price = [], 100.0
    for i in range(n):
        o, price = price, price * (1 + a_candle)
        c.append({"ts": T0 + i * H, "open": o, "high": price, "low": o, "close": price, "volume": 1.0})
    return c


def test_a_long_in_a_rising_market_is_no_better_than_any_moment():
    c = rising()
    p = ae.Prices(c, "1h")
    e = {"side": "long", "at": c[300]["ts"], "fill": c[300]["open"], "stop": c[300]["open"] * 0.98}
    got = ae.look(e, p, p.period(e["at"], e["at"]), c[-1]["ts"] + H)
    assert got["day"]["move"] > 1.0 and got["day"]["any"] == pytest.approx(got["day"]["move"], abs=1e-3)
    short = ae.look({**e, "side": "short", "stop": e["fill"] * 1.02}, p, p.period(e["at"], e["at"]), c[-1]["ts"] + H)
    assert short["day"]["move"] < -1.0 and short["day"]["any"] == pytest.approx(short["day"]["move"], abs=1e-3)


def test_any_moment_pays_the_same_slippage():
    c = flat()
    got = looked(entry(100, fill=100.1, stop=98.1, slip=0.001), c)
    assert got["candle"]["move"] == pytest.approx(-0.05) and got["candle"]["any"] == pytest.approx(-0.05, abs=1e-3)


def test_the_period_is_that_of_the_trades_and_never_too_short():
    p = ae.Prices(rising(3000), "1h")
    lo, hi = p.period(p.ts[1000], p.ts[2500])
    assert lo == 1000 and hi == 2525
    lo, hi = p.period(p.ts[2000], p.ts[2001])
    assert hi - lo >= 30 * 24 and lo < 2000 < hi


# ---------------------------------------------------------------- the answer

def row(day, better=0.0, result=0.0, net=None, symbol="AAA", at=None, i=0, noise=0.0):
    move = {"move": better + noise, "any": 0.0}
    return {"symbol": symbol, "timeframe": "1h", "at": T0 + (at if at is not None else day * 2 * DAY + i), "candle": move, "day": move, "best": 1.0, "worst": -1.0,
            "result": result, "held_any": 0.0, "net": result if net is None else net}


def many(n=60, spread=0.3, **k):
    rng = random.Random(3)
    return [row(i, noise=rng.gauss(0, spread), **k) for i in range(n)]


def test_the_four_answers():
    assert ae.judge(many(better=-0.4, result=-0.3))["verdict"] == "weak_entry"
    assert ae.judge(many(better=0.4, result=-0.2))["verdict"] == "bad_exit"
    assert ae.judge(many(better=0.4, result=0.2))["verdict"] == "both_work"
    assert ae.judge(many(better=0.4, result=0.05, net=-0.02))["verdict"] == "costs"


def test_no_better_than_any_moment_is_weak_when_it_loses_and_not_judged_when_it_wins_later():
    assert ae.judge(many(result=-0.2))["verdict"] == "weak_entry"
    got = ae.judge(many(result=0.4))
    assert got["verdict"] == "cannot_tell" and "later than in the first day" in got["why"]
    # a gain that anybody had in that market in the same time is not the entry's
    assert ae.judge([{**r, "held_any": 0.5} for r in many(result=0.4)])["verdict"] == "weak_entry"


def test_too_few_trades_say_nothing_however_good():
    got = ae.judge(many(29, better=2.0, result=2.0, spread=0.1))
    assert got["verdict"] == "cannot_tell" and not got["enough"] and "29 separate trades" in got["why"]
    assert ae.judge(many(30, better=2.0, result=2.0, spread=0.1))["verdict"] == "both_work"


def test_trades_that_share_one_move_count_once():
    together = [r for i in range(12) for r in (row(0, 1.0, 1.0, at=i * 2 * DAY + j * H) for j in range(10))]
    assert ae.judge(together)["separate"] == 12 and not ae.judge(together)["enough"]
    rng = random.Random(1)
    same = {k: rng.gauss(0, 0.02) for k in range(90)}
    rows = [row(i, 1.0, 1.0, symbol=s) for i in range(12) for s in ("AAA", "BBB", "CCC")]
    assert ae.separate(rows, {s: same for s in ("AAA", "BBB", "CCC")}) == pytest.approx(12)
    apart = {s: {k: rng.gauss(0, 0.02) for k in range(90)} for s in ("AAA", "BBB", "CCC")}
    assert ae.separate(rows, apart) > 30


def test_trades_of_a_few_weeks_only_are_not_enough_to_be_sure():
    """Forty entries in three weeks are three samples of that market's mood, not forty."""
    rows = [row(0, (0.1, 0.9, 0.2, 0.8, 0.1)[i % 5], 0.3, symbol=f"M{i % 8}", at=(i % 5) * 4 * DAY + i) for i in range(40)]
    assert ae.judge(rows, {})["enough"] and ae.judge(rows, {})["verdict"] == "cannot_tell"
    spread_out = [{**r, "at": T0 + i * 7 * DAY} for i, r in enumerate(rows)]
    assert ae.judge(spread_out, {})["verdict"] == "both_work"


# ---------------------------------------------------------------- journal, store and answers

def opened(i, **k):
    at = (T0 + 100 * H + i * 30 * H) // 1000 + 45
    return {"event": "opened", "connection": "demo-exchange", "strategy": "sample-trend", "symbol": "TESTUSDT", "side": "long", "qty": 2.0,
            "entry": 100.0, "stop": 98.0, "initial_stop": 98.0, "timeframe": "1h", "opened_at": at, "at": at, **k}


def closed(o, exit_, pnl):
    return {"event": "closed", "connection": o["connection"], "strategy": o["strategy"], "symbol": o["symbol"], "side": o["side"], "qty": 2.0, "entry": 100.0,
            "exit": exit_, "pnl": pnl, "at": o["at"] + 5 * 3600}


def journal(rows):
    (state.home() / "trades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


NOW = (T0 + 400 * H) / 1000


def test_live_entries_start_from_the_real_fill_and_the_first_stop(strat_home):
    o = opened(0, entry=100.3, stop=99.5)          # the stop was moved since; the first one was 98
    e, = ae.live_entries([o, closed(o, 101.3, 2.0)])
    assert e["fill"] == 100.3 and e["stop"] == 98.0 and e["at"] == o["opened_at"] * 1000
    assert e["exit"] == 101.3 and e["net"] == pytest.approx(2.0 / (2.3 * 2.0), abs=1e-4)
    assert ae.live_entries([{**o, "strategy": None}, {**o, "side": None}, {**o, "entry": None}]) == []


def test_refresh_reads_once_keeps_it_and_build_never_reads(strat_home, monkeypatch):
    a, b = opened(0), opened(1, initial_stop=None, stop=None)
    journal([a, closed(a, 101.0, 2.0), b, closed(b, 99.0, -2.0)])
    reads = []

    def fetch(source, sym, tf, bars):
        reads.append((sym, tf))
        return flat()
    before = ae.build()
    assert before["catching_up"] == 2 and before["live"]["measured"] == 0 and "still being read" in before["says"]
    assert ae.refresh(now=NOW, fetch=fetch)["looked"] == 1 and reads == [("TESTUSDT", "1h")]
    assert ae.refresh(now=NOW + 9 * 3600, fetch=fetch)["looked"] == 0 and len(reads) == 1        # all is final: nothing is read again
    monkeypatch.setattr(data, "load", lambda *a, **k: pytest.fail("a page read must never reach a source"))
    got = ae.build()
    assert got["catching_up"] == 0 and got["live"]["measured"] == 1 and got["live"]["left_out"]["no_stop"] == 1
    assert got["live"]["strategies"][0]["strategy"] == "sample-trend" and got["live"]["result"] == 0.5
    assert got["live"]["verdict"] == "cannot_tell" and got["paper"]["trades"] == 0
    assert " R" not in json.dumps([got["live"]["says"], got["says"]])


def test_a_busy_source_is_left_to_trading_and_a_fault_stops_nothing(strat_home, monkeypatch):
    journal([opened(0), opened(0, symbol="OTHER")])

    def fetch(source, sym, tf, bars):
        if sym == "TESTUSDT":
            raise RuntimeError("no such market")
        return flat()
    got = ae.refresh(now=NOW, fetch=fetch)
    assert got["looked"] == 2 and got["problems"] == ["sample-trend on TESTUSDT: RuntimeError"]
    assert ae.build()["live"]["measured"] == 1
    monkeypatch.setattr(ratelimit, "blocked_until", lambda s: NOW + 60)
    journal([opened(0), opened(3)])
    got = ae.refresh(now=NOW, fetch=lambda *a: pytest.fail("it reads a source that asked for less"))
    assert "busy" in got["stopped"] and not got["done"]


def test_one_round_is_small_and_the_next_goes_on(strat_home):
    journal([opened(0, symbol=f"M{i}") for i in range(5)])
    seen = []
    for k in range(3):
        ae.refresh(now=NOW + k, max_markets=2, fetch=lambda s, sym, tf, n: seen.append(sym) or flat())
    assert sorted(seen) == [f"M{i}" for i in range(5)]
    seen.clear()             # and when all of them wait for more prices, each gets its turn
    journal([opened(9, symbol=f"N{i}") for i in range(3)])
    for k in range(1, 7):
        ae.refresh(now=NOW + k * 7200, max_markets=1, fetch=lambda s, sym, tf, n: seen.append(sym) or flat())
    assert sorted(seen) == ["N0", "N0", "N1", "N1", "N2", "N2"]


def test_a_market_without_prices_is_said_and_not_asked_for_again_and_again(strat_home):
    journal([opened(0)])
    tries = []
    for k in range(4):
        ae.refresh(now=NOW + k * 60, fetch=lambda *a: tries.append(1) or [])
    got = ae.build()
    assert len(tries) == 1 and got["catching_up"] == 0 and got["live"]["left_out"]["no_prices"] == 1
    ae.refresh(now=NOW + 2 * 3600, fetch=lambda *a: flat())
    assert ae.build()["live"]["measured"] == 1


def test_a_strategy_that_changed_its_candles_is_measured_on_both(strat_home):
    journal([opened(0), opened(2, timeframe="4h")])
    seen = []
    ae.refresh(now=NOW, fetch=lambda s, sym, tf, n: seen.append(tf) or (flat() if tf == "1h" else flat(100, step=4 * H)))
    assert sorted(seen) == ["1h", "4h"] and ae.build()["live"]["measured"] == 2 and ae.build()["catching_up"] == 0


def test_what_was_measured_stays_when_the_prices_no_longer_reach_back(strat_home):
    a = opened(0)
    journal([a])
    ae.refresh(now=NOW, fetch=lambda *x: flat())
    assert ae.build()["live"]["measured"] == 1
    journal([a, closed(a, 101.0, 2.0)])
    ae.refresh(now=NOW + 90 * 86400, fetch=lambda *x: flat(t0=T0 + 80 * DAY))
    assert ae.build()["live"]["measured"] == 1


PAPER = "if position == 'flat' and candles[-1]['ts'] // 3600000 % 30 == 0:\n        return {'action': 'long', 'stop': candles[-1]['close'] - 2.0, 'target': None}\n    " \
        "return {'action': 'hold'}"


def test_paper_is_measured_from_its_own_fills_and_kept_apart(strat_home, strategy_factory, monkeypatch):
    s = strategy_factory(name="sample-trend", body=PAPER, extra_front="exits:\n  time_limit: 5\n")
    since = (T0 + 100 * H) // 1000
    row_ = {"strategy": s.name, "symbol": "TESTUSDT", "paper": {"since": since, "mode": "paper"}, "live": []}
    monkeypatch.setattr(deployments, "summary", lambda: [row_])
    c = flat()

    def track(strat, sym, cfg, candles, with_trades):
        trades = backtest.run(s, candles, slippage_bps=5, oos_fraction=0.0, wf_blocks=0, trade_from_ts=since * 1000)["trades"]
        return {"strategy": strat, "symbol": sym, "timeframe": "1h", "since": since, "slippage_bps": 5, "closed": trades}
    got = ae.refresh(now=NOW, fetch=lambda *x: c, track=track)
    assert got["looked"] == 1 and not got["problems"], got
    out = ae.build()
    assert out["live"]["trades"] == 0 and out["paper"]["measured"] >= 8
    assert out["paper"]["day"]["move"] == pytest.approx(-0.025, abs=0.002) and out["paper"]["day"]["better"] == pytest.approx(0, abs=1e-3)
    assert ae.refresh(now=NOW + 60, fetch=lambda *x: pytest.fail("a paper track is replayed at most once an hour"), track=track)["looked"] == 0
    row_["paper"]["since"] = since + 5          # started anew: the old run's entries are not this one's
    assert ae.build()["paper"]["trades"] == 0


def test_the_command_and_the_page_give_the_same_and_change_nothing(strat_home, api, capsys, monkeypatch):
    a = opened(0)
    journal([a, closed(a, 101.0, 2.0)])
    monkeypatch.setattr(data, "load", lambda *x, **k: flat())
    cli.main(["after-entry", "sample-trend", "--live"])
    out = json.loads(capsys.readouterr().out)
    assert out["live"]["measured"] == 1 and out["paper"] is None and out["live"]["entries"][0]["candle"]["move"] == 0.0
    monkeypatch.setattr(data, "load", lambda *x, **k: pytest.fail("a page read must never reach a source"))
    ae.asked.clear()
    code, got = api("/api/after-entry?strategy=sample-trend&kind=live")
    assert code == 200 and got["live"]["says"] == out["live"]["says"] and not ae.asked.is_set()
    journal([a, closed(a, 101.0, 2.0), opened(2)])
    assert api("/api/after-entry")[1]["catching_up"] == 1 and ae.asked.is_set()
    ae.asked.clear()
    assert remote.GET_RIGHTS["/api/after-entry"] == "view"


def test_the_sentence_counts_the_trades_its_average_is_of():
    at = {"trades": 10, "move": -0.8, "any_moment": -0.1}
    g = {"measured": 12, "candle": {**at, "trades": 12}, "day": at, "word": "Cannot tell yet", "why": "only 4 separate trades so far, 30 are needed"}
    assert "(10 live trades)" in ae.says(g, "live")
    assert "(12 live trades)" in ae.says({**g, "day": None}, "live")
