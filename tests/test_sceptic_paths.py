"""Every road that starts a version or changes which one runs, with every setting and every kind of
record: one table, one oracle. The roads all reach ``sceptic.may_start`` (or ``may_unlock``)."""
import json

import pytest

from dashboard import cli, deployments, paper, sceptic, spec, state, trader, versions

SYM = "TESTUSDT"

#: (path, step, which version is asked about, the version lock off at that moment)
PATHS = {
    "activate":                 ("paper", "A", False),
    "go_live_new":              ("live", "A", False),
    "go_live_again":            ("live", "A", False),
    "switch_paper":             ("paper", "B", False),
    "switch_live_paper_has_it": ("live", "B", False),
    "switch_live_paper_lacks":  ("live", "B", False),
    "lock_off":                 (None, None, False),
    # the version lock off: required and following the files cannot go together, so every gated
    # start is refused whatever is on record
    "activate_lock_off":        ("paper", "A", True),
    "promote_paper_lock_off":   ("paper", "A", True),
    "go_live_new_lock_off":     ("live", "A", True),
    "go_live_again_lock_off":   ("live", "A", True),
    "switch_live_lock_off":     ("live", "B", True),
}
SETTINGS = {
    "off": {"mode": "off", "before": ["live"]},
    "advice": {"mode": "advice", "before": ["paper", "live"]},
    "req_paper": {"mode": "required", "before": ["paper"]},
    "req_live": {"mode": "required", "before": ["live"]},
    "req_both": {"mode": "required", "before": ["paper", "live"]},
}
RECORDS = ("none", "pass", "fix", "reject", "pass_own_name", "pass_other_version", "person_pass",
           "pass_waiting", "pass_without_recorder", "pass_then_broken_line", "person_reject", "recheck_after_pass", "agent_pass_after_person_reject", "pass_without_fingerprint")
OPENS = {"pass", "person_pass"}


def expected_hold(path, setting, record):
    """The one rule, written again here on its own: under required, a gated start needs a valid pass
    for exactly that version and market ("before paper" gates live starts too), and nothing starts on
    a gated step with the lock off. Nothing is inferred from what paper runs."""
    step, _, lock_off = PATHS[path]
    rule = SETTINGS[setting]
    if path == "lock_off":
        return rule["mode"] == "required"
    if rule["mode"] != "required":
        return False
    gated = step in rule["before"] or (step == "live" and "paper" in rule["before"])
    return gated and (lock_off or record not in OPENS)


def write_records(name, fp, record):
    def rev(verdict, fpx=fp, who="other-bot", at=10, **kw):
        return sceptic._append({"kind": "review", "at": at, "strategy": name, "symbol": SYM, "verdict": verdict,
                                **({"fingerprint": fpx} if fpx else {}), "reasons": ["x"], "next_test": "y",
                                "reviewer": {"name": who}, "waits_for_user": [], **kw})

    def ans(choice, about, at=20, **kw):
        return sceptic._append({"kind": "answer", "at": at, "strategy": name, "symbol": SYM, "fingerprint": fp,
                                "choice": choice, "reason": "mine", "about": about, "by": "user", **kw})
    if record == "none":
        return
    if record in ("pass", "fix", "reject"):
        rev(record)
    elif record == "pass_own_name":
        rev("pass", who="builder-bot", waits_for_user=["it was recorded by the builder"])
    elif record == "pass_waiting":
        rev("pass", waits_for_user=["the brief did not show everything"])
    elif record == "pass_without_recorder":                   # a line somebody wrote by hand
        kept = rev("pass")
        p = state.home() / sceptic.FILE
        p.write_text(json.dumps({k: v for k, v in kept.items() if k != "waits_for_user"}) + "\n")
    elif record == "pass_then_broken_line":                   # it may have been a reject
        rev("pass")
        with open(state.home() / sceptic.FILE, "a") as f:
            f.write('{"kind": "review", "verdict": "rej\n')
    elif record == "pass_other_version":
        rev("pass", fpx="0" * 16)
    elif record == "person_pass":
        ans("pass", rev("reject")["id"])
    elif record == "person_reject":
        ans("reject", rev("pass")["id"])
    elif record == "recheck_after_pass":
        ans("recheck", rev("pass")["id"], covers=[fp])
    elif record == "agent_pass_after_person_reject":
        ans("reject", rev("fix")["id"])
        rev("pass", at=30)
    elif record == "pass_without_fingerprint":
        rev("pass", fpx=None)


@pytest.fixture
def world(strategy_factory, monkeypatch, capsys):
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "builder-bot")
    s = strategy_factory(name="paths-demo", body="return {'action': 'hold'}")
    state.write_json(trader.CONNECTIONS, {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    monkeypatch.setattr(paper, "check_ready", lambda *a, **k: {"ready": True})
    s.capsys = capsys
    return s


def _cli(s, *argv):
    s.capsys.readouterr()
    try:
        cli.main(list(argv))
    except SystemExit as e:
        if e.code:
            raise ValueError(json.loads(s.capsys.readouterr().out).get("error") or "refused") from None


def _edit(s):
    (s.path / "signal.py").write_text((s.path / "signal.py").read_text() + "\n# edited\n")
    return sceptic.files_fingerprint(spec.get(s.name))


def setup(path, s):
    """Bring the world to just before the road is taken, with the check off. Returns (A, B, act)."""
    name = s.name
    a = sceptic.files_fingerprint(spec.get(name))
    b = None
    if path == "activate":
        return a, b, lambda: deployments.send_to_paper(name, SYM)
    if path == "activate_lock_off":
        versions.set_lock(False)
        return a, b, lambda: deployments.send_to_paper(name, SYM)
    if path == "promote_paper_lock_off":
        versions.set_lock(False)
        return a, b, lambda: _cli(s, "promote", name, "--symbol", SYM, "--to", "paper")
    deployments.send_to_paper(name, SYM)
    if path == "go_live_new":
        return a, b, lambda: deployments.go_live(name, SYM, "demo")
    if path == "go_live_new_lock_off":
        versions.set_lock(False)
        return a, b, lambda: deployments.go_live(name, SYM, "demo")
    if path == "go_live_again_lock_off":
        deployments.go_live(name, SYM, "demo")
        deployments.stop_live(name, SYM)
        versions.set_lock(False, confirmed=True)
        return a, b, lambda: deployments.go_live(name, SYM, "demo")
    if path == "switch_live_lock_off":
        deployments.go_live(name, SYM, "demo")
        b = _edit(s)
        state.record_run(name, fingerprint=b, verdict="pass", symbols=[SYM], metrics={})
        versions.set_lock(False, confirmed=True)
        return a, b, lambda: versions.switch(name, SYM, "live", "demo", confirmed=True, anyway=True)
    if path == "go_live_again":
        deployments.go_live(name, SYM, "demo")
        deployments.stop_live(name, SYM)
        return a, b, lambda: deployments.go_live(name, SYM, "demo")
    if path == "switch_paper":
        b = _edit(s)
        return a, b, lambda: versions.switch(name, SYM, "paper", confirmed=True)
    if path.startswith("switch_live"):
        deployments.go_live(name, SYM, "demo")
        b = _edit(s)
        state.record_run(name, fingerprint=b, verdict="pass", symbols=[SYM], metrics={})
        if path == "switch_live_paper_has_it":
            versions.switch(name, SYM, "paper", confirmed=True)
        return a, b, lambda: versions.switch(name, SYM, "live", "demo", confirmed=True, anyway=True)
    if path == "lock_off":
        return a, b, lambda: versions.set_lock(False)
    raise AssertionError(path)


CASES = [(p, st, r) for p in PATHS for st in SETTINGS for r in RECORDS]


@pytest.mark.parametrize("path, setting, record", CASES, ids=[f"{p}-{s}-{r}" for p, s, r in CASES])
def test_every_road_every_setting_every_record(world, path, setting, record):
    a, b, act = setup(path, world)
    asked = {"A": a, "B": b}.get(PATHS[path][1])
    if asked:
        write_records(world.name, asked, record)
    state.write_json(sceptic.SETTING_FILE, {**SETTINGS[setting], "set_by": "dashboard", "set_at": 1})
    before = deployments.load()
    want = expected_hold(path, setting, record)
    if want:
        with pytest.raises((sceptic.Hold, versions.SwitchRefused, ValueError)) as e:
            act()
        if isinstance(e.value, versions.SwitchRefused):
            assert "sceptic" in [m["step"] for m in e.value.missing]
        else:
            assert "sceptic" in str(e.value)
        assert deployments.load() == before                        # nothing started, nothing switched
    else:
        act()
        if path == "lock_off":
            assert not versions.enabled()
        elif path.startswith("switch") and path.endswith("_lock_off"):
            assert versions.row_for(world.name, SYM, "live")["fingerprint"] == b
        elif path.startswith("switch"):
            mode = "paper" if path == "switch_paper" else "live"
            assert versions.row_for(world.name, SYM, mode)["fingerprint"] == b
        elif path.startswith("go_live"):
            assert versions.row_for(world.name, SYM, "live")["approval"] != "off"
        else:
            assert versions.row_for(world.name, SYM, "paper") is not None


def test_a_recheck_after_an_edit_cancels_the_pass_of_the_version_on_paper(world):
    name = world.name
    deployments.send_to_paper(name, SYM)
    a = versions.row_for(name, SYM, "paper")["fingerprint"]
    first = sceptic._append({"kind": "review", "at": 1, "strategy": name, "symbol": SYM, "fingerprint": a,
                             "verdict": "pass", "reasons": ["x"], "next_test": "y", "reviewer": {"name": "o"}, "waits_for_user": []})
    b = _edit(world)
    rec = sceptic.answer(spec.get(name), SYM, "recheck", about=first["id"])
    assert rec["covers"] == sorted([a, b])
    state.write_json(sceptic.SETTING_FILE, {"mode": "required", "before": ["live"]})
    with pytest.raises(sceptic.Hold):
        deployments.go_live(name, SYM, "demo")


def test_a_recheck_with_nothing_to_tie_it_to_is_refused(world, monkeypatch):
    name = world.name
    first = sceptic._append({"kind": "review", "at": 1, "strategy": name, "symbol": SYM, "verdict": "pass",
                             "reasons": ["x"], "next_test": "y", "reviewer": {"name": "o"}})
    monkeypatch.setattr(sceptic, "files_fingerprint", lambda s: None)
    with pytest.raises(ValueError, match="no version to ask a new review for"):
        sceptic.answer(spec.get(name), SYM, "recheck", about=first["id"])


def test_an_edit_between_the_check_and_the_save_cannot_slip_past(world, monkeypatch):
    """The gate asks about the copy that was saved, not the files as they were a moment before."""
    name = world.name
    a = sceptic.files_fingerprint(spec.get(name))
    write_records(name, a, "pass")                                     # A was reviewed
    state.write_json(sceptic.SETTING_FILE, {"mode": "required", "before": ["paper"]})
    real = versions.save

    def edit_then_save(s):
        _edit(world)                                                   # B lands just before the copy
        return real(s)
    monkeypatch.setattr(versions, "save", edit_then_save)
    with pytest.raises(sceptic.Hold):
        deployments.send_to_paper(name, SYM)
    assert deployments.load() == []


@pytest.mark.parametrize("setting", list(SETTINGS))
@pytest.mark.parametrize("record", RECORDS)
def test_relock_after_an_edit_keeps_what_runs_and_a_live_start_still_needs_a_pass(world, setting, record):
    """With the lock off, paper follows the files; an edit lands; the lock goes back on. The row keeps
    what it runs now (it is never stopped), and that never counts as a pass."""
    name = world.name
    deployments.send_to_paper(name, SYM)
    versions.set_lock(False)
    b = _edit(world)
    write_records(name, b, record)
    state.write_json(sceptic.SETTING_FILE, {**SETTINGS[setting], "set_by": "dashboard", "set_at": 1})
    versions.set_lock(True)
    row = versions.row_for(name, SYM, "paper")
    assert row["fingerprint"] == b
    gated = expected_hold("go_live_new", setting, record)
    if gated:
        with pytest.raises(sceptic.Hold):
            deployments.go_live(name, SYM, "demo")
    else:
        assert deployments.go_live(name, SYM, "demo")["mode"] == "live"
