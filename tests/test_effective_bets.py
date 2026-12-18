"""Effective number of independent bets: offline, synthetic series only. No network.

The behaviours the feature promises:
  * perfectly correlated positions collapse to about one bet,
  * independent positions stay near n,
  * a long and a short in the same market cancel (the pair is one bet, not two),
  * a market with no data degrades gracefully instead of raising.
"""
import math
import random

from dashboard import dashboard, effective_bets as eb


def _rets(vals, t0=0):
    """A timestamp->return map from a list of returns (daily steps)."""
    return {t0 + i * 86_400_000: v for i, v in enumerate(vals)}


def _closes(rets, start=100.0, t0=0):
    """Candles whose close-to-close log returns are (approximately) ``rets``."""
    out, price = [], start
    out.append({"ts": t0, "open": price, "high": price, "low": price, "close": price, "volume": 1.0})
    for i, r in enumerate(rets):
        price *= math.exp(r)
        ts = t0 + (i + 1) * 86_400_000
        out.append({"ts": ts, "open": price, "high": price, "low": price, "close": price, "volume": 1.0})
    return out


# ---- pure maths -----------------------------------------------------------------------

def test_perfectly_correlated_positions_are_about_one_bet():
    shared = _rets([math.sin(i / 5.0) + 0.01 * i for i in range(60)])
    bets = [{"label": f"P{k}", "symbol": "BTCUSDT", "side": "long", "returns": dict(shared)}
            for k in range(6)]
    out = eb.effective_bets(bets)
    assert out["n_with_data"] == 6
    assert abs(out["n_eff"] - 1.0) < 0.05        # six positions, one real bet
    assert out["rho_avg"] > 0.99


def test_independent_positions_stay_near_n():
    random.seed(7)
    bets = [{"label": f"P{k}", "symbol": f"S{k}USDT", "side": "long",
             "returns": _rets([random.gauss(0, 1) for _ in range(200)])} for k in range(6)]
    out = eb.effective_bets(bets)
    assert out["n_eff"] > 5.0                    # close to 6; uncorrelated noise
    assert abs(out["rho_avg"]) < 0.2


def test_long_and_short_same_market_cancel():
    random.seed(3)
    market = _rets([random.gauss(0, 1) for _ in range(150)])
    bets = [{"label": "L", "symbol": "BTCUSDT", "side": "long", "returns": eb.sign_adjust(market, "long")},
            {"label": "S", "symbol": "BTCUSDT", "side": "short", "returns": eb.sign_adjust(market, "short")}]
    out = eb.effective_bets(bets)
    assert out["rho_avg"] == -1.0                # sign adjustment makes them exact opposites
    assert abs(out["n_eff"] - 1.0) < 1e-9        # not two independent bets, they offset


def test_sign_adjust_flips_only_shorts():
    r = _rets([0.1, -0.2, 0.3])
    assert eb.sign_adjust(r, "long") == r
    assert eb.sign_adjust(r, "short") == {t: -v for t, v in r.items()}


def test_pearson_none_on_flat_series():
    assert eb.pearson([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]) is None


def test_too_little_overlap_is_unknown_not_invented():
    a = _rets([0.1] * 5)
    b = _rets([0.1] * 5)
    assert eb.aligned_corr(a, b, min_overlap=20) is None


def test_base_symbol():
    assert eb.base_symbol("BTCUSDT") == "BTC"
    assert eb.base_symbol("ETH-PERP") == "ETH"
    assert eb.base_symbol("SOL") == "SOL"


# ---- summarize over positions --------------------------------------------------------

def test_summarize_reports_missing_and_degrades():
    random.seed(1)
    market = _rets([random.gauss(0, 1) for _ in range(120)])

    def load(p):
        if p["symbol"] == "GONE":
            return None, "binance"           # no data for this market
        return dict(market), "binance"

    summ = eb.summarize(
        [{"symbol": "BTCUSDT", "side": "long"},
         {"symbol": "ETHUSDT", "side": "long"},
         {"symbol": "GONE", "side": "long"}],
        load)
    assert summ["n_positions"] == 3
    assert summ["n_with_data"] == 2
    assert len(summ["missing"]) == 1 and summ["missing"][0]["symbol"] == "GONE"
    assert "had no data" in summ["sentence"]


def test_summarize_never_raises_when_loader_throws():
    def load(p):
        raise RuntimeError("provider down")

    summ = eb.summarize([{"symbol": "BTCUSDT", "side": "long"}], load)
    assert summ["n_with_data"] == 0
    assert summ["missing"]


def test_summarize_names_common_driver():
    # two altcoins that both track one driver series -> a common-driver sentence.
    random.seed(9)
    driver = [random.gauss(0, 1) for _ in range(150)]
    alt_a = _rets([driver[i] + 0.05 * random.gauss(0, 1) for i in range(150)])
    alt_b = _rets([driver[i] + 0.05 * random.gauss(0, 1) for i in range(150)])
    data = {"AAAUSDT": alt_a, "BBBUSDT": alt_b}

    def load(p):
        return dict(data[p["symbol"]]), "binance"

    summ = eb.summarize([{"symbol": "AAAUSDT", "side": "long"},
                         {"symbol": "BBBUSDT", "side": "long"}], load)
    assert summ["n_eff"] < 1.5
    assert summ["top_pairs"] and summ["top_pairs"][0]["rho"] > 0.9


# ---- dashboard wiring (synthetic candles, no network) --------------------------------

def _reset_caches():
    dashboard._bets_cache.update(key=None, at=0.0, value=None)
    dashboard._bets_candle_cache.clear()


def test_effective_bets_for_uses_providers_and_caches(monkeypatch):
    _reset_caches()
    random.seed(5)
    series = {"BTCUSDT": [0.01 * math.sin(i / 4.0) for i in range(60)],
              "ETHUSDT": [0.01 * math.sin(i / 4.0) for i in range(60)]}
    calls = {"n": 0}

    def fake_load(source, symbol, timeframe, bars, **kw):
        calls["n"] += 1
        assert timeframe == eb.DEFAULT_TIMEFRAME
        return _closes(series[symbol])

    monkeypatch.setattr(dashboard.data, "load", fake_load)
    cfg = {"data": {"source": "binance"}}
    positions = [{"symbol": "BTCUSDT", "side": "long", "connection": "c1", "strategy": None},
                 {"symbol": "ETHUSDT", "side": "long", "connection": "c1", "strategy": None}]

    out = dashboard.effective_bets_for(cfg, positions)
    assert out["n_with_data"] == 2
    assert abs(out["n_eff"] - 1.0) < 0.1          # the two synthetic markets move together
    first = calls["n"]
    # second call for the same position set is served from cache: no new provider reads.
    dashboard.effective_bets_for(cfg, positions)
    assert calls["n"] == first
    _reset_caches()


def test_effective_bets_for_degrades_when_source_unreachable(monkeypatch):
    _reset_caches()

    def boom(*a, **k):
        raise OSError("network down")

    monkeypatch.setattr(dashboard.data, "load", boom)
    cfg = {"data": {"source": "binance"}}
    out = dashboard.effective_bets_for(
        cfg, [{"symbol": "BTCUSDT", "side": "long", "connection": "c1", "strategy": None}])
    assert out["n_with_data"] == 0
    assert out["missing"]
    _reset_caches()
