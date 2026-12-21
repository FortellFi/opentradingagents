"""A missing library item answers 404, not 500.

The page tells "not found" from "the server is down" by the HTTP status, so an unknown slug
must be a clean 404. A 500 (or a non-JSON crash) would make the page blame the server for an
item that simply does not exist.
"""


def test_an_unknown_library_item_is_a_clean_404(api):
    code, body = api("/api/library/item?kind=indicators&slug=no-such-indicator")
    assert code == 404 and "error" in body


def test_a_known_library_item_still_opens(api):
    # pick whatever the bundled set lists first, so this does not pin a specific slug
    _, listing = api("/api/library?kind=indicators")
    slug = listing["items"][0]["slug"]
    code, body = api(f"/api/library/item?kind=indicators&slug={slug}")
    assert code == 200 and body["slug"] == slug
