"""The Phoenix order book reader (providers/phoenix.py ``book``): one paced request with a short
time limit, the shared back-off honoured before any network call, a 429 recorded, a huge or broken
answer refused, trading hours kept until they can change, and a stale book recognised by its slot.

No network: ``urlopen`` is replaced by a made-up venue. Made-up prices and slots only."""
import io
import json
import time
import urllib.error

import pytest

from dashboard import orderbook, ratelimit, reqbudget
from dashboard.providers import phoenix


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def made_up_book(slot=1000, mid=50.0):
    return {"slot": slot, "symbol": "MADEUP", "mid": mid,
            "bids": [[mid - 0.01, 10.0], [mid - 0.05, 50.0]], "asks": [[mid + 0.01, 10.0], [mid + 0.05, 50.0]]}


@pytest.fixture
def venue(strat_home, monkeypatch):
    """A made-up Phoenix: routes answer from ``answers``; every URL asked is kept in ``asked``."""
    phoenix._slot_ref.clear()
    phoenix._last_book.clear()
    phoenix._sessions.clear()
    monkeypatch.setattr(phoenix, "_bucket", reqbudget.TokenBucket(100.0, 100.0))
    v = {"asked": [], "book": made_up_book(), "calendar": (404, {"error": "market_calendar_not_configured"}),
         "raise": None}

    def urlopen(req, timeout=None):
        url = req.full_url
        v["asked"].append((url, timeout))
        if v["raise"] is not None:
            raise v["raise"]
        if "/view/orderbook/" in url:
            b = v["book"]
            if isinstance(b, dict):   # a book answers with the very name it was asked for
                b = {**b, "symbol": url.rsplit("/", 1)[1]}
            return Resp(b if isinstance(b, bytes) else json.dumps(b).encode())
        code, body = v["calendar"]
        if code != 200:
            raise urllib.error.HTTPError(url, code, "x", {}, io.BytesIO(json.dumps(body).encode()))
        return Resp(json.dumps(body).encode())
    monkeypatch.setattr(phoenix.urllib.request, "urlopen", urlopen)
    yield v
    ratelimit.clear(phoenix.VENUE)


def test_one_read_gives_levels_slot_and_hours(venue):
    bk = orderbook.read("phoenix", "MADEUP", timeout_s=1.5)
    assert bk["bids"][0] == (49.99, 10.0) and bk["asks"][0] == (50.01, 10.0)
    assert bk["seq"] == 1000 and bk["session"] == "always" and bk["stale"] is False
    assert [u for u, _ in venue["asked"]][0].endswith("/v1/view/orderbook/MADEUP")
    assert all(t <= 1.5 for _u, t in venue["asked"])     # the short time limit reaches the socket
    # the trading hours are kept: a second read asks only for the book
    orderbook.read("phoenix", "MADEUP")
    assert sum("calendar" in u for u, _ in venue["asked"]) == 1 and len(venue["asked"]) == 3


def test_out_of_hours_is_closed_until_the_next_change(venue):
    later = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600))
    venue["calendar"] = (200, {"currentState": "afterHours", "nextMarketState": "open", "utcNextTransition": later})
    bk = orderbook.read("phoenix", "MADEUP")
    assert bk["session"] == "closed" and bk["session_until_ms"] > time.time() * 1000


def test_a_rate_limit_already_recorded_means_no_network_call(venue):
    ratelimit.record(phoenix.VENUE, 120)
    with pytest.raises(orderbook.RateLimited) as e:
        orderbook.read("phoenix", "MADEUP")
    assert e.value.until and not venue["asked"]


def test_a_429_is_recorded_for_every_phoenix_reader(venue):
    venue["raise"] = urllib.error.HTTPError("u", 429, "x", {"Retry-After": "90"}, io.BytesIO(b"rate_limited"))
    with pytest.raises(orderbook.RateLimited):
        orderbook.read("phoenix", "MADEUP")
    assert ratelimit.blocked_until(phoenix.VENUE)
    with pytest.raises(ValueError, match="rate-limited"):
        phoenix.candles("BTC", "1h", 10)            # the candle path honours the same back-off


def test_a_timeout_is_said_plainly(venue):
    import socket
    venue["raise"] = socket.timeout("timed out")
    with pytest.raises(orderbook.BookUnreadable, match="timed out after 0.5 s"):
        orderbook.read("phoenix", "MADEUP", timeout_s=0.5)


def test_no_budget_room_in_time_sends_nothing(venue, monkeypatch):
    monkeypatch.setattr(phoenix, "_bucket", reqbudget.TokenBucket(0.01, 1.0))
    phoenix._bucket.try_acquire(1)
    with pytest.raises(orderbook.BudgetBusy):
        orderbook.read("phoenix", "MADEUP", timeout_s=0.5)
    assert not venue["asked"]


def test_a_huge_or_broken_answer_is_refused(venue):
    venue["book"] = b"x" * (phoenix.BOOK_MAX_BYTES + 10)
    with pytest.raises(orderbook.BookUnreadable, match="more than 2 MB"):
        orderbook.read("phoenix", "MADEUP")
    venue["book"] = b"<html>"
    with pytest.raises(orderbook.BookUnreadable, match="not JSON"):
        orderbook.read("phoenix", "MADEUP")
    venue["book"] = {**made_up_book(), "bids": [[51.0, 1.0]], "asks": [[50.0, 1.0]]}
    with pytest.raises(orderbook.BookUnreadable, match="crossed"):
        orderbook.read("phoenix", "MADEUP")


def test_a_book_far_behind_the_newest_slot_is_stale(venue):
    orderbook.read("phoenix", "MADEUP")                 # slot 1000, now
    phoenix._slot_ref["at"] -= 100                       # that was 100 s ago
    venue["book"] = made_up_book(slot=1010)              # only 10 slots on: about 96 s behind
    bk = orderbook.read("phoenix", "OTHER")
    assert bk["stale"] is True and "before the newest Solana slot" in bk["stale_why"]


def test_a_book_that_never_changes_slot_is_stale(venue):
    orderbook.read("phoenix", "MADEUP")
    phoenix._last_book["MADEUP"] = (1000, time.time() - 60)
    phoenix._slot_ref.clear()
    bk = orderbook.read("phoenix", "MADEUP")
    assert bk["stale"] is True and "has not changed slot" in bk["stale_why"]


def test_the_candle_reader_is_unchanged_by_the_book_reader():
    assert phoenix._fetch.__defaults__ is None   # one argument, the 30 s limit inside, as before
    import inspect
    assert "timeout=30" in inspect.getsource(phoenix._fetch)


def test_try_acquire_waits_at_most_its_limit_and_keeps_room():
    now = [0.0]
    slept = []
    b = reqbudget.TokenBucket(1.0, 5.0, clock=lambda: now[0], sleep=lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)))
    assert b.try_acquire(1, keep=2.0) and b.try_acquire(1, keep=2.0) and b.try_acquire(1, keep=2.0)
    assert not b.try_acquire(1, keep=2.0)               # would leave fewer than 2 for trading
    assert b.try_acquire(1, max_wait=1.5, keep=2.0) and slept   # waited for a refill, within the limit
    assert not b.try_acquire(10)                         # more than the bucket can ever hold
