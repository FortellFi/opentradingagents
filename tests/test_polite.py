"""The shared polite HTTP helper for the outside data sources: https only, a host allow-list, no
redirects, a size cap, and a recorded back-off on 403/429. Fully offline: every call is a fake,
and a test that expects fail-fast makes the opener itself an error if it is ever reached."""
import io
import urllib.error

import pytest

from dashboard import ratelimit, reqbudget
from dashboard.providers import polite

HOST = "example.gov"
URL = f"https://{HOST}/thing.json"


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _bucket():
    return reqbudget.TokenBucket(1e9, 1e9)


@pytest.fixture(autouse=True)
def fresh():
    ratelimit.clear("t-src")
    yield
    ratelimit.clear("t-src")


def _opener(monkeypatch, fn):
    class _O:
        def open(self, req, timeout=None):
            return fn(req, timeout)
    monkeypatch.setattr(polite, "_opener", _O())


def test_https_only(monkeypatch):
    _opener(monkeypatch, lambda req, t: (_ for _ in ()).throw(AssertionError("no socket for http")))
    with pytest.raises(polite.SourceError, match="https"):
        polite.get("http://example.gov/x", source="t-src", allow_hosts=[HOST],
                   headers={}, bucket=_bucket())


def test_host_allow_list(monkeypatch):
    _opener(monkeypatch, lambda req, t: (_ for _ in ()).throw(AssertionError("not an allowed host")))
    with pytest.raises(polite.SourceError, match="not an allowed host"):
        polite.get("https://evil.test/x", source="t-src", allow_hosts=[HOST],
                   headers={}, bucket=_bucket())


def test_redirect_is_refused():
    with pytest.raises(polite.SourceError, match="redirect"):
        polite._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://evil.test/")


def test_size_cap(monkeypatch):
    _opener(monkeypatch, lambda req, t: _Resp(b"x" * 50))
    with pytest.raises(polite.SourceError, match="more than"):
        polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket(), max_bytes=10)


def test_body_returned(monkeypatch):
    _opener(monkeypatch, lambda req, t: _Resp(b'{"ok":1}'))
    assert polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket()) == b'{"ok":1}'


def test_429_records_backoff_then_fails_fast(monkeypatch):
    def throw(req, t):
        raise urllib.error.HTTPError(URL, 429, "Too Many", {"Retry-After": "120"}, io.BytesIO(b""))
    _opener(monkeypatch, throw)
    monkeypatch.setattr(polite.ratelimit.time, "time", lambda: 1000.0)
    with pytest.raises(polite.SourceError, match="slow down"):
        polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket())
    assert ratelimit.blocked_until("t-src", now=1000.0) == 1120.0

    # now blocked: the next call must not touch the opener at all
    _opener(monkeypatch, lambda req, t: (_ for _ in ()).throw(AssertionError("called while blocked")))
    with pytest.raises(polite.SourceError, match="not calling it until then"):
        polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket())


def test_403_also_backs_off(monkeypatch):
    def throw(req, t):
        raise urllib.error.HTTPError(URL, 403, "Forbidden", {}, io.BytesIO(b""))
    _opener(monkeypatch, throw)
    with pytest.raises(polite.SourceError, match="slow down"):
        polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket())
    assert ratelimit.blocked_until("t-src") is not None


class _Boom(io.BytesIO):
    """An error body that explodes if anyone reads it: the back-off must not depend on reading it."""
    def read(self, *a):
        raise IOError("this error body must never be read")


def test_backoff_does_not_read_the_error_body(monkeypatch):
    # a huge or broken error body can neither blow up nor slip past anything: we read the header,
    # record the back-off, and never touch the body.
    def throw(req, t):
        raise urllib.error.HTTPError(URL, 429, "Too Many", {"Retry-After": "90"}, _Boom(b""))
    _opener(monkeypatch, throw)
    monkeypatch.setattr(polite.ratelimit.time, "time", lambda: 2000.0)
    with pytest.raises(polite.SourceError, match="slow down"):
        polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket())
    assert ratelimit.blocked_until("t-src", now=2000.0) == 2090.0


def test_missing_retry_after_uses_the_default(monkeypatch):
    def throw(req, t):
        raise urllib.error.HTTPError(URL, 429, "Too Many", {}, io.BytesIO(b""))
    _opener(monkeypatch, throw)
    monkeypatch.setattr(polite.ratelimit.time, "time", lambda: 3000.0)
    with pytest.raises(polite.SourceError):
        polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket())
    assert ratelimit.blocked_until("t-src", now=3000.0) == 3000.0 + polite._DEFAULT_BACKOFF


@pytest.mark.parametrize("hdr,expect", [("-5", polite._DEFAULT_BACKOFF), ("nan", polite._DEFAULT_BACKOFF),
                                        ("999999999999", polite._MAX_BACKOFF)])
def test_absurd_retry_after_is_bounded(monkeypatch, hdr, expect):
    def throw(req, t):
        raise urllib.error.HTTPError(URL, 429, "Too Many", {"Retry-After": hdr}, io.BytesIO(b""))
    _opener(monkeypatch, throw)
    monkeypatch.setattr(polite.ratelimit.time, "time", lambda: 5000.0)
    with pytest.raises(polite.SourceError):
        polite.get(URL, source="t-src", allow_hosts=[HOST], headers={}, bucket=_bucket())
    assert ratelimit.blocked_until("t-src", now=5000.0) == 5000.0 + expect


def test_sane_backoff_units():
    assert polite._sane_backoff(30) == 30
    assert polite._sane_backoff(-1) == polite._DEFAULT_BACKOFF
    assert polite._sane_backoff(float("nan")) == polite._DEFAULT_BACKOFF
    assert polite._sane_backoff(float("inf")) == polite._DEFAULT_BACKOFF
    assert polite._sane_backoff(10 ** 9) == polite._MAX_BACKOFF
