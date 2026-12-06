"""A market is facts about a symbol, asked of the venue - never invented."""
import pytest

from dashboard import markets
from dashboard.adapters import fake


def test_parsing_is_a_last_resort_and_admits_it():
    m = markets.parse("BTCUSDT")
    assert (m.base, m.quote) == ("BTC", "USDT")
    assert m.kind == "unknown" and not m.margined      # a guess never claims a kind
    assert markets.parse("ETHUSDC").quote == "USDC"    # longest quote wins over USD
    assert markets.parse("AAPL").quote is None         # nothing to strip, and it says so


def test_a_venue_that_knows_overrides_the_guess():
    fake.reset(balance=1000, prices={"AAPL": 348.2})
    fake.BOOK["markets"] = {"AAPL": {"base": "AAPL", "quote": "USD", "kind": "stock",
                                     "lot": 0.001, "min_notional": 0.35, "max_leverage": 2}}
    ad = fake.FakeAdapter({"kind": "fake"}, {})
    m = markets.resolve("AAPL", ad, venue="fortell")
    assert (m.base, m.quote, m.kind) == ("AAPL", "USD", "stock")
    assert m.min_notional == 0.35 and m.venue == "fortell"
    assert not m.margined                              # leverage does not apply to a stock


def test_an_unknown_kind_is_not_believed():
    m = markets.from_dict("XYZ", {"base": "X", "kind": "wormhole"})
    assert m.kind == "unknown"


def test_a_venue_that_raises_does_not_break_the_trade():
    class Broken:
        def market(self, symbol):
            raise RuntimeError("exchange down")
    m = markets.resolve("BTCUSDT", Broken())
    assert m.base == "BTC"                             # falls back to the guess, no exception


def test_perps_and_futures_are_the_margined_kinds():
    assert markets.Market("BTCUSDT", "BTC", kind="perp").margined
    assert markets.Market("ESZ6", "ES", kind="future").margined
    assert not markets.Market("AAPL", "AAPL", kind="stock").margined
    assert not markets.Market("BTCUSDT", "BTC", kind="spot").margined
