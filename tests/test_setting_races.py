"""Two writers of one safety setting at the same moment (dashboard/state.py ``exclusive`` and
``set_config_paths(judge=)``). A program that is not the page may only make a setting stricter. Its
change must be judged against the setting in force when it is written, never against an older one:
else the user's stricter choice, saved a moment before, is put back to the looser one.

Each race here is forced, not hoped for: the agent reads and is judged, then the user saves a
stricter setting, then the agent writes. Where the two cannot overlap any more, the user's save
waits its turn, and is the one in force at the end either way."""
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from dashboard import (book_check, book_record, cli, dashboard, deployments, events, late_signal, news_sources,
                       sceptic, state, testplan, versions)

AGENT = "sample-agent"


def forced(monkeypatch, where, name, agent, user):
    """Run ``agent()`` and, at its first call of ``where.name`` (after a judgement, before a write),
    run ``user()`` in another thread. The agent goes on when the user is done, or after a moment when
    the user is waiting for the agent. Returns what each raised, or None."""
    real, at_write, user_done = getattr(where, name), threading.Event(), threading.Event()
    said = {"agent": None, "user": None}
    writes = name.startswith("write")

    def paused(*a, **k):
        out = None if writes else real(*a, **k)
        if threading.current_thread().name == "agent" and not at_write.is_set():
            at_write.set()
            user_done.wait(0.6)
        return real(*a, **k) if writes else out
    monkeypatch.setattr(where, name, paused)

    def run(who, fn):
        try:
            fn()
        except BaseException as e:  # noqa: BLE001 - told apart by the test
            said[who] = e
        finally:
            if who == "user":
                user_done.set()
    a = threading.Thread(target=run, args=("agent", agent), name="agent", daemon=True)
    u = threading.Thread(target=lambda: (at_write.wait(5), run("user", user)), name="user", daemon=True)
    a.start(), u.start()
    a.join(15), u.join(15)
    assert not a.is_alive() and not u.is_alive(), "the two writers wait for each other"
    assert at_write.is_set(), "the race was not set up"
    return said


# ------------------------------------------------------------------ the settings with a file of their own

def test_sceptic_a_stricter_choice_is_not_put_back(monkeypatch):
    sceptic.set_rule({"mode": "off"}, "dashboard", page=True)
    said = forced(monkeypatch, state, "write_json",
                  lambda: sceptic.set_rule({"mode": "advice"}, AGENT),
                  lambda: sceptic.set_rule({"mode": "required"}, "dashboard", page=True))
    assert said["user"] is None and sceptic.load()["rule"]["mode"] == "required"
    with pytest.raises(ValueError, match="loosens"):
        sceptic.set_rule({"mode": "advice"}, AGENT)


def test_late_signal_a_stricter_choice_is_not_put_back(monkeypatch):
    late_signal.set_choice("enter", "dashboard", page=True)
    said = forced(monkeypatch, state, "write_json",
                  lambda: late_signal.set_choice("ask", AGENT),
                  lambda: late_signal.set_choice("skip", "dashboard", page=True))
    assert said["user"] is None and late_signal.load()["choice"] == "skip"
    with pytest.raises(ValueError, match="loosens"):
        late_signal.set_choice("ask", AGENT)


def test_news_sources_a_stricter_rule_is_not_put_back(monkeypatch):
    news_sources.set_rule({"min_sources": 1, "official": ["sec.gov", "example.gov"]}, "dashboard", page=True)
    # the agent takes a site off the list; the user asks for two sources. Both hold at the end
    said = forced(monkeypatch, state, "write_json",
                  lambda: news_sources.set_rule({"official": ["sec.gov"]}, AGENT),
                  lambda: news_sources.set_rule({"min_sources": 2}, "dashboard", page=True))
    rule = news_sources.load()["rule"]
    assert said["user"] is None and rule["min_sources"] == 2 and rule["official"] == ["sec.gov"]


def test_test_plan_a_stricter_mode_is_not_put_back(monkeypatch):
    testplan.set_mode("off", "dashboard", page=True)
    said = forced(monkeypatch, state, "write_json",
                  lambda: testplan.set_mode("advice", AGENT),
                  lambda: testplan.set_mode("required", "dashboard", page=True))
    assert said["user"] is None and testplan.setting()["mode"] == "required"
    with pytest.raises(ValueError, match="looser"):
        testplan.set_mode("advice", AGENT)


def test_book_recorder_of_two_changes_at_once_neither_is_lost(monkeypatch):
    before = book_record.load()["rule"]
    said = forced(monkeypatch, state, "write_json",
                  lambda: book_record.set_rule({"cap": before["cap"] - 1}, AGENT),
                  lambda: book_record.set_rule({"on": not before["on"]}, "dashboard"))
    rule = book_record.load()["rule"]
    assert said == {"agent": None, "user": None}
    assert rule["cap"] == before["cap"] - 1 and rule["on"] is not before["on"]


# ------------------------------------------------------------------ limits and pass rules (config.yaml)

def test_a_limit_from_the_command_line_is_judged_as_it_is_written(monkeypatch, capsys):
    state.set_limit("max_risk_per_trade_usd", 5.0)
    said = forced(monkeypatch, state, "limits_loosening_reason",
                  lambda: cli.main(["limits", "--set", "max_risk_per_trade_usd=4"]),
                  lambda: dashboard.apply_limits({"max_risk_per_trade_usd": 1.0}))
    assert said["user"] is None and state.load_config()["limits"]["max_risk_per_trade_usd"] == 1.0


def test_a_limit_answered_in_the_interview_is_judged_as_it_is_written(monkeypatch):
    state.set_limit("max_risk_per_trade_usd", 5.0)
    said = forced(monkeypatch, state, "limits_loosening_reason",
                  lambda: state.answer("risk_per_trade_usd", 4.0),
                  lambda: dashboard.apply_limits({"max_risk_per_trade_usd": 1.0}))
    assert said["user"] is None and state.load_config()["limits"]["max_risk_per_trade_usd"] == 1.0


@pytest.mark.no_per_trade_choice
def test_the_per_trade_answer_and_its_live_gate_flag_are_one_write():
    """The per-trade answer and the flag that unlocks live go into profile.json in a single locked
    write (state._edit_profile), so a stop or a stale copy between two writes can never leave the
    answer looking like an old choice and open the live door on a tighten. A CLI/chat answer records
    the answer but stores the flag False; the page records it True, and a later tighten never pulls
    the choice back."""
    state.answer("risk_per_trade_usd", 20.0)                        # a non-page answer: recorded, not a choice
    prof = state.read_json("profile.json", {})
    assert "risk_per_trade_usd" in prof["answered"] and prof["per_trade_chosen"] is False
    assert state.per_trade_chosen() is False
    dashboard.apply_limits({"max_risk_per_trade_usd": 10.0})        # the page choosing it: flag True
    assert state.per_trade_chosen() is True
    cli.main(["limits", "--set", "max_risk_per_trade_usd=5"])       # a later CLI tighten
    assert state.per_trade_chosen() is True                          # never pulled back to False


def test_a_refused_set_of_limits_writes_none_of_them():
    state.set_limits({"max_risk_per_trade_usd": 5.0, "max_open_positions": 3})
    before = state.config_path().read_bytes()
    seen = []

    def judge(now):
        seen.append(now["max_open_positions"])
        return "no"
    with pytest.raises(ValueError, match="^no$"):
        state.set_limits({"max_risk_per_trade_usd": 1.0, "max_open_positions": 2}, judge)
    assert seen == [3] and state.config_path().read_bytes() == before
    state.set_limit("max_open_positions", 2)          # the lock was let go
    assert state.load_config()["limits"]["max_open_positions"] == 2


@pytest.fixture
def post():
    """POST to a real dashboard server, as a script (no browser headers) or as the page."""
    from http.server import ThreadingHTTPServer

    class L:
        cfg = state.load_config()
        trader = type("T", (), {"cfg": cfg, "connections": lambda self: {}})()

        def __getattr__(self, name):
            return lambda *a, **k: None
    handler = type("H", (dashboard._Handler,), {"live": L(), "token": "tok"})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{handler.port}"

    def send(path, body, page=False):
        head = {"X-Opentradingagents-Token": "tok", "Content-Type": "application/json",
                **({"Origin": base} if page else {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, json.dumps(body).encode(), head),
                                        timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    yield send
    srv.shutdown(), srv.server_close()


def by_script(monkeypatch, name, post, path, body, user):
    """The script's call over HTTP: the server's own thread is judged, then ``user()`` saves, then the
    server writes. The first judgement is the one that pauses, so a second one, at the write, sees it."""
    real, once = getattr(state, name), []

    def paused(*a, **k):
        out = real(*a, **k)
        if not once:
            once.append(1)
            user()
        return out
    monkeypatch.setattr(state, name, paused)
    code, res = post(path, body)
    assert once, "the race was not set up"
    return code, res


def test_a_limit_a_script_posts_is_judged_as_it_is_written(post, monkeypatch):
    state.set_limit("max_risk_per_trade_usd", 5.0)
    code, res = by_script(monkeypatch, "limits_loosening_reason", post, "/api/connections/limits",
                          {"limits": {"max_risk_per_trade_usd": 4.0}},
                          lambda: state.set_limit("max_risk_per_trade_usd", 1.0))
    assert code == 400 and "raising max_risk_per_trade_usd from 1 to 4" in res["error"]
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 1.0
    assert post("/api/connections/limits", {"limits": {"max_risk_per_trade_usd": 4.0}}, page=True)[0] == 200


@pytest.mark.parametrize("path, body", [
    ("/api/rules", {"rules": {"trades_min": 50}}),
    ("/api/profile", {"answers": {"rules": {"trades_min": 50}}})])
def test_a_pass_rule_a_script_posts_is_judged_as_it_is_written(post, monkeypatch, path, body):
    state.set_rule("trades_min", 40)
    code, res = by_script(monkeypatch, "rules_loosening_reason", post, path, body,
                          lambda: state.set_rule("trades_min", 80))
    assert code == 400 and "trades_min from 80 to 50" in res["error"]
    assert state.load_config()["rules"]["trades_min"] == 80
    assert post(path, body, page=True)[0] == 200 and state.load_config()["rules"]["trades_min"] == 50


# ------------------------------------------------------------------ the version lock

def test_the_version_lock_and_a_required_sceptic_check_never_end_up_apart(monkeypatch):
    """Off is allowed while the check is not required, and required is allowed while the lock is on.
    At the same moment both used to pass, and every edit then ran without the review asked for."""
    assert versions.enabled()
    said = forced(monkeypatch, sceptic, "may_unlock",
                  lambda: versions.set_lock(False),
                  lambda: sceptic.set_rule({"mode": "required"}, "dashboard", page=True))
    assert not (sceptic.load()["rule"]["mode"] == "required" and not versions.enabled())
    assert said["user"] is not None and "version lock off" in str(said["user"])   # told, not dropped


def test_a_row_that_goes_live_meanwhile_needs_the_users_yes_too(monkeypatch):
    row = {"strategy": "sample-trend", "symbol": "ZEPH", "mode": "live", "venue": "demo-exchange",
           "account": None, "approval": "auto", "since": 1}
    real = sceptic.may_unlock
    monkeypatch.setattr(sceptic, "may_unlock", lambda: (real(), deployments._save([dict(row)]))[0])
    with pytest.raises(versions.SwitchRefused, match="1 live row would trade"):
        versions.set_lock(False)
    assert versions.enabled() and deployments.load() == [row]


# ------------------------------------------------------------------ trading never waits

def test_trading_reads_every_setting_while_one_is_being_saved():
    """Each lock held by somebody else: what the engine reads before an entry answers at once, and the
    deployments lock (which the engine does take) is free."""
    held, go = threading.Event(), threading.Event()

    def hold():
        with state.exclusive(sceptic.SETTING_FILE), state.exclusive(late_signal.FILE), \
                state.exclusive(news_sources.FILE), state.exclusive(testplan.SETTING_FILE), \
                state.exclusive(book_check.FILE), state.exclusive(events.RULE_FILE), \
                state.exclusive(book_record.FILE), state._config_lock():
            held.set()
            go.wait(20)
    t = threading.Thread(target=hold, daemon=True)
    t.start()
    assert held.wait(5)
    done = threading.Event()

    def engine():
        with versions.edit_lock():
            sceptic.load(), late_signal.load(), news_sources.load(), testplan.setting()
            book_check.load(), events.load_rule(), book_record.load(), state.load_config()
        done.set()
    started = time.monotonic()
    threading.Thread(target=engine, daemon=True).start()
    try:
        assert done.wait(5), "a read before an entry waits for a setting being saved"
        assert time.monotonic() - started < 5
    finally:
        go.set()
        t.join(5)


def test_a_check_that_writes_the_config_itself_fails_at_once_and_blocks_nobody():
    """The file lock would wait for itself for ever, and every later change of a setting behind it."""
    before = state.load_config()["limits"]
    with pytest.raises(RuntimeError, match="nothing was written"):
        state.set_limits({"max_risk_per_trade_usd": 1.0}, lambda now: state.set_limit("max_daily_loss_usd", 2.0) and None)
    assert state.load_config()["limits"] == before
    state.set_limits({"max_risk_per_trade_usd": 1.0})            # the lock is free again
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 1.0


def test_answers_saved_at_the_same_moment_are_all_kept():
    keys = ["goal", "experience", "trader_type", "venues", "rules", "max_total_loss_usd"]
    for _ in range(15):
        state.write_json("profile.json", {})
        failed, go = [], threading.Barrier(len(keys))

        def one(k):
            try:
                go.wait(5)
                state._mark_answered(k)
            except Exception as e:  # noqa: BLE001 - told below
                failed.append(e)
        who = [threading.Thread(target=one, args=(k,), daemon=True) for k in keys]
        [t.start() for t in who], [t.join(10) for t in who]
        assert not failed and sorted(state.profile()["answered"]) == sorted(keys)
