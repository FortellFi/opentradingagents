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
    monkeypatch.setattr(a, "_foreign_open", lambda s: False)  # no other agent in this market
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


def test_no_position_after_the_call_is_unknown_never_a_nofill(monkeypatch):
    """A read that misses a fill is not the venue saying nothing filled: a NoFill here was
    retried with a new order. It is an unknown outcome, which is never retried."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    _opened(monkeypatch, a, {"ok": True}, None)
    monkeypatch.setattr(fortell.time, "sleep", lambda s: None)
    with pytest.raises(fortell.UnknownOrderError) as e:
        a.open("BTCUSDT", "short", 0.0002, 46760.0, None, 1, "isolated")
    assert not isinstance(e.value, fortell.NoFillError) and e.value.order_id


# ---- how much of the margin a position may use: Fortell's own rule, not a 5% reserve

ETH = {"marketId": "PHOENIX-PERP-ETH", "markUsd": 1445.0, "lotUsd": 1.445, "minOrderUsd": 1.445,
       "maxLeverage": 5, "takerFeeBps": 3.5, "tradable": True, "fresh": True}


@pytest.fixture
def eth(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda symbol: dict(ETH))
    return a


def test_a_100_dollar_account_at_1x_can_use_nearly_all_of_it(eth):
    """Live test, 2026-12-11: $100 free at 1x became 65 lots ($93.93) under the generic 5%
    reserve. Fortell only needs the position plus its taker fee to fit the margin."""
    cap = eth.max_notional("ETHUSDT", 100.0, 1.0, 0.2)
    qty = eth.round_qty("ETHUSDT", cap / ETH["markUsd"])
    assert round(qty * ETH["markUsd"] / ETH["lotUsd"]) == 69          # was 65
    # and it still fits at the worst fill the slippage limit allows
    worst = ETH["markUsd"] * 1.002
    value = qty * worst
    assert value + value * 3.5 / 1e4 <= 100.0


def test_the_cap_follows_the_leverage_fortell_will_actually_use(eth):
    asked_10x = eth.max_notional("ETHUSDT", 100.0, 10.0, 0.0)
    at_5x = 100.0 / (1 / 5 + 3.5 / 1e4)
    assert asked_10x == pytest.approx(at_5x)                           # capped at the market's 5x


def test_without_a_published_fee_the_generic_reserve_applies(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_market", lambda symbol: {k: v for k, v in ETH.items() if k != "takerFeeBps"})
    assert a.max_notional("ETHUSDT", 100.0, 1.0, 0.2) == pytest.approx(95.0)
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
    held = [a.position("BTCUSDT")]
    monkeypatch.setattr(a, "position", lambda s: held[0] if not any(p == "/perps/close" for p, _ in sent) else None)
    a.close("BTCUSDT")
    paths = [p for p, _ in sent]
    assert "/perps/open" in paths and "/perps/close" in paths and "/perps/protection" in paths
    assert all(b.get("ledger") == "challenge" for _, b in sent)
def test_position_carries_the_venues_resting_orders_from_the_same_read(monkeypatch):
    """The active stop/take orders Fortell already holds in the account blob position() reads ride
    along on position()["orders"], so the dashboard shows them with no extra venue call. Only this
    market's active orders are included; a filled one and another market's are left out."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    acct = {"equityUsd": 100.0,
            "positions": [{"marketId": "PHOENIX-PERP-BTC", "side": "long", "entryUsd": 50000.0,
                           "sizeUsd": 50.0, "openTag": fortell.TAG}],
            "stopAndTakeOrders": [
                {"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "orderId": "s1",
                 "status": "active", "triggerPrice": 48000.0},
                {"marketId": "PHOENIX-PERP-BTC", "kind": "take_profit", "orderId": "t1",
                 "status": "active", "triggerPrice": 55000.0},
                {"marketId": "PHOENIX-PERP-ETH", "kind": "stop_loss", "orderId": "x",
                 "status": "active", "triggerPrice": 1.0},          # a different market
                {"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "orderId": "old",
                 "status": "filled", "triggerPrice": 40000.0},      # not active
            ]}
    monkeypatch.setattr(a, "_account", lambda: acct)
    pos = a.position("BTCUSDT")
    orders = pos["orders"]
    assert [o["kind"] for o in orders] == ["stop", "take_profit"]
    assert orders[0]["trigger"] == 48000.0 and orders[0]["order_id"] == "s1"
    assert orders[1]["trigger"] == 55000.0 and orders[1]["order_id"] == "t1"


def test_position_omits_orders_when_another_agents_position_shares_the_market(monkeypatch):
    """When another agent's position is open in the same market, the resting orders could be protecting
    theirs, so they are not attributed to ours."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    acct = {"equityUsd": 100.0,
            "positions": [{"marketId": "PHOENIX-PERP-BTC", "side": "long", "entryUsd": 50000.0,
                           "sizeUsd": 50.0, "openTag": fortell.TAG},
                          {"marketId": "PHOENIX-PERP-BTC", "side": "short", "entryUsd": 50010.0,
                           "sizeUsd": 20.0, "openTag": "someone-else"}],
            "stopAndTakeOrders": [{"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss",
                                   "orderId": "s1", "status": "active", "triggerPrice": 48000.0}]}
    monkeypatch.setattr(a, "_account", lambda: acct)
    assert "orders" not in a.position("BTCUSDT")


def test_malformed_resting_orders_never_change_the_position(monkeypatch):
    """position() is a money read: reconcile and the loss floor depend on side/qty/entry. The resting
    orders are display only, so malformed order rows must leave the position identical and never raise.
    A non-dict row makes the list unknown (key left off); a NaN/infinite/missing number becomes None; the stop is still listed."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    base_pos = {"marketId": "PHOENIX-PERP-BTC", "side": "long", "entryUsd": 50000.0,
                "sizeUsd": 50.0, "openTag": fortell.TAG}

    clean = {"equityUsd": 100.0, "positions": [dict(base_pos)]}   # no stopAndTakeOrders key at all
    monkeypatch.setattr(a, "_account", lambda: clean)
    good = a.position("BTCUSDT")
    assert "orders" not in good          # field absent in the reply -> we do not know, key left off

    junk = {"equityUsd": 100.0, "positions": [dict(base_pos)],
            "stopAndTakeOrders": [
                {"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "orderId": "s1",
                 "status": "active", "triggerPrice": float("nan")},       # NaN trigger -> None
                {"marketId": "PHOENIX-PERP-BTC", "kind": "take_profit", "orderId": "t1",
                 "status": "active", "triggerPrice": float("inf")},       # inf trigger -> None
                {"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss", "status": "active"},  # no id/price
            ]}
    monkeypatch.setattr(a, "_account", lambda: junk)
    pos = a.position("BTCUSDT")
    # the money fields are byte-for-byte what the clean read gave
    for f in ("side", "qty", "entry", "liquidation", "unrealized_pnl", "opened_by_us"):
        assert pos.get(f) == good.get(f)
    kinds = [o["kind"] for o in pos["orders"]]
    assert kinds == ["stop", "take_profit", "stop"]       # odd numbers do not drop a row
    assert pos["orders"][0]["trigger"] is None and pos["orders"][1]["trigger"] is None
    assert pos["orders"][2]["order_id"] is None and pos["orders"][2]["trigger"] is None

    # one unreadable row could be the stop, so the list is unknown rather than "no stop"
    unreadable = {**junk, "stopAndTakeOrders": ["not-a-dict"]}
    monkeypatch.setattr(a, "_account", lambda: unreadable)
    pos = a.position("BTCUSDT")
    assert "orders" not in pos and pos["side"] == good["side"] and pos["entry"] == good["entry"]


def test_a_raising_foreign_open_check_leaves_orders_off_not_the_position(monkeypatch):
    """If anything in the orders path raises (here _foreign_open), position() still returns its money
    fields and simply leaves "orders" off; the display never breaks the read."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    acct = {"equityUsd": 100.0,
            "positions": [{"marketId": "PHOENIX-PERP-BTC", "side": "long", "entryUsd": 50000.0,
                           "sizeUsd": 50.0, "openTag": fortell.TAG}],
            "stopAndTakeOrders": [{"marketId": "PHOENIX-PERP-BTC", "kind": "stop_loss",
                                   "orderId": "s1", "status": "active", "triggerPrice": 48000.0}]}
    monkeypatch.setattr(a, "_account", lambda: acct)

    def boom(_symbol):
        raise RuntimeError("venue blip reading foreign positions")
    monkeypatch.setattr(a, "_foreign_open", boom)
    pos = a.position("BTCUSDT")
    assert pos["side"] == "long" and pos["qty"] > 0 and pos["entry"] == 50000.0
    assert "orders" not in pos


def _closed_row(**kw):
    """The shape /perps/positions?closed= really returns (one deal per row)."""
    row = {"marketId": "PHOENIX-PERP-ETH", "side": "short", "state": "closed", "final": True,
           "openedAt": 1000, "closedAt": 1300, "entryUsd": 1454, "exitUsd": 1455.4,
           "size": 0.068, "lots": "68", "feeUsd": -0.069245, "fundingUsd": 0,
           "spreadUsd": -0.0272, "netPnlUsd": -0.164445, "closedBy": "stop loss"}
    row.update(kw)
    return row


def test_exit_fills_reads_the_trades_list_fortell_returns(monkeypatch):
    """The adapter looked for {ledger: {closed: [...]}}, found nothing in {"trades": [...]}
    and the engine fell back to an estimate with no fees: -$0.08 for a -$0.16 trade."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    seen = {}

    def fake_call(method, path, params=None, body=None):
        seen.update(params or {})
        return {"trades": [_closed_row()], "more": False, "total": 1}

    monkeypatch.setattr(a, "_call", fake_call)
    got = a.exit_fills("ETHUSDT", "short", 1000 * 1000)
    assert seen["ledger"] == "challenge"
    assert got["price"] == pytest.approx(1455.4) and got["qty"] == pytest.approx(0.068)
    # spread is already in the exit price; only the fee (and funding) comes on top
    assert got["fee"] == pytest.approx(0.069245)
    assert got["pnl"] == pytest.approx(-0.164445)
    assert a.exit_fills("ETHUSDT", "long", 1000 * 1000) is None


def test_exit_fills_add_up_partial_closes_and_skip_older_deals(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    rows = [_closed_row(size=0.04, exitUsd=1455.0, feeUsd=-0.04, netPnlUsd=-0.08),
            _closed_row(size=0.028, exitUsd=1456.0, feeUsd=-0.03, fundingUsd=-0.01, netPnlUsd=-0.096),
            _closed_row(closedAt=500, netPnlUsd=-9.0),            # an earlier trade
            _closed_row(state="open", netPnlUsd=0.0)]             # the open-at-end row
    monkeypatch.setattr(a, "_call", lambda *x, **k: {"trades": rows})
    got = a.exit_fills("ETHUSDT", "short", 1000 * 1000)
    assert got["qty"] == pytest.approx(0.068)
    assert got["price"] == pytest.approx((0.04 * 1455.0 + 0.028 * 1456.0) / 0.068)
    assert got["fee"] == pytest.approx(0.08)
    assert got["pnl"] == pytest.approx(-0.176)


def test_exit_fills_never_invents_a_price(monkeypatch):
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    monkeypatch.setattr(a, "_call", lambda *x, **k: {"trades": [_closed_row(exitUsd=None, priceUnavailable=True)]})
    assert a.exit_fills("ETHUSDT", "short", 1000 * 1000) is None
def test_free_margin_is_the_cash_not_the_margin_limit(monkeypatch):
    """After a $0.16 loss Fortell still reported openMarginRoomUsd 100 while the account held
    $99.84; every entry sized to 100 was refused with margin_short and nothing traded."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    acct = {"equityUsd": 99.835555, "marginInUseUsd": 0,
            "limits": {"openMarginRoomUsd": 100, "maxMarginPerPositionUsd": 100}}
    monkeypatch.setattr(a, "_account", lambda: acct)
    assert a.free_margin("CRVUSDT") == pytest.approx(99.835555)
    # in profit, the evaluation's own limits bite first
    acct.update(equityUsd=104.0)
    assert a.free_margin("CRVUSDT") == 100
    # margin already in use comes off the cash
    acct.update(equityUsd=99.0, marginInUseUsd=40.0, limits={"openMarginRoomUsd": 60, "maxMarginPerPositionUsd": 100})
    assert a.free_margin("CRVUSDT") == pytest.approx(59.0)


def test_one_positions_read_serves_every_position_in_a_round(monkeypatch):
    """Fortell meters every call (6,000 a day on an evaluation): checking three open
    positions must not cost three reads, and an order must make the next read fresh."""
    import io
    import json as _json
    calls = []

    def urlopen(req, timeout=None):
        calls.append((req.get_method(), req.full_url.split("?")[0].rsplit("/", 2)[-2:]))
        body = {"challenge": {"equityUsd": 100.0, "positions": [
            {"marketId": "PHOENIX-PERP-BTC", "side": "long", "entryUsd": 50000.0, "sizeUsd": 50.0,
             "openTag": "opentradingagents"}]}}
        return io.BytesIO(_json.dumps(body).encode())

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    assert a.reconcile_every == 60.0
    assert a.position("BTCUSDT")["side"] == "long"
    assert a.position("ETHUSDT") is None
    assert len(calls) == 1
    a._call("POST", "/perps/close", body={})
    a.position("BTCUSDT")
    assert [m for m, _ in calls] == ["GET", "POST", "GET"]


def test_close_and_open_never_ask_for_more_slippage_than_fortell_allows(monkeypatch):
    """Fortell refuses slippageBps above 300 with 400 invalid_arguments; a refused close left a
    position open (and the kill switch's closes would fail the same way)."""
    from dashboard.adapters import fortell as F
    a = F.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    sent = []
    def fake_call(method, path, params=None, body=None):
        sent.append((path, body))
        if path == "/perps/positions":   # the position leaves the account once closed
            gone = any(p == "/perps/close" for p, _ in sent)
            return {"challenge": {"positions": [] if gone else [{"marketId": "PHOENIX-PERP-ETH", "side": "short",
                                                                  "entryUsd": 1473.0, "sizeUsd": 25.0}]}}
        return {"ok": True}
    monkeypatch.setattr(a, "_call", fake_call)
    monkeypatch.setattr(a, "_account", lambda: fake_call("GET", "/perps/positions")["challenge"])
    a.close("ETHUSDT")
    closes = [b for p, b in sent if p == "/perps/close"]
    assert closes and all(b["slippageBps"] <= F.MAX_SLIPPAGE_BPS == 300 for b in closes)
