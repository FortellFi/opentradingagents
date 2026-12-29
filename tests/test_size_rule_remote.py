"""Trade size while losing over the remote link: seen by anyone signed in, never set there."""
import pytest
from test_remote import Session, approve, cookie_of, login, quick_hash_and_clean_memory, refused, runner  # noqa: F401 - fixtures

from dashboard import dashboard as dash


@pytest.mark.parametrize("path, body", [
    ("/api/size-rule", {"mode": "smaller", "steps": [{"from_pct": 50, "size_pct": 50}]}),
    ("/api/size-rule", {"mode": "bigger", "steps": [{"from_pct": 50, "size_pct": 150}], "confirm_bigger": True})])
def test_it_is_set_only_on_this_computers_own_page(runner, monkeypatch, path, body):  # noqa: F811
    """Refused before the route runs, also in a browser unlocked at the highest level."""
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert refused(s.post(path, body))
    approve("keys")
    s.unlock()
    ran = []
    monkeypatch.setattr(dash._Handler, "do_POST", lambda self: ran.append(self.path))
    assert refused(s.post(path, body)) and ran == []


def test_it_can_be_seen(runner):  # noqa: F811
    s = Session(runner.port, cookie_of(login(runner.port)))
    assert s.get("/api/size-rule").status == 200
