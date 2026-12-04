"""Symbol mapping and lot sizing for the Fortell adapter (no network)."""
import pytest

from dashboard.adapters import fortell


def test_market_id_strips_the_quote_currency():
    assert fortell.market_id("BTCUSDT") == "PHOENIX-PERP-BTC"
    assert fortell.market_id("ethusdc") == "PHOENIX-PERP-ETH"
    assert fortell.market_id("AAPL") == "PHOENIX-PERP-AAPL"          # stocks have no quote
    assert fortell.market_id("PHOENIX-PERP-BTC") == "PHOENIX-PERP-BTC"
    assert fortell.market_id("USDT") == "PHOENIX-PERP-USDT"          # never strip to nothing


@pytest.fixture
def adapter(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda symbol: {
        "marketId": "PHOENIX-PERP-BTC", "markUsd": 50000.0, "lotUsd": 5.0,
        "minOrderUsd": 5.0, "maxLeverage": 5, "tradable": True, "fresh": True})
    return a


def test_round_qty_rounds_down_to_whole_lots(adapter):
    # 0.0011 BTC = $55 = 11 lots exactly
    assert adapter.round_qty("BTCUSDT", 0.0011) == pytest.approx(0.0011)
    # $57 worth rounds down to 11 lots ($55)
    assert adapter.round_qty("BTCUSDT", 57 / 50000) == pytest.approx(55 / 50000)


def test_round_qty_is_zero_below_the_minimum_order(adapter):
    assert adapter.round_qty("BTCUSDT", 4.0 / 50000) == 0.0        # under one $5 lot


def test_key_is_required():
    with pytest.raises(fortell.AdapterError):
        fortell.Adapter({}, {})


def test_funded_ledger_is_refused_because_orders_need_a_wallet_signature():
    with pytest.raises(fortell.AdapterError, match="sign each order"):
        fortell.Adapter({"ledger": "funded"}, {"api_key": "fk_live_test"})


def test_a_read_only_key_is_rejected_at_connect_time(adapter, monkeypatch):
    monkeypatch.setattr(adapter, "_call", lambda *a, **k: {"scopes": ["read"], "name": "k"})
    with pytest.raises(fortell.AdapterError, match="only read"):
        adapter.check()
