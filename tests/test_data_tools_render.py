"""The Data page's three tools (build big fund holdings, news words for a market, crypto mood)
rendered in node against the source shape. No network, no DOM. Proves each tool appears when its
source is in the registry, shows an off line when the source is off, and that no contact or key is
prefilled into a field."""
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


def _src(sid, group, name, on):
    return {"id": sid, "group": group, "name": name, "gives": "x.", "needs": "nothing",
            "built_in": False, "can_toggle": True, "official_url": None, "terms_note": None,
            "limits": "", "covers": "", "used_by": "", "on": on, "has_contact": False,
            "contact_masked": "", "last_update": None, "strategies": [], "state": "ready" if on else "off",
            "state_text": ""}


def _fix(fund_on=True, news_on=True, cmood_on=True):
    return {
        "groups": ["prices", "market_data", "filings", "news"],
        "group_labels": {"prices": "Prices", "market_data": "Market data", "filings": "Company filings", "news": "News"},
        "by_group": {
            "prices": [],
            "filings": [_src("sec-13f", "filings", "Big fund holdings", fund_on)],
            "news": [_src("gdelt", "news", "News mood", news_on)],
            "market_data": [_src("crypto-fng", "market_data", "Crypto mood", cmood_on)],
        },
    }


HARNESS = """
const el = {innerHTML: "", _h: null};
const document = {querySelector: () => el, querySelectorAll: () => [], getElementById: () => null,
                  createElement: () => ({}), body: null, addEventListener: () => {}};
__UTIL__
const ago = () => "";
const getJSON = async () => ({});
const post = async () => ({});
__DATA__
DS.data = __FIX__;
paintData(true);
process.stdout.write(el.innerHTML);
"""


def _run(fix):
    js = (HARNESS.replace("__UTIL__", _module("util"))
          .replace("__DATA__", _module("data")).replace("__FIX__", json.dumps(fix)))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_three_tools_render_when_sources_are_on():
    out = _run(_fix())
    assert "Data tools" in out
    assert "Build big fund holdings" in out
    assert "News search words for a market" in out
    assert "Crypto mood" in out
    assert "See the download" in out                     # the fund build step
    assert "Read the news" in out                        # the news words step
    assert "Read now" in out                             # the crypto mood read
    assert "Not read yet." in out                        # plain not-read text, no CLI command leaked
    assert "opentradingagents mood" not in out           # the server's CLI hint is not shown on the page
    # no contact or key is prefilled into any field
    for val in re.findall(r'value="([^"]*)"', out):
        assert "@" not in val                            # no email prefilled
    assert "A ticker is never searched on its own" in out


def test_tools_show_an_off_line_when_the_source_is_off():
    out = _run(_fix(fund_on=False, news_on=False, cmood_on=False))
    assert out.count("Switch it on above") >= 2          # fund and news point to the switch above
    assert "Switch it on above to read it here" in out   # crypto mood off line
    assert "See the download" not in out                 # the build step is hidden while off


def test_no_tools_section_when_no_such_source():
    fix = {"groups": ["prices"], "group_labels": {"prices": "Prices"}, "by_group": {"prices": []}}
    out = _run(fix)
    assert "Data tools" not in out and "Build big fund holdings" not in out and "Crypto mood" not in out
