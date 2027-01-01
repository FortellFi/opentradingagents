"""Parked ideas (idea_park.py): kept with why and what would change it, back only when what stopped them is
known to be gone, and followed on new prices cheaply, with costs, without a trade or a try."""
import json
import math
import os
import time

import pytest

from dashboard import agent_program, auto_draft, auto_ideas, data, deployments, idea_park as park, locked_code, spec, state, testplan
from test_idea_brief import brief, direction, judged, market

DAY = 86_400
SOURCE = '''
import math, time
def candles(symbol, timeframe, bars):
    if symbol == "GONEUSDT":
        raise ValueError("no such market")
    step = 14_400_000
    end = int(time.time() * 1000) // step * step
    out = []
    for i in range(-bars, 1):
        n = end // step + i
        a, b = 100 + 6 * math.sin(n / 40 * 2 * math.pi), 100 + 6 * math.sin((n + 1) / 40 * 2 * math.pi)
        out.append({"ts": n * step, "open": a, "high": max(a, b) + .05, "low": min(a, b) - .05, "close": b, "volume": 10.0})
    return out
'''
TURN = '''def generate(candles, params, position):
    print("a strategy may print")
    if len(candles) < 5:
        return {"action": "hold", "reason": "too few candles"}
    a, b, c = (x["close"] for x in candles[-3:])
    if position == "long":
        return {"action": "flat", "reason": "it turned down"} if c < b else {"action": "hold", "reason": "rising"}
    if c > b and b <= a:
        return {"action": "long", "stop": c * 0.97, "reason": "it turned up"}
    return {"action": "hold", "reason": "no turn"}
'''


def write(name, code=TURN):
    folder = spec.user_dir() / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "strategy.md").write_text(f"---\nname: {name}\ntimeframe: 4h\nmarkets: [BTCUSDT]\ndata: testsrc\nlookback: 20\n---\n\nTurns.\n")
    (folder / "signal.py").write_text(code)


@pytest.fixture
def coded(strat_home, monkeypatch):
    """A parked idea with code, prices without a network, and no live candle about to close."""
    (strat_home / "data").mkdir()
    (strat_home / "data" / "testsrc.py").write_text(SOURCE)
    write("turn-up")
    real = agent_program.clean_env
    dead = {k: "http://127.0.0.1:9" for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")}
    monkeypatch.setattr(agent_program, "clean_env", lambda p=None, extra=None: {**real(p, extra), **dead})
    monkeypatch.setattr(auto_ideas, "quiet_until", lambda now: None)
    return strat_home


def put(name="turn-up", days=40, **more):
    return park.park({"name": name, "direction": direction(), "why": "At $0.50 a trade the order is too small.", "change": "Risk more.",
                      "cause": "risk", "markets": ["BTCUSDT"], "source": "testsrc", **more}, brief(goal={"risk_usd": 0.5}),
                     now=time.time() - days * DAY)


# ------------------------------------------------------------------ kept

def test_a_parked_idea_is_kept_with_why_and_change():
    row = park.park({"direction": direction(), "why": "Too\nsmall \u2014 really.", "change": "Risk more.", "cause": "risk"}, brief(), now=1000)
    assert row["why"] == "Too small, really." and row["change"] == "Risk more." and row["state"] == "parked" and row["times"] == 1
    assert park.parked() == [row]


def test_parking_the_same_again_is_one_entry_counted():
    park.park({"direction": direction(), "why": "One.", "cause": "risk"}, brief(), now=1000)
    row = park.park({"direction": direction(), "why": "Two.", "cause": "costs"}, brief(), now=2000)
    assert len(park.parked()) == 1 and (row["times"], row["parked_at"], row["seen_at"], row["why"]) == (2, 1000, 2000, "Two.")
    park.park({"direction": direction(hold="weeks"), "why": "Other.", "cause": "risk"}, brief())
    assert len(park.parked()) == 2


def test_the_true_cause_is_found_when_the_caller_has_none():
    small = brief(goal={"risk_usd": 0.5})
    a = park.park({"direction": direction(), "why": "x", "id": "abc"}, small)
    assert (a["cause"], a["title"], a["idea"]) == ("risk", "Trend, crypto, held for days", "abc")
    b = park.park({"name": "deep-drop", "direction": direction(), "why": "x", "cause": "does_not_fit", "judged": judged(drop_r=20.0)}, brief())
    assert (b["cause"], b["title"]) == ("room", "deep-drop")
    assert park.recheck(brief([market(min_order_usd=None), market("ETHUSDT", min_order_usd=None)])) == []
    assert [x["title"] for x in park.recheck(brief())] == ["Trend, crypto, held for days"]


def test_an_idea_without_a_name_or_a_direction_is_refused():
    with pytest.raises(ValueError):
        park.park({"why": "x"})
    assert park.parked() == []


def test_a_broken_file_is_put_aside_not_thrown_away(strat_home):
    (strat_home / park.FILE).write_text("{half")
    assert park.parked() == []
    park.park({"direction": direction(), "why": "x", "cause": "risk"})
    assert len(park.parked()) == 1
    assert [p.read_text() for p in strat_home.glob(park.FILE + ".broken-*")] == ["{half"]


# ------------------------------------------------------------------ back

def test_a_larger_risk_brings_it_back_with_the_reason():
    park.park({"direction": direction(), "why": "x", "cause": "risk"}, brief(goal={"risk_usd": 0.5}))
    assert park.recheck(brief(goal={"risk_usd": 0.5})) == []
    back = park.recheck(brief(goal={"risk_usd": 7.0}), now=5)
    assert [b["back"] for b in back] == [{"at": 5, "why": "It fits now: the risk of a trade went from $0.50 to $7.00."}]
    assert park.parked() == [] and park.parked("back")[0]["id"] == back[0]["id"] and park.recheck(brief()) == []
    assert park.take(back[0]["id"]) and park.parked("taken") and not park.take("nope")


def test_what_still_does_not_fit_gets_todays_reason():
    park.park({"direction": direction(), "why": "old", "cause": "risk"}, brief(goal={"risk_usd": 0.5}))
    assert park.recheck(brief([market()])) == []
    assert park.parked()[0]["cause"] == "min_markets" and "proves nothing" in park.parked()[0]["why"]


def test_a_fact_that_is_missing_now_brings_nothing_back():
    park.park({"direction": direction(), "why": "x", "cause": "risk"}, brief(goal={"risk_usd": 0.5}))
    unknown = brief([market(min_order_usd=None), market("ETHUSDT", min_order_usd=None)])
    assert park.recheck(unknown) == [] and park.recheck(brief(goal={"risk_usd": None})) == []
    park.park({"direction": direction(hold="weeks"), "why": "x", "cause": "history"}, brief())
    assert park.recheck(brief([market(days=None), market("ETHUSDT", days=None)], goal={"risk_usd": 0.5})) == []


def test_more_history_brings_it_back_without_any_other_change():
    young, old = ([market(days=n), market("ETHUSDT", days=n)] for n in (500, 560))
    park.park({"direction": direction(), "why": "x", "cause": "history"}, brief(young))
    assert park.recheck(brief(young)) == []
    assert park.recheck(brief(old))[0]["back"]["why"] == "It fits now: there is more history to test it on."


def test_a_reason_the_fit_does_not_look_at_ends_only_with_a_change():
    park.park({"direction": direction(), "why": "The person said no.", "cause": "other"}, brief())
    assert park.recheck(brief()) == [] and park.recheck(brief(goal={"left_to_lose": 5.1})) == []      # one lost trade is no change
    assert "venue is other" in park.recheck(brief(venue={"name": "other"}))[0]["back"]["why"]
    park.park({"direction": direction(hold="weeks"), "why": "Nobody knew the facts then.", "cause": "other"})
    long = [market(days=1600), market("ETHUSDT", days=1600)]
    assert park.recheck(brief(long)) == [] and len(park.recheck(brief(long, data=["funding", "crypto_mood"]))) == 1


def test_a_tested_idea_comes_back_only_when_its_measures_fit_too():
    park.park({"name": "deep-drop", "direction": direction(), "why": "x", "cause": "room", "judged": judged(drop_r=20.0)}, brief())
    assert park.recheck(brief()) == []
    assert len(park.recheck(brief(goal={"left_to_lose": 160.0}))) == 1


def test_parked_again_after_it_came_back_starts_a_new_stay():
    park.park({"direction": direction(), "why": "x", "cause": "risk"}, brief(goal={"risk_usd": 0.5}), now=1)
    park.recheck(brief())
    row = park.park({"direction": direction(), "why": "y", "cause": "risk"}, brief(goal={"risk_usd": 0.5}), now=9)
    assert (row["state"], row["parked_at"], row["back"], row["times"]) == ("parked", 9, None, 2)


# ------------------------------------------------------------------ followed on new prices

def test_a_parked_idea_is_followed_from_the_day_it_was_parked_with_costs(coded):
    row = put(days=40)
    got = park.replay()
    r = got[0]["replay"]
    # one turn up in 40 candles of 4h: 40 days hold six
    assert 4 <= r["trades"] <= 7 and all(t["at"] >= row["parked_at"] for t in r["trips"]) and r["r"] > 0 and "Too few" in r["says"]
    assert "problem" not in r and "bps" in r["costs"] and r["markets"]["BTCUSDT"]["trades"] == r["trades"]
    w = park.forward()
    assert w["rows"][0]["trades"] == r["trades"] and w["says"].startswith("1 parked idea would have made ") and "times what one trade risks" in w["says"] and w["waiting"] == 0
    # it is no test, no try, no trade
    assert state.read_runs() == [] and testplan.read() == [] and deployments.load() == []


def test_dearer_costs_make_it_worse(coded):
    put()
    cheap = park.replay()[0]["replay"]["r"]
    state.set_config_path("execution.fee_bps", 80.0)
    park._edit(lambda d: d["items"][0].pop("tried_at"))
    assert park.replay()[0]["replay"]["r"] < cheap


def test_only_a_few_a_day_the_longest_waiting_first(coded, monkeypatch):
    ran = []
    monkeypatch.setattr(park, "_in_child", lambda item, venue, stop=None: ran.append(item["name"]) or {})
    for i in range(5):
        write(f"turn-{i}")
        put(f"turn-{i}", days=10 + i)
    assert len(park.replay(limit=10)) == park.REPLAYS_A_DAY == 3 and ran == ["turn-4", "turn-3", "turn-2"]
    assert park.replay(limit=10) == []
    tomorrow = time.time() + DAY + 60
    assert len(park.replay(limit=10, now=tomorrow)) == 3 and ran[3:5] == ["turn-1", "turn-0"]


def test_it_waits_while_a_live_candle_closes_or_when_that_is_not_known(coded, monkeypatch):
    put()
    monkeypatch.setattr(park, "_in_child", lambda *a, **k: pytest.fail("it ran"))
    monkeypatch.setattr(auto_ideas, "quiet_until", lambda now: now + 60)
    assert park.replay() == []
    monkeypatch.setattr(auto_ideas, "quiet_until", lambda now: 1 / 0)
    assert park.replay() == []


def test_a_crash_in_the_middle_still_counts_as_one_of_the_day(coded, monkeypatch):
    put()

    def dies(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(park, "_in_child", dies)
    with pytest.raises(KeyboardInterrupt):
        park.replay()
    assert park._read()["replays"]["n"] == 1 and park.replay() == []


def test_changed_or_missing_code_is_not_run_and_what_was_found_stays(coded, monkeypatch):
    put()
    found = park.replay()[0]["replay"]["trades"]
    write("turn-up", TURN + "\n# another rule\n")
    got = park.replay(now=time.time() + 2 * DAY)[0]["replay"]
    assert got["trades"] == found and "its code was changed" in got["problem"]
    (spec.user_dir() / "turn-up" / "signal.py").unlink()
    assert "its files are gone" in park.replay(now=time.time() + 4 * DAY)[0]["replay"]["problem"]


def test_one_market_without_prices_does_not_hide_the_other(coded):
    put(markets=["GONEUSDT", "BTCUSDT"])
    r = park.replay()[0]["replay"]
    assert "no such market" in r["markets"]["GONEUSDT"]["error"] and r["trades"] > 0
    park._edit(lambda d: d["items"].clear())
    put(markets=["GONEUSDT"])
    got = park.replay(now=time.time() + DAY)[0]["replay"]
    assert got["trades"] is None and got["says"].startswith("It could not be followed") and park.forward()["waiting"] == 1


def test_a_source_that_needs_a_key_is_never_read(coded):
    put(source="fortell")
    assert "which is not read here" in park.replay()[0]["replay"]["says"]


def test_a_strategy_that_never_ends_is_stopped(coded, monkeypatch):
    write("turn-up", "import time\ndef generate(c, p, s):\n    time.sleep(60)\n")
    put()
    monkeypatch.setattr(park, "REPLAY_SECONDS", 3)
    t = time.time()
    assert "longer than" in park.replay()[0]["replay"]["says"] and time.time() - t < 20


def test_nothing_new_yet_is_no_trade_and_no_fault(coded):
    put(days=1.01)
    park._edit(lambda d: d["items"][0].update(parked_at=int(time.time()) - 3600, tried_at=1))
    r = park.replay()[0]["replay"]
    assert (r["trades"], r["says"]) == (0, "Parked today. No finished trade since.")


def test_ideas_without_code_and_those_that_came_back_are_not_followed(coded, monkeypatch):
    monkeypatch.setattr(park, "_in_child", lambda *a, **k: pytest.fail("it ran"))
    park.park({"direction": direction(), "why": "x", "cause": "risk"}, now=1)
    put()
    park._edit(lambda d: [i.update(state="back") for i in d["items"] if i["name"]])
    assert park.replay(limit=5) == []


@pytest.mark.skipif(locked_code._wall() is None, reason="no system sandbox here")
def test_code_nobody_has_read_runs_locked(coded):
    code = ("import os\n" + TURN).replace('    print("a strategy may print")\n',
                                          f'    open({str(coded / "leak")!r}, "w").write("x")\n')
    write("turn-up", code)
    locked_code.mark(spec.user_dir() / "turn-up")
    put()
    r = park.replay()[0]["replay"]
    assert not (coded / "leak").exists() and not r["trades"]
    write("turn-up")            # the same mark, clean code: it is followed as any other
    park._edit(lambda d: d["items"].clear())
    put()
    assert park.replay(now=time.time() + DAY)[0]["replay"]["trades"] > 0


def test_reading_for_a_page_runs_nothing(coded, monkeypatch):
    put()
    monkeypatch.setattr(agent_program, "run", lambda *a, **k: pytest.fail("a page ran something"))
    monkeypatch.setattr(data, "load", lambda *a, **k: pytest.fail("a page read prices"))
    assert park.forward()["says"] == "No parked idea has a finished trade yet." and len(park.parked()) == 1
    assert json.dumps(park.forward()) and math.isfinite(park.parked()[0]["parked_at"]) and os.path.exists(coded / park.FILE)
