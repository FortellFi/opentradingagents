"""Only this app's positions count on a shared Fortell account (issue #55).

Fortell keeps ONE position per market per account, whoever opened it. Every order this app
sends carries the tag "opentradingagents", which Fortell echoes back as ``openTag`` (and
``closeTag``). Rows below follow the real closed-trade shape, ids redacted. No network."""
import json

import pytest

from dashboard.adapters import AdapterError
from dashboard.adapters import fortell

TAG = "opentradingagents"

# Two real rows from /perps/positions?closed= (ids redacted): our stop fired on DOGE, and
# this app closed FET itself (Fortell puts "mcp:" in front of our clientOrderId).
STOP_ROW = {"tradeId": "EV-XXXX-54559", "marketId": "PHOENIX-PERP-DOGE", "side": "long", "state": "closed",
            "size": 984, "lots": "984", "entryUsd": 0.043665, "exitUsd": 0.042884, "openedAt": 1797426019,
            "closedAt": 1797433832, "netPnlUsd": -0.798313, "spreadUsd": -0.05412, "feeUsd": -0.029809,
            "fundingUsd": 0, "reason": "stop", "closedBy": "stop loss", "closedByActor": "protection",
            "clientOrderId": "protection:<uuid>:55381", "partial": False, "final": True,
            "stopAtEntryUsd": 0.042916, "takeAtEntryUsd": 0.045759, "triggeredAt": 1797433831,
            "filledAt": 1797433832, "openTag": TAG, "closeTag": TAG}
APP_CLOSE_ROW = {"tradeId": "EV-XXXX-54561", "marketId": "PHOENIX-PERP-FET", "side": "short", "state": "closed",
                 "size": 3, "lots": "3", "entryUsd": 0.08037, "exitUsd": 0.07938, "openedAt": 1797426024,
                 "closedAt": 1797440470, "netPnlUsd": 0.00281, "spreadUsd": -0.0003, "feeUsd": -0.000169,
                 "fundingUsd": 9e-06, "reason": "trader", "closedBy": "you", "closedByActor": "agent",
                 "clientOrderId": "mcp:ota-943d6fc5e35ba42d6fdf", "partial": False, "final": True,
                 "stopAtEntryUsd": 0.08217, "takeAtEntryUsd": 0.07477, "triggeredAt": None, "filledAt": None,
                 "openTag": TAG, "closeTag": None}


def _row(base, **kw):
    r = dict(base)
    r.update(kw)
    return r


def _adapter(monkeypatch, positions=None, trades=None, stops=None):
    """An adapter whose venue holds ``positions`` open and ``trades`` in its trade list."""
    a = fortell.Adapter({"ledger": "challenge"}, {"api_key": "fk_live_test"})
    calls = []
    held = list(positions or [])

    def fake_call(method, path, params=None, body=None):
        calls.append((method, path, dict(params or {}), dict(body or {})))
        if path == "/perps/positions" and "closed" in (params or {}):
            return {"trades": list(trades or []), "more": False}
        if path == "/perps/positions":
            return {"challenge": {"equityUsd": 100.0, "positions": list(held),
                                  "stopAndTakeOrders": list(stops or [])}}
        if path == "/perps/close":
            # the venue closes this app's position in that market, as it would
            mid = (body or {}).get("marketId")
            held[:] = [p for p in held if not (p.get("marketId") == mid and p.get("openTag") == TAG)]
        return {"ok": True}

    monkeypatch.setattr(a, "_call", fake_call)
    monkeypatch.setattr(a, "_market", lambda s: {"marketId": fortell.market_id(s), "markUsd": 1.0,
                                                 "lotUsd": 1.0, "minOrderUsd": 1.0, "maxLeverage": 5,
                                                 "tradable": True, "fresh": True})
    a.calls = calls
    return a


OURS = {"marketId": "PHOENIX-PERP-ARM", "side": "long", "entryUsd": 164.69, "sizeUsd": 50.0,
        "openedAt": 1797400000, "openTag": TAG}
THEIRS = {"marketId": "PHOENIX-PERP-ARM", "side": "long", "entryUsd": 165.10, "sizeUsd": 80.0,
          "openedAt": 1797401000, "openTag": "ladder_trail"}
UNTAGGED = {"marketId": "PHOENIX-PERP-SOL", "side": "short", "entryUsd": 120.0, "sizeUsd": 30.0,
            "openTag": None}


# ---- open positions

def test_another_agents_position_in_the_market_is_not_ours(monkeypatch):
    """Issue #55 (1): the app counted any position in the market as its own."""
    a = _adapter(monkeypatch, positions=[THEIRS])
    assert a.position("ARMUSDT") is None


def test_our_tagged_position_is_ours(monkeypatch):
    a = _adapter(monkeypatch, positions=[OURS])
    pos = a.position("ARMUSDT")
    assert pos["side"] == "long" and pos["entry"] == pytest.approx(164.69)
    assert pos["opened_by_us"] is True


def test_a_position_tagged_by_nobody_is_not_ours(monkeypatch):
    """openTag present but null: opened without our label (by hand, or another agent)."""
    a = _adapter(monkeypatch, positions=[UNTAGGED])
    assert a.position("SOLUSDT") is None


def test_without_opentag_on_the_open_row_the_trade_lists_open_row_decides(monkeypatch):
    """If the account's open rows ever come without openTag, the trade list's open-at-end row
    (state: open) carries it. That costs one read per position, kept while it stays open."""
    row = {k: v for k, v in THEIRS.items() if k != "openTag"}
    open_at_end = {"marketId": "PHOENIX-PERP-ARM", "side": "long", "state": "open", "entryUsd": 165.10,
                   "openTag": "ladder_trail", "closeTag": None}
    a = _adapter(monkeypatch, positions=[row], trades=[open_at_end])
    assert a.position("ARMUSDT") is None
    a._account_cache = None
    assert a.position("ARMUSDT") is None
    trade_reads = [c for c in a.calls if "closed" in c[2]]
    assert len(trade_reads) == 1                       # asked once, not every round
    assert json.loads(trade_reads[0][2]["closed"])["market"] == "PHOENIX-PERP-ARM"


def test_when_fortell_cannot_say_who_opened_it_the_position_stays_ours(monkeypatch):
    """Dropping a real position of ours would leave it with no one watching it, so an answer
    Fortell cannot give keeps the old behaviour, marked unknown."""
    row = {k: v for k, v in OURS.items() if k != "openTag"}
    a = _adapter(monkeypatch, positions=[row], trades=[])
    pos = a.position("ARMUSDT")
    assert pos is not None and pos["opened_by_us"] is None


def test_foreign_positions_lists_what_this_app_did_not_open(monkeypatch):
    a = _adapter(monkeypatch, positions=[OURS | {"marketId": "PHOENIX-PERP-BTC"}, THEIRS, UNTAGGED])
    got = a.foreign_positions()
    assert [(f["symbol"], f["side"], f["open_tag"]) for f in got] == [("ARM", "long", "ladder_trail"),
                                                                       ("SOL", "short", None)]
    assert got[0]["entry"] == pytest.approx(165.10) and got[0]["size_usd"] == 80.0


# ---- orders never touch another agent's position

def test_close_never_closes_another_agents_position_or_cancels_its_stop(monkeypatch):
    stop = {"marketId": "PHOENIX-PERP-ARM", "kind": "stop_loss", "orderId": "s1", "status": "active"}
    a = _adapter(monkeypatch, positions=[THEIRS], stops=[stop])
    assert a.close("ARMUSDT") == {}
    assert [c for c in a.calls if c[0] == "POST"] == []
    assert a.cleanup("ARMUSDT") == 0


def test_open_refuses_a_market_another_agent_holds(monkeypatch):
    """One position per market: an order would add to theirs and move their stop."""
    a = _adapter(monkeypatch, positions=[THEIRS])
    with pytest.raises(AdapterError, match="another agent"):
        a.open("ARMUSDT", "long", 0.3, 160.0, None, 1, "isolated")
    assert [c for c in a.calls if c[0] == "POST"] == []


def test_close_labels_itself_so_fortell_shows_who_closed_it(monkeypatch):
    """Our closes came back with closeTag null; open already sends the tag."""
    a = _adapter(monkeypatch, positions=[OURS])
    a.close("ARMUSDT")
    close = next(c[3] for c in a.calls if c[1] == "/perps/close")
    assert close["tag"] == TAG and close["clientOrderId"].startswith("ota-")


def test_close_still_closes_if_fortell_refuses_the_label(monkeypatch):
    a = _adapter(monkeypatch, positions=[OURS])
    real = a._call
    sent = []

    def picky(method, path, params=None, body=None):
        if path == "/perps/close":
            sent.append(dict(body))
            if "tag" in body:
                raise AdapterError('Fortell POST /perps/close failed (400): {"error": '
                                   '"invalid_arguments: Unrecognized key(s) in object: \'tag\'"}')
        return real(method, path, params, body)

    monkeypatch.setattr(a, "_call", picky)
    a.close("ARMUSDT")
    assert len(sent) == 2 and "tag" not in sent[1]


def test_close_does_not_retry_any_other_refusal(monkeypatch):
    a = _adapter(monkeypatch, positions=[OURS])
    real = a._call

    def refuse(method, path, params=None, body=None):
        if path == "/perps/close":
            raise AdapterError("Fortell POST /perps/close failed (400): slippage")
        return real(method, path, params, body)

    monkeypatch.setattr(a, "_call", refuse)
    with pytest.raises(AdapterError, match="slippage"):
        a.close("ARMUSDT")


def test_our_client_order_ids_are_recognised_through_fortells_channel_prefix():
    assert fortell.ours("mcp:ota-943d6fc5e35ba42d6fdf")
    assert fortell.ours("ota-943d6fc5e35ba42d6fdf")
    assert not fortell.ours("protection:<uuid>:55381")
    assert not fortell.ours("mcp:ladder-1") and not fortell.ours(None)


# ---- the exit record

def test_exit_fills_leave_out_another_agents_trades(monkeypatch):
    """Issue #55 (3): the exit price and profit added up every closed trade in that market and
    direction since our entry, whoever made it."""
    ours = _row(STOP_ROW)
    theirs = _row(STOP_ROW, tradeId="EV-XXXX-00001", exitUsd=0.05, size=5000, netPnlUsd=31.0,
                  openTag="ladder_trail", closeTag="ladder_trail")
    a = _adapter(monkeypatch, trades=[ours, theirs])
    got = a.exit_fills("DOGEUSDT", "long", 1797426019 * 1000)
    assert got["qty"] == pytest.approx(984) and got["price"] == pytest.approx(0.042884)
    assert got["pnl"] == pytest.approx(-0.798313)
    assert got["fee"] == pytest.approx(0.029809)


def test_exit_fills_return_fortells_account_of_the_close(monkeypatch):
    a = _adapter(monkeypatch, trades=[STOP_ROW])
    got = a.exit_fills("DOGEUSDT", "long", 1797426019 * 1000)
    assert (got["reason"], got["closed_by_venue"], got["closed_by_actor"], got["close_tag"]) == \
        ("stop", "stop loss", "protection", TAG)
    assert got["client_order_id"] == "protection:<uuid>:55381"
    assert got["opened_by_us"] is True

    a = _adapter(monkeypatch, trades=[APP_CLOSE_ROW])
    got = a.exit_fills("FETUSDT", "short", 1797426024 * 1000)
    assert (got["reason"], got["closed_by_venue"], got["closed_by_actor"]) == ("trader", "you", "agent")
    assert fortell.ours(got["client_order_id"])
    assert got["pnl"] == pytest.approx(0.00281)


def test_the_last_deal_tells_who_closed_a_position_closed_in_parts(monkeypatch):
    part = _row(STOP_ROW, size=484, closedAt=1797430000, partial=True, final=False, reason="trader",
                closedBy="you", closedByActor="agent", clientOrderId="mcp:ota-aaaa", closeTag=None)
    rest = _row(STOP_ROW, size=500)
    a = _adapter(monkeypatch, trades=[rest, part])
    got = a.exit_fills("DOGEUSDT", "long", 1797426019 * 1000)
    assert got["qty"] == pytest.approx(984)
    assert got["reason"] == "stop" and got["closed_by_actor"] == "protection"


def test_exit_fills_of_only_another_agents_trades_is_nothing(monkeypatch):
    a = _adapter(monkeypatch, trades=[_row(STOP_ROW, openTag=None)])
    assert a.exit_fills("DOGEUSDT", "long", 1797426019 * 1000) is None
