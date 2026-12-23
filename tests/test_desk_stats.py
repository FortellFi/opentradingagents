"""The Desk's read-only scorecards, aggregated from the trade journal.

The function is pure: it takes journal rows and returns per-strategy realised P&L and win%,
an account equity series and today's closed trades. These tests feed it rows directly and
also prove the live endpoint serves the same shape from a trader journal on disk.
"""
import json

from dashboard import desk_stats, trader


DAY = 86400


def _closed(at, strategy, symbol, pnl, side="long", connection="demo"):
    return {"at": at, "event": "closed", "strategy": strategy, "symbol": symbol,
            "side": side, "pnl": pnl, "connection": connection, "qty": 1, "entry": 100, "exit": 101}


def test_per_strategy_wins_losses_and_realised_pnl():
    now = 10 * DAY + 5000
    rows = [
        _closed(now - 100, "coppock", "ONDOUSDT", 0.45),
        _closed(now - 200, "coppock", "ONDOUSDT", -0.10),
        _closed(now - 300, "coppock", "ONDOUSDT", 0.30),
        _closed(now - 400, "fisher", "XRPUSDT", -0.61),
    ]
    out = desk_stats.scorecards(rows, now=now)
    cop = out["strategies"]["coppock"]
    assert cop["trades"] == 3
    assert cop["wins"] == 2 and cop["losses"] == 1
    assert cop["win_pct"] == round(2 / 3 * 100, 1)
    assert cop["realised_pnl"] == 0.65
    fish = out["strategies"]["fisher"]
    assert fish["realised_pnl"] == -0.61 and fish["win_pct"] == 0.0


def test_order_does_not_matter_equity_accumulates_in_time_order():
    now = 10 * DAY
    # handed newest-first, as the live journal() returns it
    rows = [_closed(now - 100, "s", "A", 2.0), _closed(now - 300, "s", "A", 1.0),
            _closed(now - 200, "s", "A", -0.5)]
    out = desk_stats.scorecards(rows, now=now)
    assert [p[1] for p in out["equity"]] == [1.0, 0.5, 2.5]           # +1, -0.5, +2
    assert out["totals"]["realised_pnl"] == 2.5


def test_a_close_with_no_pnl_counts_as_a_trade_but_not_a_win_or_loss():
    now = 10 * DAY
    rows = [_closed(now - 100, "s", "A", None), _closed(now - 200, "s", "A", 1.0)]
    out = desk_stats.scorecards(rows, now=now)
    sc = out["strategies"]["s"]
    assert sc["trades"] == 2
    assert sc["wins"] == 1 and sc["losses"] == 0
    assert sc["win_pct"] == 100.0                 # 1 of 1 decided, the None is not counted
    assert sc["realised_pnl"] == 1.0
    assert len(out["equity"]) == 1                # only the decided close moves equity


def test_today_closed_is_only_trades_since_the_utc_day_started():
    now = 10 * DAY + 50000
    rows = [_closed(now - 100, "s", "A", 0.2),            # today
            _closed(now - 60000, "s", "B", 0.3)]          # before 00:00 UTC
    out = desk_stats.scorecards(rows, now=now)
    syms = [t["symbol"] for t in out["today_closed"]]
    assert syms == ["A"]


def test_only_closed_events_are_aggregated():
    now = 10 * DAY
    rows = [{"at": now - 10, "event": "opened", "strategy": "s", "symbol": "A"},
            {"at": now - 20, "event": "rejected", "strategy": "s", "symbol": "A"},
            _closed(now - 30, "s", "A", 1.5)]
    out = desk_stats.scorecards(rows, now=now)
    assert out["strategies"]["s"]["trades"] == 1


def test_empty_journal_is_empty_not_an_error():
    out = desk_stats.scorecards([], now=10 * DAY)
    assert out["strategies"] == {} and out["equity"] == []
    assert out["totals"]["realised_pnl"] == 0.0 and out["totals"]["win_pct"] is None


def test_the_endpoint_serves_the_same_shape_from_a_real_journal(strat_home):
    """The live endpoint reads the trader's journal on disk and hands it to the same pure
    function. Write two closes through the real journal writer and read them back."""
    trader._journal("closed", strategy="s", symbol="A", side="long", pnl=1.25, connection="demo")
    trader._journal("closed", strategy="s", symbol="A", side="short", pnl=-0.25, connection="demo")
    out = desk_stats.scorecards(trader.journal(1_000_000))
    sc = out["strategies"]["s"]
    assert sc["trades"] == 2 and sc["wins"] == 1 and sc["losses"] == 1
    assert sc["realised_pnl"] == 1.0


def test_a_nan_pnl_never_reaches_a_sum_or_the_page():
    assert desk_stats._is_num(float("nan")) is False and desk_stats._is_num(float("inf")) is False
    rows = [{"at": 1, "event": "closed", "connection": "c", "strategy": "s", "symbol": "A", "pnl": 10.0},
            {"at": 2, "event": "closed", "connection": "c", "strategy": "s", "symbol": "A", "pnl": float("nan")},
            {"at": 3, "event": "closed", "connection": "c", "strategy": "s", "symbol": "A", "pnl": 3.0}]
    out = desk_stats.scorecards(rows, now=86_400)
    json.dumps(out, allow_nan=False)   # NaN is not valid JSON: this raises if one got through
