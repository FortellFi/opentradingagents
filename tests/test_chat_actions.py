"""The money-action permission model of the dashboard chat: the fixed catalogue, the checked
request, the one resolved target, the pure resolve and group rules, and the store (settings,
per-account grants, the one open box, decide, the record of what each message led to). The cases at
the end try every way round the rules we could think of. Everything fails closed."""
import json
import threading
import time

import pytest

from dashboard import chat, chat_actions as ca, deployments, state

PRACTICE = {"kind": "fake", "testnet": True, "added_at": 100}
REAL = {"kind": "fake", "testnet": False, "added_at": 200}
DEPS = [{"strategy": "ma-x", "symbol": "BTCUSDT", "mode": "paper", "venue": None, "account": None},
        {"strategy": "ma-x", "symbol": "BTCUSDT", "mode": "live", "venue": "demo", "account": None,
         "approval": "ask"}]


def conns(**extra):
    out = {"demo": dict(PRACTICE), "live": dict(REAL)}
    out.update(extra)
    return out


def target(kind, raw, c=None, deps=None):
    f = ca.clean_request(kind, raw)
    return f, ca.resolve_target(kind, f, conns() if c is None else c, DEPS if deps is None else deps)


def seen(t, limits=None):
    """What a yes is bound to, as far as these tests change it (chat_actions.BOUND has the whole list)."""
    return {"connection": t.get("connection"), "account": t.get("id"), "accounts": t.get("all"), "limits": limits or {}}


def msg(text="please do it"):
    return chat.send_user(text, page="Desk")["id"]


def ask(kind, raw, c=None, deps=None, limits=None, mid=None):
    f, t = target(kind, raw, c, deps)
    return chat.request(kind, f, t, mid or msg(), seen(t, limits)), f, t


# ---------------------------------------------------------------- the catalogue

def test_only_enforceable_write_actions_are_listed():
    assert ca.KINDS == ["start_paper", "stop_paper", "trading_off", "tighten_limit",
                        "turn_on_ask", "turn_on_auto", "take_live", "raise_limit"]
    for kind in ("read", "build", "backtest", "backtest_nearby"):
        assert kind not in ca.BY_KIND


def test_defaults_plain_rows_allow_money_rows_ask():
    p = ca.default_perms()
    assert p["start_paper"] == ca.ALLOW and p["tighten_limit"] == ca.ALLOW and p["trading_off"] == ca.ALLOW
    assert p["take_live"] == ca.ASK and p["turn_on_auto"] == ca.ASK and p["raise_limit"] == ca.ASK


# ---------------------------------------------------------------- no global allow for money

def test_money_rows_offer_only_ask_or_never():
    for a in ca.ACTIONS:
        assert ca.modes_for(a["kind"]) == ([ca.ASK, ca.NEVER] if a["money"] else [ca.ALLOW, ca.ASK, ca.NEVER])
    with pytest.raises(ValueError):
        chat.set_permission("take_live", "allow")


def test_a_stored_row_allow_on_money_never_runs_on_any_account():
    perms = {**ca.default_perms(), "take_live": ca.ALLOW, "turn_on_auto": ca.ALLOW}
    for name in ("demo", "live"):
        _, t = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": name})
        assert ca.resolve(perms, {}, "take_live", t) == "ask"
        assert ca.resolve(perms, {}, "turn_on_auto", t) == "ask"


def test_a_grant_runs_only_its_own_account():
    _, demo = target("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    grants = {"turn_on_auto": {demo["id"]: {"name": "demo", "real": False}}}
    assert ca.resolve(ca.default_perms(), grants, "turn_on_auto", demo) == "run"
    c = conns()
    c["demo"] = dict(REAL, added_at=100)     # the same name, now real money: a different account
    deps = [dict(d) for d in DEPS]
    _, demo_real = target("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"}, c, deps)
    assert demo_real["id"] != demo["id"]
    assert ca.resolve(ca.default_perms(), grants, "turn_on_auto", demo_real) == "ask"


def test_group_allow_covers_money_only_on_ticked_accounts():
    accts = ca.accounts(conns())
    demo = next(x for x in accts if x["name"] == "demo")
    assert chat.set_group("allow", accts, [demo["id"]])["outcome"] == "ok"
    v = chat.settings_view(accts)
    modes = {r["kind"]: r["mode"] for r in v["rows"]}
    assert modes["start_paper"] == "allow" and modes["take_live"] == "ask" and modes["raise_limit"] == "ask"
    m = chat._read_meta(chat.home())
    _, t_demo = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    _, t_live = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "live"})
    assert ca.resolve(m["perms"], m["grants"], "take_live", t_demo) == "run"
    assert ca.resolve(m["perms"], m["grants"], "take_live", t_live) == "ask"   # real was not ticked
    assert v["group"] == "allow"


def test_group_allow_on_real_money_needs_the_extra_confirmation():
    accts = ca.accounts(conns())
    live = next(x for x in accts if x["name"] == "live")
    assert chat.set_group("allow", accts, [live["id"]])["outcome"] == "confirm_real"
    assert chat._read_meta(chat.home())["grants"] == {}          # nothing written before the confirm
    assert chat.set_group("allow", accts, [live["id"]], confirm_real=True)["outcome"] == "ok"
    assert live["id"] in chat._read_meta(chat.home())["grants"]["take_live"]


def test_group_ask_removes_every_grant():
    accts = ca.accounts(conns())
    chat.set_group("allow", accts, [a["id"] for a in accts], confirm_real=True)
    chat.set_group("ask", accts)
    v = chat.settings_view(accts)
    assert v["group"] == "ask" and all(not r["grants"] for r in v["rows"])


def test_add_and_remove_one_account_in_the_settings():
    accts = ca.accounts(conns())
    demo = next(x for x in accts if x["name"] == "demo")
    live = next(x for x in accts if x["name"] == "live")
    assert chat.add_grant("take_live", demo["id"], accts)["outcome"] == "ok"
    assert chat.add_grant("take_live", live["id"], accts)["outcome"] == "confirm_real"
    with pytest.raises(ValueError):
        chat.add_grant("raise_limit", demo["id"], accts)              # a raise always asks
    with pytest.raises(ValueError):
        chat.add_grant("start_paper", demo["id"], accts)              # not a per-account row
    row = next(r for r in chat.settings_view(accts)["rows"] if r["kind"] == "take_live")
    assert [g["name"] for g in row["grants"]] == ["demo"] and row["grants"][0]["connected"]
    assert [x["name"] for x in row["addable"]] == ["live"]
    chat.remove_grant("take_live", demo["id"])
    row = next(r for r in chat.settings_view(accts)["rows"] if r["kind"] == "take_live")
    assert row["grants"] == []


# ---------------------------------------------------------------- one canonical target

def test_take_live_names_one_connection_and_acts_on_it(monkeypatch):
    f, t = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "venue": "live"})
    assert t["connection"] == "live" and t["real"] is True
    with pytest.raises(ca.Refused):
        ca.clean_request("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT",
                                       "connection": "demo", "venue": "live"})
    with pytest.raises(ca.Refused):
        ca.clean_request("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT",
                                       "connection": "demo", "account": "live"})
    seen = {}
    from dashboard import paper
    monkeypatch.setattr(paper, "check_ready", lambda *a, **k: {"ready": True, "track": {"fingerprint": "fp1"}})
    monkeypatch.setattr(deployments, "go_live", lambda s, y, venue, account, approval, tags=None, checked=None, still=None:
                        seen.update(venue=venue, account=account, approval=approval, checked=checked) or {})
    ca.execute("take_live", f, t, {"source": "x"}, approved={"run": "r", "version": "fp1"})
    # the version the practice record is of goes with it, so a switch meanwhile is refused
    assert seen == {"venue": "live", "account": None, "approval": "ask", "checked": "fp1"}


def test_unknown_connection_is_refused_not_guessed():
    with pytest.raises(ca.Refused, match="no connection is named"):
        target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "nope"})
    with pytest.raises(ca.Refused, match="Did you mean 'demo'"):
        target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "Demo"})


# ---------------------------------------------------------------- Auto only through turn_on_auto

def test_take_live_never_takes_approval_from_the_agent():
    with pytest.raises(ca.Refused, match="Ask first"):
        ca.clean_request("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo",
                                       "approval": ["auto"]})


# ---------------------------------------------------------------- stop_paper touches paper only

def test_stop_paper_refused_when_live_exists():
    with pytest.raises(ca.Refused, match="live deployment"):
        target("stop_paper", {"strategy": "ma-x", "symbol": "BTCUSDT"})
    with pytest.raises(ca.Refused, match="needs: symbol"):
        ca.clean_request("stop_paper", {"strategy": "ma-x"})


def test_discard_paper_never_removes_live(tmp_path):
    state.write_json(deployments.FILE, [dict(d) for d in DEPS])
    with pytest.raises(ValueError, match="live deployment"):
        deployments.discard_paper("ma-x", "BTCUSDT")
    assert len(deployments.load()) == 2
    state.write_json(deployments.FILE, [dict(DEPS[0])])
    gone = deployments.discard_paper("ma-x", "btcusdt")
    assert gone and deployments.load() == []


# ---------------------------------------------------------------- unknown means refuse

def test_missing_or_odd_testnet_counts_as_real():
    assert ca.is_real({"kind": "fake"}) is True
    assert ca.is_real({"testnet": "true"}) is True
    assert ca.is_real({"testnet": 1}) is True
    assert ca.is_real({"testnet": True}) is False
    assert ca.is_real(None) is True


def test_unreadable_connections_refuse():
    with pytest.raises(ca.Refused, match="could not be read"):
        ca.resolve_target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"}, None, DEPS)


def test_no_connection_named_uses_what_the_engine_would_and_shows_it():
    f, t = target("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT"})
    assert t["connection"] == "demo" and t["named"] is False       # the one it is live on
    p = {"id": "x", "kind": "turn_on_auto", "fields": f, "target": t, "snapshot": {"limits": {}}}
    rows = ca.box_view(p, conns(), DEPS, {})["rows"]
    assert any(r[0] == "Picked" for r in rows)
    with pytest.raises(ca.Refused, match="name a connection"):
        target("take_live", {"strategy": "ma-x", "symbol": "ETHUSDT"})   # two accounts, none live


def test_turn_on_needs_it_live_there_first():
    with pytest.raises(ca.Refused, match="take_live first"):
        target("turn_on_ask", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "live"})


# ---------------------------------------------------------------- limits are for all accounts

def test_raise_never_touches_the_loss_floor():
    with pytest.raises(ca.Refused, match="total loss floor"):
        ca.clean_request("raise_limit", {"limits": ["max_total_loss_usd=5000"]})
    with pytest.raises(ca.Refused, match="total loss floor"):
        ca._set_limits({"max_total_loss_usd": 5000}, loosen=True, tags={})


def test_tighten_cannot_set_an_unset_floor(tmp_path):
    (state.home() / "config.yaml").write_text("limits:\n  max_daily_loss_usd: 50\n")
    with pytest.raises(ca.Refused):
        ca._set_limits({"max_total_loss_usd": 100}, loosen=False, tags={})
    assert state.load_config()["limits"].get("max_total_loss_usd") is None


def test_raise_box_shows_old_and_new_for_all_accounts_and_asks_to_loosen():
    f, t = target("raise_limit", {"limits": ["max_daily_loss_usd=80"]})
    assert t["scope"] == "limits" and t["connection"] is None
    p = {"id": "x", "kind": "raise_limit", "fields": f, "target": t,
         "snapshot": {"limits": {"max_daily_loss_usd": 50}}}
    box = ca.box_view(p, conns(), DEPS, {"max_daily_loss_usd": 50})
    rows = {r[0]: r[1] for r in box["rows"]}
    assert rows["Daily loss limit"] == "$50 to $80" and rows["Applies to"] == "all accounts"
    assert box["confirm"] == "loosen" and box["can_always"] is False


# ---------------------------------------------------------------- tied to the box seen

def test_decide_needs_the_id_of_the_open_box_and_runs_once():
    out, f, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    pid = out["proposal"]["id"]
    assert chat.decide("someother", "allow_once", seen(t))["outcome"] == "stale"
    first = chat.decide(pid, "allow_once", seen(t))
    assert first["outcome"] == "run"
    assert first["proposal"]["target"]["connection"] == "demo" and first["proposal"]["fields"] == f
    assert chat.decide(pid, "allow_once", seen(t))["outcome"] == "none"        # a second click does nothing


def test_two_clicks_at_once_run_once():
    out, _, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    pid, results = out["proposal"]["id"], []
    ts = [threading.Thread(target=lambda: results.append(chat.decide(pid, "allow_once", seen(t))["outcome"]))
          for _ in range(6)]
    for x in ts:
        x.start()
    for x in ts:
        x.join()
    assert sorted(results) == ["none"] * 5 + ["run"]


# ---------------------------------------------------------------- the box shows the facts

def test_box_shows_mode_venue_market_risk_limits_version_and_state(strategy_factory):
    strategy_factory(name="ma-x")
    f, t = target("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    lim = {"max_total_loss_usd": 200, "max_risk_per_trade_usd": 10}
    p = {"id": "x", "kind": "turn_on_auto", "fields": f, "target": t,
         "snapshot": ca.bound_to("turn_on_auto", f, t, DEPS, {"limits": lim})}
    box = ca.box_view(p, conns(), DEPS, lim, {"version": "1.3.0", "risk_per_trade_pct": 1.0})
    rows = {r[0]: r[1] for r in box["rows"]}
    assert rows["Mode"].startswith("Auto")
    assert rows["Account"] == "demo (practice)" and rows["Venue"] == "fake"
    assert rows["Market"] == "BTCUSDT" and rows["Strategy"] == "ma-x v1.3.0"
    assert rows["Now"] == "paper on, live Ask first on demo"
    assert rows["Risk per trade"] == "1% of the account, at most $10"
    assert rows["Limit: Total loss floor"] == "$200"
    assert box["blocked"] is None and box["practice"] is True


def test_take_live_box_shows_readiness_and_needs_the_tick_when_not_ready():
    f, t = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "live"})
    p = {"id": "x", "kind": "take_live", "fields": f, "target": t, "snapshot": {"limits": {}}}
    box = ca.box_view(p, conns(), DEPS, {}, ready={"ready": False, "says": "needs 3 more days"})
    assert ["Practice run", "needs 3 more days", "warn"] in box["rows"]
    assert box["needs_tick"] is True and box["confirm"] == "real"
    box = ca.box_view(p, conns(), DEPS, {}, ready={"ready": False, "error": "no prices"})
    assert box["needs_tick"] is True and "could not be checked" in dict((r[0], r[1]) for r in box["rows"])["Practice run"]
    box = ca.box_view(p, conns(), DEPS, {}, ready={"ready": True, "says": "Ready for real money."})
    assert box["needs_tick"] is False


def test_anyway_and_unknown_fields_are_refused():
    with pytest.raises(ca.Refused, match="tick in the box"):
        ca.clean_request("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "anyway": True})
    with pytest.raises(ca.Refused, match="unknown field"):
        ca.clean_request("start_paper", {"strategy": "ma-x", "symbol": "BTCUSDT", "leverage": "50"})
    with pytest.raises(ca.Refused, match="does not apply"):
        ca.clean_request("start_paper", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})


# ---------------------------------------------------------------- the user's Ask is respected

def test_ask_on_a_lowering_action_asks():
    for kind in ("trading_off", "tighten_limit", "stop_paper"):
        assert ca.resolve({kind: ca.ASK}, {}, kind, {"key": "x"}) == "ask"
        assert ca.resolve({}, {}, kind, {"key": "x"}) == "run"          # the default stays Always allow
        assert ca.resolve({kind: ca.NEVER}, {}, kind, {"key": "x"}) == "refuse"


# ---------------------------------------------------------------- one message, once, a few

def test_a_message_runs_each_action_and_target_once():
    mid = msg()
    f, t = target("start_paper", {"strategy": "ma-x", "symbol": "BTCUSDT"})
    first = chat.request("start_paper", f, t, mid, {})
    assert first["outcome"] == "run"
    chat.finish_run(first["run"], True)
    assert chat.request("start_paper", f, t, mid, {})["outcome"] == "already"
    f2, t2 = target("start_paper", {"strategy": "ma-x", "symbol": "ETHUSDT"})
    assert chat.request("start_paper", f2, t2, mid, {})["outcome"] == "run"      # another target is fine


def test_a_message_leads_to_a_few_actions_at_most():
    mid = msg()
    outs = []
    for sym in ("AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT"):
        f, t = target("start_paper", {"strategy": "ma-x", "symbol": sym})
        outs.append(chat.request("start_paper", f, t, mid, {})["outcome"])
    assert outs == ["run"] * ca.MAX_PER_MESSAGE + ["too_many"]


def test_a_denied_box_is_not_asked_again_on_the_same_message():
    out, f, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    chat.decide(out["proposal"]["id"], "deny", seen(t))
    assert chat.request("take_live", f, t, out["proposal"]["for"], {})["outcome"] == "already"


def test_an_old_or_cleared_message_is_refused():
    mid = msg()
    f, t = target("start_paper", {"strategy": "ma-x", "symbol": "BTCUSDT"})
    with pytest.raises(ca.Refused):
        chat.request("start_paper", f, t, mid, {}, now=time.time() + chat.FOR_FRESH + 5)
    chat.clear()
    with pytest.raises(ca.Refused):
        chat.request("start_paper", f, t, mid, {})


# ---------------------------------------------------------------- a crash leaves it unclear

def test_a_run_left_running_by_a_stopped_process_is_unclear_and_not_rerun(monkeypatch):
    mid = msg()
    f, t = target("start_paper", {"strategy": "ma-x", "symbol": "BTCUSDT"})
    rid = chat.request("start_paper", f, t, mid, {})["run"]
    monkeypatch.setattr(chat, "_BOOT", "a-new-process")          # the dashboard restarted
    st = chat.proposal_status(rid)
    assert st["state"] == "unclear" and "check the dashboard" in st["says"]
    assert any("Unclear: Start a paper run" in m["text"] for m in chat.history()["messages"])
    assert chat.request("start_paper", f, t, mid, {})["outcome"] == "already"   # never again by itself
    chat.finish_run(rid, True)                                   # a late result does not overwrite it
    assert chat.proposal_status(rid)["state"] == "unclear"


def test_a_box_left_running_is_unclear(monkeypatch):
    out, _, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    assert chat.decide(out["proposal"]["id"], "allow_once", seen(t))["outcome"] == "run"
    monkeypatch.setattr(chat, "_BOOT", "a-new-process")
    chat.sweep()
    assert chat.proposal_status(out["proposal"]["id"])["state"] == "unclear"
    assert chat.current_proposal() is None


# ---------------------------------------------------------------- odd and broken input

@pytest.mark.parametrize("kind", ca.KINDS)
def test_every_kind_with_every_field_missing_is_refused(kind):
    if ca.BY_KIND[kind]["required"]:
        with pytest.raises(ca.Refused):
            ca.clean_request(kind, {})


@pytest.mark.parametrize("kind", ["Take_Live", "TAKE_LIVE", "take-live", "", None, "take_live ", "raise"])
def test_an_odd_kind_is_refused(kind):
    with pytest.raises(ca.Refused):
        ca.clean_request(kind, {"strategy": "ma-x", "symbol": "BTCUSDT"})


@pytest.mark.parametrize("raw", [
    {"strategy": ["ma-x", "ma-y"], "symbol": "BTCUSDT"},
    {"strategy": "ma-x", "symbol": ["BTCUSDT", "ETHUSDT"]},
    {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": ["demo", "demo"]},
    {"strategy": "MA-X", "symbol": "BTCUSDT"},
    {"strategy": "ma-x; rm -rf", "symbol": "BTCUSDT"},
    {"strategy": "ma-x", "symbol": "BTC USDT"},
    {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo\nlive"},
])
def test_doubled_or_odd_fields_are_refused(raw):
    with pytest.raises(ca.Refused):
        ca.clean_request("take_live", raw)


@pytest.mark.parametrize("lims", [["max_daily_loss_usd=1", "max_daily_loss_usd=2"], ["max_daily_loss_usd=nan"],
                                  ["max_daily_loss_usd=1e9"], ["allowed_symbols=BTC"], ["bogus=1"],
                                  ["max_daily_loss_usd"], ["max_daily_loss_usd=inf"]])
def test_bad_limits_are_refused(lims):
    with pytest.raises(ca.Refused):
        ca.clean_request("tighten_limit", {"limits": lims})


def test_a_connection_removed_and_added_again_has_no_grant_and_blocks_its_box():
    accts = ca.accounts(conns())
    demo = next(x for x in accts if x["name"] == "demo")
    chat.add_grant("take_live", demo["id"], accts)
    out, f, t = ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    readded = conns(demo=dict(PRACTICE, added_at=999))
    _, t2 = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"}, readded)
    m = chat._read_meta(chat.home())
    assert ca.resolve(m["perms"], m["grants"], "take_live", t2) == "ask"
    p = chat.current_proposal()
    assert ca.box_view(p, readded, DEPS, {})["blocked"]
    assert chat.decide(p["id"], "allow_once", seen(t2))["outcome"] == "cancelled"
    row = next(r for r in chat.settings_view(ca.accounts(readded))["rows"] if r["kind"] == "take_live")
    assert row["grants"][0]["connected"] is False           # shown, so it can be removed, never used


def test_practice_switched_to_real_between_box_and_click_cancels():
    out, f, t = ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    switched = conns(demo=dict(REAL, added_at=100))
    _, now_t = target("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"}, switched)
    assert now_t["real"] is True
    r = chat.decide(out["proposal"]["id"], "always", seen(now_t))
    assert r["outcome"] == "cancelled"
    assert chat._read_meta(chat.home())["grants"] == {}       # no grant written for either account


def test_limits_changed_between_box_and_click_cancels():
    chat.set_permission("tighten_limit", "ask")
    out, f, t = ask("tighten_limit", {"limits": ["max_daily_loss_usd=40"]}, limits={"max_daily_loss_usd": 50})
    assert out["outcome"] == "asked"
    assert chat.decide(out["proposal"]["id"], "allow_once", seen(t, {"max_daily_loss_usd": 45}))["outcome"] == "cancelled"


def test_limits_changed_cancels_a_raise():
    out, f, t = ask("raise_limit", {"limits": ["max_daily_loss_usd=80"]}, limits={"max_daily_loss_usd": 50})
    assert out["outcome"] == "asked"
    assert chat.decide(out["proposal"]["id"], "allow_once", seen(t, {"max_daily_loss_usd": 60}))["outcome"] == "cancelled"


def test_permission_set_to_never_between_box_and_click_cancels():
    out, f, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    pid = out["proposal"]["id"]
    chat.set_permission("take_live", "never")                     # cancels the waiting box at once
    assert chat.decide(pid, "allow_once", seen(t))["outcome"] == "none"
    chat.set_permission("take_live", "ask")
    out, f, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    m = chat._read_meta(chat.home())                              # Never written behind the lock's back
    m["perms"]["take_live"] = "never"
    chat._write_meta(chat.home(), m)
    assert chat.decide(out["proposal"]["id"], "allow_once", seen(t))["outcome"] == "cancelled"


def test_two_agents_asking_at_once_get_one_box_and_one_run():
    mid = msg()
    f, t = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    outs = []
    ts = [threading.Thread(target=lambda: outs.append(chat.request("take_live", f, t, mid, {})["outcome"]))
          for _ in range(5)]
    for x in ts:
        x.start()
    for x in ts:
        x.join()
    assert outs.count("asked") == 1 and set(outs) <= {"asked", "already"}
    f2, t2 = target("start_paper", {"strategy": "ma-x", "symbol": "BTCUSDT"})
    outs = []
    ts = [threading.Thread(target=lambda: outs.append(chat.request("start_paper", f2, t2, mid, {})["outcome"]))
          for _ in range(5)]
    for x in ts:
        x.start()
    for x in ts:
        x.join()
    assert outs.count("run") == 1


@pytest.mark.parametrize("version", [None, 0, 1, 99, "2"])
def test_a_permissions_file_of_another_version_allows_nothing(version):
    """What an unknown layout meant by "allow" is not guessed at: every row asks, the grants are gone
    and its open box does not survive."""
    accts = ca.accounts(conns())
    other = {"perms": {"start_paper": "allow", "take_live": "allow"},
             "grants": {"take_live": {accts[0]["id"]: {"name": "demo", "real": False}}},
             "proposal": {"id": "p1", "kind": "take_live", "fields": {}, "target": {}, "for": "m1",
                          "created": time.time(), "state": "open", "snapshot": {}}}
    if version is not None:
        other["perm_version"] = version
    (chat.home() / chat.META).write_text(json.dumps(other))
    v = chat.settings_view(accts)
    assert {r["mode"] for r in v["rows"]} == {"ask"} and all(not r["grants"] for r in v["rows"])
    assert chat.current_proposal() is None
    chat.set_permission("start_paper", "never")                   # written back in this version
    m = json.loads((chat.home() / chat.META).read_text())
    assert m["perm_version"] == chat.PERM_VERSION and m["perms"]["take_live"] == "ask"


@pytest.mark.parametrize("content", ["{not json", "[]", "null", '{"perms": ["allow"]}', '{"perms": "allow"}'])
def test_a_broken_permissions_file_means_ask_never_allow(content):
    (chat.home() / chat.META).write_text(content)
    m = chat._read_meta(chat.home())
    for kind in ca.KINDS:
        assert ca.resolve(m["perms"], m["grants"], kind, {"key": "x", "id": "0" * 16}) == "ask"


def test_a_broken_file_stays_ask_after_the_next_write():
    (chat.home() / chat.META).write_text("{broken")
    chat.reply("hello")                                          # any write rewrites the meta file
    m = chat._read_meta(chat.home())
    assert set(ca.clean_perms(m["perms"]).values()) == {ca.ASK}


def test_damaged_grants_allow_nothing():
    bad = {"take_live": {"not-an-id": {"name": "demo", "real": False}},
           "start_paper": {"0" * 16: {"name": "demo", "real": False}},
           "turn_on_auto": {"1" * 16: {"name": "demo", "real": "no"}},
           "raise_limit": {"2" * 16: {"name": "demo", "real": False}}}
    assert ca.clean_grants(bad) == {}
    assert ca.clean_grants(["x"]) == {}


def test_a_bad_value_in_one_row_asks():
    p = ca.clean_perms({"start_paper": "always", "trading_off": 1, "take_live": "allow"})
    assert p["start_paper"] == ca.ASK and p["trading_off"] == ca.ASK and p["take_live"] == ca.ASK
    assert p["tighten_limit"] == ca.ALLOW            # a row not stored keeps its default


def test_box_always_on_raise_is_refused():
    out, f, t = ask("raise_limit", {"limits": ["max_daily_loss_usd=80"]})
    with pytest.raises(ValueError):
        chat.decide(out["proposal"]["id"], "always", seen(t))


def test_box_expires():
    out, f, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    later = chat.current_proposal()["created"] + chat.PROPOSAL_TTL + 5
    assert chat.proposal_status(out["proposal"]["id"], now=later)["state"] == "expired"
    assert chat.open_box(now=later) is None
    # an expired box may be asked again on the same message: it was never answered
    assert chat.request("take_live", f, t, out["proposal"]["for"], {}, now=later)["outcome"] == "asked"


def test_always_in_the_box_adds_a_grant_for_that_account_only():
    out, f, t = ask("turn_on_auto", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    assert chat.decide(out["proposal"]["id"], "always", seen(t))["outcome"] == "run"
    g = chat._read_meta(chat.home())["grants"]
    assert list(g) == ["turn_on_auto"] and list(g["turn_on_auto"]) == [t["id"]]


def test_always_in_the_box_on_a_plain_row_sets_it_to_allow():
    chat.set_permission("trading_off", "ask")
    out, f, t = ask("trading_off", {"strategy": "ma-x", "symbol": "BTCUSDT"})
    assert out["outcome"] == "asked"
    assert chat.decide(out["proposal"]["id"], "always", seen(t))["outcome"] == "run"
    assert chat.settings_view()["rows"][ca.KINDS.index("trading_off")]["mode"] == "allow"


def test_outcomes_are_posted_into_the_chat():
    out, f, t = ask("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "demo"})
    pid = out["proposal"]["id"]
    chat.decide(pid, "allow_once", seen(t))
    chat.record_outcome(pid, True)
    assert chat.proposal_status(pid)["state"] == "done"
    mid = msg()
    f, t = target("start_paper", {"strategy": "ma-x", "symbol": "ETHUSDT"})
    chat.finish_run(chat.request("start_paper", f, t, mid, {})["run"], False, error="no such strategy")
    texts = [m["text"] for m in chat.history()["messages"]]
    assert any("Take a strategy live on demo (practice) (you allowed this)" in x for x in texts)
    assert any("Could not do Start a paper run" in x and "no such strategy" in x for x in texts)
    chat.set_permission("take_live", "never")
    f, t = target("take_live", {"strategy": "ma-x", "symbol": "BTCUSDT", "connection": "live"})
    assert chat.request("take_live", f, t, msg(), {})["outcome"] == "refused"
    assert any(x.startswith("Refused: Take a strategy live on live (real money)")
               for x in [m["text"] for m in chat.history()["messages"]])


def test_needs_real_confirm_rules():
    assert ca.needs_real_confirm("turn_on_auto", "allow_once", True)
    assert ca.needs_real_confirm("take_live", "allow_once", True)
    assert ca.needs_real_confirm("turn_on_ask", "always", True)
    assert not ca.needs_real_confirm("turn_on_ask", "allow_once", True)
    assert not ca.needs_real_confirm("turn_on_auto", "always", False)
    assert not ca.needs_real_confirm("take_live", "deny", True)
