"""Funding and open interest as optional inputs beside price (dashboard/inputs.py).

All offline: a made-up source (demo-exchange) and small made-up venue replies."""
import io
import json
import urllib.error

import pytest

from dashboard import backtest, cli, data, deployments, inputs, ratelimit, spec, state
from dashboard.providers import binance_futures, hyperliquid

H = 3_600_000
T0 = 1_700_006_400_000          # a whole hour, so candle closes are whole hours too


def hourly(n, start=T0):
    return [{"ts": start + i * H, "open": 100.0 + i % 5, "high": 102.0 + i % 5, "low": 98.0 + i % 5,
             "close": 100.5 + i % 5, "volume": 1.0} for i in range(n)]


def close(c):
    return c["ts"] + H


@pytest.fixture(autouse=True)
def fresh_series():
    inputs._reset()
    yield
    inputs._reset()


class Venue:
    """A made-up venue: rows are (known_at, value); a read sees only rows known by its end."""

    def __init__(self, funding=(), open_interest=()):
        self.rows = {"funding": sorted(funding), "open_interest": sorted(open_interest)}
        self.calls = []
        self.fail = False

    def fetcher(self, name):
        def fetch(symbol, start_ms, end_ms, timeout):
            self.calls.append((name, start_ms, end_ms, timeout))
            if self.fail:
                raise ValueError("demo-exchange is down")
            return [r for r in self.rows[name] if start_ms - 9 * H <= r[0] <= end_ms]
        return fetch


@pytest.fixture
def venue(monkeypatch):
    v = Venue()
    monkeypatch.setitem(data.INPUT_SOURCES, "demo-exchange", {
        "label": "demo-exchange perpetual", "note": None,
        "history": {"funding": "made up", "open_interest": "made up"},
        "funding": v.fetcher("funding"), "open_interest": v.fetcher("open_interest")})
    return v


@pytest.fixture
def reader(strategy_factory):
    """A strategy that reads both inputs and goes long whenever funding is negative."""
    return strategy_factory(
        name="sample-trend", extra_front="inputs: [funding, open_interest]\n",
        body="f = candles[-1].get('funding')\n    "
             "if f is not None and f < 0:\n        "
             "return {'action': 'long', 'stop': candles[-1]['close'] * 0.95, 'reason': 'crowd is short'}\n    "
             "return {'action': 'flat', 'reason': 'funding not negative'}")


# ------------------------------------------------------------------ nothing asked, nothing done

def test_a_strategy_without_inputs_gets_the_same_list_and_no_read(strategy_factory, monkeypatch):
    s = strategy_factory(name="plain-one")
    monkeypatch.setattr(data, "input_source", lambda *a: pytest.fail("no input read expected"))
    candles = hourly(60)
    out, rep = inputs.attach(s, "binance", "ZEPHUSDT", candles, live=True)
    assert out is candles and rep is None
    assert s.inputs == [] and "funding" not in candles[0]


def test_show_and_the_signal_are_unchanged_without_inputs(strategy_factory, capsys):
    s = strategy_factory(name="plain-two", body="return {'action': 'long', 'stop': 1.0, 'reason': 'x'}")
    assert s.generate(hourly(60), "flat") == {"action": "long", "stop": 1.0, "target": None, "reason": "x"}
    cli.main(["show", s.name])
    assert "inputs" not in json.loads(capsys.readouterr().out)


# ------------------------------------------------------------------ the timing rule

def test_a_value_known_one_ms_after_the_close_never_appears(reader, venue):
    c = hourly(20)
    venue.rows["funding"] = [(close(c[5]) + 1, -3.0)]
    venue.rows["open_interest"] = [(close(c[8]), 500.0)]
    out, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c)
    assert out[5]["funding"] is None and out[6]["funding"] == -3.0
    assert out[7]["open_interest"] is None and out[8]["open_interest"] == 500.0   # at the close: known
    assert "funding" not in c[6]                                                   # input list untouched


def test_binance_funding_is_known_a_minute_after_settlement_and_scaled_to_8h():
    rows = [{"fundingTime": T0 - 8 * H, "fundingRate": "0.00090000"},        # first: period unknown, left out
            {"fundingTime": T0 + 1, "fundingRate": "0.00010000"},            # 8 h period
            {"fundingTime": T0 + 4 * H + 2, "fundingRate": "0.00010000"},    # 4 h period: doubled
            {"fundingTime": T0 + 12 * H + 1, "fundingRate": "-0.00020000"}]  # 8 h period
    got = binance_futures.funding_rows(rows)
    assert [t for t, _ in got] == [T0 + 60_000, T0 + 4 * H + 60_000, T0 + 12 * H + 60_000]
    assert [round(v, 9) for _, v in got] == [1.0, 2.0, -2.0]
    # a settlement at 08:00:00.001 is not on the candle that closes at 08:00, nor at 08:00:59.999
    assert inputs.value_at(got, T0 + 59_999, 12 * H) is None
    assert inputs.value_at(got, T0 + 60_000, 12 * H) == 1.0


def test_hyperliquid_hourly_funding_times_eight_is_per_8h():
    got = hyperliquid.funding_rows([{"coin": "ZEPH", "fundingRate": "0.0000125", "premium": "0", "time": T0 + 31}])
    assert got == [(T0 + 60_000, pytest.approx(1.0))]


def test_binance_open_interest_is_used_one_period_after_its_stamp():
    got = binance_futures.oi_rows([{"sumOpenInterest": "120.5", "timestamp": T0}])
    assert got == [(T0 + H, 120.5)]


def test_cutting_the_history_changes_no_earlier_candle(reader, venue):
    c = hourly(48)
    venue.rows["funding"] = [(T0 + k * 8 * H + 60_000 + 7, (-1) ** k * 0.5) for k in range(7)]
    venue.rows["open_interest"] = [(T0 + k * H + H, 1000.0 + k) for k in range(49)]
    full, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c)
    for cut in (5, 17, 30, 47):
        inputs._reset()
        state_cut = close(c[cut])
        keep = Venue([r for r in venue.rows["funding"] if r[0] <= state_cut],
                     [r for r in venue.rows["open_interest"] if r[0] <= state_cut])
        data.INPUT_SOURCES["demo-exchange"].update(funding=keep.fetcher("funding"),
                                                    open_interest=keep.fetcher("open_interest"))
        part, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c[:cut + 1])
        for a, b in zip(part, full):
            assert (a["funding"], a["open_interest"]) == (b["funding"], b["open_interest"])


def test_live_at_each_close_agrees_with_the_backtest_afterwards(reader, venue):
    c = hourly(30)
    venue.rows["funding"] = [(T0 + k * 4 * H + 60_013, k - 3.0) for k in range(9)]
    venue.rows["open_interest"] = [(T0 + k * H + H, 50.0 + k) for k in range(31)]
    seen = []
    for i in range(len(c)):
        now = (close(c[i]) + 2_000) / 1000.0           # the engine reads two seconds after the close
        out, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c[:i + 1], live=True, now=now)
        seen.append((out[-1]["funding"], out[-1]["open_interest"]))
    inputs._reset()
    later, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c)
    assert seen == [(x["funding"], x["open_interest"]) for x in later]


def test_a_value_older_than_its_max_age_is_unknown(reader, venue):
    c = hourly(20)
    venue.rows["funding"] = [(T0, 4.0)]
    venue.rows["open_interest"] = [(T0, 9.0)]
    out, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c)
    assert out[11]["funding"] == 4.0 and out[12]["funding"] is None      # closes 12 h, then 13 h after
    assert out[1]["open_interest"] == 9.0 and out[2]["open_interest"] is None


# ------------------------------------------------------------------ no trade on a missing value

def test_an_unknown_input_holds_a_new_position_but_not_an_exit(strategy_factory):
    s = strategy_factory(name="sample-flip", extra_front="inputs: [funding]\n",
                         extra="WANT = {}\n",
                         body="return {'action': params.get('want', 'long'), 'stop': 1.0, 'reason': 'rule'}")
    c = hourly(60)
    blank = [dict(x, funding=None) for x in c]
    held = s.generate(blank, "flat", {"want": "long"})
    assert held["action"] == "hold" and "funding not known" in held["reason"] and "long wanted" in held["reason"]
    assert s.generate(blank, "long", {"want": "short"})["action"] == "hold"     # no flip either
    assert s.generate(blank, "long", {"want": "flat"})["action"] == "flat"      # an exit passes
    assert s.generate(blank, "long", {"want": "long"})["action"] == "long"      # already in it
    known = [dict(x, funding=-1.0) for x in c]
    assert s.generate(known, "flat", {"want": "long"})["action"] == "long"


def test_a_backtest_opens_nothing_before_the_input_is_known(reader, venue):
    c = hourly(120)
    venue.rows["funding"] = [(close(c[80]) - 5, -2.0)] + [(close(c[80]) + k * 8 * H, -2.0) for k in range(1, 6)]
    venue.rows["open_interest"] = [(close(x), 10.0) for x in c]
    out, rep = inputs.attach(reader, "demo-exchange", "ZEPH", c)
    res = backtest.run(reader, out, oos_fraction=0.0, wf_blocks=0)
    assert res["trades"] and min(t["entry_ts"] for t in res["trades"]) > c[80]["ts"]
    inputs.into_result(res, rep)
    assert res["inputs"]["funding"]["known_bars"] == 40
    assert res["inputs"]["funding"]["says"] == "funding covers the last 1.7 of 5.0 days"
    assert any("opened nothing" in w for w in res["warnings"])


# ------------------------------------------------------------------ live never blocks on a read

def test_live_keeps_cached_values_when_a_read_fails_and_waits_before_retrying(reader, venue):
    c = hourly(10)
    venue.rows["funding"] = [(close(c[8]) - 60_000, -1.0)]
    venue.rows["open_interest"] = [(close(c[9]) - 1, 5.0)]
    now = close(c[9]) / 1000.0 + 2
    inputs.attach(reader, "demo-exchange", "ZEPH", c, live=True, now=now)
    venue.fail = True
    nxt = c + hourly(1, start=c[-1]["ts"] + H)
    out, rep = inputs.attach(reader, "demo-exchange", "ZEPH", nxt, live=True, now=now + 3600)
    assert out[-1]["funding"] == -1.0                                  # still fresh: kept
    assert out[-1]["open_interest"] == 5.0                             # 1 h old, max 2 h
    assert "down" in rep["funding"]["read_error"]
    assert all(call[3] == inputs.LIVE_TIMEOUT_S for call in venue.calls)
    n = len(venue.calls)
    inputs.attach(reader, "demo-exchange", "ZEPH", nxt, live=True, now=now + 3610)
    assert len(venue.calls) == n                                       # no retry within a minute
    late = nxt + hourly(2, start=nxt[-1]["ts"] + H)
    out, _ = inputs.attach(reader, "demo-exchange", "ZEPH", late, live=True, now=now + 3 * 3600)
    assert out[-1]["open_interest"] is None                            # too old now: unknown
    assert reader.generate(out, "flat")["action"] in ("hold", "flat")


def test_a_backtest_says_when_a_read_fails(reader, venue):
    venue.fail = True
    with pytest.raises(inputs.InputsError, match="could not be read: demo-exchange is down"):
        inputs.attach(reader, "demo-exchange", "ZEPH", hourly(10))


def test_a_second_read_extends_the_cache_from_its_end(reader, venue):
    c = hourly(10 * 24)
    venue.rows["funding"] = [(T0 + k * 8 * H, 1.0) for k in range(31)]
    venue.rows["open_interest"] = [(T0 + k * H, 1.0) for k in range(241)]
    now = close(c[-1]) / 1000.0 + 2
    inputs.attach(reader, "demo-exchange", "ZEPH", c, now=now)
    first = [x for x in venue.calls if x[0] == "funding"]
    assert len(first) == 2 and first[0][1] == close(c[-1]) + 2000 - inputs.TAIL_MS   # newest first
    inputs._reset()                                                    # a new process: disk cache only
    venue.calls.clear()
    inputs.attach(reader, "demo-exchange", "ZEPH", c, now=now + 600)
    again = [x for x in venue.calls if x[0] == "funding"]
    assert len(again) == 1 and again[0][1] == close(c[-1]) + 2000 - inputs.OVERLAP_MS


# ------------------------------------------------------------------ the sources and the errors

def test_a_source_without_the_input_names_the_ones_that_have_it(reader, strategy_factory):
    with pytest.raises(inputs.InputsError) as e:
        inputs.require(reader, "phoenix")
    assert "binance" in str(e.value) and "--data" in str(e.value)
    oi = strategy_factory(name="sample-oi", extra_front="inputs: [open_interest]\n")
    with pytest.raises(inputs.InputsError, match="Sources with open interest: binance\\."):
        inputs.require(oi, "hyperliquid")
    fu = strategy_factory(name="sample-fu", extra_front="inputs: [funding]\n")
    inputs.require(fu, "tradexyz")


def test_paper_refuses_a_price_source_without_the_input(strategy_factory, monkeypatch):
    s = strategy_factory(name="sample-paper", extra_front="inputs: [funding]\ndata: yahoo\n")
    monkeypatch.setattr(spec, "get", lambda name: s)
    with pytest.raises(ValueError, match="the yahoo source has none"):
        deployments.send_to_paper(s.name, "ZEPH")
    assert deployments.load() == []


@pytest.mark.parametrize("front,msg", [
    ("inputs: [funding, gossip]\n", "unknown 'gossip'"),
    ("inputs: [funding, funding]\n", "twice"),
    ("inputs: funding\n", "must be a list"),
    ("inputs: [funding]\nuniverse: {kind: basket, symbols: [AAA, BBB]}\n", "single-symbol"),
])
def test_validate_checks_the_names(strategy_factory, front, msg):
    with pytest.raises(spec.SpecError, match=msg):
        strategy_factory(name="sample-bad", extra_front=front)


def test_list_inputs_shows_each_source_and_its_limits(capsys):
    cli.main(["list", "--inputs"])
    out = json.loads(capsys.readouterr().out)
    assert out["sources"]["binance"]["open_interest"].endswith("the last 29 days only (Binance keeps one month)")
    assert out["sources"]["hyperliquid"]["open_interest"] is None
    assert "only the current value" in out["sources"]["hyperliquid"]["why_not"]["open_interest"]
    assert out["sources"]["phoenix"] == {"funding": None, "open_interest": None}
    assert out["inputs"]["funding"]["max_age_hours"] == 12.0


# ------------------------------------------------------------------ the venue replies

class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_binance_funding_pages_forward_from_seventeen_hours_before(monkeypatch):
    sent = []
    pages = [[{"fundingTime": T0 + 1, "fundingRate": "0.0001"}, {"fundingTime": T0 + 8 * H + 1, "fundingRate": "0.0001"}],
             [{"fundingTime": T0 + 16 * H + 1, "fundingRate": "-0.0001"}]]

    def urlopen(req, timeout):
        sent.append((req.full_url, req.headers.get("User-agent"), timeout))
        return Reply(json.dumps(pages[len(sent) - 1]).encode())
    monkeypatch.setattr(binance_futures, "FUNDING_PAGE", 2)
    monkeypatch.setattr(binance_futures, "_funding_bucket", type("B", (), {"acquire": lambda self: None})())
    monkeypatch.setattr(binance_futures.urllib.request, "urlopen", urlopen)
    got = binance_futures.funding("zephusdt", T0 + 17 * H, T0 + 20 * H, timeout=5.0)
    assert f"startTime={T0}&" in sent[0][0] and "symbol=ZEPHUSDT" in sent[0][0]
    assert f"startTime={T0 + 8 * H + 2}&" in sent[1][0] and sent[0][2] == 5.0
    assert [round(v, 9) for _, v in got] == [1.0, -1.0]


def test_binance_open_interest_asks_for_29_days_at_most_in_windows(monkeypatch):
    sent = []
    monkeypatch.setattr(binance_futures, "_oi_bucket", type("B", (), {"acquire": lambda self: None})())
    monkeypatch.setattr(binance_futures.urllib.request, "urlopen",
                        lambda req, timeout: sent.append(req.full_url) or Reply(b"[]"))
    now = T0 + 100 * 86_400_000
    binance_futures.open_interest("ZEPHUSDT", T0, now, now_ms=now)
    assert len(sent) == 2 and f"startTime={now - 29 * 86_400_000}&" in sent[0]


def test_a_429_from_binance_futures_blocks_later_calls(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 429, "busy", {"Retry-After": "120"}, io.BytesIO(b"{}"))
    monkeypatch.setattr(binance_futures, "_funding_bucket", type("B", (), {"acquire": lambda self: None})())
    monkeypatch.setattr(binance_futures.urllib.request, "urlopen", urlopen)
    with pytest.raises(ValueError, match="429"):
        binance_futures.funding("ZEPHUSDT", T0, T0 + H)
    monkeypatch.setattr(binance_futures.urllib.request, "urlopen", lambda *a, **k: pytest.fail("blocked"))
    with pytest.raises(ValueError, match="rate-limited"):
        binance_futures.funding("ZEPHUSDT", T0, T0 + H)
    ratelimit.clear(binance_futures.VENUE)


def test_hyperliquid_funding_pages_by_the_last_time(monkeypatch):
    bodies = []
    pages = [[{"coin": "xyz:ZEPH", "fundingRate": "0.00001", "time": T0 + 10}, {"coin": "xyz:ZEPH", "fundingRate": "0.00001", "time": T0 + H + 9}],
             []]

    def urlopen(req, timeout):
        bodies.append(json.loads(req.data))
        return Reply(json.dumps(pages[len(bodies) - 1]).encode())
    monkeypatch.setattr(hyperliquid, "FUNDING_PAGE", 2)
    monkeypatch.setattr(hyperliquid, "_funding_bucket", type("B", (), {"acquire": lambda self: None})())
    monkeypatch.setattr(hyperliquid.urllib.request, "urlopen", urlopen)
    got = hyperliquid.funding("ZEPH", T0 + H, T0 + 3 * H, dex="xyz")
    assert bodies[0] == {"type": "fundingHistory", "coin": "xyz:ZEPH", "startTime": T0, "endTime": T0 + 3 * H}
    assert bodies[1]["startTime"] == T0 + H + 10 and len(got) == 2


# ------------------------------------------------------------------ end to end, offline

LOCAL = '''
T0 = 1_700_006_400
def candles(symbol, timeframe, bars):
    return [[T0 + i * 3600, 100 + i % 9, 103 + i % 9, 97 + i % 9, 100 + (i * 7) % 9, 1] for i in range(300)]

def funding(symbol, start_ms, end_ms):
    # settlements every 8 h from candle 150 on, known a minute after; made-up values
    return [{"known_at": (T0 + 150 * 3600 + k * 28800 + 60) * 1000, "value": (-1) ** k * 0.8} for k in range(20)]
'''


@pytest.fixture
def demo_exchange(strat_home):
    (strat_home / "data").mkdir(parents=True, exist_ok=True)
    (strat_home / "data" / "demo-exchange.py").write_text(LOCAL)
    return "demo-exchange"


def test_a_backtest_reports_the_inputs_it_used(strategy_factory, demo_exchange, capsys):
    s = strategy_factory(
        name="sample-carry", extra_front=f"inputs: [funding]\ndata: {demo_exchange}\n",
        body="f = candles[-1].get('funding')\n    "
             "if f is not None and f < 0:\n        "
             "return {'action': 'long', 'stop': candles[-1]['close'] * 0.9, 'reason': 'crowd short'}\n    "
             "return {'action': 'flat', 'reason': 'no'}")
    cli.main(["backtest", s.name, "--symbol", "ZEPH", "--bars", "300", "--venue", "binance", "--trades"])
    out = json.loads(capsys.readouterr().out)
    assert out["inputs"]["used"] == ["funding"] and out["inputs"]["source"] == demo_exchange
    assert out["inputs"]["funding"]["known_bars"] == 150 and out["inputs"]["funding"]["missing_pct"] == 50.0
    assert "funding covers the last" in out["inputs"]["funding"]["says"]
    assert out["trades"] and all(t["entry_ts"] >= 1_700_006_400_000 + 150 * H for t in out["trades"])
    assert state.read_runs(s.name)[-1]["inputs"]["used"] == ["funding"]
    cli.main(["list", "--inputs"])
    listed = json.loads(capsys.readouterr().out)["sources"][demo_exchange]
    assert listed["funding"].startswith("your own source") and listed["open_interest"] is None


def test_the_live_card_and_the_strategy_page_show_the_inputs(strategy_factory, demo_exchange, strat_home):
    from dashboard import dashboard, strategy_page
    early = LOCAL.replace("150 * 3600", "0 * 3600").replace("range(20)", "range(10)")   # ends at candle ~80
    (strat_home / "data" / "demo-early.py").write_text(early)
    s = strategy_factory(name="sample-card", extra_front="inputs: [funding]\ndata: demo-early\n",
                         body="side = 'short' if position == 'long' else 'long'\n    "
                              "return {'action': side, 'stop': candles[-1]['close'] * (0.9 if side == 'long' else 1.1), "
                              "'reason': 'turn'}")
    candles = data.load("demo-early", "ZEPH", "1h", 300)
    item, _ = dashboard.evaluate(s, "ZEPH", candles, state.load_config(), log=False, source="demo-early")
    assert item["inputs"]["funding"]["known_pct"] == 26.7   # 8 h after its last value: the next one was due
    assert item["inputs"]["funding"]["value"] is None          # the feed ended long ago: unknown now
    assert item["signal"]["action"] == "hold" and "funding not known" in item["signal"]["reason"]
    page = strategy_page.info(s.name)
    assert page["inputs"][0]["name"] == "funding" and page["inputs"][0]["from"] == "your own source demo-early"
    plain = strategy_factory(name="sample-plain")
    assert "inputs" not in strategy_page.info(plain.name)


def test_validate_runs_the_signal_with_known_and_unknown_inputs(strategy_factory, capsys):
    s = strategy_factory(name="sample-val", extra_front="inputs: [funding, open_interest]\n",
                         body="assert 'funding' in candles[-1] and 'open_interest' in candles[-1]\n    "
                              "return {'action': 'hold'}")
    cli.main(["validate", s.name])
    row = json.loads(capsys.readouterr().out)[0]
    assert row["ok"] is True and "warnings" not in row          # binance, the default, has both


# ------------------------------------------------------------------ what a review found

def test_a_four_hour_market_has_no_wrongly_scaled_value_anywhere(reader, monkeypatch):
    """The newest part is read first, then the older one: the seam must not keep a guess."""
    every = [{"fundingTime": T0 + k * 4 * H + 1, "fundingRate": "0.0001"} for k in range(-10, 70)]

    def get(path, params, bucket, timeout):
        return [r for r in every if params["startTime"] <= r["fundingTime"] <= params["endTime"]]
    monkeypatch.setattr(binance_futures, "_get", get)
    now = T0 / 1000 + 260 * 3600
    got = inputs.series("binance", "funding", "ZEPHUSDT", T0, now=now)["rows"]
    assert len(got) > 60 and {round(v, 9) for _, v in got} == {2.0}
    assert got[0][0] <= T0


def test_a_value_is_dropped_once_the_next_one_was_due():
    rows = [(T0 + k * H, float(k)) for k in range(5)]                      # hourly, then it stops
    assert inputs.value_at(rows, T0 + 5 * H - 1, 12 * H) == 4.0
    assert inputs.value_at(rows, T0 + 5 * H, 12 * H) is None               # not 12 h of an old value
    hole = [(T0 + k * 8 * H, 1.0) for k in (0, 1, 2, 4, 5)]                # one settlement missing
    assert inputs.value_at(hole, T0 + 24 * H + 120_000, 12 * H) is None
    assert inputs.value_at(hole, T0 + 39 * H, 12 * H) == 1.0


def test_a_failed_live_read_never_uses_a_value_the_backtest_would_not(reader, venue):
    c = hourly(30)
    venue.rows["funding"] = [(T0 + k * H, float(k)) for k in range(40)]
    venue.rows["open_interest"] = [(T0 + k * H, 1.0) for k in range(40)]
    inputs.attach(reader, "demo-exchange", "ZEPH", c[:20], live=True, now=close(c[19]) / 1000 + 2)
    venue.fail = True
    live, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c[:24], live=True, now=close(c[23]) / 1000 + 2)
    venue.fail = False
    inputs._reset()
    later, _ = inputs.attach(reader, "demo-exchange", "ZEPH", c, now=close(c[-1]) / 1000 + 600)
    assert live[-1]["funding"] is None
    assert all(a["funding"] in (None, b["funding"]) for a, b in zip(live, later))


def test_a_venue_that_hangs_costs_one_timeout_not_one_per_market(reader, venue, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(inputs.time, "monotonic", lambda: clock.__setitem__(0, clock[0] + 5) or clock[0])
    venue.fail = True
    c, now = hourly(10), T0 / 1000 + 10 * 3600 + 2
    for sym in ("AAA", "BBB", "CCC", "DDD"):
        out, rep = inputs.attach(reader, "demo-exchange", sym, c, live=True, now=now)
        assert out[-1]["funding"] is None and rep["funding"]["read_error"]
    assert len(venue.calls) == 1
    inputs.attach(reader, "demo-exchange", "AAA", c, live=True, now=now + 61)
    assert len(venue.calls) == 2


def test_one_market_with_a_quick_error_does_not_pause_the_others(reader, venue):
    c, now = hourly(10), T0 / 1000 + 10 * 3600 + 2
    venue.fail = True
    inputs.attach(reader, "demo-exchange", "AAA", c, live=True, now=now)
    venue.fail = False
    venue.rows["funding"] = [(T0 + k * H, 1.0) for k in range(12)]
    out, _ = inputs.attach(reader, "demo-exchange", "BBB", c, live=True, now=now)
    assert out[-1]["funding"] == 1.0


def test_hourly_funding_is_read_once_an_hour_and_never_late(reader, venue, monkeypatch):
    monkeypatch.setitem(data.INPUT_SOURCES["demo-exchange"], "hourly", ("funding",))
    venue.rows["funding"] = [(T0 + k * H + 60_000, float(k)) for k in range(30)]
    start, reads = T0 + 20 * H, []
    for minute in range(0, 130):
        end = start + minute * 60_000
        venue.calls.clear()
        rows = inputs.series("demo-exchange", "funding", "ZEPH", T0, live=True, now=end / 1000 + 2)["rows"]
        reads += [minute] * bool(venue.calls)
        assert inputs.value_at(rows, end, 12 * H) == (19.0 + (minute + 59) // 60)
    assert reads == [0, 1, 61, 121]


def test_the_cache_is_replaced_in_one_step(reader, venue):
    venue.rows["funding"] = [(T0 + k * H, 0.1 * k) for k in range(12)]
    inputs.attach(reader, "demo-exchange", "ZEPH", hourly(10), now=T0 / 1000 + 10 * 3600)
    files = sorted(p.name for p in (state.home() / "cache").glob("inputs-*"))
    assert files and all(f.endswith(".json") for f in files)          # no temporary file left
    (state.home() / "cache" / files[0]).write_text('{"rows": [[1,')   # damaged: read again, not trusted
    inputs._reset()
    out, _ = inputs.attach(reader, "demo-exchange", "ZEPH", hourly(10), now=T0 / 1000 + 10 * 3600)
    assert out[-1]["funding"] is not None


@pytest.mark.parametrize("name", ["../outside", "../../outside", "sub/../../outside", "ABS", "..", ".hidden", ""])
def test_a_source_name_cannot_run_a_file_outside_the_data_folder(name, tmp_path):
    ran = state.home() / "ran"
    code = f"open({str(ran)!r}, 'w').close()\ndef candles(*a): return []\ndef funding(*a): return []\n"
    (state.home() / "data" / "sub").mkdir(parents=True, exist_ok=True)
    for f in (state.home() / "outside.py", state.home().parent / "outside.py", tmp_path / "outside.py",
              state.home() / "data" / ".hidden.py"):
        f.write_text(code)
    name = str(tmp_path / "outside") if name == "ABS" else name
    assert data.input_source(name) is None
    with pytest.raises(ValueError, match="unknown data source"):
        data.load(name, "ZEPH", "1h", 10)
    assert not ran.exists()
