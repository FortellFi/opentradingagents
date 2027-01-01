"""The paper track: the permanent control group, and whether it is ready for real money."""
import json
import time

import pytest

from dashboard import deployments, paper, state, trader

DAY = 86_400_000


def daily(n, drift=0.004, start=100.0, end_ms=None):
    """n daily bars ending yesterday, so they are all closed."""
    end = end_ms if end_ms is not None else (int(time.time() * 1000) // DAY) * DAY - DAY
    out, price = [], start
    for i in range(n):
        o = price
        c = max(1.0, o * (1 + drift * (1 if i % 3 else -2)))
        out.append({"ts": end - (n - 1 - i) * DAY, "open": o, "high": max(o, c) * 1.01,
                    "low": min(o, c) * 0.99, "close": c, "volume": 1.0})
        price = c
    return out


@pytest.fixture
def papered(strategy_factory):
    """A built strategy already on paper, with its start date pushed back by `days`."""
    def make(days=60, body=None):
        s = strategy_factory(
            name="a-paper-one", lookback=50,
            body=body or ("return {'action': 'long', 'stop': candles[-1]['close'] * 0.97}"
                          " if position == 'flat' else {'action': 'flat'}"))
        deployments.send_to_paper(s.name, "BTCUSDT")
        items = deployments.load()
        items[0]["since"] = int(time.time()) - days * 86_400
        state.write_json(deployments.FILE, items)
        return s
    return make


# ----------------------------------------------------------------- readiness, in plain words

@pytest.mark.parametrize("days,trades,says", [
    (2, 18, "Not yet - needs 28 more days and 2 more trades."),
    (29, 25, "Not yet - needs 1 more day."),
    (45, 19, "Not yet - needs 1 more trade."),
    (45, 31, "Ready for real money."),
])
def test_readiness_says_exactly_what_is_missing(days, trades, says):
    r = paper.readiness({"days": float(days), "trades": trades}, state.DEFAULT_CONFIG)
    assert r["says"] == says
    assert r["ready"] is (days >= 30 and trades >= 20)


def test_a_losing_forward_test_is_not_ready_however_long_it_ran():
    """Enough days and enough trades, but it lost money the whole time -- the one thing this
    gate exists to stop. "Ready for real money." over a loss is exactly the wrong claim."""
    r = paper.readiness({"days": 60.0, "trades": 40, "metrics": {"return_pct": -3.2}},
                        state.DEFAULT_CONFIG)
    assert r["ready"] is False
    assert r["says"] == "Not yet - lost 3.2% on paper."
    assert r["return_pct"] == -3.2 and r["profit_need"] == 0.0


def test_a_winning_forward_test_that_cleared_the_other_gates_is_ready():
    r = paper.readiness({"days": 60.0, "trades": 40, "metrics": {"return_pct": 6.4}},
                        state.DEFAULT_CONFIG)
    assert r["ready"] is True and r["says"] == "Ready for real money."


def test_break_even_is_not_a_loss_so_it_still_passes():
    """0.0 means "must not have lost money", not "must have made money": break-even passes."""
    r = paper.readiness({"days": 60.0, "trades": 40, "metrics": {"return_pct": 0.0}},
                        state.DEFAULT_CONFIG)
    assert r["ready"] is True


def test_a_loss_and_a_shortfall_are_both_named():
    r = paper.readiness({"days": 10.0, "trades": 5, "metrics": {"return_pct": -1.5}},
                        state.DEFAULT_CONFIG)
    assert r["ready"] is False
    assert r["says"] == ("Not yet - needs 20 more days and 15 more trades, "
                         "and lost 1.5% on paper.")


# ----------------------------------------------------------------- the track itself

def test_paper_measures_only_what_happened_since_it_started(papered):
    """The whole point of the control: a backtest covers all of history, paper covers only
    the part the user has actually been watching."""
    s = papered(days=60)
    candles = daily(400)
    t = paper.track(s.name, "BTCUSDT", state.load_config(), candles=candles)
    assert t["bars"] < 400                      # not the whole series
    assert t["from_ts"] >= t["since"] * 1000
    assert 59 <= t["days"] <= 61
    assert t["metrics"]["trades"] > 0
    assert t["complete"] is True                # the candles reach back past the start


def test_paper_and_the_backtest_use_the_same_engine(papered):
    """Comparing the two is the product. Two different simulators would make the comparison
    meaningless, so paper is the backtester run over a later window, not a second one. Paper
    charges the venue's default costs, so the comparison run must charge the same ones."""
    from dashboard import backtest, costs as costs_mod
    cfg = state.load_config()
    s = papered(days=60)
    candles = daily(400)
    t = paper.track(s.name, "BTCUSDT", cfg, candles=candles)
    charged = costs_mod.charge(cfg, s.name, "BTCUSDT")
    costs = {k: charged[k] for k in ("fee_bps", "slippage_bps")}
    start = next(i for i, c in enumerate(candles) if c["ts"] >= t["since"] * 1000)
    # a paper record started now charges funding too, so the comparison run charges the very same
    # settlements, read the same way
    from dashboard import data, funding
    assert t["costs"]["model"] == backtest.COSTS_MODEL
    plan = costs_mod.charge(cfg, s.name, "BTCUSDT", source=s.data or cfg["data"]["source"])["funding"]
    fund = funding.events_for(plan, "BTCUSDT", candles[0]["ts"], candles[-1]["ts"] + data.timeframe_ms(s.timeframe))
    assert fund["events"]
    same = backtest.run(s, candles[start - s.lookback:], oos_fraction=0.0,
                        trade_from_ts=candles[start]["ts"], funding_events=fund["events"], **costs)
    assert t["metrics"] == same["all"]


def test_a_track_that_just_started_says_so_rather_than_inventing_a_number(papered):
    s = papered(days=0)
    t = paper.track(s.name, "BTCUSDT", state.load_config(), candles=daily(400))
    assert t["metrics"] is None
    # not 0: the engine was never run over this window, so nothing counted the trades, and
    # a printed 0 beside a row that is holding a position is a claim rather than a count
    assert t["trades"] is None
    assert "Too early to say anything yet" in t["says"]


def test_paper_decides_on_the_history_before_it_started(papered):
    """The live signal sees the strategy's full lookback. Paper used to see only the bars
    since its start, so a strategy needing 50 bars of history could not act for 50 bars --
    8 days on 4h candles, 50 days for a 300-bar lookback -- and said nothing meanwhile."""
    s = papered(days=10, body="return {'action': 'long', 'stop': candles[-1]['close'] * 0.97}"
                              " if position == 'flat' and len(candles) >= 50 else {'action': 'flat'}")
    candles = daily(400)
    t = paper.track(s.name, "BTCUSDT", state.load_config(), candles=candles)
    assert t["warmup_bars"] == s.lookback
    assert t["trades"] > 0                       # it acted within its first 10 days
    assert t["metrics"] is None                  # ...but 10 bars is still too few to score


def test_warm_up_never_trades(papered):
    """History is for deciding, not for counting: nothing entered before the start date."""
    from dashboard import backtest
    s = papered(days=60)
    candles = daily(400)
    start = next(i for i, c in enumerate(candles) if c["ts"] >= (time.time() - 60 * 86_400) * 1000)
    res = backtest.run(s, candles, oos_fraction=0.0, trade_from_ts=candles[start]["ts"])
    assert res["trades"] and min(t["entry_ts"] for t in res["trades"]) >= candles[start]["ts"]
    assert res["bars"] == len(candles) - start and res["warmup_bars"] == start
    assert res["equity_curve"][0][0] >= candles[start]["ts"]


def test_without_a_start_the_engine_is_unchanged(papered):
    from dashboard import backtest
    s = papered(days=60)
    candles = daily(400)
    assert backtest.run(s, candles)["all"] == backtest.run(s, candles, trade_from_ts=None)["all"]
    assert backtest.run(s, candles, trade_from_ts=candles[0]["ts"])["all"] == backtest.run(s, candles)["all"]


def test_the_track_says_what_paper_holds_now(papered):
    """The row needs the paper position, not the backtest's: the backtest over all history
    can be in a trade opened weeks before paper started."""
    s = papered(days=60, body="return {'action': 'long', 'stop': candles[-1]['close'] * 0.5}"
                              " if position == 'flat' else {'action': 'hold'}")
    t = paper.track(s.name, "BTCUSDT", state.load_config(), candles=daily(400))
    assert t["position"]["side"] == "long"
    assert t["position"]["entry_ts"] >= t["since"] * 1000


def test_paper_running_longer_than_the_candles_says_it_is_incomplete(papered):
    """A year of paper and a month of candles is not a year of results, and the number must
    not pretend otherwise."""
    s = papered(days=400)
    t = paper.track(s.name, "BTCUSDT", state.load_config(), candles=daily(90))
    assert t["complete"] is False
    assert t["days"] >= 399


def test_paper_that_outran_its_prices_is_never_ready(papered):
    """A track that has run longer than the prices on hand is judged on its latest part only.
    It passes days, trades and profit there, and still must not read as ready for real money."""
    # in after a down bar, out after the two up bars that follow it: a steady winner here
    s = papered(days=400, body=(
        "c = candles\n    up = [x['close'] > x['open'] for x in c[-2:]]\n    "
        "if position == 'flat' and not up[-1]:\n        "
        "return {'action': 'long', 'stop': c[-1]['close'] * 0.97}\n    "
        "return {'action': 'flat'} if position == 'long' and all(up) else {'action': 'hold'}"))
    t = paper.track(s.name, "BTCUSDT", state.load_config(), candles=daily(200))
    assert t["complete"] is False
    assert t["trades"] >= 20 and t["metrics"]["return_pct"] > 0
    r = paper.readiness(t, state.DEFAULT_CONFIG)
    assert r["ready"] is False and r["covers_whole_run"] is False
    assert r["says"].startswith("Not yet - the prices on hand cover only the last ")
    assert "days of the 400 days it has run, so the whole run cannot be checked." in r["says"]


def test_a_short_window_reads_in_hours():
    t = {"days": 30.0, "trades": 40, "metrics": {"return_pct": 5.0}, "complete": False,
         "since": 1_000_000, "from_ts": (1_000_000 + int(29.5 * 86_400)) * 1000}
    r = paper.readiness(t, state.DEFAULT_CONFIG)
    assert r["says"] == ("Not yet - the prices on hand cover only the last 12 hours of the "
                         "30 days it has run, so the whole run cannot be checked.")
    # the same track covering its whole run is ready, as before
    assert paper.readiness({**t, "complete": True}, state.DEFAULT_CONFIG)["ready"] is True


def test_paper_charges_the_venue_cost_by_default(papered):
    """A forward test on the default config is never costless: the same candles, run with the
    venue's default fee and slippage, come out lower than with no costs at all. A paper BTC
    strategy that looked like +14.9% costless was -66.6% once real costs were charged."""
    from dashboard import backtest, costs as costs_mod
    cfg = state.load_config()                   # default execution: fee_bps/slippage_bps 0
    s = papered(days=60)
    candles = daily(400)
    t = paper.track(s.name, "BTCUSDT", cfg, candles=candles)

    charged = costs_mod.charge(cfg, s.name, "BTCUSDT")
    costs = {k: charged[k] for k in ("fee_bps", "slippage_bps")}
    assert costs["fee_bps"] > 0 and costs["slippage_bps"] > 0
    assert t["fee_bps"] == costs["fee_bps"] and t["slippage_bps"] == costs["slippage_bps"]

    start = next(i for i, c in enumerate(candles) if c["ts"] >= t["since"] * 1000)
    free = backtest.run(s, candles[start - s.lookback:], oos_fraction=0.0,
                        trade_from_ts=candles[start]["ts"])          # fee/slippage default to 0
    assert t["metrics"]["trades"] == free["all"]["trades"]           # same trades, just costed
    assert t["metrics"]["return_pct"] < free["all"]["return_pct"]    # costs drag the result down


def test_an_explicit_fee_wins_over_the_venue_default(papered):
    """A user who pins a positive fee in config gets exactly that, not the venue default."""
    cfg = state.load_config()
    cfg["execution"]["fee_bps"] = 25.0
    cfg["execution"]["slippage_bps"] = 7.0
    s = papered(days=60)
    t = paper.track(s.name, "BTCUSDT", cfg, candles=daily(400))
    assert t["fee_bps"] == 25.0 and t["slippage_bps"] == 7.0


def test_a_strategy_not_on_paper_has_no_track(built):
    with pytest.raises(ValueError, match="not running on paper"):
        paper.track(built.name, "BTCUSDT", state.load_config())


# ----------------------------------------------------------------- the gate on real money

def test_real_money_waits_for_the_forward_test(papered, monkeypatch):
    s = papered(days=3)
    monkeypatch.setattr(paper, "track", lambda *a, **k: {"days": 3.0, "trades": 2})
    with pytest.raises(ValueError, match="not ready for real money"):
        paper.check_ready(s.name, "BTCUSDT", state.load_config())


def test_someone_who_has_read_the_number_can_go_anyway(papered, monkeypatch):
    s = papered(days=3)
    monkeypatch.setattr(paper, "track", lambda *a, **k: {"days": 3.0, "trades": 2})
    r = paper.check_ready(s.name, "BTCUSDT", state.load_config(), anyway=True)
    assert r["ready"] is False                  # it still says so; it just does not block


def test_a_ready_track_passes_the_gate(papered, monkeypatch):
    s = papered(days=90)
    monkeypatch.setattr(paper, "track", lambda *a, **k: {"days": 90.0, "trades": 44})
    assert paper.check_ready(s.name, "BTCUSDT", state.load_config())["ready"] is True


# ----------------------------------------------------------------- live keeps its control

def test_a_live_strategy_still_has_a_paper_row(papered, monkeypatch):
    """Step 3 keeps listing it, tagged with where else it is running, because paper is the
    control for the live result. The mock drops live strategies, which is the bug."""
    s = papered(days=60)
    state.write_json(trader.CONNECTIONS,
                     {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    deployments.go_live(s.name, "BTCUSDT", "demo")
    monkeypatch.setattr(paper, "track", lambda st, sy, cfg, **k: {"strategy": st, "symbol": sy,
                                                                  "days": 60.0, "trades": 40})
    rows = paper.tracks(state.load_config())
    assert len(rows) == 1
    assert rows[0]["also_live_on"] == ["demo"]
    assert rows[0]["readiness"]["ready"] is True


def test_one_broken_data_source_does_not_hide_the_other_tracks(papered, monkeypatch):
    s = papered(days=60)
    monkeypatch.setattr(paper, "track", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no network")))
    rows = paper.tracks(state.load_config())
    assert rows[0]["error"] == "no network" and rows[0]["strategy"] == s.name


def test_the_track_names_the_last_trade_that_closed(papered):
    """"3 trades" with no "when" cannot tell a strategy that traded this morning from one
    that last did anything in March."""
    from dashboard import paper
    assert paper._last_trade([]) is None
    assert paper._last_trade([{"exit_reason": "end", "side": "long", "entry": 1.0, "qty": 1.0,
                               "exit_ts": 1, "pnl": 0.0, "r": 0.0}]) is None
    got = paper._last_trade([
        {"exit_reason": "target", "side": "short", "entry": 100.0, "qty": 2.0,
         "exit_ts": 1796985540000, "pnl": 4.0, "r": 0.28},
        {"exit_reason": "end", "side": "long", "entry": 100.0, "qty": 1.0,
         "exit_ts": 1796985600000, "pnl": 9.0, "r": 1.0},      # still open: not a last trade
    ])
    assert got["exit_reason"] == "target" and got["side"] == "short"
    assert got["exit_ts"] == 1796985540000
    assert got["pnl_pct"] == 2.0                                # 4 on 200 of entry value


def test_readiness_carries_the_numbers_not_only_the_shortfall(papered):
    from dashboard import paper, state
    cfg = state.load_config()
    r = paper.readiness({"days": 3.0, "trades": 5}, cfg)
    assert r["days"] == 3 and r["days_need"] == cfg["promotion"]["paper_days_min"]
    assert r["trades"] == 5 and r["trades_need"] == cfg["promotion"]["paper_trades_min"]
    assert not r["ready"]


def test_the_detail_of_a_track_carries_its_trades_and_the_list_does_not(papered, monkeypatch):
    """One page lists every paper trade; the list of tracks is polled every minute and shows
    five numbers a row. The trades go to the one that asks."""
    s = papered(days=60)
    candles = daily(400)
    monkeypatch.setattr(paper, "_candles_for", lambda *a, **k: candles)
    cfg = state.load_config()

    listed = paper.tracks(cfg)[0]
    assert "closed" not in listed
    assert listed["trades"] >= 1                 # the count, not the list

    one = paper.detail(s.name, "btcusdt", cfg)
    assert len(one["closed"]) == one["trades"]
    assert {"side", "entry", "exit", "pnl", "r", "exit_reason"} <= set(one["closed"][0])
    assert one["readiness"]["days_need"] == 30   # and the gates the page draws
    assert one["also_live_on"] == []


def test_a_paper_track_reads_the_prices_of_the_venue_it_trades_on(papered, monkeypatch):
    """Paper read the config default (Binance) even after the strategy was set to trade on
    Fortell. Binance does not list stocks or venue-only coins, so every such row showed
    "HTTP Error 400". It reads what the live card reads, from the shared candle cache."""
    from dashboard import dashboard as live
    s = papered(days=60)
    candles = daily(400)
    state.write_json(trader.CONNECTIONS, {"fv": {"kind": "fortell"}})
    monkeypatch.setattr(live, "_entry_for", lambda strategy, symbol: {
        "strategy": strategy, "symbol": symbol, "trade": {"connection": "fv", "mode": "auto"}})
    asked = []
    monkeypatch.setattr(live, "_load_candles", lambda source, symbol, tf: asked.append(source) or candles)
    row = paper.tracks(state.load_config())[0]
    assert "error" not in row and asked == ["fortell"]

    # not trading anywhere: the config default, as before
    monkeypatch.setattr(live, "_entry_for", lambda strategy, symbol: None)
    asked.clear()
    paper.tracks(state.load_config())
    assert asked == [state.load_config()["data"]["source"]]


# ----------------------------------------------------- the dashboard's door to real money

def _promote(post_body, monkeypatch, papered):
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer
    from dashboard import dashboard, deployments
    s = papered(days=3)
    monkeypatch.setattr(paper, "track", lambda *a, **k: {"days": 3.0, "trades": 2})
    went = []
    monkeypatch.setattr(deployments, "go_live", lambda *a, **k: went.append(a) or {"mode": "live"})
    live = dashboard.Live(state.load_config())
    handler = type("H", (dashboard._Handler,), {"live": live, "token": "t", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    body = {"strategy": s.name, "symbol": "BTCUSDT", "to": "live", "venue": "v", **post_body}
    req = urllib.request.Request(f"http://127.0.0.1:{handler.port}/api/promote", method="POST",
                                 data=json.dumps(body).encode(),
                                 headers={"X-Opentradingagents-Token": "t", "Sec-Fetch-Site": "same-origin"})
    try:
        try:
            r = urllib.request.urlopen(req)
            return r.status, json.loads(r.read()), went
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read()), went
    finally:
        srv.shutdown()


def test_the_page_gets_a_structured_not_ready_answer(papered, monkeypatch):
    status, body, went = _promote({}, monkeypatch, papered)
    assert status == 409 and body["not_ready"] is True
    assert body["missing"] == {"days": 27, "trades": 18}
    assert "--anyway" not in body["error"] and "Not yet" in body["error"]
    assert went == []                                   # nothing went live


def test_the_page_goes_live_when_the_person_says_anyway(papered, monkeypatch):
    status, body, went = _promote({"anyway": True}, monkeypatch, papered)
    assert status == 200 and body["promoted"] == {"mode": "live"} and len(went) == 1


def test_paper_is_judged_against_the_same_backtest_the_page_names(monkeypatch):
    """The page compares paper with a run that charged costs, on paper's own market when there is
    one. The server's win rate verdict has to read the same run, or the page contradicts itself."""
    def run(n, sym, fee, win, verdict="pass"):
        return {"n": n, "symbols": [sym], "costs": {"fee_bps": fee, "slippage_bps": 0},
                "verdict": verdict, "metrics": {"win_rate": win}}
    runs = [run(1, "BTCUSDT", 4.5, 0.41), run(2, "BTCUSDT", 0, 0.70), run(3, "ETHUSDT", 4.5, 0.55)]
    monkeypatch.setattr(state, "read_runs", lambda strategy=None: runs)
    t = {"symbol": "BTCUSDT", "metrics": {"trades": 20, "wins": 8}}
    assert paper._vs_backtest("s", t)["run_n"] == 1                  # not the free one, not ETH
    assert paper._pick_run(runs[1:2], "BTCUSDT")["n"] == 2          # a free run only when alone
    assert paper._pick_run(runs, "SOLUSDT")["n"] == 3               # no run on this market: last costed pass


def test_recent_trades_shape_cap_and_agreement():
    """The short recent list the Desk paper card reads: newest closed trades only, capped, each
    {w, pct, at}; the open 'end' trade is dropped; and the per-trade pcts sum to the run's return
    on the paper balance, so the sparkline, the win/loss marks and the headline agree."""
    trades = [{"exit_ts": 1_700_000_000_000 + i * 1000, "pnl": (i - 25) * 4.0,
               "exit_reason": "target", "r": 0.1} for i in range(60)]
    trades.append({"exit_ts": 1_700_100_000_000, "pnl": 9999.0, "exit_reason": "end", "r": 9.0})
    out = paper._recent_trades(trades)
    assert len(out) == paper._RECENT_MAX == 40                      # capped to the newest 40
    assert all(set(t) == {"w", "pct", "at"} for t in out)          # exactly the shape the card reads
    assert out[-1]["at"] == trades[59]["exit_ts"]                  # newest last, the open trade left out
    assert all(t["w"] == (c["pnl"] > 0) for t, c in zip(out, trades[20:60]))
    # each pct is the trade's PnL as a percent of the 10,000 paper balance
    assert out[0]["pct"] == pytest.approx(trades[20]["pnl"] / 10_000.0 * 100, abs=1e-6)
    # the cumulative of the sent pcts equals the return those same closed trades make on 10,000
    net = sum(c["pnl"] for c in trades[20:60])
    assert sum(t["pct"] for t in out) == pytest.approx(net / 10_000.0 * 100, abs=1e-4)
    assert paper._recent_trades([]) == [] and paper._recent_trades(None) == []


def test_a_card_with_more_trades_than_its_line_shows_the_whole_return():
    """The card gets the newest 40 trades: their sum is not the return of a longer run."""
    from pathlib import Path
    from dashboard import paper as paper_mod
    js = (Path(paper_mod.__file__).parent / "static" / "desk-v3.js").read_text()
    assert "r.trades > r.recent.length && r.ret != null" in js
