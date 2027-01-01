"""The brief of an account and the fit of an idea (idea_brief.py): facts from stored files only, a plain
reason and a change for every "no", and what is not known is never a "no"."""
import copy
import sys
import time
import types
import urllib.request

import pytest

from dashboard import auto_draft, data, deployments, idea_brief as ib, inputs, markets, screen, sources, spec, state

DAY = 86_400
CRYPTO = ["BTC", "ETH", "SOL", "ZEPH", "NODE"]
STOCKS = ["AAPL", "MSFT", "NVDA"]


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def never(*a, **k):
        raise AssertionError("the brief reached for the network")
    monkeypatch.setattr(urllib.request, "urlopen", never)
    ib._files.clear()


def goal_is(monkeypatch, **more):
    g = {"connection": "demo", "account": "demo#1", "label": "Demo", "make_usd": 500.0, "lose_usd": 100.0, "made_usd": 0.0,
         "left_to_make": 500.0, "left_to_lose": 100.0, "risk_usd": 7.0, "max_open": 3, "says": "Make $500 before losing $100.", **more}
    from dashboard.goals import from_the_start
    m = types.ModuleType("dashboard.goals")
    m.from_the_start = from_the_start
    m.asked = []
    m.for_account = lambda connection=None: (m.asked.append(connection), {**g, "connection": connection or g["connection"]})[1]
    import dashboard
    monkeypatch.setitem(sys.modules, "dashboard.goals", m)
    monkeypatch.setattr(dashboard, "goals", m, raising=False)
    return m


def candles(days, tf="4h", width=1.0, dead=0):
    """``dead`` flat candles without volume first, as a source fills in before a market was listed."""
    step = data.timeframe_ms(tf)
    end = int(time.time() * 1000) // step * step
    n = int(days * 86_400_000 / step)
    out = []
    for i in range(-n - dead, 0):
        flat = i < -n
        out.append({"ts": end + i * step, "open": 100.0, "high": 100.0 if flat else 100 + width / 2,
                    "low": 100.0 if flat else 100 - width / 2, "close": 100.0, "volume": 0.0 if flat else 5.0})
    return out


def keep_candles(source, symbol, tf, rows):
    data.write_csv(ib._cache_file(source, symbol, tf), rows)


@pytest.fixture
def desk(strat_home, monkeypatch):
    """A made-up account on a venue with an open market list."""
    (strat_home / "cache").mkdir()
    state.write_json("connections.json", {"demo": {"kind": "fake", "exchange": "hyperliquid", "leverage": 2}})
    state.write_json("cache/screen-markets-hyperliquid.json", {"at": int(time.time()), "rows": [
        *({"symbol": s, "class": "crypto"} for s in CRYPTO), *({"symbol": s, "class": "stocks"} for s in STOCKS),
        {"symbol": "GOLD", "class": "commodities"}, {"symbol": "EURUSD", "class": "fx"}]})
    goal_is(monkeypatch)
    return strat_home


def direction(**more):
    return {"family": "trend", "kind": "crypto", "hold": "days", "reason": None, "timeframe": "4h", **more}


def market(symbol="BTCUSDT", kind="crypto", days=800, atr=1.0, full=True, tf="4h", **more):
    return {"symbol": symbol, "kind": kind, "long_source": "binance", "history_days": days, "timeframes": [tf], "short": True,
            "min_order_usd": 100.0, "cost_pct": 0.11, "history": {tf: {"source": "binance", "days": days, "all": full, "atr_pct": atr}}, **more}


def brief(rows=None, goal=None, venue=None, **more):
    return {"at": 0, "goal": {"risk_usd": 7.0, "left_to_lose": 100.0, "make_usd": 500.0, **(goal or {})},
            "venue": {"name": "demo", "source": "binance", "fee_bps": 3.5, "slippage_bps": 2.0, "min_order_usd": 100.0, "max_order_usd": 5000.0, **(venue or {})},
            "markets": rows if rows is not None else [market(), market("ETHUSDT")], "markets_known": True, "data": ["funding"], "running": [],
            "left_out": {"allowed": {"crypto": 0, "stocks": 0, "commodities": 0}, "other": 0}, "says": [], **more}


def says_why(got):
    """Every "no" has a reason and a change, as sentences."""
    assert got["ok"] is False and got["why"].endswith(".") and got["change"].endswith(".") and got["cause"] in ib.CHANGE_COST
    assert "\u2014" not in got["why"] + got["change"]
    return got


# ------------------------------------------------------------------ the brief

def test_an_empty_home_still_has_a_brief_that_says_what_it_does_not_know():
    b = ib.build()
    assert b["venue"]["name"] is None and b["venue"]["assumed"] and not b["markets_known"]
    assert b["goal"]["lose_usd"] == 1000.0 and b["goal"]["risk_usd"] == 100.0       # from the limits: no goal on record
    assert all(m["history_days"] is None and m["min_order_usd"] is None for m in b["markets"])
    text = " ".join(b["says"])
    assert "usual lists stand in" in text and "smallest order of this venue is not known" in text and "not known yet for" in text
    assert ib.fit(direction(), b)["ok"] and {"history", "market", "order_size"} <= set(ib.fit(direction(), b)["unknown"])


def test_the_brief_of_an_account_has_its_goal_costs_and_markets(desk):
    keep_candles("binance", "BTCUSDT", "4h", candles(700, width=2.0))
    b = ib.build()
    assert b["goal"]["label"] == "Demo" and b["goal"]["left_to_lose"] == 100.0 and b["says"][0] == "Make $500 before losing $100."
    assert (b["venue"]["fee_bps"], b["venue"]["slippage_bps"], b["venue"]["source"]) == (10.0, 5.0, "hyperliquid")
    kinds = {k: [m["symbol"] for m in b["markets"] if m["kind"] == k] for k in ib.KINDS}
    assert kinds == {"crypto": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "NODEUSDT", "ZEPHUSDT"], "stocks": STOCKS, "commodities": ["GOLD"]}
    btc, aapl = b["markets"][0], next(m for m in b["markets"] if m["symbol"] == "AAPL")
    assert btc["cost_pct"] == 0.3 and btc["long_source"] == "binance" and btc["timeframes"] == ["4h", "1d"]
    assert 699 <= btc["history_days"] <= 700 and btc["history"]["4h"]["atr_pct"] == pytest.approx(2.0)
    # a venue's own 4h history of a stock is not proven, so only the long daily one is offered
    assert aapl["long_source"] == auto_draft.LONG and aapl["timeframes"] == ["1d"]
    assert b["left_out"]["other"] == 1 and b["markets_known"]
    assert "funding" in b["data"] and "open_interest" not in b["data"]      # one month of it is no history


def test_a_goal_that_cannot_be_read_never_stops_the_brief(desk, monkeypatch):
    m = goal_is(monkeypatch)
    m.for_account = lambda connection=None: 1 / 0
    b = ib.build("demo")
    assert b["goal"]["connection"] == "demo" and "could not be read" in b["says"][0]
    assert ib.build()["venue"]["source"] == "hyperliquid"        # the only connection there is


def test_the_account_asked_for_is_the_one_in_the_brief(desk, monkeypatch):
    m = goal_is(monkeypatch)
    ib.build("demo")
    assert m.asked == ["demo"]
    b = ib.build("gone")
    assert any("not connected any more" in s for s in b["says"]) and b["venue"]["source"] is None


def test_broken_files_leave_facts_out_and_nothing_else(desk):
    for name in ("cache/screen-markets-hyperliquid.json", "approvals.json", ib.HISTORY_FILE, ib.VENUE_FILE):
        (desk / name).write_text("{not json")
    p = ib._cache_file("binance", "BTCUSDT", "4h")
    p.write_text("ts,open,high\nx,y\n")
    b = ib.build()
    assert not b["markets_known"] and b["markets"][0]["history_days"] is None


def test_a_page_never_asks_and_fresh_asks_one_list_and_survives_a_failure(desk, monkeypatch):
    asked = []

    def listing(source, fresh=False):
        asked.append((source, fresh))
        raise screen.ScreenError("busy")
    monkeypatch.setattr(screen, "market_list", listing)
    ib.build()
    assert asked == []
    b = ib.build(fresh=True)
    assert asked == [("hyperliquid", True)] and b["markets_known"]          # the kept list still counts
    assert any("could not be read again: busy" in s for s in b["says"])


def test_a_venue_that_trades_on_another_market_uses_that_ones_open_list(desk):
    (desk / "adapters").mkdir()
    (desk / "adapters" / "sample.py").write_text(
        "from dashboard.adapters import BaseAdapter\nclass Adapter(BaseAdapter):\n    BOOK_SOURCE = 'phoenix'\n")
    state.write_json("connections.json", {"demo": {"kind": "local", "adapter": "sample"}})
    state.write_json("cache/screen-markets-phoenix.json", {"at": 1, "rows": [{"symbol": "BTC", "class": "crypto"}]})
    b = ib.build()
    assert b["venue"]["source"] == "phoenix" and [m["symbol"] for m in b["markets"]] == ["BTCUSDT"]
    assert any("days old" in s for s in b["says"])


def test_the_smallest_order_comes_from_what_the_app_has_seen(desk):
    state.write_json("approvals.json", {"a": {"connection": "demo", "order": {"symbol": "BTCUSDT", "market": {"min_notional": 5}}},
                                        "b": {"connection": "other", "order": {"symbol": "ETHUSDT", "market": {"min_notional": 99}}}})
    b = ib.build()
    assert {m["min_order_usd"] for m in b["markets"]} == {5.0} and b["venue"]["min_order_usd"] == 5.0    # one figure seen: the venue's
    ib.learn_venue("demo", {"ETHUSDT": markets.Market("ETHUSDT", "ETH", min_notional=20), "bad symbol!": {"min_notional": 1}})
    got = {m["symbol"]: m["min_order_usd"] for m in ib.build()["markets"]}
    assert (got["BTCUSDT"], got["ETHUSDT"], got["SOLUSDT"]) == (5.0, 20.0, None)     # two figures: no guess for the rest


def test_only_allowed_markets_are_offered(desk):
    state.set_limit("allowed_symbols", ["BTCUSDT"])
    b = ib.build()
    assert [m["symbol"] for m in b["markets"]] == ["BTCUSDT"] and b["left_out"]["allowed"]["crypto"] == 4
    got = says_why(ib.fit(direction(), b))
    assert got["cause"] == "allowed" and "allow more crypto markets" in got["change"].lower()


def test_what_runs_is_listed_with_its_kind_and_family(desk):
    folder = spec.user_dir() / "sample-trend"
    folder.mkdir(parents=True)
    (folder / "strategy.md").write_text("---\nname: sample-trend\ntimeframe: 4h\nmarkets: [BTCUSDT]\nfamily: trend\n---\n\nTrend.\n")
    (folder / "signal.py").write_text("def generate(c, p, s):\n    return {'action': 'hold'}\n")
    deployments._save([{"strategy": "sample-trend", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "since": 1}])
    assert ib.build()["running"] == [{"name": "sample-trend", "symbol": "BTCUSDT", "kind": "crypto", "family": "trend", "mode": "paper"}]


# ------------------------------------------------------------------ how far back

def test_history_starts_at_the_first_real_candle(desk):
    keep_candles("phoenix", "AAPL", "4h", candles(100, dead=600))
    h = ib.history("phoenix", "AAPL", "4h")
    assert h["days"] in (99, 100) and h["all"] is False          # a short file proves nothing about the source


def test_measured_history_is_kept_and_a_missing_market_is_asked_again_after_a_day(desk, monkeypatch):
    b = ib.build()
    want, asked = {}, []

    def bars_of(source, symbol, timeframe, bars, stop=None):
        asked.append((source, symbol, timeframe, bars))
        want[symbol] = bars
        return {"BTCUSDT": bars, "ZEPHUSDT": 600}.get(symbol, 0)
    monkeypatch.setattr(auto_draft, "bars_of", bars_of)
    got = ib.measure_history(b, ["BTCUSDT", "ZEPHUSDT", "NODEUSDT", "NOPE"], "4h", "days")
    assert got == {"BTCUSDT": 550, "ZEPHUSDT": 100, "NODEUSDT": 0, "NOPE": None} and asked[0] == ("binance", "BTCUSDT", "4h", 3300)
    after = {m["symbol"]: m for m in ib.build()["markets"]}
    assert (after["BTCUSDT"]["history"]["4h"]["all"], after["ZEPHUSDT"]["history"]["4h"]["all"]) == (False, True)
    assert after["NODEUSDT"]["history_days"] == 0
    assert ib.history("binance", "NODEUSDT", "4h", now=time.time() + 2 * DAY)["days"] is None
    fits = ib.fit(direction(), b)       # the brief in hand knows it too
    assert "ZEPHUSDT" not in fits["markets"] and "NODEUSDT" not in fits["markets"] and "BTCUSDT" in fits["markets"]


def test_a_source_that_needs_a_key_is_never_asked(desk, monkeypatch):
    monkeypatch.setattr(auto_draft, "bars_of", lambda *a, **k: pytest.fail("asked"))
    b = brief([market()])
    b["markets"][0]["history"]["4h"]["source"] = "fortell"
    assert ib.measure_history(b, ["BTCUSDT"], "4h") == {"BTCUSDT": None}


# ------------------------------------------------------------------ fit

def test_a_direction_that_fits_says_where_the_stop_may_be():
    got = ib.fit(direction(), brief())
    assert got["ok"] and got["change"] is None and got["markets"] == ["BTCUSDT", "ETHUSDT"] and got["unknown"] == []
    assert got["stop_pct"] == [1.1, 7.0]     # 0.11% / 0.1 R; $7 at 7% away is an order of $100


@pytest.mark.parametrize("change, d, cause, words", [
    ({"rows": [market(), market("AAPL", "stocks")]}, {}, "min_markets", ("only BTCUSDT", "offers crypto")),
    ({}, {"kind": "commodities"}, "market", ("no market for commodities", "offers commodities")),
    ({"rows": [market(days=200), market("ETHUSDT", days=300)]}, {}, "history", ("needs about 550", "Wait about")),
    ({"rows": [market(tf="1d"), market("ETHUSDT", tf="1d")]}, {}, "timeframe", ("No long history of 4h", "Use 1d candles")),
    ({"rows": [market(atr=0.3), market("ETHUSDT", atr=0.3)]}, {}, "costs", ("round trip costs 0.11%", "Hold for longer")),
    ({"goal": {"risk_usd": 0.5}}, {}, "risk", ("below the smallest one here, $100.00", "Risk at least $1.10 a trade")),
    ({"venue": {"max_order_usd": 80.0}}, {}, "order_limit", ("your largest is $80.00", "at least $100.00")),
    ({"goal": {"left_to_lose": 6.5}}, {}, "room", ("One loss of $7.00", "Risk less than $2.17")),
    ({"goal": {"left_to_lose": 0.0}}, {}, "room", ("Nothing may be lost", "room to lose")),
    ({"goal": {"risk_usd": 0.5, "left_to_lose": 1.0}}, {}, "market", ("may still be lost", "smaller smallest order")),
    ({}, {"kind": "stocks", "family": "funding_positioning"}, "market", ("no market", "offers stocks")),
    ({"data": []}, {"family": "funding_positioning"}, "need", ("needs funding", "without it")),
    ({"rows": [market(short=False), market("ETHUSDT", short=False)]}, {"side": "short"}, "short", ("cannot be sold short", "long trades")),
    ({}, {"kind": "tulips"}, "need", ("not known", "another direction")),
])
def test_every_no_has_a_plain_reason_and_what_would_change_it(change, d, cause, words):
    got = says_why(ib.fit(direction(**d), brief(**change)))
    assert got["cause"] == cause and words[0] in got["why"] and words[1] in got["change"], got


def test_who_holds_what_is_only_known_where_a_source_has_it():
    b = brief([market("AAPL", "stocks", 4000, tf="1d"), market("MSFT", "stocks", 4000, tf="1d")], data=[])
    got = says_why(ib.fit(direction(family="funding_positioning", kind="stocks", timeframe="1d"), b))
    assert got["cause"] == "need" and "for stocks here" in got["why"] and got["change"] == "Pick a direction without it."


def test_an_input_of_another_price_source_does_not_count():
    b = brief([market("AAPL", "stocks", 4000, tf="1d", long_source="yahoo"), market("MSFT", "stocks", 4000, tf="1d", long_source="yahoo")],
              data_by_source={"binance": ["funding"], "yahoo": []})
    for m in b["markets"]:
        m["history"]["1d"]["source"] = "yahoo"
    assert ib.fit(direction(kind="stocks", timeframe="1d", needs=["funding"]), b)["cause"] == "need"


def test_what_is_not_known_is_never_a_no():
    m = [market(s, days=None, atr=None, min_order_usd=None, short=None) for s in ("BTCUSDT", "ETHUSDT")]
    got = ib.fit(direction(side="short"), brief(m, goal={"risk_usd": None, "left_to_lose": None}))
    assert got["ok"] and got["unknown"] == ["costs", "history", "order_size", "risk", "room", "short"]
    short = [market(s, days=100, full=False) for s in ("BTCUSDT", "ETHUSDT")]      # at least 100 days
    assert ib.fit(direction(), brief(short))["unknown"] == ["history"]


def test_the_risk_asked_for_opens_enough_markets_not_only_the_easiest():
    rows = [market(s, min_order_usd=v) for s, v in (("BTCUSDT", 100.0), ("ETHUSDT", 400.0), ("SOLUSDT", 900.0))]
    b = brief(rows, goal={"risk_usd": 0.5})
    got = says_why(ib.fit(direction(), b))
    assert got["need_risk"] == 4.4
    b["goal"]["risk_usd"] = got["need_risk"]
    assert ib.fit(direction(), b)["markets"] == ["BTCUSDT", "ETHUSDT"]


def test_a_broken_block_library_leaves_the_family_to_speak(monkeypatch):
    m = types.ModuleType("dashboard.blocks")
    m.load = lambda kind=None: [{"id": "crowded", "needs": ["open_interest"]}]
    import dashboard
    monkeypatch.setitem(sys.modules, "dashboard.blocks", m)
    monkeypatch.setattr(dashboard, "blocks", m, raising=False)
    assert ib.fit(direction(reason="crowded"), brief())["cause"] == "need"
    m.load = lambda kind=None: 1 / 0
    assert ib.fit(direction(reason="crowded"), brief())["ok"]


# ------------------------------------------------------------------ after the test

def judged(**more):
    return {"cost_r": 0.06, "gross_r": 0.2, "drop_r": 5.0, "drop_usd": 35.0,
            "markets": {"BTCUSDT": {"cost_r": 0.06}, "ETHUSDT": {"stop_pct": 2.0}}, **more}


def test_a_tested_idea_that_fits():
    got = ib.fit_after(judged(), brief())
    assert got["ok"] and got["unknown"] == [] and got["markets"] == ["BTCUSDT", "ETHUSDT"]


@pytest.mark.parametrize("j, goal, cause, words", [
    ({"cost_r": 0.15}, {}, "costs", ("$0.15 of each $1 risked", "wider stops")),
    ({"drop_r": 20.0}, {}, "room", ("$140.00 at your size", "Risk $4.95 or less")),
    ({"drop_r": None, "drop_usd": -130.0}, {}, "room", ("$130.00 at your size", "or less")),
    ({"drop_r": 12.0}, {"left_to_lose": 0.0}, "room", ("$0.00 may still be lost", "more room")),
    ({"markets": {"BTCUSDT": {"stop_pct": 10.0}, "ETHUSDT": {"stop_pct": 12.0}}}, {}, "risk", ("below the smallest one", "at least $12.00")),
    ({"markets": {"BTCUSDT": {"stop_pct": 70.0}, "ETHUSDT": {"stop_pct": 80.0}}}, {"left_to_lose": 60.0}, "market", ("larger risk does not fit", "smaller smallest")),
])
def test_measured_facts_say_no_with_a_change(j, goal, cause, words):
    got = says_why(ib.fit_after(judged(**j), brief(goal=goal)))
    assert got["cause"] == cause and words[0] in got["why"] and words[1] in got["change"], got


def test_a_large_edge_may_carry_larger_costs_and_missing_measures_are_not_a_no():
    assert ib.fit_after(judged(cost_r=0.15, gross_r=0.6), brief())["ok"]
    got = ib.fit_after({}, brief())
    assert got["ok"] and got["unknown"] == ["costs", "room"]
    assert ib.fit_after(judged(cost_r=float("nan")), brief())["unknown"] == ["costs"]


def test_the_drop_follows_todays_risk_not_the_one_of_the_test():
    b = brief(goal={"risk_usd": 3.5})
    assert ib.fit_after(judged(drop_r=20.0, drop_usd=140.0, markets={}), b)["ok"]


# ------------------------------------------------------------------ nothing fits

def test_something_fits_says_nothing():
    assert ib.nothing_fits(brief()) is None


def test_nothing_fits_names_the_cheapest_change_and_it_really_opens_something():
    b = brief(goal={"risk_usd": 0.5})
    said = ib.nothing_fits(b)
    assert said == "Nothing fits this account now; the cheapest change is to risk at least $1.10 a trade."
    b["goal"]["risk_usd"] = 1.1
    assert ib.nothing_fits(b) is None


def test_a_change_that_only_meets_the_next_no_is_said_to_be_a_first_step():
    b = brief(goal={"risk_usd": 0.5}, venue={"max_order_usd": 80.0})
    assert ib.nothing_fits(b, [direction()]) == ("Nothing fits this account now, and no single change is enough; "
                                                 "the first step is to allow orders of at least $100.00 in your limits.")


def test_a_direction_that_leaves_parts_open_is_asked_with_the_usual_ones():
    got = ib.fit(direction(hold=None, family=None), brief())
    assert got["ok"] and got["why"] == "2 crypto markets fit."


def test_asking_changes_neither_the_brief_nor_the_direction():
    b, d = brief(goal={"risk_usd": 0.5}), direction()
    was = copy.deepcopy((b, d))
    ib.nothing_fits(b, [d])
    ib.fit(d, b)
    ib.fit_after(judged(), b)
    assert (b, d) == was
