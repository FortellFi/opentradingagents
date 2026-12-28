"""The state read never replays paper tests: it shows the last answer and returns at once."""
import threading
import time

import pytest

from dashboard import dashboard as dash
from dashboard import paper, state

ROW = {"strategy": "sample-trend", "symbol": "ZEPHUSDT",
       "readiness": {"ready": False, "trades": 3, "trades_need": 20, "days": 2, "days_need": 14}}


@pytest.fixture(autouse=True)
def built(strategy_factory):
    return strategy_factory(name="sample-trend")


def _on_paper(symbols=("ZEPHUSDT",)):
    state.write_json("deployments.json", [{"strategy": "sample-trend", "symbol": s, "mode": "paper", "since": 1}
                                          for s in symbols])


def _settle():
    for t in threading.enumerate():
        if t.name == "paper-progress":
            t.join(5)


def test_two_snapshots_in_a_row_replay_the_paper_tests_once(strat_home, monkeypatch):
    calls = []
    monkeypatch.setattr(paper, "tracks", lambda cfg: calls.append(1) or [ROW])
    _on_paper()
    live = dash.Live(state.load_config())
    live.snapshot()
    _settle()
    second = live.snapshot()
    _settle()
    assert len(calls) == 1
    assert "3 of 20 trades" in second["next"]["says"]      # the last answer is kept and shown


def test_a_slow_paper_replay_does_not_delay_a_snapshot(strat_home, monkeypatch):
    release, calls = threading.Event(), []

    def slow(cfg):
        calls.append(1)
        release.wait(10)
        return [ROW]

    monkeypatch.setattr(paper, "tracks", slow)
    _on_paper()
    live = dash.Live(state.load_config())
    start = time.monotonic()
    first = live.snapshot()
    again = live.snapshot()
    assert time.monotonic() - start < 3
    assert first["next"]["step"] == again["next"]["step"] == "paper"
    assert live.lock.acquire(timeout=1)          # and the replay holds nothing the live loop needs
    live.lock.release()
    release.set()
    _settle()
    assert len(calls) == 1                       # one at a time, however often it is asked


def test_a_failed_replay_keeps_the_last_answer_and_a_stopped_track_is_dropped(strat_home, monkeypatch):
    monkeypatch.setattr(paper, "tracks", lambda cfg: [ROW])
    _on_paper()
    live = dash.Live(state.load_config())
    live.snapshot()
    _settle()

    def broken(cfg):
        raise OSError("venue down")

    monkeypatch.setattr(paper, "tracks", broken)
    live._paper_prog["at"] = 0.0
    live.snapshot()
    _settle()
    assert "3 of 20 trades" in live.snapshot()["next"]["says"]
    _on_paper(("NODEUSDT",))                      # the track the kept answer is about was stopped
    assert "3 of 20 trades" not in live.snapshot()["next"]["says"]
    _settle()
