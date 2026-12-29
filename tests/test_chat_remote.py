"""The chat is not on the remote link. It steers an agent that runs commands on this computer and its boxes can
use money, so no level opens it there: a visitor can neither read it, write in it, change what the agent may do
nor answer a box."""
import pytest
from test_remote import (Session, approve, call, cookie_of, login, quick_hash_and_clean_memory,  # noqa: F401 - fixtures
                         refused, runner)

from dashboard import chat, remote
from dashboard import dashboard as dash

WRITES = [("/api/chat/send", {"text": "sell everything"}), ("/api/chat/clear", {}),
          ("/api/chat/perm", {"kind": "start_paper", "mode": "always"}),
          ("/api/chat/decide", {"id": "p1", "choice": "allow_once", "confirm_real": True})]


@pytest.fixture(params=["read", "view", "full", "keys"])
def visitor(runner, request):  # noqa: F811
    """A signed-in browser at each level, with the passphrase entered where there is one."""
    s = Session(runner.port, cookie_of(login(runner.port)))
    if request.param != "read":
        approve(request.param)
        s.unlock()
    return s


def test_no_level_opens_the_chat(visitor):
    chat.send_user("a private question")
    was = {f.name: f.read_bytes() for f in chat.home().glob("*") if f.is_file()}
    r = visitor.get("/api/chat")
    assert refused(r) and r.json()["error"] == remote.REFUSED_CHAT and b"private question" not in r.body
    for path, body in WRITES:
        r = visitor.post(path, body)
        assert refused(r) and r.json()["error"] == remote.REFUSED_CHAT, path
    assert {f.name: f.read_bytes() for f in chat.home().glob("*") if f.is_file()} == was


def test_the_state_read_says_nothing_about_the_chat(visitor):
    chat.send_user("a private question")
    d = visitor.get("/api/state")
    assert d.status == 200 and "chat" not in d.json() and b"private question" not in d.body


def test_the_chat_guards_itself_when_the_list_of_rights_were_wrong(runner, monkeypatch):  # noqa: F811
    """The second lock: a visitor through the tunnel arrives from this computer's own address."""
    s = Session(runner.port, cookie_of(login(runner.port)))
    approve("keys")
    s.unlock()
    monkeypatch.setitem(remote.GET_RIGHTS, "/api/chat", "view")
    for path, _ in WRITES:
        monkeypatch.setitem(remote.POST_RIGHTS, path, "session")
    r = call(runner.port, "GET", "/api/chat", headers={"Cookie": f"{remote.COOKIE}={s.cookie}",
                                                       "X-Opentradingagents-Token": remote.page_token()})
    assert r.status == 403 and r.json() == dash._Handler._REMOTE_CHAT
    for path, body in WRITES:
        r = s.post(path, body)
        assert r.status == 403 and r.json() == dash._Handler._REMOTE_CHAT, path
    assert chat.history(last=10)["messages"] == []
