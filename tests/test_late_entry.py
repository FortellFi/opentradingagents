"""If you enter late (dashboard/late_entry.py): the same trades of a test, entered later."""
import json
import random

import pytest

from dashboard import backtest, cli, data, late_entry as le, remote, sceptic, spec, state
from test_backtest_edges import Script

H, M5 = 3_600_000, 300_000
T0 = 1_699_920_000_000 // H * H
HOLD = {"action": "hold", "stop": None, "target": None, "reason": ""}


def walk(n=3000, seed=4):
    """1-hour candles and the 5-minute ones they are made of."""
    rng, small, p = random.Random(seed), [], 100.0
    for k in range(n * 12):
        o, p = p, p * (1 + rng.gauss(0, 0.0015))
        small.append({"ts": T0 + k * M5, "open": o, "high": max(o, p) * 1.0002, "low": min(o, p) * 0.9998, "close": p, "volume": 1.0})
    return join(small, 12), small


def join(small, k):
    return [{"ts": g[0]["ts"], "open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"],
             "volume": 1.0} for g in (small[i:i + k] for i in range(0, len(small), k))]


class Flips(Script):
    """In the market all the time, on one side or the other."""

    def __init__(self):
        super().__init__({})
        self.exits = {}

    def generate(self, w, position="flat", params=None):
        x, mean = w[-1]["close"], sum(b["close"] for b in w[-20:]) / 20
        side = "long" if x > mean else "short"
        d = 0.02 * x * (1 if side == "long" else -1)
        return HOLD if side == position else {"action": side, "stop": x - d, "target": x + 3 * d, "reason": ""}


ENGINES = [{"fee_bps": 5, "slippage_bps": 3}, {"fee_bps": 5, "slippage_bps": 3, "exits": {"time_limit": 7}},
           {"exits": {"trailing_stop": {"activation_r": 0.5, "distance_r": 0.5}}, "funding_bps": 2.0}]


@pytest.mark.parametrize("engine", ENGINES)
def test_the_same_trades_entered_on_time_give_the_test_itself(engine):
    """The proof that the replay adds nothing of its own: zero minutes late is the test, trade by trade."""
    c, _ = walk()
    s = Flips()
    trades = le.on_time(s, c, engine)
    test = [t for t in backtest.run(s, c, oos_fraction=0.0, wf_blocks=0, **engine)["trades"] if t["exit_reason"] != "end"]
    assert [(t["entry_ts"], t["r"]) for t in trades] == [(t["entry_ts"], t["r"]) for t in test] and len(trades) > 200
    again = le.entered_late(s, c, engine, trades, 0, {})
    assert [g["r"] for g in again] == pytest.approx([t["r"] for t in trades], abs=1e-9)


# ---------------------------------------------------------------- one trade, worked out by hand

def flat(n=70, price=100.0):
    return [{"ts": T0 + i * H, "open": price, "high": price, "low": price, "close": price, "volume": 1.0} for i in range(n)]


def level(c, frm, price):
    for i in range(frm, len(c)):
        c[i] = {**c[i], "open": price, "high": price, "low": price, "close": price}


def one(c, side="long", stop=98.0, target=None, late=le.CANDLE, small=(), cfg=None, at=55, exits_={"time_limit": 5}):
    s = Script({c[at]["ts"]: {"action": side, "stop": stop, "target": target, "reason": ""}})
    s.exits = exits_
    trades = le.on_time(s, c, {})
    assert len(trades) == 1
    return trades[0], le.entered_late(s, c, {}, trades, late, cfg or {}, small)[0]


def test_one_candle_late_pays_the_price_of_then_and_keeps_the_stop():
    c = flat()
    level(c, 57, 101.0)           # it goes up during the candle that was missed
    level(c, 59, 104.0)
    on, late = one(c)
    assert on["r"] == pytest.approx(2.0)                 # 100 to 104 on $2 of risk
    assert late["r"] == pytest.approx(1.0)               # 101 to 104, and the stop at 98 is $3 away now


def test_the_size_never_grows_past_the_one_on_time():
    c = flat()
    level(c, 57, 99.2)
    level(c, 59, 103.2)
    on, late = one(c)
    assert on["r"] == pytest.approx(1.6)
    assert late["r"] == pytest.approx(4.0 / 2.0)         # 1.2 to the stop: a size for that would earn 4 / 1.2


@pytest.mark.parametrize("price,target,cfg,words", [
    (97.0, None, {}, "past the stop"), (103.0, 102.5, {}, "reached the target"), (98.9, None, {}, "way to the stop"), (102.5, None, {}, "chasing"),
    (101.0, None, {"max_favourable_drift": 0.25}, "chasing")])
def test_an_entry_live_refuses_is_not_taken_and_counts_as_nothing(price, target, cfg, words):
    c = flat()
    c[57:] = [{**x, "open": price, "high": price, "low": price, "close": price} for x in c[57:]]
    _, late = one(c, target=target, cfg=cfg)
    assert late["r"] == 0.0 and words in late["why"]


def test_an_entry_the_strategy_already_wants_to_leave_is_not_taken():
    c = flat()
    s = Script({c[55]["ts"]: {"action": "long", "stop": 98.0, "target": None, "reason": ""},
                c[56]["ts"]: {"action": "flat", "stop": None, "target": None, "reason": ""}})
    trades = le.on_time(s, c, {})
    assert le.entered_late(s, c, {}, trades, le.CANDLE, {})[0] == {"r": 0.0, "why": le.WANTED_OUT}


def fives(c):
    return [{"ts": x["ts"] + k * M5, "open": x["open"], "high": x["high"], "low": x["low"], "close": x["close"], "volume": 1.0} for x in c for k in range(12)]


def test_minutes_late_counts_only_what_came_after_the_entry():
    """The low that would have hit the stop lies in the first ten minutes: 15 minutes late never saw it, on time did."""
    c = flat()
    small = fives(c)
    i = 56 * 12
    small[i + 1] = {**small[i + 1], "low": 97.5}
    for k in range(i + 3, len(small)):
        small[k] = {**small[k], "open": 99.8, "high": 99.8, "low": 99.8, "close": 99.8}
    c = join(small, 12)
    on, late = one(c, late=15, small=small)
    assert on["r"] == pytest.approx(-1.0) and late["r"] == pytest.approx(0.0)
    low = [dict(x) for x in small]
    low[i + 6]["low"] = 97.9                                  # and one that comes after the entry does count
    assert one(join(low, 12), late=15, small=low)[1]["r"] == pytest.approx(-1.8 / 2.0)


def test_without_small_candles_there_the_trade_is_left_out():
    c = flat()
    small = fives(c)
    del small[56 * 12 + 3]
    assert one(c, late=15, small=small)[1] is None
    small = [x for x in fives(c) if not (c[56]["ts"] + 6 * M5 <= x["ts"] < c[56]["ts"] + 9 * M5)]
    assert one(c, late=15, small=small)[1] is None


def test_the_strategy_never_sees_a_cut_candle():
    c, small = walk(400)

    class Looks(Flips):
        seen = []

        def generate(self, w, position="flat", params=None):
            self.seen.append(all(b == real[b["ts"]] for b in w))
            return super().generate(w, position, params)
    real, s = {b["ts"]: b for b in c}, Looks()
    le.entered_late(s, c, {}, le.on_time(s, c, {}), 15, {}, small)
    assert all(s.seen) and len(s.seen) > 500


# ---------------------------------------------------------------- the answer

def pairs(n, on, late, spread=0.8, seed=1):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        luck = rng.gauss(0, spread)
        out.append({"symbol": "AAA", "entry_ts": T0 + i * 40 * H, "r": on + luck, "late": late + luck + rng.gauss(0, 0.05)})
    return out


def test_the_answers():
    say = lambda on, late, n=200: le.answer(pairs(n, on, late), n)["verdict"]     # noqa: E731
    assert say(0.4, 0.38) == "keeps_most" and say(0.4, 0.2) == "half" and say(0.4, 0.0) == "gone" and say(0.4, -0.3) == "gone"
    assert say(0.0, 0.0) == "cannot_tell" and say(-0.3, 0.3) == "cannot_tell"
    few = le.answer(pairs(29, 2.0, 0.0, 0.1), 29)
    assert few["verdict"] == "cannot_tell" and not few["enough"] and few["left_pct"] is None and "30 are needed" in few["why"]
    nothing = le.answer(pairs(200, 0.0, 0.0), 200)
    assert nothing["enough"] and "nothing that is clear of luck" in nothing["why"]


def test_markets_that_move_together_do_not_make_enough():
    c, _ = walk(1000)
    same = {m: c for m in ("AAA", "BBB", "CCC")}
    assert le._separate([{**p, "symbol": m} for m in same for p in pairs(20, 1, 1)], same) == pytest.approx(20, abs=0.5)


def test_what_live_would_do_follows_its_own_rule():
    """A signal ends with the next candle (``signals.make``), so one candle late there is nothing left to enter."""
    assert le.live_rule(5)["live"] == le.live_rule(15)["live"] == "enters" and le.live_rule(le.CANDLE)["live"] == "skips"
    assert all(le.live_rule(x)["live_says"].startswith("Live ") for x in (5, le.CANDLE))


def test_small_candles_are_read_only_when_they_can_tell_something(monkeypatch):
    c, small = walk(1000)
    now, since, until, reads = (T0 + 1000 * H) / 1000, c[0]["ts"], c[-1]["ts"] + H, []

    def load(source, symbol, tf, bars, closed_only=True):
        reads.append((tf, bars))
        return small
    monkeypatch.setattr(data, "load", load)
    got, why = le.small_candles("here", "AAA", 5, since, until, lambda frm: 40, now)
    assert len(got) == 12_000 and why is None and reads[0][0] == "5m" and reads[0][1] <= le.SMALL_BARS + 2
    assert le.small_candles("here", "AAA", 5, since, until, lambda frm: 29, now)[1] == "only 29 trades in the time 5-minute candles can cover"
    assert le.small_candles("here", "AAA", 5, since, until, lambda frm: 40, now + 365 * 86400)[0] == []     # too long ago for them
    assert len(reads) == 1
    monkeypatch.setattr(data, "load", lambda *a, **k: c)              # a file that gives its own candles whatever is asked
    assert "no 5-minute candles" in le.small_candles("here", "AAA", 5, since, until, lambda frm: 40, now)[1]


def test_the_whole_check_and_its_sentence():
    c, small = walk()
    s = Flips()
    got = le.check(s, {"AAA": {"candles": c, "engine": ENGINES[0]}}, state.load_config(), "here",
                   small=lambda src, sym, minutes, *_: (join(small, minutes // 5)[len(c) * 6 // (minutes // 5):], None))
    assert [r["key"] for r in got["rows"]] == ["candle", "5m", "15m"] and got["counted_as_try"] is False
    whole, five, fifteen = got["rows"]
    assert whole["trades"] > five["trades"] > 0 and five["from_ts"] > whole["from_ts"]
    # every row compares the same trades with themselves
    trades = le.on_time(s, c, ENGINES[0])
    part = [t["r"] for t in trades if t["entry_ts"] >= five["from_ts"]]
    assert five["trades"] == len(part) and five["on_time"] == pytest.approx(sum(part) / len(part), abs=1e-4)
    assert whole["not_taken"] == sum(n for _, n in whole["not_taken_why"]) > 0
    assert "for each $1 risked" in got["says"] and " R" not in got["says"] and got["verdict"] == whole["verdict"]
    with pytest.raises(le.OutOfTime):
        le.check(s, {"AAA": {"candles": c, "engine": {}}}, {}, "here", max_seconds=-1)


# ---------------------------------------------------------------- a strategy's own test, the sceptic check and the page

BODY = ("x = candles[-1]['close']\n    m = sum(c['close'] for c in candles[-20:]) / 20\n    side = 'long' if x > m else 'short'\n    "
        "if side == position:\n        return {'action': 'hold'}\n    d = 0.02 * x * (1 if side == 'long' else -1)\n    "
        "return {'action': side, 'stop': x - d, 'target': x + 3 * d}")


@pytest.fixture
def tested(strat_home, strategy_factory, monkeypatch, capsys):
    """A strategy with one recorded test, on prices of this test only."""
    c, small = walk(1500)
    s = strategy_factory(name="sample-trend", body=BODY)
    monkeypatch.setattr(spec, "get", lambda name: s if name == s.name else (_ for _ in ()).throw(spec.SpecError(f"no strategy {name}")))
    monkeypatch.setattr(data, "load", lambda src, sym, tf, bars, closed_only=True: {"1h": c, "5m": small, "15m": join(small, 3)}[tf][-bars:])
    cli.main(["backtest", "sample-trend", "--symbol", "TESTUSDT", "--data", "binance", "--bars", "1500", "--write"])
    capsys.readouterr()
    return s


def test_the_command_repeats_the_recorded_test_and_records_nothing(tested, capsys, monkeypatch):
    runs = state.read_runs()
    journal = (state.home() / "journal.jsonl").read_text() if (state.home() / "journal.jsonl").exists() else ""
    cli.main(["late-entry", "sample-trend", "--symbol", "testusdt"])
    out = json.loads(capsys.readouterr().out)
    done = [t for t in runs[-1]["trades"] if t["exit_reason"] != "end"]
    assert out["run"] == runs[-1]["n"] and out["rows"][0]["trades"] in (len(done), len(done) - 1)
    assert state.read_runs() == runs
    assert ((state.home() / "journal.jsonl").read_text() if (state.home() / "journal.jsonl").exists() else "") == journal
    kept = le.saved("sample-trend", "TESTUSDT")
    assert kept["says"] == out["says"] and kept["stale"] is False
    monkeypatch.setattr(sceptic, "files_fingerprint", lambda s: "another")
    assert le.saved("sample-trend", "TESTUSDT")["stale"] is True


def test_a_market_the_strategy_does_not_list_is_found_too(tested, capsys):
    """It lists TESTUSDT only, and has a test there; it was tested on NODE as well."""
    cli.main(["backtest", "sample-trend", "--symbol", "NODE", "--data", "binance", "--bars", "1500", "--write"])
    capsys.readouterr()
    runs = state.read_runs()
    assert "NODE" not in tested.markets and runs[-1]["symbols"] == ["NODE"]
    assert le.for_strategy("sample-trend", "NODE")["run"] == runs[-1]["n"]
    assert le.for_strategy("sample-trend", "TESTUSDT")["run"] == runs[0]["n"]
    facts = sceptic.facts(tested, "NODE")
    assert facts["run"] and facts["facts"]


def test_no_test_on_record_says_what_to_do(tested):
    with pytest.raises(ValueError, match="Run a backtest with costs on OTHER first"):
        le.for_strategy("sample-trend", "OTHER")


def test_the_sceptic_check_has_it_as_one_more_fact_and_no_verdict_moves(tested, capsys):
    before = state.read_runs()
    cli.main(["sceptic", "facts", "sample-trend", "--symbol", "TESTUSDT"])
    got = json.loads(capsys.readouterr().out)
    facts = {f["key"]: f for f in got["reruns"]["facts"]}
    assert list(facts) == ["costs_doubled_rerun", "nearby", "late_entry"]
    assert facts["late_entry"]["says"].startswith("One candle late:") and facts["late_entry"]["numbers"]["rows"][0]["key"] == "candle"
    assert state.read_runs() == before


def test_the_page_asks_for_it_and_reads_what_is_stored(tested, api, monkeypatch):
    monkeypatch.setattr(sceptic, "markets_of", lambda s: ["TESTUSDT"])
    monkeypatch.setattr(le, "in_child", lambda name, symbol: le.for_strategy(name, symbol) and None)
    url = "/api/late-entry?strategy=sample-trend&symbol=TESTUSDT"
    code, got = api(url)
    assert code == 200 and got["result"] is None and not got["job"]["running"]
    assert api("/api/late-entry", {"strategy": "sample-trend", "symbol": "OTHER"})[0] == 400
    assert api("/api/late-entry", {"strategy": "sample-trend", "symbol": "TESTUSDT"})[1]["running"]
    import time
    for _ in range(200):
        got = api(url)[1]
        if not got["job"]["running"]:
            break
        time.sleep(0.05)
    assert got["job"]["error"] is None and got["result"]["rows"][0]["key"] == "candle"
    assert api("/api/late-entry?strategy=../x&symbol=A")[0] == 404
    assert remote.GET_RIGHTS["/api/late-entry"] == "view" and remote.POST_RIGHTS["/api/late-entry"] == "never"


def test_the_page_works_it_out_in_a_process_of_its_own(strat_home, strategy_factory, tmp_path, capsys):
    """A real child, on prices from a file: what it finds is kept for the page, and what goes wrong comes back as its own plain reason."""
    c, _ = walk(400)
    strategy_factory(name="sample-trend", body=BODY)
    f = tmp_path / "prices.csv"
    f.write_text("ts,open,high,low,close,volume\n" + "".join(f"{x['ts']},{x['open']},{x['high']},{x['low']},{x['close']},1\n" for x in c))
    cli.main(["backtest", "sample-trend", "--symbol", "TESTUSDT", "--data", f"csv:{f}", "--fee-bps", "5", "--slippage-bps", "3", "--write"])
    capsys.readouterr()
    le.in_child("sample-trend", "TESTUSDT")
    got = le.saved("sample-trend", "TESTUSDT")
    assert got["rows"][0]["trades"] > 10 and got["stale"] is False
    assert [r["trades"] for r in got["rows"][1:]] == [0, 0]            # those prices are too old for small candles
    with pytest.raises(ValueError, match="Run a backtest with costs on OTHER first"):
        le.in_child("sample-trend", "OTHER")
    with pytest.raises(ValueError, match="took longer than"):
        le.in_child("sample-trend", "TESTUSDT", seconds=0.01)


@pytest.mark.parametrize("late, says", [(0.0, "the strategy's code raised KeyError"), (100.0, "the time budget for reruns was used up")])
def test_a_check_that_fails_is_said_in_the_sceptic_facts_and_stops_nothing(tested, late, says):
    """Never with the words of the error: a strategy's code may have written them."""
    run, _ = sceptic.main_run(state.read_runs("sample-trend"), "TESTUSDT", "1h")
    now = [0.0]

    def rerun(params, factor):
        return dict(run["metrics"])

    def fails(left):
        now[0] = late
        raise KeyError("read this <b>text</b>")
    rerun.late = fails
    out = sceptic.rerun_facts(run, rerun, {}, 60, clock=lambda: now[0])
    assert out["done"] and {f["key"]: f["says"] for f in out["facts"]}["late_entry"] == f"Could not run: {says}."


def test_a_rerun_is_charged_what_the_run_was(tested):
    """The stop at the US open and the event pause of the run are part of its rerun, so the trades compared are its own."""
    run, _ = sceptic.main_run(state.read_runs("sample-trend"), "TESTUSDT", "1h")
    assert sceptic.rerun_setup(tested, run, {})[0]["engine"]["open_stop"] is None
    stock = {**run, "symbols": ["NVDA"], "data_source": "phoenix", "costs": {**run["costs"], "open_stop": {"extra_r": 0.4}}}
    assert sceptic.rerun_setup(tested, stock, {})[0]["engine"]["open_stop"]["extra_r"] == 0.4
    several = {**run, "symbols": ["TESTUSDT", "NODE"]}
    assert sceptic.rerun_setup(tested, several, {})[0] is None
    assert sceptic.rerun_setup(tested, several, {}, "NODE")[0]["symbol"] == "NODE"
