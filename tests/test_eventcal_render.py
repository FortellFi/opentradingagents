"""The event calendar on the Data page, rendered in node over what the server itself says
(``events.listing``), so a renamed field breaks the test and not only the page. No network, no DOM."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import events, sources

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")
NOW = 1798761600000   # 2027-01-01 00:00 UTC


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    src = 'var assetMark = () => "";\n' + src  # stub the asset-mark import the harness drops
    return re.sub(r"^export ", "", src, flags=re.M)


def _cal(now=NOW, **over):
    out = events.listing(upcoming=8, past=5, now_ms=now)
    return {**out, "sources": [sources.status(s) for s in ("us-events-fed", "us-events-bls")], **over}


def _pause(on=False, held=(), now=None):
    return {"event_pause": {**events.status(), "on": on}, "now": now or {"on": on, "held_now": False, "says": ""},
            "held_recently": list(held)}


HARNESS = """
const el = {innerHTML: "", querySelectorAll: () => []};
const document = {querySelector: () => el, addEventListener: () => {}};
Date.now = () => __NOW__;
__UTIL__
const itip = t => `<i>${esc(t)}</i>`, getJSON = async () => ({}), post = async () => ({});
__EC__
Object.assign(EC, __STATE__);
process.stdout.write(ecSection());
"""


def _run(now=NOW, **st):
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__EC__", _module("eventcal"))
          .replace("__STATE__", json.dumps(st)).replace("__NOW__", str(now)))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_the_next_three_releases_with_their_source_and_how_far_the_dates_go(strat_home):
    out = _run(data=_cal(), pause=_pause())
    assert out.count('class="ec-when"') == 3 + 5 and "Show 5 more" in out        # three to come, five past ones folded
    assert "US jobs report" in out and "in 8 days" in out and "08:30 US Eastern" in out
    assert "https://www.bls.gov/schedule/news_release/empsit.htm" in out and "Federal Reserve Board" in out
    assert "US jobs report: 3 Dec 2027, checked 27 Dec 2026" in out
    assert "never read as no event" in out and "new trades are held there" in out
    assert "is off" in out and 'data-view="profile"' in out
    more = _run(data=_cal(), pause=_pause(on=True), all=True)
    assert more.count('class="ec-when"') == 8 + 5 and "Show fewer" in more and "is on" in more


def test_plain_ui_text():
    out = _run(data=_cal(), pause=_pause())
    assert not re.search("[\u00b7\u2022\u2014]", out)
    tent = _run(now=1830000000000, data=_cal(now=1830000000000), pause=_pause())  # late 2027: the last one is tentative
    assert "date not confirmed" in tent


def test_a_page_left_open_drops_a_release_that_is_over(strat_home):
    data = _cal()
    first = data["upcoming"][0]
    out = _run(now=first["at_ms"] + 60_000, data={**data, "past": []}, pause=_pause())
    assert "ago" not in out and data["upcoming"][1]["name"] in out


def test_the_warning_the_hold_and_the_trades_held(strat_home):
    late = 1836000000000   # inside the last 60 days of the dates
    held = [{"at": NOW // 1000, "strategy": "sample-trend", "symbol": "ZEPH", "connection": "demo-exchange", "reasons": ["x"]}]
    out = _run(now=late, data=_cal(now=late), pause=_pause(True, held, {"held_now": True, "says": "No new entries <b>now</b>"}))
    assert "opentradingagents events --refresh" in out
    assert "New trades held lately (1)" in out and "ZEPH" in out and "sample-trend" in out
    assert "No new entries &lt;b&gt;now" in out


def test_checking_for_changed_dates_needs_a_source_that_is_on(strat_home):
    assert "data-ecrefresh" not in _run(data=_cal(), pause=_pause())
    sources.change("us-events-fed", on=True)
    assert "data-ecrefresh" in _run(data=_cal(), pause=_pause())


def test_loading_empty_and_error(strat_home):
    assert "Loading" in _run()
    assert "No later release is known" in _run(data=_cal(upcoming=[]), pause=_pause())
    err = _run(err="the event calendar <x> could not be read")
    assert "data-ecretry" in err and "&lt;x&gt;" in err and "new trades are held" in err


def test_time_words():
    js = _module("eventcal")
    fn = js[js.index("function ecWhen"):js.index("const ecLocal")]
    code = ("const EC_HOUR = 3600000;\n" + fn + "const M = 60000, H = 60 * M;"
            "process.stdout.write([30, 60, 90, 47 * 60, 49 * 60, 24 * 60 * 9].map(m => ecWhen(m * M, 0)).join('|') + '|' + ecWhen(0, 3 * H));")
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30).stdout
    assert out == "in 30 minutes|in 1 hour|in 2 hours|in 47 hours|in 2 days|in 9 days|3 hours ago"
