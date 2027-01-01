"""The paper trial (dashboard/idea_trial.py): a rule fixed at the start, on new trades only, that never goes live."""
import ast
import json
import random
from pathlib import Path

import pytest

from dashboard import deployments, idea_trial as T, state

T0 = 1_800_000_000
H4 = 14_400


@pytest.fixture
def paper(monkeypatch):
    """A made-up paper account: rows on paper, and the closed trades each market shows."""
    class P:
        rows = {}
        trades = {}
        position = {}
        broken = set()
        reads = 0

        def on(self, name="sample-trend", markets=("ZEPH",), version="v1"):
            for m in markets:
                self.rows[(name, m)] = version

        def add(self, m, r, entered, held=H4):
            self.trades.setdefault(m, []).append({"entry_ts": entered * 1000, "exit_ts": (entered + held) * 1000, "r": r, "exit_reason": "stop"})

        def read(self, name, m):
            self.reads += 1
            if m in self.broken:
                raise OSError("no prices")
            return {"fingerprint": self.rows[(name, m)], "timeframe": "4h", "complete": True, "from_ts": T0 * 1000,
                    "closed": self.trades.get(m, []), "position": self.position.get(m)}
    p = P()
    p.rows, p.trades, p.position, p.broken = {}, {}, {}, set()
    monkeypatch.setattr(deployments, "load", lambda: [{"strategy": s, "symbol": m, "mode": "paper", "fingerprint": v} for (s, m), v in p.rows.items()])
    return p


def tick(p, at):
    return T.tick(now=at, reader=p.read, force=True)


JUDGED = {"avg_r": 0.4, "avg_r_low": 0.2, "drop_r": 8.0, "trades": 120}


def test_the_rule_is_written_down_at_the_start_and_never_changes(paper, monkeypatch):
    paper.on()
    first = T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    assert first["state"] == "trial" and first["trades"] == 0 and first["ends_at"] == T0 + 365 * 86400
    monkeypatch.setattr(T, "PROVEN_AT", 2)
    monkeypatch.setattr(T, "MIN_RESULTS", 1)
    again = T.start("sample-trend", ["ZEPH"], {"avg_r": 9.0}, now=T0 + 50)
    assert again["rule"] == first["rule"] and again["started_at"] == T0
    paper.add("ZEPH", 3.0, T0 + 100)
    assert tick(paper, T0 + 86400) == [] and T.status("sample-trend")["rule"] == first["rule"]


def test_only_trades_opened_after_the_start_count_and_each_only_once(paper):
    paper.on()
    paper.add("ZEPH", 5.0, T0 - 100)
    T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    paper.add("ZEPH", 1.0, T0 + 100)
    for i in range(4):
        tick(paper, T0 + 86400 + i)
    s = T.status("sample-trend")
    assert s["trades"] == 1 and s["avg_r"] == 1.0


def test_a_trade_keeps_the_result_it_had_when_it_was_first_seen(paper):
    paper.on()
    T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    paper.add("ZEPH", -1.0, T0 + 100)
    tick(paper, T0 + 86400)
    paper.trades["ZEPH"][0]["r"] = 4.0
    tick(paper, T0 + 90000)
    assert T.status("sample-trend")["avg_r"] == -1.0
    paper.trades["ZEPH"].clear()             # the prices no longer reach back to it
    tick(paper, T0 + 95000)
    assert T.status("sample-trend")["trades"] == 1


def test_good_results_prove_it_and_nothing_goes_live(paper):
    paper.on()
    T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    for i in range(40):
        paper.add("ZEPH", 1.5 if i % 2 else -1.0 if i % 4 else 1.0, T0 + 100 + i * 20_000)
    got = tick(paper, T0 + 900_000)
    assert [(c["from"], c["to"], c["by"]) for c in got] == [("trial", "proven", "results")]
    s = T.status("sample-trend")
    assert s["state"] == "proven" and "Real money is your own step" in s["says"] and s["trades"] >= 20
    assert tick(paper, T0 + 990_000) == []      # said once
    assert deployments.load()[0]["mode"] == "paper"


def test_poor_results_retire_it_and_a_deep_fall_ends_it(paper):
    paper.on()
    T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    for i in range(30):
        paper.add("ZEPH", -1.0, T0 + 100 + i * 20_000)
    assert tick(paper, T0 + 900_000)[0]["to"] == "retired"
    rule = T.make_rule(JUDGED, 1, T0)
    up_then_down = [1.0, -0.9] * 8 + [8.0] * 1 + [-1.05] * 25
    assert T.decide({**rule, "retired_at": 10 ** 9, "proven_at": 10 ** 9}, up_then_down)[:2] == ("retired", "drop")


def test_when_the_time_is_over_it_says_so_and_gives_no_verdict(paper):
    paper.on()
    s = T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    paper.add("ZEPH", 0.1, T0 + 100)
    got = tick(paper, s["ends_at"] + 1)
    assert (got[0]["to"], got[0]["by"]) == ("unfinished", "time")
    assert "no verdict" in T.status("sample-trend")["says"]


def test_no_prices_wait_but_do_not_keep_a_trial_open_for_ever(paper):
    paper.on()
    s = T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    paper.broken = {"ZEPH"}
    assert tick(paper, T0 + 86400) == [] and T.status("sample-trend")["state"] == "trial"
    assert tick(paper, s["ends_at"] + 1)[0]["by"] == "time"


def test_a_changed_version_starts_again_and_asks_for_more(paper):
    paper.on()
    first = T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    for i in range(19):
        paper.add("ZEPH", 1.0, T0 + 100 + i * 20_000)
    tick(paper, T0 + 500_000)
    paper.on(version="v2")
    got = tick(paper, T0 + 600_000)
    assert (got[0]["to"], got[0]["by"]) == ("unfinished", "version")
    s = T.status("sample-trend")
    assert s["state"] == "trial" and s["attempt"] == 2 and s["trades"] == 0 and s["version"] == "v2"
    assert s["rule"]["proven_at"] == 2 * first["rule"]["proven_at"]
    tick(paper, T0 + 700_000)
    assert T.status("sample-trend")["trades"] == 0      # the old version's trades stay with the old trial


def test_a_version_already_judged_gets_no_second_try(paper):
    paper.on()
    T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    for i in range(30):
        paper.add("ZEPH", -1.0, T0 + 100 + i * 20_000)
    tick(paper, T0 + 900_000)
    assert T.start("sample-trend", ["ZEPH"], JUDGED, now=T0 + 10 ** 6)["state"] == "retired"


def test_taken_off_paper_ends_it(paper):
    paper.on()
    T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    paper.rows.clear()
    assert tick(paper, T0 + 9000)[0]["by"] == "paper"


def test_it_needs_paper_and_a_real_name(paper):
    with pytest.raises(ValueError, match="paper first"):
        T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    with pytest.raises(ValueError):
        T.start("../x", ["ZEPH"], JUDGED, now=T0)


def test_an_unreadable_file_is_left_as_it_is(paper, strat_home):
    paper.on()
    (strat_home / T.FILE).write_text("{broken")
    with pytest.raises(ValueError, match="cannot be read"):
        T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    assert T.tick(now=T0) == [] and T.listing() == [] and T.status("sample-trend")["state"] is None
    assert (strat_home / T.FILE).read_text() == "{broken"


def test_trades_opened_together_in_several_markets_are_one_result():
    span = T.GROUP_CANDLES * H4
    trades = [["ZEPH", T0, T0 + 10, 1.0], ["NODE", T0 + 5, T0 + 20, 2.0], ["ZEPH", T0 + span + 5, T0 + span + 10, -1.0]]
    late = T0 + 10 * span
    assert T.group(trades, 2, H4, late) == [1.5, -1.0]
    assert T.group(trades, 2, H4, T0 + span + 20) == [1.5]              # the second stretch is not over
    assert T.group(trades, 2, H4, late, holding=[T0 + 6]) == [-1.0]      # one of the first is still open
    assert T.group(trades, 1, H4, late) == [1.0, 2.0, -1.0]


def test_it_is_not_read_more_often_than_needed(paper):
    paper.on()
    T.start("sample-trend", ["ZEPH"], JUDGED, now=T0)
    T.tick(now=T0 + 10, reader=paper.read)
    T.tick(now=T0 + 20, reader=paper.read)
    assert paper.reads == 1


def test_a_huge_or_odd_result_never_breaks_the_sum():
    rule = T.make_rule(None, 1, T0)
    assert T.decide(rule, [-9.0] * 25)[0] == "retired"
    assert T.decide(rule, [60.0] + [-1.0] * 60)[0] == "retired"
    assert T.decide(rule, []) == (None, None, 0)


def test_the_simulation_says_what_the_table_in_the_module_says():
    none = T.simulate(0.0, 250, 500)
    assert none["proven"] <= 0.10
    assert T.simulate(0.0, 250, 500, "steady")["proven"] <= 0.10
    assert T.simulate(-0.1, 120, 300)["proven"] <= 0.05
    assert T.simulate(0.45, 120, 300)["proven"] >= 0.85
    assert 0.2 <= T.simulate(0.2, 120, 400)["proven"] <= 0.5


def test_markets_that_move_together_do_not_prove_luck():
    rng, rule, proven = random.Random(5), T.make_rule(None, 1, 0), 0
    for _ in range(300):
        at, trades = 0.0, []
        for _e in range(60):
            at += rng.expovariate(1 / 6.0) * 86400
            same = T.made_up(rng)
            for m in range(4):
                a = int(at + rng.uniform(0, 1) * 86400)
                trades.append([str(m), a, a + int(rng.uniform(1, 5) * 86400), same if rng.random() < 0.8 else T.made_up(rng)])
        proven += T.decide(rule, T.group(trades, 4, H4, 1e12))[0] == "proven"
    assert proven / 300 <= 0.10


def test_need_and_length_follow_the_test():
    assert T.need_for(0.1) > T.need_for(0.2) > T.need_for(0.3) > T.need_for(0.5)
    fast = T.make_rule({"avg_r": 0.6, "avg_r_low": 0.4, "results_per_month": 40}, 1, T0)
    slow = T.make_rule({"avg_r": 0.2, "avg_r_low": 0.05, "results_per_month": 3}, 1, T0)
    assert fast["ends_at"] == T0 + T.MIN_DAYS * 86400 and fast["enough_time"] is True
    assert slow["ends_at"] == T0 + T.MAX_DAYS * 86400 and slow["enough_time"] is False


def test_it_knows_no_way_to_an_order():
    src = Path(T.__file__).read_text()
    names = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert not names & {"trader", "adapters", "go_live"} and "go_live" not in src and "send_to_paper" not in src
    assert json.dumps(state.read_json(T.FILE, {})) == "{}"


def test_the_real_paper_track_is_read(built, monkeypatch):
    """The real reader on a real paper track, with candles of our own and no network."""
    import time as _t

    from conftest import make_candles
    from dashboard import paper as real
    now = int(_t.time())
    cs = make_candles(n=300)
    for i, c in enumerate(cs):
        c["ts"] = (now - (300 - i) * 3600) * 1000
    monkeypatch.setattr(real, "_candles_for", lambda *a: cs)
    monkeypatch.setattr(real, "_source_for", lambda *a: "sample")
    deployments.send_to_paper(built.name, "TESTUSDT")
    s = T.start(built.name, ["TESTUSDT"], JUDGED)
    assert s["state"] == "trial" and T.tick(force=True) == []
    assert T.status(built.name)["checked_at"] is not None
