"""A library card's picture is fetched only over https from the hosts the library uses.
Proven by a fault-injection run: a file:// imageUrl read a local file into the image cache
and served it, and http:// reached a host on the local network. Fakes only, no network."""
import io

import pytest

from dashboard import library


@pytest.fixture
def entry(monkeypatch):
    rows = [{"slug": "card", "name": "Card", "imageUrl": ""}]
    monkeypatch.setattr(library, "load", lambda kind: rows)
    calls = []

    class Resp(io.BytesIO):
        def __init__(self, url):
            super().__init__(b"\x89PNG fake")
            self.url = url

        def geturl(self):
            return self.url

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(url, timeout=None):
        calls.append(url)
        return Resp(opts["redirect"] or url)
    opts = {"redirect": None}
    monkeypatch.setattr(library.urllib.request, "urlopen", urlopen)
    rows[0]["_opts"] = opts
    return rows[0], calls


@pytest.mark.parametrize("url", ["file:///etc/hosts", "http://luxalgo-production.s3.amazonaws.com/a.png",
                                 "https://10.0.0.1/admin", "https://example.com/a.png",
                                 "https://user:pw@luxalgo-production.s3.amazonaws.com/a.png",
                                 "https://luxalgo-production.s3.amazonaws.com:8443/a.png",
                                 "ftp://luxalgo-production.s3.amazonaws.com/a.png"])
def test_anything_but_https_on_the_library_host_is_never_fetched(entry, url):
    row, calls = entry
    row["imageUrl"] = url
    with pytest.raises(ValueError):
        library.image_path("indicators", "card")
    assert calls == []


def test_the_library_host_is_fetched(entry):
    row, calls = entry
    row["imageUrl"] = "https://luxalgo-production.s3.amazonaws.com/Screenshot 1.png"
    assert library.image_path("indicators", "card").read_bytes().startswith(b"\x89PNG")
    assert calls == ["https://luxalgo-production.s3.amazonaws.com/Screenshot%201.png"]


def test_a_redirect_off_the_host_is_refused_and_not_cached(entry):
    row, calls = entry
    row["imageUrl"] = "https://luxalgo-images-production.s3.amazonaws.com/b.png"
    row["_opts"]["redirect"] = "http://169.254.169.254/latest"
    with pytest.raises(ValueError):
        library.image_path("indicators", "card")
    row["_opts"]["redirect"] = None
    library.image_path("indicators", "card")          # fetched again, nothing was kept from before
    assert len(calls) == 2


def test_every_image_in_the_shipped_library_is_on_an_allowed_host():
    for kind in library.KINDS:
        for r in library.load(kind):
            if r.get("imageUrl"):
                library.image_url_ok(r["imageUrl"])      # raises for one that would be refused
