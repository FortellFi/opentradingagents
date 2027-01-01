"""Market data over the remote link: what is stored can be seen, nothing is read outside or built."""
import pytest
from test_remote import Session, approve, cookie_of, login, quick_hash_and_clean_memory, refused, runner  # noqa: F401 - fixtures

from dashboard import dashboard as dash


@pytest.mark.parametrize("path, body", [
    ("/api/insiders", {"symbol": "ZEPH"}), ("/api/positioning", {"symbol": "ZEPH"}), ("/api/mood", {"symbol": "ZEPH"}),
    ("/api/funds", {"symbol": "ZEPH"}), ("/api/funds", {"symbol": "ZEPH", "confirm": True})])
def test_it_never_reads_outside_for_the_link(runner, monkeypatch, path, body):  # noqa: F811
    """Refused before the route runs, also in a browser unlocked at the highest level."""
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert refused(s.post(path, body))
    approve("keys")
    s.unlock()
    ran = []
    monkeypatch.setattr(dash._Handler, "do_POST", lambda self: ran.append(self.path))
    assert refused(s.post(path, body)) and ran == []


@pytest.mark.parametrize("path", ["/api/funds", "/api/funds?symbol=ZEPH", "/api/mood", "/api/mood?symbol=ZEPH"])
def test_what_is_kept_here_can_be_seen(runner, path):  # noqa: F811
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert s.get(path).status == 200
