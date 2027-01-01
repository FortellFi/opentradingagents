"""After a reconnect the stream is read at once, and what closed meanwhile is read beside it. The venue ends
a stream that leaves its ping unanswered for a minute: reading every market first made it drop again and again."""
import json
import threading
import time

import pytest

from dashboard import dashboard, state

H = 3_600_000
PAIR = ("binance", "ZEPHUSDT", "1h")


def bars(n, start=1_700_000_000_000 // H * H):
    return [{"ts": start + i * H, "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.0, "volume": 1.0} for i in range(n)]


@pytest.fixture
def live(monkeypatch):
    x = dashboard.Live(state.load_config())
    x.done = []
    monkeypatch.setattr(x, "_recompute", lambda *p, **k: x.done.append(p))
    monkeypatch.setattr(x, "_pair_has_open", lambda *p: False)
    return x


def served(monkeypatch, rows):
    asked = []
    monkeypatch.setattr(dashboard, "_load_candles", lambda *a, **k: asked.append(a) or list(rows))
    return asked


def closed(ts):
    return json.dumps({"data": {"E": 1, "k": {"s": "ZEPHUSDT", "i": "1h", "t": ts, "T": ts + H - 1, "o": "1", "h": "2", "l": "0.5",
                                              "c": "1.5", "v": "10", "x": True}}})


def test_a_market_with_nothing_new_is_not_worked_out_again(live, monkeypatch):
    b = bars(5)
    live.candles[PAIR] = list(b)
    served(monkeypatch, b)
    live._refresh_pair(*PAIR, known_is_done=True)
    assert live.done == []
    live._refresh_pair(*PAIR)                                  # asked for plainly, it always is
    assert live.done == [PAIR]


def test_a_new_candle_a_first_read_and_an_open_position_are_worked_out(live, monkeypatch):
    b = bars(6)
    served(monkeypatch, b)
    live._refresh_pair(*PAIR, known_is_done=True)              # never read before
    live.candles[PAIR] = b[:5]
    live._refresh_pair(*PAIR, known_is_done=True)              # one closed meanwhile
    assert live.done == [PAIR, PAIR] and live.candles[PAIR] == b
    monkeypatch.setattr(live, "_pair_has_open", lambda *p: True)
    live._refresh_pair(*PAIR, known_is_done=True)              # an exit it owes is tried again
    assert len(live.done) == 3


def test_a_candle_that_closed_while_reading_is_kept(live, monkeypatch):
    b = bars(6)
    live.candles[PAIR] = list(b)
    served(monkeypatch, b[:5])
    live._refresh_pair(*PAIR, known_is_done=True)
    assert live.candles[PAIR] == b and live.done == []


def test_a_closed_candle_is_never_decided_on_a_hole(live, monkeypatch):
    b = bars(8)
    live.candles[PAIR] = b[:4]
    asked = served(monkeypatch, b[:7])
    live._on_message(closed(b[7]["ts"]))
    assert len(asked) == 1 and [c["ts"] for c in live.candles[PAIR]] == [c["ts"] for c in b] and live.done == [PAIR]
    live._on_message(closed(b[7]["ts"] + H))                   # the next one follows on: nothing is read
    assert len(asked) == 1 and len(live.candles[PAIR]) == 9 and len(live.done) == 2


def test_without_the_missing_candles_nothing_is_decided(live, monkeypatch):
    live.candles[PAIR] = bars(4)
    def down(*a, **k): raise OSError("no network")
    monkeypatch.setattr(dashboard, "_load_candles", down)
    with pytest.raises(OSError):                               # ends the stream: it reconnects and catches up
        live._on_message(closed(bars(8)[7]["ts"]))
    assert live.done == [] and len(live.candles[PAIR]) == 4


def test_the_stream_is_read_while_the_catch_up_is_still_busy(live, monkeypatch):
    free, seen, over = threading.Event(), threading.Event(), threading.Event()

    class Sock:
        def __init__(self, url): pass
        def messages(self):
            yield "first"
            over.wait(5)
        def close(self): pass
    monkeypatch.setattr(dashboard, "WebSocket", Sock)
    monkeypatch.setattr(live, "_on_message", lambda m: seen.set())
    busy = []
    monkeypatch.setattr(live, "_refresh_pair", lambda *p, **k: busy.append((p, k)) or free.wait(5))
    live._streams_key = "zephusdt@kline_1h/nodeusdt@kline_1h"
    threading.Thread(target=live.stream_loop, daemon=True).start()
    try:
        assert seen.wait(3) and len(busy) == 1                 # a message was read, one market is still being read
        free.set()
        end = time.time() + 3
        while len(busy) < 2 and time.time() < end:
            time.sleep(0.01)
        assert sorted(p for p, _ in busy) == [("binance", "NODEUSDT", "1h"), ("binance", "ZEPHUSDT", "1h")]
        assert all(k == {"known_is_done": True} for _, k in busy)
    finally:
        live._streams_key = ""
        over.set()


def test_a_market_that_could_not_be_read_is_tried_again_and_an_old_catch_up_ends(live, monkeypatch):
    sock, calls = object(), []
    live._sock = sock
    live.CATCH_UP_AGAIN = 0.01

    def read(source, sym, tf, known_is_done):
        calls.append(sym)
        if sym == "NODEUSDT" and calls.count(sym) < 3:
            raise OSError("no network")
    monkeypatch.setattr(live, "_refresh_pair", read)
    live._catch_up_stream("zephusdt@kline_1h/nodeusdt@kline_1h", sock)
    assert calls.count("NODEUSDT") == 3 and calls.count("ZEPHUSDT") == 1
    calls.clear()
    live._catch_up_stream("zephusdt@kline_1h", object())       # the connection it belongs to is gone
    assert calls == []
