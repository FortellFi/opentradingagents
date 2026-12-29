"""The book checked is the market the order is sent to (adapters/fortell.py ``book_market``,
providers/phoenix.py ``book``): every spelling ``market_id`` accepts gives the same market to both;
Phoenix's own spelling (kPEPE) is used only when exactly one market matches; otherwise, or when the
venue answers for another market, or the book's price is far from the price the order was sized on,
the book is treated as unavailable and said so, never another market checked.

No network: a made-up Phoenix. Made-up prices only."""
import io
import json
import urllib.error

import pytest

from dashboard import book_check, orderbook, reqbudget, state
from dashboard.adapters import fortell
from dashboard.providers import phoenix

PREFIX = "PHOENIX-PERP-"
SPELLINGS = ["BTC", "btc", "BTCUSDT", "btcusdt", "BTCUSDC", "BTCUSD", "BTCPERP", "btc-usd", "PHOENIX-PERP-BTC",
             "phoenix-perp-btc", "Phoenix-Perp-BtcUsdt", "kPEPE", "KPEPE", "kpepeusdt", "PHOENIX-PERP-kPEPE",
             " BTC ", "BTC USDT", "XUSDTUSDT", "AAPL", "aapl", "GOLD", ""]


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def venue(strat_home, monkeypatch):
    """A made-up Phoenix with these markets; a book answers with its own exact name."""
    for d in (phoenix._slot_ref, phoenix._last_book, phoenix._sessions, phoenix._names):
        d.clear()
    monkeypatch.setattr(phoenix, "_bucket", reqbudget.TokenBucket(100.0, 100.0))
    v = {"markets": ["BTC", "kPEPE", "AAPL", "GOLD", "XUSDT"], "asked": [], "names_fail": False, "answer_as": {}}

    def urlopen(req, timeout=None):
        url = req.full_url
        v["asked"].append(url)
        if url.endswith("/v1/view/exchange"):
            if v["names_fail"]:
                raise urllib.error.HTTPError(url, 500, "x", {}, io.BytesIO(b"{}"))
            return Resp(json.dumps({"markets": [{"symbol": n} for n in v["markets"]]}).encode())
        if "/view/orderbook/" in url:
            name = urllib.parse.unquote(url.rsplit("/", 1)[1])
            if name not in v["markets"]:
                raise urllib.error.HTTPError(url, 404, "x", {}, io.BytesIO(b'{"error":"market_not_found"}'))
            return Resp(json.dumps({"slot": 5, "symbol": v["answer_as"].get(name, name),
                                    "bids": [[99.9, 10.0]], "asks": [[100.1, 10.0]]}).encode())
        raise urllib.error.HTTPError(url, 404, "x", {}, io.BytesIO(b'{"error":"market_calendar_not_configured"}'))
    import urllib.parse   # noqa: F401 - used inside urlopen
    monkeypatch.setattr(phoenix.urllib.request, "urlopen", urlopen)
    return v


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_every_spelling_gives_the_book_of_the_market_the_order_goes_to(venue, spelling):
    sent_to = fortell.market_id(spelling)              # what the order itself is sent to
    checked = fortell.Adapter.book_market(spelling)
    assert PREFIX + checked == sent_to                 # the same market, by construction
    sure = [n for n in venue["markets"] if n.upper() == checked.upper()] if phoenix._NAME_OK.fullmatch(checked) else []
    if len(sure) == 1:
        bk = orderbook.read("phoenix", checked)
        assert bk["market"] == sure[0] and bk["market"].upper() == sent_to[len(PREFIX):].upper()
    else:   # no Phoenix market is surely this one: unavailable, and the sentence says why
        with pytest.raises(orderbook.BookUnreadable) as e:
            orderbook.read("phoenix", checked)
        assert str(e.value)


def test_mixed_case_is_found_once_and_kept(venue):
    bk = orderbook.read("phoenix", fortell.Adapter.book_market("kpepeusdt"))
    assert bk["market"] == "kPEPE" and bk["asked_as"] == "KPEPE"
    asked = len(venue["asked"])
    orderbook.read("phoenix", "KPEPE")
    assert not any(u.endswith("/v1/view/exchange") for u in venue["asked"][asked:])   # the list is kept


def test_two_markets_differing_only_in_case_are_never_guessed(venue):
    venue["markets"] += ["kPepe2", "kpepe2"]
    with pytest.raises(orderbook.BookUnreadable, match=r"no market that is surely KPEPE2 \(2 match\)"):
        orderbook.read("phoenix", "KPEPE2")   # neither is exact: asked in another case
    # an exact name is used as it is
    assert orderbook.read("phoenix", "kpepe2")["market"] == "kpepe2"


def test_no_market_list_means_no_book_never_another_market(venue):
    venue["names_fail"] = True
    with pytest.raises(orderbook.BookUnreadable, match="market list could not be read"):
        orderbook.read("phoenix", "KPEPE")
    assert orderbook.read("phoenix", "BTC")["market"] == "BTC"   # an exact answer needs no list


def test_an_answer_for_another_market_is_refused(venue):
    venue["answer_as"]["BTC"] = "ETH"
    with pytest.raises(orderbook.BookUnreadable, match="no market that is surely BTC|did not answer with the book"):
        orderbook.read("phoenix", "BTC")


def test_a_name_that_is_not_a_market_name_is_refused_without_a_request(venue):
    for bad in (" BTC ", "BTC USDT", "../x", "", "A" * 40):
        with pytest.raises(orderbook.BookUnreadable):
            orderbook.read("phoenix", bad)
    assert venue["asked"] == []


def _look(book, rule):
    return {"rule": rule, "second": True, "symbol": "X", "at": __import__("time").monotonic(),
            "src": ("phoenix", "BTC"), "book": book, "error": None}


@pytest.mark.parametrize("mode,action", [("block", "refuse"), ("watch", "note")])
def test_a_book_far_from_the_price_the_order_was_sized_on_is_a_mismatch(strat_home, mode, action):
    rule = book_check.validate({"mode": mode})
    bk = {**orderbook.normalize([[99.9, 1e6]], [[100.1, 1e6]]), "market": "BTC", "session": "always"}
    far = book_check.judge(_look(bk, rule), {"side": "long", "qty": 0.35, "price": 104.0, "risk_usd": 1.0})
    assert far["action"] == action and "may not be this order's market" in far["says"]
    assert far["detail"]["unreadable"]
    near = book_check.judge(_look(bk, rule), {"side": "long", "qty": 0.35, "price": 101.0, "risk_usd": 1.0})
    assert "may not be this order's market" not in (near["says"] or "")
    unknown = book_check.judge(_look(bk, rule), {"side": "long", "qty": 0.35, "risk_usd": 1.0})
    assert "may not be this order's market" not in (unknown["says"] or "")


def test_the_phoenix_adapter_checks_the_name_its_orders_use():
    from dashboard.adapters import phoenix as phx_adapter
    for s in ("BTCUSDT", "kPEPE", "AAPL", "EURUSD", " BTC "):
        assert phx_adapter.Adapter.book_market(s) == phx_adapter.phoenix_symbol(s)
    assert state is not None
