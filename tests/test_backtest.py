from dashboard import backtest


def test_no_lookahead(strategy_factory, candles):
    """generate() must never see a bar beyond the one it is deciding on."""
    s = strategy_factory(body="SEEN.append(candles[-1]['ts']); return {'action': 'hold'}", extra="SEEN = []")
    s.generate(candles[:60])  # load the module
    seen = s._generate.__globals__["SEEN"]
    seen.clear()
    backtest.run(s, candles)
    ts = [c["ts"] for c in candles]
    # each call's newest bar is strictly increasing and never the final bar (nothing left to fill on)
    assert seen == sorted(set(seen))
    assert seen[-1] == ts[-2]


def test_stop_loss_costs_one_r_without_fees(strategy_factory, candles):
    body = ("p = candles[-1]['close']\n    "
            "return {'action': 'long', 'stop': p - 0.01, 'target': None} if position == 'flat' else {'action': 'hold'}")
    s = strategy_factory(body=body)
    res = backtest.run(s, candles, fee_bps=0, slippage_bps=0)
    stops = [t for t in res["trades"] if t["exit_reason"] in ("stop", "stop_gap")]
    assert stops, "expected stop-outs with a 0.01 stop"
    assert all(t["r"] <= -0.999 for t in stops if t["exit_reason"] == "stop")


def test_costs_reduce_pnl(strategy_factory, candles):
    body = ("p = candles[-1]['close']\n    "
            "return {'action': 'long' if (candles[-1]['ts'] // 3600000) % 2 else 'flat', 'stop': p * 0.9}")
    s = strategy_factory(body=body)
    free = backtest.run(s, candles, fee_bps=0, slippage_bps=0)["all"]["net_pnl"]
    costly = backtest.run(s, candles, fee_bps=10, slippage_bps=5)["all"]["net_pnl"]
    assert costly < free


def test_short_disabled(strategy_factory, candles):
    s = strategy_factory(body="p = candles[-1]['close']\n    return {'action': 'short', 'stop': p * 1.1}",
                         risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": False})
    assert backtest.run(s, candles)["all"]["trades"] == 0


# ---------------------------------------------------------------- walk-forward

TF = 3_600_000


def _bars(n, tf=TF):
    return [{"ts": i * tf, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0}
            for i in range(n)]


def test_wf_block_boundaries_and_gap_exact():
    """Every block starts exactly one embargo after its segment, and the gaps are exact."""
    n, seg, gap = 100, 20, 3
    traded = _bars(n)
    curve = [10_000.0 + i for i in range(n)]  # strictly rising, so every block is positive
    wf = backtest.walk_forward([], curve, traded, TF, blocks=5, min_gap_bars=gap)
    assert wf["blocks"] == 5
    assert wf["gap_bars"] == gap
    assert wf["block_bars"] == seg
    for j, b in enumerate(wf["results"]):
        lo = j * seg + gap
        hi = (j + 1) * seg if j < 4 else n
        assert b["from_ts"] == traded[lo]["ts"]
        assert b["to_ts"] == traded[hi - 1]["ts"]
        assert b["bars"] == hi - lo
    assert len(wf["gaps"]) == 5
    for j, g in enumerate(wf["gaps"]):
        assert g["bars"] == gap
        assert g["from_ts"] == traded[j * seg]["ts"]
        assert g["to_ts"] == traded[j * seg + gap - 1]["ts"]
    assert wf["positive_blocks"] == 5


def test_wf_no_trade_straddles_a_gap():
    """A trade that spans a block end into the next block's embargo is counted in no block."""
    n, seg, gap = 100, 20, 3
    traded = _bars(n)
    curve = [10_000.0] * n
    trades = [
        {"entry_ts": traded[5]["ts"], "exit_ts": traded[8]["ts"], "pnl": 50.0},    # inside block 1
        {"entry_ts": traded[19]["ts"], "exit_ts": traded[24]["ts"], "pnl": -20.0},  # straddles the seam
        {"entry_ts": traded[25]["ts"], "exit_ts": traded[28]["ts"], "pnl": 10.0},   # inside block 2
    ]
    wf = backtest.walk_forward(trades, curve, traded, TF, blocks=5, min_gap_bars=gap)
    assert wf["gap_bars"] == gap  # median hold is 3, min is 3
    counts = [b["trades"] for b in wf["results"]]
    assert counts == [1, 1, 0, 0, 0]
    assert sum(counts) == 2  # the straddling trade is counted nowhere
    # no counted trade's holding period overlaps any embargo gap
    for g in wf["gaps"]:
        for t in trades:
            overlaps = t["entry_ts"] <= g["to_ts"] and t["exit_ts"] >= g["from_ts"]
            if overlaps:
                assert t["pnl"] == -20.0  # only the deliberately straddling trade touches a gap


def test_wf_per_block_results_and_profit_factor():
    """Block return follows its own slice of the curve; profit factor uses its own trades."""
    n, seg, gap = 60, 20, 2
    traded = _bars(n)
    curve = [10_000.0] * n
    for i in range(0, 20):            # block 1 region rises
        curve[i] = 10_000.0 + i * 10
    for i in range(40, 60):           # block 3 region falls
        curve[i] = 10_000.0 - (i - 40) * 10
    trades = [{"entry_ts": traded[5]["ts"], "exit_ts": traded[6]["ts"], "pnl": 30.0},
              {"entry_ts": traded[7]["ts"], "exit_ts": traded[8]["ts"], "pnl": -10.0}]
    wf = backtest.walk_forward(trades, curve, traded, TF, blocks=3, min_gap_bars=gap)
    assert wf["blocks"] == 3
    b1, b2, b3 = wf["results"]
    assert b1["return_pct"] > 0 and b3["return_pct"] < 0
    assert b1["trades"] == 2 and b1["profit_factor"] == 3.0  # 30 won / 10 lost
    assert wf["worst_return_pct"] == b3["return_pct"]
    assert wf["return_spread_pct"] == round(wf["best_return_pct"] - wf["worst_return_pct"], 2)


def test_wf_too_short_reports_empty_with_note():
    # history far too short for even one block behind an 8-bar embargo
    wf = backtest.walk_forward([], [10_000.0] * 8, _bars(8), TF, blocks=5, min_gap_bars=8)
    assert wf["blocks"] == 0 and wf["results"] == [] and wf["note"]


def test_wf_present_and_deterministic(strategy_factory, candles):
    """run() reports a walk-forward, and the same candles give byte-identical results."""
    body = ("p = candles[-1]['close']\n    "
            "return {'action': 'long' if (candles[-1]['ts'] // 3600000) % 2 else 'flat', 'stop': p * 0.9}")
    s = strategy_factory(body=body)
    a = backtest.run(s, candles)
    b = backtest.run(s, candles)
    assert "walk_forward" in a                                   # fails before this change
    assert a["walk_forward"]["blocks"] >= 1
    assert a["walk_forward"] == b["walk_forward"]                 # determinism
    assert backtest.run(s, candles, wf_blocks=0).get("walk_forward") is None


def test_oos_gap_opt_in_keeps_old_numbers(strategy_factory, candles):
    """With no gap the out-of-sample numbers are unchanged; a gap embargoes the seam."""
    body = ("p = candles[-1]['close']\n    "
            "return {'action': 'long' if (candles[-1]['ts'] // 3600000) % 2 else 'flat', 'stop': p * 0.9}")
    s = strategy_factory(body=body)
    base = backtest.run(s, candles)["out_of_sample"]
    assert base["gap_bars"] == 0                                 # default is opt-in off
    assert base["from_ts"] == base["split_ts"]                   # no gap: start == split
    gapped = backtest.run(s, candles, oos_gap_bars="auto")["out_of_sample"]
    assert gapped["gap_bars"] > 0                                # fails before this change
    assert gapped["from_ts"] > gapped["split_ts"]                # the gap pushes the start later


def test_oos_gap_moves_the_buy_and_hold_tail_and_reaches_the_holdout_run(strategy_factory, candles):
    """The out-of-sample buy-and-hold check starts where the out-of-sample part starts (after
    the gap), and a holdout run passes the gap and walk-forward settings to its main part."""
    body = ("p = candles[-1]['close']\n    "
            "return {'action': 'long' if (candles[-1]['ts'] // 3600000) % 2 else 'flat', 'stop': p * 0.9}")
    s = strategy_factory(body=body)
    res = backtest.run(s, candles, oos_gap_bars="auto")
    assert res["out_of_sample"]["from_ts"] > res["out_of_sample"]["split_ts"]
    assert res["buy_and_hold"]["out_of_sample"]["from_ts"] == res["out_of_sample"]["from_ts"]
    held = backtest.run(s, candles, oos_gap_bars=3, wf_blocks=0, holdout_fraction=0.2)
    assert held["out_of_sample"]["gap_bars"] == 3
    assert "walk_forward" not in held
    assert "walk_forward" in backtest.run(s, candles, holdout_fraction=0.2)
