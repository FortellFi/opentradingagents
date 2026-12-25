"""The "Stop all trading" button must give instant, honest feedback while the kill switch closes
positions one by one. The page builds that feedback from the trade events the engine publishes as
each close happens, so this guards the engine half of the contract: every successful close is
announced on its own (not only failures), each as it happens, and the one-line summary comes last.

The page half (the spinner banner, the live count, the dismissable summary and the honest
not-confirmed state) is covered by test_stop_feedback_render.py.
"""
from test_kill_every_position import two  # noqa: F401 - the two-position fixture
from test_trader import no_keychain  # noqa: F401 - the in-memory keychain the fixture needs


def test_kill_publishes_a_closed_event_for_every_position_as_it_closes(two, no_keychain):  # noqa: F811
    seen = []
    two.publish = lambda kind, e: seen.append((kind, e))
    res = two.kill(True)
    trade = [e for k, e in seen if k == "trade"]
    closed = [e for e in trade if e.get("event") == "closed"]
    # both positions closed, each announced in its own event (the page counts "Closing 2 of 2")
    assert [e["symbol"] for e in closed] == ["BTCUSDT", "ETHUSDT"]
    # the kill() return value stays the authoritative tally the summary is built from
    assert [e["symbol"] for e in res["closed"]] == ["BTCUSDT", "ETHUSDT"] and not res["failed"]
    # the per-close events arrive before the final one-line summary, so progress shows live
    assert trade[-1].get("event") == "kill_switch"
    assert trade[-1] == {"event": "kill_switch", "on": True, "closed": 2, "failed": 0}


def test_a_refused_close_is_published_too_so_the_row_can_say_still_open(two, no_keychain, monkeypatch):  # noqa: F811
    from dashboard import adapters
    from dashboard.adapters import fake
    real = fake.FakeAdapter.close

    def close(self, symbol):
        if symbol == "BTCUSDT":
            raise adapters.AdapterError("venue down")
        return real(self, symbol)
    monkeypatch.setattr(fake.FakeAdapter, "close", close)
    seen = []
    two.publish = lambda kind, e: seen.append(e)
    two.kill(True)
    # the refused close is published as a failed close, with the symbol, so the page can mark that
    # one row "still open" rather than leaving it looking closed
    fails = [e for e in seen if e.get("event") == "failed" and e.get("action") == "close"]
    assert [e["symbol"] for e in fails] == ["BTCUSDT"]
    closed = [e for e in seen if e.get("event") == "closed"]
    assert [e["symbol"] for e in closed] == ["ETHUSDT"]
