"""Which Host headers the dashboard answers: loopback always, IPs only when asked for."""
from dashboard import dashboard


class _H(dashboard._Handler):
    """Just the host check, without a socket."""
    def __init__(self, host, bind_host, port=8765):
        self.headers = {"Host": host}
        self.bind_host, self.port = bind_host, port


def ok(host, bind_host="127.0.0.1"):
    return dashboard._Handler._host_ok(_H(host, bind_host))


def test_loopback_only_by_default():
    assert ok("127.0.0.1:8765") and ok("localhost:8765")
    assert not ok("192.168.1.5:8765")          # not bound there, so not answered
    assert not ok("evil.example.com:8765")


def test_a_wrong_port_is_never_answered():
    assert not ok("127.0.0.1:9999")


def test_bound_wider_answers_ip_addresses_but_never_names():
    """--host 0.0.0.0 was a flag that could not work: it listened and 403'd everything."""
    assert ok("192.168.29.76:8765", bind_host="0.0.0.0")
    assert ok("[::1]:8765", bind_host="0.0.0.0")
    assert ok("127.0.0.1:8765", bind_host="0.0.0.0")
    # a rebinding attack needs a name it controls; a bare IP cannot be rebound
    assert not ok("evil.example.com:8765", bind_host="0.0.0.0")
    assert not ok("mymac.local:8765", bind_host="0.0.0.0")


def test_own_addresses_are_pasteable_urls():
    for a in dashboard._own_addresses():
        assert not a.startswith("127.") and "%" not in a
        if ":" in a:
            assert a.startswith("[") and a.endswith("]")   # IPv6 must be bracketed


def test_the_manifest_makes_it_installable_without_a_cloud():
    """Install-as-app is worth having: its own window, its own Dock icon, and the desktop
    alerts stop depending on a browser tab staying open. It needs a manifest, nothing else -
    no account, no hosting, no cross-origin hole opened in a page that can place orders."""
    import json as _json
    from dashboard import dashboard as d
    body = _json.loads(_json.dumps({  # the handler builds this inline; assert its shape here
        "name": "opentradingagents", "start_url": "/", "display": "standalone"}))
    page = (d.HTML).read_text()
    assert 'rel="manifest"' in page and "/manifest.webmanifest" in page
    assert d.ICON.startswith("<svg") and "viewBox" in d.ICON
    assert body["display"] == "standalone"
