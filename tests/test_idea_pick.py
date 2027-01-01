"""Picking a direction and its cards: only what fits, no kind ruled out, repeatable, and a pick of the person that cannot be
used is said. The brief, the fit and the records are fakes of the contract's shapes."""
import collections
import json
import sys

import pytest

from dashboard import blocks, idea_pick, ideas, inputs

BRIEF = {"markets": [{"symbol": s, "kind": k, "timeframes": tf} for s, k, tf in (
    ("ZEPHUSDT", "crypto", ["4h", "1d"]), ("NODEUSDT", "crypto", ["4h", "1d"]), ("GLID", "stocks", ["1d"]), ("LUMA", "stocks", ["1d"]), ("ORBT", "commodities", ["1d"]))],
    "data": ["funding"], "running": []}


def yes(direction, brief):
    return {"ok": True, "why": None, "change": None}


def rec(family, state="dropped", n=1, cause="no_edge", **more):
    d = {"family": family, "kind": "crypto", "hold": "days", "timeframe": "4h", "reason": None, **more}
    return [{"direction": dict(d), "state": state, "cause": cause if state == "dropped" else None} for _ in range(n)]


def many(who="agent", n=150, **kw):
    kw.setdefault("brief", BRIEF)
    kw.setdefault("fit", yes)
    return [idea_pick.choose(who, seed=s, **kw) for s in range(n)]


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """The band behind the table needs thousands of draws, which these many picks do not."""
    monkeypatch.setattr(ideas, "BAND_DRAWS", 40)


@pytest.fixture(autouse=True)
def basic_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(blocks, "FACTS", tmp_path / "facts.json")
    return tmp_path / "facts.json"


# ------------------------------------------------------------------ the shape, and the same seed

def test_a_direction_has_the_shape_of_the_contract():
    got = idea_pick.choose("agent", None, BRIEF, [], yes, 7)
    d = got["direction"]
    r = blocks.get(d["reason"], "reason")
    assert set(d) == {"family", "kind", "hold", "reason", "timeframe"}
    assert d["family"] in r["families"] and d["kind"] in r["kinds"] and d["hold"] in r["hold"] and d["timeframe"] in idea_pick.TIMEFRAMES[d["hold"]]
    assert got["seed"] == 7 and got["from"] == "agent" and r["name"] in got["why"]
    assert [c["family"] for c in got["considered"] if c["picked"]] == [d["family"]]
    json.dumps(got)


@pytest.mark.parametrize("who", idea_pick.WHO)
def test_the_same_seed_gives_the_same_pick_and_cards(who):
    recs = rec("trend", n=5) + rec("volume", "candidate")
    a, b = (idea_pick.choose(who, {"families": ["trend", "volume"]}, BRIEF, recs, yes, 11) for _ in range(2))
    assert a == b
    assert idea_pick.cards(a["direction"], None, recs, 11) == idea_pick.cards(b["direction"], None, recs, 11)


def test_without_a_seed_one_is_made_and_repeats():
    a = idea_pick.choose("random", brief=BRIEF, fit=yes)
    assert a["seed"] >= 1 and idea_pick.choose("random", brief=BRIEF, fit=yes, seed=a["seed"]) == a


def test_who_is_checked():
    with pytest.raises(ValueError):
        idea_pick.choose("somebody")


# ------------------------------------------------------------------ the agent's draw

def test_what_passed_comes_up_more_and_nothing_drops_to_zero():
    recs = rec("trend", n=20) + rec("trend", "candidate", 8) + [r for f in ideas.FAMILIES if f not in ("trend", "other") for r in rec(f, n=30)]
    n = collections.Counter(g["direction"]["family"] for g in many(n=600, records=recs))
    assert n["trend"] == max(n.values()) and n["trend"] > 200
    assert set(n) == set(ideas.FAMILIES) - {"other"}


def test_a_few_failures_do_not_rule_a_kind_out():
    n = collections.Counter(g["direction"]["family"] for g in many(n=400, records=rec("mean_reversion", n=10)))
    assert n["mean_reversion"] >= 8


def test_twenty_tries_without_a_pass_mean_little_when_one_in_twenty_passes():
    recs = [r for f in ideas.FAMILIES if f not in ("volume", "other") for r in rec(f, "candidate", 1) + rec(f, n=19)] + rec("volume", n=20)
    n = collections.Counter(g["direction"]["family"] for g in many(n=400, records=recs, explore=0))
    assert n["volume"] >= 10


def test_a_part_goes_to_the_kind_tried_least():
    recs = [r for f in ideas.FAMILIES if f not in ("volume", "other") for r in rec(f, n=4) + rec(f, "proven", 4)]
    got = many(n=40, records=recs, explore=1.0)
    assert {g["drawn"] for g in got} <= {"least", "any"}
    assert all(g["direction"]["family"] == "volume" for g in got if g["drawn"] == "least")
    assert "tried least" in next(g for g in got if g["drawn"] == "least")["why"]
    assert all(g["drawn"] == "share" for g in many(n=20, records=recs, explore=0))


def test_what_was_never_judged_does_not_count():
    quiet = [{**r, "state": s} for r in rec("trend") for s in ("parked", "unfinished")] + rec("trend", cause="duplicate") + rec("trend", cause="does_not_fit")
    assert idea_pick._seen(quiet) == []
    assert idea_pick._seen([None, 3, {}, {"state": "dropped", "direction": "x"}])[0]["family"] == "other"
    assert idea_pick._seen(None) == []


def test_a_retired_idea_counts_as_tried_and_not_as_passed():
    assert [r["passed"] for r in idea_pick._seen(rec("trend", "retired") + rec("trend", "trial"))] == [False, True]


def test_a_record_without_a_family_gets_one_from_its_name():
    got = idea_pick._seen([{"name": "funding-crowded-fade", "state": "dropped", "kind": "crypto"}])
    assert got[0]["family"] == "funding_positioning"


def test_a_kind_that_runs_already_comes_up_less():
    busy = {**BRIEF, "running": [{"name": f"r{i}", "family": "trend"} for i in range(8)]}
    recs = [r for f in ideas.FAMILIES if f != "other" for r in rec(f, "candidate", 2) + rec(f, n=8)]
    a, b = (sum(g["direction"]["family"] == "trend" for g in many(n=300, records=recs, brief=br, explore=0)) for br in (BRIEF, busy))
    assert 0 < b < a


def test_better_proof_comes_up_more():
    n = collections.Counter(blocks.get(g["direction"]["reason"], "reason")["strength"] for g in many(n=300))
    assert n["mixed"] + n["strong"] > n["weak"] + n["unproven"] > 0


# ------------------------------------------------------------------ only what fits

@pytest.mark.parametrize("who", ["agent", "random"])
def test_only_what_fits_is_picked_and_the_rest_is_said(who):
    def only_crypto(d, b):
        return {"ok": d["kind"] == "crypto", "why": f"No {d['kind']} here.", "change": f"Allow {d['kind']}."}
    got = many(who, 60, fit=only_crypto)
    assert {g["direction"]["kind"] for g in got} == {"crypto"}
    parked = got[0]["parked"]
    assert {(p["why"], p["change"]) for p in parked} == {("No stocks here.", "Allow stocks."), ("No commodities here.", "Allow commodities.")}
    assert all(p["count"] > 0 and p["direction"]["kind"] != "crypto" for p in parked)


@pytest.mark.parametrize("who", idea_pick.WHO)
def test_when_nothing_fits_no_direction_is_made_up(who):
    got = idea_pick.choose(who, {"families": ["trend"]}, BRIEF, [], lambda d, b: {"ok": False, "why": "The room is used up.", "change": "Use another account."}, 1)
    assert got["direction"] is None and "The room is used up. Use another account." in got["why"]
    assert idea_pick.cards(got["direction"]) == []


def test_a_fit_that_breaks_lets_nothing_through():
    def broken(d, b):
        if d["kind"] == "stocks":
            raise KeyError("goal")
        return "yes" if d["kind"] == "commodities" else {"ok": True}
    got = many(n=40, fit=broken)
    assert {g["direction"]["kind"] for g in got} == {"crypto"}
    assert any("could not be checked (KeyError)" in p["why"] for p in got[0]["parked"])


def test_fit_is_told_the_data_a_reason_needs_and_asked_once():
    asked = []
    idea_pick.choose("agent", None, BRIEF, [], lambda d, b: asked.append((tuple(d["needs"]), d["family"] == "funding_positioning", d["kind"], d["hold"], d["timeframe"])) or {"ok": True}, 1)
    assert len(asked) == len(set(asked)) and any(a[0] == ("funding",) for a in asked)


def test_without_idea_brief_the_plain_checks_hold(monkeypatch):
    monkeypatch.setitem(sys.modules, "dashboard.idea_brief", None)      # the import fails, as before that part is there
    import dashboard
    monkeypatch.delattr(dashboard, "idea_brief", raising=False)
    got = [idea_pick.choose("random", None, {**BRIEF, "goal": {}}, [], None, s) for s in range(80)]
    for g in got:
        d = g["direction"]
        assert not (d["kind"] != "crypto" and d["timeframe"] == "4h")
        assert set(blocks.get(d["reason"], "reason")["needs"]) <= {"candles", "funding", "market_open"}
    assert all(p["why"] and p["change"] for g in got for p in g["parked"])


def test_an_empty_brief_still_gives_a_direction_without_extra_data():
    got = idea_pick.choose("agent", seed=3)
    assert got["direction"] and set(blocks.get(got["direction"]["reason"], "reason")["needs"]) <= {"candles", "market_open"}


def test_without_reasons_it_says_so(monkeypatch, tmp_path):
    monkeypatch.setattr(blocks, "DIR", tmp_path)
    got = idea_pick.choose("agent", None, BRIEF, [], yes, 1)
    assert got["direction"] is None and "could not be read" in got["why"]


# ------------------------------------------------------------------ surprise me

def test_random_uses_no_results_and_reaches_every_kind():
    recs = rec("trend", "proven", 30)
    a, b = many("random", 300, records=recs), many("random", 300)
    assert [g["direction"] for g in a] == [g["direction"] for g in b]
    n = collections.Counter(g["direction"]["family"] for g in a)
    assert set(n) == set(ideas.FAMILIES) - {"other"} and max(n.values()) < 3 * min(n.values())


# ------------------------------------------------------------------ I choose

def mine(seed=1, brief=BRIEF, fit=yes, **picks):
    return idea_pick.choose("mine", picks, brief, [], fit, seed)


def test_picks_narrow_the_draw():
    for s in range(30):
        d = mine(s, families=["Trend", "mean reversion"], markets=["crypto"], hold="days")["direction"]
        assert d["family"] in ("trend", "mean_reversion") and d["kind"] == "crypto" and d["hold"] == "days"
    assert mine(reasons=["month-end-cash"])["direction"]["reason"] == "month-end-cash"
    assert mine(data=["funding"])["direction"]["reason"] in ("crowded-longs", "shorts-pay-to-stay")
    assert mine()["direction"]


def test_own_markets_are_passed_on_to_the_fit_and_the_direction():
    seen = []
    got = mine(markets=["ZEPHUSDT", "nodeusdt"], fit=lambda d, b: seen.append(d.get("markets")) or {"ok": True})
    assert got["direction"]["kind"] == "crypto" and got["direction"]["markets"] == ["ZEPHUSDT", "NODEUSDT"] == seen[0]


@pytest.mark.parametrize("picks,what,text", [
    ({"families": ["trend", "magic"]}, "magic", "not known"),
    ({"families": ["trend"], "reasons": ["nope"]}, "nope", "not in the library"),
    ({"families": ["trend"], "data": ["open_interest"]}, "open_interest", "no history here"),
    ({"families": ["trend"], "data": ["moon_phase"]}, "moon_phase", "not known"),
    ({"families": ["trend"], "tools": ["nope"]}, "nope", "not in the library"),
    ({"markets": ["crypto", "QQQQQQQUSDT"]}, "QQQQQQQUSDT", "does not offer"),
    ({"hold": ["days", "years"]}, "years", "not known"),
])
def test_a_pick_that_cannot_be_used_is_said(picks, what, text):
    got = mine(**picks)
    row = next(p for p in got["parked"] if p.get("pick") == what)
    assert text in row["why"] and row["change"]
    if "reasons" not in picks:
        assert got["direction"] and "could not be used" in got["why"]


def test_a_pick_nobody_understands_is_never_read_as_anything():
    for picks in ({"families": ["magic"]}, {"reasons": ["nope"]}, {"markets": ["QQQQQQQUSDT"]}, {"hold": ["years"]}):
        got = mine(**picks)
        assert got["direction"] is None and got["parked"][0]["change"], picks


def test_picks_that_contradict_each_other_are_said_once():
    got = mine(reasons=["crowded-longs"], markets=["stocks"])
    assert got["direction"] is None and "does not go with" in got["why"]
    assert len([p for p in got["parked"] if p.get("pick")]) == 1
    both = mine(reasons=["crowded-longs", "month-end-cash"], markets=["stocks"])
    assert both["direction"]["reason"] == "month-end-cash" and [p["pick"] for p in both["parked"]] == ["crowded-longs"]


def test_a_picked_reason_that_does_not_fit_is_named_while_another_goes_on():
    def no_funding(d, b):
        return {"ok": "funding" not in d["needs"], "why": "This needs funding, and its source is off.", "change": "Switch it on."}
    got = mine(reasons=["crowded-longs", "slow-news-trend"], fit=no_funding)
    assert got["direction"]["reason"] == "slow-news-trend"
    assert got["parked"][0]["pick"] == "crowded-longs" and got["parked"][0]["change"] == "Switch it on."


def test_own_words_narrow_and_say_what_they_matched():
    got = [mine(s, text="fade a sharp push when funding is overcrowded, on bitcoin") for s in range(15)]
    assert "crowded-longs" in {g["direction"]["reason"] for g in got} and {g["direction"]["kind"] for g in got} == {"crypto"}
    assert "Your words come closest to" in got[0]["why"] and "Your words name crypto" in got[0]["why"]
    odd = mine(text="qqqq zzzz")
    assert odd["direction"] and "match no reason" in odd["why"]
    clash = mine(reasons=["month-end-cash"], text="do this on gold")
    assert clash["direction"]["kind"] == "stocks" and "does not go with the rest" in clash["why"]


def test_picks_are_used_only_when_the_person_chooses():
    assert idea_pick.choose("agent", {"families": ["magic"]}, BRIEF, [], yes, 2) == idea_pick.choose("agent", None, BRIEF, [], yes, 2)


@pytest.mark.parametrize("junk", [{"families": 3, "reasons": {"a": 1}, "hold": [None, 4], "text": 9, "markets": [[]]}, {"text": "x" * 50_000}, "no dict"])
def test_junk_picks_do_not_break_it(junk):
    assert "direction" in idea_pick.choose("mine", junk, BRIEF, [], yes, 1)


# ------------------------------------------------------------------ the cards

def test_cards_for_every_reason():
    for r in blocks.load("reason"):
        for fam in r["families"]:
            d = {"family": fam, "kind": r["kinds"][0], "hold": r["hold"][0], "timeframe": idea_pick.TIMEFRAMES[r["hold"][0]][0], "reason": r["id"]}
            got = idea_pick.cards(d, None, [], 4)
            n = collections.Counter(c["kind"] for c in got)
            assert n["reason"] == 1 and 1 <= n["state"] <= 2 and 3 <= n["tool"] <= 6 and 2 <= n["exit"] <= 3 and 8 <= len(got) <= 14, (r["id"], fam, n)
            assert all(c["buildable"] and c["why"] and c["by"] == "library" for c in got) and len({c["id"] for c in got}) == len(got)
            assert [c["role"] for c in got if c["kind"] == "exit"].count("stop") == 1
            assert not {"calm", "wild"} <= {c["id"] for c in got} and not {"trending", "ranging"} <= {c["id"] for c in got}
            extra = [x for x in r["needs"] if x != "candles" and x not in inputs.COMPUTED]
            assert [c["id"] for c in got if c["kind"] == "data"] == extra


TREND = {"family": "trend", "kind": "crypto", "hold": "days", "timeframe": "4h", "reason": "crypto-new-money"}


def test_the_reason_carries_its_record():
    got = idea_pick.cards(TREND, None, rec("trend", reason="crypto-new-money") + rec("trend", "trial", reason="crypto-new-money"), 1)
    assert got[0]["known"] == {"tried": 2, "passed": 1, "says": "1 of 2 ideas with this reason passed."}
    assert "tested yet" in idea_pick.cards(TREND, None, [], 1)[0]["known"]["says"]


def test_tools_are_buildable_have_their_data_and_differ(basic_tools):
    def t(helpers, **more):
        return {"buildable": True, "helpers": helpers, "needs": ["candles"], "speed": "medium", "families": ["trend"], "line": "Something.", **more}
    basic_tools.write_text(json.dumps({
        **{f"cross-{i}": t(["macd", "ema"]) for i in range(30)}, "st": t(["supertrend"]), "adx": t(["adx"]), "zz": t(["zigzag"]), "bb": t(["bollinger"]),
        "vol": t(["volume_zscore"]), "no": t([], buildable=False), "oi": t(["roc"], needs=["candles", "open_interest"]), "other": t(["rsi"], families=["volume"])}))
    for s in range(12):
        got = {c["id"] for c in idea_pick.cards(TREND, None, [], s, brief=BRIEF) if c["kind"] == "tool"}
        assert got >= {"st", "adx", "zz", "bb", "vol"} and len(got) == 6 and not got & {"no", "oi", "other"}
    on = {**BRIEF, "data": ["funding", "open_interest"]}
    assert any("oi" in {c["id"] for c in idea_pick.cards(TREND, None, [], s, brief=on)} for s in range(12))


def test_own_tools_and_data_come_first_and_say_so():
    got = idea_pick.cards(TREND, {"tools": ["vwap", "nope"], "data": ["funding", "open_interest"]}, [], 1, brief=BRIEF)
    tools = [c for c in got if c["kind"] == "tool"]
    assert tools[0]["id"] == "vwap" and tools[0]["by"] == "you" and tools[1]["by"] == "library"
    assert [(c["id"], c["by"]) for c in got if c["kind"] == "data"] == [("funding", "you")]     # what is off is no card; choose says it


def test_data_that_is_off_is_never_a_card():
    for s in range(10):
        assert not [c for c in idea_pick.cards(TREND, None, [], s, brief={**BRIEF, "data": []}) if c["kind"] == "data"]


def test_a_time_limit_suits_the_holding_time():
    seen = {}
    for hold, tf in idea_pick.HOLD_CANDLES:
        d = {"family": "funding_positioning", "kind": "crypto", "hold": hold, "timeframe": tf, "reason": None}
        seen[(hold, tf)] = {c["setting"]["time_limit"] for s in range(5) for c in idea_pick.cards(d, None, [], s) if c["id"] == "time-limit"}
    assert seen == {k: {v} for k, v in idea_pick.HOLD_CANDLES.items()}


# ------------------------------------------------------------------ a family for strategies that carry none

@pytest.mark.parametrize("strategy,family", [
    ("funding-crowded-fade", "funding_positioning"), ("donchian-breakout", "breakout"), ("turn-of-month-hold", "seasonality"), ("ema-pullback", "pullback"),
    ("sample-trend", "other"), ("atr-breakout", "breakout"), ("zeph", "other"), ("", "other"), (None, "other"), (5, "other"),
    ({"name": "x1", "tags": ["idea", "donchian"]}, "breakout"), ({"name": "x1", "family": "momentum", "tags": ["donchian"]}, "momentum"),
    ({"name": "x1", "family": "calendar"}, "seasonality"), ({"name": "x1-breakout", "family": "other"}, "other"),
    ({"name": "x1", "inputs": ["market_open", "open_interest"]}, "funding_positioning"),
    ({"name": "x1", "text": "Sells when the price is overbought and buys when it is oversold, back to the average."}, "mean_reversion"),
    ({"name": "x1", "text": "Buys a breakout on heavy volume while volatility is low."}, "other"),
    ({"name": "x1", "text": "It waits.\n\n**When it fails:** a breakout, a new high, a donchian channel break."}, "other"),
    ({"name": "x1", "text": "It waits.", "code": "v = vwap(candles)"}, "volume"),
])
def test_families_for(strategy, family):
    how = idea_pick.family_how(strategy)
    assert idea_pick.families_for(strategy) == how["family"] == family, how
    assert how["how"]


def test_a_strategy_in_the_folders_is_read_and_its_code_never_run(tmp_path, monkeypatch):
    from dashboard import spec
    d = tmp_path / "plain-one"
    d.mkdir()
    (d / "strategy.md").write_text("---\nname: plain-one\ntags: [idea]\n---\n\nBuys the first pullback to the average after a retest.\n")
    (d / "signal.py").write_text("raise SystemExit('run')\n")
    monkeypatch.setattr(spec, "discover", lambda: {"plain-one": d})
    assert idea_pick.families_for("plain-one") == "pullback"
    (d / "strategy.md").write_text("no front matter")
    assert idea_pick.families_for("plain-one") == "other"
