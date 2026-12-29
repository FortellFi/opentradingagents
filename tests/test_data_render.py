"""The Data page rendered in node against the shape /api/sources serves, so a renamed field breaks
the test, not just the live page. Also proves a source's text is escaped exactly once (names and
notes are plain data). No network, no DOM: the page's own render function runs over a fixture."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


FIXTURE = {
    "groups": ["prices", "economy", "filings", "news"],
    "group_labels": {"prices": "Prices", "economy": "Economy", "filings": "Company filings", "news": "News"},
    "sources": [],
    "by_group": {
        "prices": [{"id": "binance", "group": "prices", "name": "binance", "gives": "Public candles.",
                    "needs": "nothing", "built_in": True, "can_toggle": False, "official_url": None,
                    "terms_note": None, "limits": "Paced.", "covers": "its markets", "used_by": "strategies",
                    "on": True, "has_contact": False, "contact_masked": "", "last_update": None,
                    "strategies": [], "state": "built_in", "state_text": "Built in."}],
        "economy": [{"id": "us-treasury", "group": "economy", "name": "US Treasury rates",
                     "gives": "The yield curve.", "needs": "nothing", "built_in": False, "can_toggle": True,
                     "official_url": "https://home.treasury.gov/x", "terms_note": "Public data.",
                     "limits": "Small.", "covers": "1990 to today", "used_by": "No strategy yet", "on": True,
                     "has_contact": False, "contact_masked": "", "last_update": 1700000000,
                     "strategies": ["<b>evil</b>-strat"], "state": "ready", "state_text": "Ready."}],
        "filings": [{"id": "sec-edgar", "group": "filings", "name": "SEC EDGAR",
                     "gives": "Filings.", "needs": "contact", "built_in": False, "can_toggle": True,
                     "contact_why": "Sent only to the SEC.", "official_url": "https://www.sec.gov/x",
                     "terms_note": "Free to reuse.", "limits": "Two a second.", "covers": "US stocks",
                     "used_by": "the news check", "on": True, "has_contact": False,
                     "contact_masked": "", "last_update": None,
                     "strategies": [], "state": "needs_contact", "state_text": "Needs a contact."}],
        "news": [{"id": "news-check", "group": "news", "name": "News check", "gives": "A stop.",
                  "needs": "nothing", "built_in": True, "can_toggle": False, "official_url": None,
                  "terms_note": "Headlines are data.", "limits": "Your agent looks.", "covers": "any market",
                  "used_by": "strategies with news_check on", "on": True, "has_contact": False,
                  "contact_masked": "", "last_update": None,
                  "strategies": [], "state": "built_in", "state_text": "Built in."}],
    },
}

HARNESS = """
const el = {innerHTML: "", _h: null};
const document = {querySelector: () => el, addEventListener: () => {}};
__UTIL__
const ago = () => "2 days ago";
const getJSON = async () => ({});
const post = async () => ({});
const brPaint = () => {};   // the order book recorder paints its own card (test_bookrecord_render.py)
const EC = {}, ecPaint = () => {};   // the event calendar paints itself (test_eventcal_render.py)
__DATA__
DS.data = __FIX__;
paintData(true);
process.stdout.write(el.innerHTML);
"""


def _run():
    js = (HARNESS.replace("__UTIL__", _module("util"))
          .replace("__DATA__", _module("data"))
          .replace("__FIX__", json.dumps(FIXTURE)))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_renders_every_group_and_card():
    out = _run()
    for label in ("Prices", "Economy", "Company filings", "News"):
        assert label in out
    assert "SEC EDGAR" in out and "US Treasury rates" in out
    assert "Binance" in out                             # prices compact row uses the proper name
    assert "Built in" in out                            # built-in has no switch
    assert "always on" not in out                       # the old redundant note is gone
    assert 'role="switch"' in out                       # outside sources have a switch
    assert "Needs a contact" in out                     # the state badge
    assert 'type="text"' in out                         # the contact field for an on+contact source
    assert "needs nothing" not in out.lower()           # a "needs nothing" row is blanked out


def test_source_text_is_escaped_once():
    out = _run()
    assert "<b>evil</b>-strat" not in out               # a strategy name is data, not markup
    assert "&lt;b&gt;evil&lt;/b&gt;-strat" in out


NEWS_HARNESS = """
const document = {querySelector: () => null, addEventListener: () => {}};
__UTIL__
__NEWS__
const rows = [
  {accepted_utc: "2026-12-22T21:05:00.000Z", filed: "2026-12-22"},
  {accepted_utc: "", filed: "2026-12-22"},
];
process.stdout.write(JSON.stringify(rows.map(filingWhen)));
"""


def test_news_card_filing_time_reads_once_in_plain_words():
    js = (NEWS_HARNESS.replace("__UTIL__", _module("util")).replace("__NEWS__", _module("newscheck")))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    # the raw "2026-12-22 · 2026-12-22T21:05:00.000Z UTC" now reads once, plainly
    assert out[0] == "22 Dec 2026, 21:05 UTC"
    assert out[1] == "22 Dec 2026"                      # no acceptance time: just the day


def test_every_tone_a_market_chip_can_have_has_a_colour():
    """The chip's class says its asset class; without a rule for it the chip is just grey."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "dashboard"
    js, css = (root / "static" / "data.js").read_text(), (root / "dashboard.html").read_text()
    tones = set(re.findall(r':\s*"(up|accent|claude|warn)"', js[js.index("const DS_ASSET = "):js.index("function dsAssetTone")]))
    assert tones and all(f".sr-mchip.tone-{t}{{" in css for t in tones)
