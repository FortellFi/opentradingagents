"""Offline tests for the floor-hit odds (dashboard/floor_odds.py).

Nothing here touches a venue or the network: the Monte Carlo is pure, and the state readers
are driven from an in-memory journal, from a temporary OPENTRADINGAGENTS_HOME, and from a
fake trader object. The random seed is fixed, so every probability below is exact for this
implementation and the suite is deterministic.
"""
import math

from dashboard import floor_odds as fo


# --------------------------------------------------------------- gambler's ruin ground truth

def _ruin_within_n(k, n):
    """Exact probability that a symmetric +-1 walk starting at distance ``k`` from the floor
    reaches the floor within ``n`` steps. Computed by dynamic programming over the full state
    distribution (an absorbing barrier at 0), so it is a true reference, not another sample."""
    # state = distance to the floor; 0 is absorbing (floor reached)
    dist = {k: 1.0}
    absorbed = 0.0
    for _ in range(n):
        nxt = {}
        for d, p in dist.items():
            for step in (+1, -1):
                nd = d + step
                if nd <= 0:
                    absorbed += p * 0.5
                else:
                    nxt[nd] = nxt.get(nd, 0.0) + p * 0.5
        dist = nxt
    return absorbed


def test_coin_flip_matches_gamblers_ruin():
    # A 1R-win / 1R-loss coin flip, risk 1 unit a trade, room = 5 units. The simulated chance
    # of reaching the floor within N trades must track the exact random-walk probability.
    for k, n in [(5, 50), (3, 20), (8, 60), (4, 30)]:
        res = fo.simulate(room_left_usd=float(k), risk_per_trade_usd=1.0,
                          r_multiples=[1.0, -1.0], n_trades=n, paths=20000, seed=fo.SEED)
        exact = _ruin_within_n(k, n)
        assert abs(res["prob"] - exact) < 0.02, (k, n, res["prob"], exact)


def test_exact_small_cases_are_deterministic():
    # Every trade loses exactly 1R; room 1 at risk 1 is gone on the first trade.
    res = fo.simulate(1.0, 1.0, [-1.0], n_trades=10, paths=100)
    assert res["prob"] == 1.0 and res["median_trades_to_floor"] == 1
    # Room 3 at 1R losses needs 3 trades; two is not enough, so it is never reached.
    res = fo.simulate(3.0, 1.0, [-1.0], n_trades=2, paths=100)
    assert res["prob"] == 0.0 and res["median_trades_to_floor"] is None
    # All winners can never reach the floor.
    res = fo.simulate(5.0, 1.0, [1.0, 2.0], n_trades=50, paths=100)
    assert res["prob"] == 0.0


def test_smaller_risk_lowers_the_odds():
    rows = fo.odds_table(room_left_usd=20.0, max_risk_per_trade_usd=4.0,
                         r_multiples=[1.0, 1.0, -1.0, -1.0, -2.0], n_trades=50, paths=4000)
    probs = [r["prob"] for r in rows]           # rows are 100%, 75%, 50% of the limit
    assert probs == sorted(probs, reverse=True)  # less risk per trade, lower chance of ruin
    assert rows[0]["risk_per_trade_usd"] == 4.0 and rows[-1]["risk_per_trade_usd"] == 2.0


def test_zero_or_negative_room_is_certain():
    assert fo.simulate(0.0, 2.0, [1.0, -1.0])["prob"] == 1.0
    assert fo.simulate(-5.0, 2.0, [1.0, -1.0])["median_trades_to_floor"] == 0


def test_determinism_with_seed():
    a = fo.odds_table(15.0, 3.0, [1.0, -1.0, -1.5, 2.0], seed=fo.SEED)
    b = fo.odds_table(15.0, 3.0, [1.0, -1.0, -1.5, 2.0], seed=fo.SEED)
    assert a == b
    c = fo.odds_table(15.0, 3.0, [1.0, -1.0, -1.5, 2.0], seed=fo.SEED + 1)
    assert c != a   # a different seed is a different (still deterministic) draw


# --------------------------------------------------------------- fallback order and labels

def test_fallback_prefers_live_then_paper_then_backtest():
    live = [0.5, -1.0, 2.0, -1.0, 0.3]      # >= MIN_TRADES
    paper = [1.0] * 10
    backtest = [-0.5] * 10
    assert fo.gather_r_multiples(live, paper, backtest)["source"] == "live"
    assert fo.gather_r_multiples([], paper, backtest)["source"] == "paper"
    assert fo.gather_r_multiples([], [], backtest)["source"] == "backtest"
    # Too few live trades falls through to paper, not a thin live sample.
    assert fo.gather_r_multiples([1.0, -1.0], paper, backtest)["source"] == "paper"


def test_no_trades_says_not_enough():
    out = fo.gather_r_multiples([], [], [])
    assert out["source"] is None and out["r"] == []
    rep = fo.account_report(room_to_floor=100.0, venue_loss_room=None,
                            max_risk_per_trade_usd=10.0, r_multiples=[], source=None)
    assert rep["ok"] is False and "not enough trades" in rep["says"].lower()


def test_report_uses_smaller_of_the_two_rooms():
    # Venue closes the account sooner than the user's own floor: the venue binds.
    rep = fo.account_report(room_to_floor=500.0, venue_loss_room=120.0,
                            max_risk_per_trade_usd=20.0,
                            r_multiples=[1.0, -1.0, -1.0, 2.0, -1.5, 0.5], source="live")
    assert rep["ok"] is True
    assert rep["room_left_usd"] == 120.0 and rep["room_basis"] == "the venue"
    # And the other way round: the user's floor is the nearer line.
    rep2 = fo.account_report(room_to_floor=80.0, venue_loss_room=400.0,
                             max_risk_per_trade_usd=20.0,
                             r_multiples=[1.0, -1.0, -1.0, 2.0, -1.5, 0.5], source="live")
    assert rep2["room_left_usd"] == 80.0 and rep2["room_basis"] == "your floor"


def test_report_needs_a_risk_limit_and_a_room():
    assert fo.account_report(room_to_floor=None, venue_loss_room=None,
                             max_risk_per_trade_usd=10.0,
                             r_multiples=[1.0] * 6, source="backtest")["ok"] is False
    assert fo.account_report(room_to_floor=100.0, venue_loss_room=None,
                             max_risk_per_trade_usd=None,
                             r_multiples=[1.0] * 6, source="backtest")["ok"] is False


# --------------------------------------------------------------- reading R from the journal

def test_live_r_multiples_from_journal():
    rows = [
        {"event": "opened", "connection": "c", "strategy": "s", "symbol": "BTCUSDT",
         "side": "long", "entry": 100.0, "stop": 90.0, "qty": 2.0},     # risk = 20
        {"event": "closed", "connection": "c", "strategy": "s", "symbol": "BTCUSDT",
         "side": "long", "entry": 100.0, "qty": 2.0, "pnl": 40.0},      # +2R
        {"event": "opened", "connection": "c", "strategy": "s", "symbol": "ETHUSDT",
         "side": "short", "entry": 50.0, "stop": 55.0, "qty": 1.0},     # risk = 5
        {"event": "closed", "connection": "c", "strategy": "s", "symbol": "ETHUSDT",
         "side": "short", "entry": 50.0, "qty": 1.0, "pnl": -5.0},      # -1R
        {"event": "closed", "connection": "c", "strategy": "s", "symbol": "XRPUSDT",
         "side": "long", "entry": 1.0, "qty": 1.0, "pnl": 1.0},         # no matching open: skipped
    ]
    assert fo.live_r_multiples(rows) == [2.0, -1.0]
    # The strategy filter keeps only deployed strategies.
    assert fo.live_r_multiples(rows, strategies={"other"}) == []


def test_live_r_multiples_handle_newest_first_journal():
    # The trade journal is served newest-first; the join must still pair each close with its
    # open. Two round trips, their four events reversed in time order.
    rows = [
        {"at": 1, "event": "opened", "connection": "c", "strategy": "s", "symbol": "BTCUSDT",
         "side": "long", "entry": 100.0, "stop": 90.0, "qty": 1.0},
        {"at": 2, "event": "closed", "connection": "c", "strategy": "s", "symbol": "BTCUSDT",
         "side": "long", "entry": 100.0, "qty": 1.0, "pnl": 20.0},   # +2R
        {"at": 3, "event": "opened", "connection": "c", "strategy": "s", "symbol": "BTCUSDT",
         "side": "long", "entry": 100.0, "stop": 90.0, "qty": 1.0},
        {"at": 4, "event": "closed", "connection": "c", "strategy": "s", "symbol": "BTCUSDT",
         "side": "long", "entry": 100.0, "qty": 1.0, "pnl": -10.0},  # -1R
    ]
    assert fo.live_r_multiples(list(reversed(rows))) == [2.0, -1.0]


def test_trade_r_multiples_skips_open_trades():
    trades = [{"r": 1.5, "exit_reason": "target"}, {"r": -1.0, "exit_reason": "stop"},
              {"r": 0.0, "exit_reason": "end"}]   # still open
    assert fo.trade_r_multiples(trades) == [1.5, -1.0]


def test_median_trades_to_floor_is_reported():
    res = fo.simulate(2.0, 1.0, [-1.0], n_trades=10, paths=50)
    assert res["prob"] == 1.0 and res["median_trades_to_floor"] == 2
    assert not math.isnan(res["median_trades_to_floor"])
