"""Counting distinct strategy variants, so a pass after many tries reads as weaker evidence.

A variant is a distinct combination of params, code version, and market/timeframe. These
tests are offline: they build run histories with ``state.record_run`` and never touch a
venue or load candles.
"""
from dashboard import state, variants


def _run(strategy="s", *, params=None, version="1", symbols=("BTCUSDT",), timeframe="1h",
         verdict="fail"):
    return state.record_run(strategy, params=params or {}, version=version,
                            symbols=list(symbols), timeframe=timeframe, verdict=verdict)


# ----------------------------------------------------------------- counting

def test_distinct_variants_are_counted():
    _run(params={"len": 10})
    _run(params={"len": 20})
    _run(params={"len": 30}, verdict="pass")
    s = variants.summary(state.read_runs("s"))
    assert s["variants_tried"] == 3
    assert s["variants_passed"] == 1
    assert s["runs"] == 3


def test_a_different_version_is_a_different_variant():
    _run(params={"len": 10}, version="1")
    _run(params={"len": 10}, version="2")      # same params, new code
    assert variants.summary(state.read_runs("s"))["variants_tried"] == 2


def test_repeated_identical_runs_are_not_double_counted():
    """Re-running an unchanged strategy is not a new try. Six identical runs are one variant,
    so a pass among them is not flagged as the best of six."""
    for _ in range(6):
        _run(params={"len": 10}, verdict="pass")
    s = variants.summary(state.read_runs("s"))
    assert s["variants_tried"] == 1
    assert s["variants_passed"] == 1
    best = max(state.read_runs("s"), key=lambda r: r["n"])
    assert variants.for_run(state.read_runs("s"), best)["warn"] is False


# ----------------------------------------------------------------- the warning

def test_the_warning_appears_once_enough_variants_were_tried():
    """WARN_AT distinct variants on one market, the last passing: the pass is flagged as the
    best of many tries. This is the test that fails if the feature is removed."""
    runs = []
    for i in range(variants.WARN_AT - 1):
        runs.append(_run(params={"len": i}))            # failing variants
    winner = _run(params={"len": 99}, verdict="pass")   # the pass, a fresh variant
    ctx = variants.for_run(state.read_runs("s"), winner)
    assert ctx["on_market_tried"] == variants.WARN_AT
    assert ctx["warn"] is True
    assert ctx["warning"] == (f"best of {variants.WARN_AT} variants tried on this market; "
                              f"a pass after many tries is weaker evidence")
    assert ctx["note"] and "does not change the verdict" in ctx["note"]


def test_below_the_threshold_there_is_no_warning():
    for i in range(variants.WARN_AT - 2):
        _run(params={"len": i})
    winner = _run(params={"len": 99}, verdict="pass")
    ctx = variants.for_run(state.read_runs("s"), winner)
    assert ctx["on_market_tried"] == variants.WARN_AT - 1
    assert ctx["warn"] is False
    assert ctx["warning"] is None


def test_a_failing_run_is_never_warned_however_many_tries():
    """The caution is about a pass being weak evidence. A failure needs no such note."""
    for i in range(variants.WARN_AT + 3):
        _run(params={"len": i})                         # all fail
    last = max(state.read_runs("s"), key=lambda r: r["n"])
    assert variants.for_run(state.read_runs("s"), last)["warn"] is False


# ----------------------------------------------------------------- per market

def test_markets_are_kept_apart():
    """Trying many variants on BTC says nothing about a pass on ETH. The pass on ETH, its
    first variant there, is not flagged by the crowd of BTC tries."""
    for i in range(variants.WARN_AT + 2):
        _run(params={"len": i}, symbols=("BTCUSDT",))
    eth = _run(params={"len": 1}, symbols=("ETHUSDT",), verdict="pass")
    ctx = variants.for_run(state.read_runs("s"), eth)
    assert ctx["on_market_tried"] == 1
    assert ctx["warn"] is False
    # the overall count still sees every variant across both markets
    assert ctx["variants_tried"] == variants.WARN_AT + 3


def test_timeframe_is_part_of_the_market():
    _run(params={"len": 10}, timeframe="1h")
    _run(params={"len": 10}, timeframe="4h")      # same params, different timeframe
    assert variants.summary(state.read_runs("s"))["variants_tried"] == 2
    by = {m["market"]: m for m in variants.summary(state.read_runs("s"))["by_market"]}
    assert set(by) == {"BTCUSDT 1h", "BTCUSDT 4h"}


# ----------------------------------------------------------------- surfaced in the API

def test_the_runs_api_carries_the_variant_count(api):
    for i in range(variants.WARN_AT - 1):
        _run(params={"len": i})
    _run(params={"len": 99}, verdict="pass")
    status, out = api("/api/runs?strategy=s")
    assert status == 200
    passing = [r for r in out["runs"] if r["verdict"] == "pass"][0]
    assert passing["variants"]["warn"] is True
    assert passing["variants"]["on_market_tried"] == variants.WARN_AT
