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


def test_market_asks_for_the_shape_it_parses(monkeypatch):
    """`detail: compact` answers with rows/columns and no marketId or lotUsd, so asking
    for it leaves every symbol unresolvable ("is not a Fortell market"). Regression."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})

    def fake_call(method, path, params=None, body=None):
        if (params or {}).get("detail") == "full":
            return {"markets": [{"marketId": "PHOENIX-PERP-BTC", "symbol": "BTC",
                                 "family": "crypto", "markUsd": 46801.0, "lotUsd": 4.68,
                                 "minOrderUsd": 4.68, "maxLeverage": 5, "tradable": True,
                                 "fresh": True}]}
        # what the server really sends for compact: no `markets`, no marketId, no lotUsd
        return {"marketIdPrefix": "PHOENIX-PERP-",
                "columns": ["symbol", "family", "markUsd", "ageSecs", "tradable", "maxLeverage"],
                "rows": [["BTC", "crypto", 46801.0, 0, True, 5]]}

    monkeypatch.setattr(a, "_call", fake_call)
    m = a._market("BTCUSDT")
    assert m["marketId"] == "PHOENIX-PERP-BTC"
    assert float(m["lotUsd"]) > 0      # sizing needs it; compact has no lotUsd at all


def test_an_unfamiliar_response_is_an_api_error_not_a_missing_market(monkeypatch):
    """`or []` turned a shape it did not recognise into {} and then into "is not a Fortell
    market", which reads like a typo in the symbol and hid the real cause."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_call", lambda *x, **k: {"rows": [], "columns": []})
    with pytest.raises(fortell.AdapterError, match="did not return a market list"):
        a._market("BTCUSDT")


def _opened(monkeypatch, a, open_reply, position):
    monkeypatch.setattr(a, "_market", lambda s: {"marketId": "PHOENIX-PERP-BTC", "symbol": "BTC",
                                                 "markUsd": 46700.0, "lotUsd": 4.67, "minOrderUsd": 4.67,
                                                 "maxLeverage": 5, "tradable": True, "fresh": True})
    monkeypatch.setattr(a, "_call", lambda m, p, params=None, body=None: open_reply)
    monkeypatch.setattr(a, "position", lambda s: position)
    monkeypatch.setattr(a, "_protection", lambda s, k: {"id": "x"})
    return a


def test_a_fill_is_confirmed_from_the_position_not_the_replys_field_names(monkeypatch):
    """The reply once used a key the adapter did not know, so a real fill was reported as
    NoFill and the position became an orphan: open at the venue, absent from the engine."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    _opened(monkeypatch, a, {"ok": True, "somethingNew": 1},
            {"side": "short", "qty": 0.0002, "entry": 46668.0, "liquidation": None, "unrealized_pnl": 0.0})
    res = a.open("BTCUSDT", "short", 0.0002, 46760.0, 46498.0, 1, "isolated")
    assert res["price"] == 46668.0 and res["qty"] == 0.0002


def test_a_named_refusal_is_a_nofill_and_never_reads_a_position(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    _opened(monkeypatch, a, {"reason": "slippage"}, None)
    with pytest.raises(fortell.NoFillError, match="slippage limit"):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")


def test_no_position_after_the_call_is_a_nofill(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    _opened(monkeypatch, a, {"ok": True}, None)
    with pytest.raises(fortell.NoFillError):
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")


def test_every_order_names_its_ledger(monkeypatch):
    """Fortell refuses an order without `ledger` ("An order never picks the account for you"),
    including on the Evaluation. Open, close and the protection cancels all name it."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    sent = []

    def fake_call(method, path, params=None, body=None):
        if method == "POST":
            sent.append((path, dict(body or {})))
        if path == "/perps/positions":
            return {"challenge": {"stopAndTakeOrders": [
                {"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "orderId": "s1", "status": "active"}]}}
        return {"ok": True}
    _opened(monkeypatch, a, {"ok": True},
            {"side": "short", "qty": 0.0002, "entry": 46668.0, "liquidation": None, "unrealized_pnl": 0.0})
    monkeypatch.setattr(a, "_call", fake_call)
    a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")
    a.close("BTCUSDT")
    paths = [p for p, _ in sent]
    assert "/perps/open" in paths and "/perps/close" in paths and "/perps/protection" in paths
    assert all(b.get("ledger") == "challenge" for _, b in sent)
