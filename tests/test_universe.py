"""The universe contract: a strategy that ranks symbols against each other.

Single-symbol strategies must be untouched by all of this, which is what the first test
here is for -- every idea in the repo predates universes and has to keep working.
"""
import pytest

from dashboard import backtest, spec


def bars(n=300, drift=0.0, start=100.0, tf_ms=3_600_000, skip=()):
    """A straight-line series, so a rotation's choice is unambiguous in the assertions."""
    out, price = [], start
    for i in range(n):
        if i in skip:
            continue
        o = price
        c = max(1.0, o * (1 + drift))
        out.append({"ts": i * tf_ms, "open": o, "high": max(o, c), "low": min(o, c),
                    "close": c, "volume": 1.0})
        price = c
    return out


ROTATE = """
    def generate_universe(candles, params, positions):
        perf = {s: c[-1]["close"] / c[-20]["close"] - 1 for s, c in candles.items() if len(c) >= 20}
        if not perf:
            return {}
        return {max(perf, key=perf.get): 1.0}
"""

EQUAL_WEIGHT = """
    def generate_universe(candles, params, positions):
        return {s: 1.0 / len(candles) for s in candles}
"""

BASKET_FRONT = "universe:\n  kind: basket\n  symbols: [AAA, BBB, CCC]\n"


@pytest.fixture
def rotation(strategy_factory):
    n = iter(range(99))   # a fresh folder per call, so one test can build two strategies
    def make(body=ROTATE, front=BASKET_FRONT, **kw):
        return strategy_factory(name=f"a-rotation-{next(n)}", extra=body, extra_front=front, **kw)
    return make


# ----------------------------------------------------------------- nothing regresses

def test_a_strategy_with_no_universe_block_is_single_symbol(built):
    """Every strategy written before universes existed says nothing about one, and must keep
    taking the generate() path untouched."""
    assert built.universe == {"kind": "single"}
    assert built.is_universe is False
    assert built.symbols == built.markets


def test_single_symbol_strategy_refuses_the_universe_call(built):
    with pytest.raises(spec.SpecError, match="single-symbol"):
        built.generate_universe({"AAA": bars(60)})
    with pytest.raises(ValueError, match="use run"):
        backtest.run_universe(built, {"AAA": bars(60), "BBB": bars(60)})


# ----------------------------------------------------------------- frontmatter

@pytest.mark.parametrize("front,err", [
    ("universe:\n  kind: nonsense\n", "universe.kind must be one of"),
    ("universe:\n  kind: basket\n", "at least two symbols"),
    ("universe:\n  kind: basket\n  symbols: [AAA]\n", "at least two symbols"),
    ("universe:\n  kind: basket\n  symbols: [AAA, BBB]\n  source: sp500\n", "not a basket"),
    ("universe:\n  kind: dynamic\n", "universe.source must name"),
    ("universe:\n  kind: dynamic\n  source: sp500\n  symbols: [AAA, BBB]\n", "not a dynamic"),
    ("universe:\n  kind: single\n  symbols: [AAA, BBB]\n", "need kind basket or dynamic"),
    ("universe:\n  kind: basket\n  symbols: [AAA, BBB]\n  rebalance: 7\n", "must be a string"),
    ("universe:\n  kind: basket\n  symbols: [AAA, BBB]\n  nope: 1\n", "unknown universe keys"),
])
def test_bad_universe_blocks_are_rejected(strategy_factory, front, err):
    with pytest.raises(spec.SpecError, match=err):
        strategy_factory(name="a-bad-one", extra_front=front)


def test_basket_and_dynamic_load(strategy_factory):
    b = strategy_factory(name="a-basket", extra=ROTATE, extra_front=BASKET_FRONT)
    assert b.is_universe and b.symbols == ["AAA", "BBB", "CCC"]
    d = strategy_factory(name="a-dynamic", extra=ROTATE,
                         extra_front="universe:\n  kind: dynamic\n  source: sp500\n  rebalance: weekly mon 09:35\n")
    assert d.is_universe and d.symbols == d.markets   # resolved at run time, not up front
    assert d.universe["rebalance"] == "weekly mon 09:35"


# ----------------------------------------------------------------- weights

def test_weights_scale_down_to_max_leverage(rotation):
    s = rotation(body="\n    def generate_universe(candles, params, positions):\n"
                      "        return {s: 1.0 for s in candles}\n")
    w = s.generate_universe({"AAA": bars(60), "BBB": bars(60), "CCC": bars(60)})
    assert sum(abs(v) for v in w.values()) == pytest.approx(1.0)   # 3.0 gross -> 1x
    assert all(v == pytest.approx(1 / 3) for v in w.values())


def test_a_short_book_is_one_x_not_zero(rotation):
    """Gross exposure, not net: five long and five short at 0.1 is 1x, not flat."""
    s = rotation(body="\n    def generate_universe(candles, params, positions):\n"
                      "        return {'AAA': 0.5, 'BBB': -0.5}\n")
    w = s.generate_universe({"AAA": bars(60), "BBB": bars(60)})
    assert w == {"AAA": 0.5, "BBB": -0.5}


@pytest.mark.parametrize("body,err", [
    ("        return {'ZZZ': 1.0}", "given no candles for"),
    ("        return {'AAA': 'lots'}", "must be a number"),
    ("        return {'AAA': float('inf')}", "finite"),
    ("        return [('AAA', 1.0)]", "must return a dict"),
])
def test_bad_weights_are_rejected(rotation, body, err):
    s = rotation(body="\n    def generate_universe(candles, params, positions):\n" + body + "\n")
    with pytest.raises(spec.SpecError, match=err):
        s.generate_universe({"AAA": bars(60), "BBB": bars(60)})


def test_a_long_only_strategy_cannot_ask_for_a_short(rotation):
    s = rotation(body="\n    def generate_universe(candles, params, positions):\n"
                      "        return {'AAA': -1.0}\n",
                 risk={"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": False})
    with pytest.raises(spec.SpecError, match="allow_short"):
        s.generate_universe({"AAA": bars(60), "BBB": bars(60)})


# ----------------------------------------------------------------- the engine

def test_a_rotation_buys_the_leader_and_makes_money(rotation):
    s = rotation()
    res = backtest.run_universe(s, {"AAA": bars(drift=0.004), "BBB": bars(drift=0.001),
                                    "CCC": bars(drift=-0.002)}, starting_equity=10_000.0)
    assert res["symbols"] == ["AAA", "BBB", "CCC"]
    assert res["universe"]["kind"] == "basket"
    assert res["bars"] == 300 and res["bars_dropped"] == 0
    assert res["trades"], "a rotation that never traded is not a rotation"
    assert {t["symbol"] for t in res["trades"]} == {"AAA"}      # AAA leads throughout
    assert res["all"]["final_equity"] > 10_000.0
    assert res["all"]["max_drawdown_pct"] >= 0.0


def test_unchanged_weights_do_not_churn_the_book(rotation):
    """The whole reason targets are weights: a weekly rotation returns the same numbers in
    between and the engine must trade nothing, rather than re-buying the book every bar."""
    s = rotation(body=EQUAL_WEIGHT)
    res = backtest.run_universe(s, {"AAA": bars(drift=0.001), "BBB": bars(drift=0.001)},
                                fee_bps=10.0)
    # one entry per symbol and one closing trade per symbol at the end, nothing in between
    assert [t["exit_reason"] for t in res["trades"]] == ["end", "end"]


def test_fees_are_charged(rotation):
    free = backtest.run_universe(rotation(), {"AAA": bars(drift=0.004), "BBB": bars(drift=0.001)})
    paid = backtest.run_universe(rotation(), {"AAA": bars(drift=0.004), "BBB": bars(drift=0.001)},
                                 fee_bps=50.0, slippage_bps=20.0)
    assert paid["all"]["final_equity"] < free["all"]["final_equity"]


def test_a_bar_one_symbol_is_missing_is_dropped_for_everyone(rotation):
    res = backtest.run_universe(rotation(), {"AAA": bars(), "BBB": bars(skip={100, 101, 102})})
    assert res["bars"] == 297
    assert res["bars_dropped"] == 3


def test_a_universe_needs_two_symbols_and_enough_common_history(rotation):
    with pytest.raises(ValueError, match="at least two symbols"):
        backtest.run_universe(rotation(), {"AAA": bars()})
    with pytest.raises(ValueError, match="at least 50 bars common"):
        backtest.run_universe(rotation(), {"AAA": bars(60), "BBB": bars(60, skip=set(range(10, 60)))})


def test_the_book_is_flat_at_the_end(rotation):
    res = backtest.run_universe(rotation(), {"AAA": bars(drift=0.004), "BBB": bars(drift=0.001)})
    assert res["trades"][-1]["exit_reason"] == "end"
    # final equity is cash, so every leg was closed and booked
    assert res["equity_curve"][-1][1] == pytest.approx(res["all"]["final_equity"])


def test_out_of_sample_counts_a_rebalanced_book(rotation):
    """A leg keeps its entry timestamp while it is trimmed, so out-of-sample has to split on
    the exit or a book that traded all year reports no recent trades at all."""
    res = backtest.run_universe(rotation(), {"AAA": bars(drift=0.004), "BBB": bars(drift=0.001)})
    assert res["all"]["trades"] > 0
    assert res["out_of_sample"]["trades"] > 0
    assert all(t["exit_ts"] >= res["out_of_sample"]["from_ts"]
               for t in res["trades"] if t["exit_ts"] >= res["out_of_sample"]["from_ts"])


@pytest.mark.parametrize("sign", [1, -1])
def test_universe_funding_is_charged_for_the_hours_held_across_a_hole(rotation, sign):
    """Funding is a rate per 8 hours. A bar missing from every symbol is still time held."""
    s = rotation(body="\n    def generate_universe(candles, params, positions):\n"
                      f"        return {{x: {sign} * 0.3 for x in candles}}\n")
    hole = set(range(150, 155))
    full = {sym: bars(300) for sym in ("AAA", "BBB", "CCC")}
    holed = {sym: bars(300, skip=hole) for sym in ("AAA", "BBB", "CCC")}
    a = backtest.run_universe(s, full, funding_bps=10)
    b = backtest.run_universe(s, holed, funding_bps=10)
    # flat prices, so the same book is held throughout: the same hours pay the same funding
    assert a["funding_usd"] * sign > 0
    assert b["funding_usd"] == pytest.approx(a["funding_usd"], rel=1e-6)
