"""The book snapshots card on the Data page, rendered in node over what the server itself says
(``book_record.status``). No network, no DOM."""
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from dashboard import book_record, state

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = """
const el = {innerHTML: ""};
const document = {querySelector: () => el, addEventListener: () => {}, activeElement: null};
__UTIL__
const itip = t => "", fmtDT = ms => `at ${ms}`, getJSON = async () => ({}), post = async () => ({});
__BR__
BR.data = __FIX__;
__DO__
process.stdout.write(brCard());
"""


def _run(data, do=""):
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__BR__", _module("bookrecord"))
          .replace("__FIX__", json.dumps(data)).replace("__DO__", do))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_off_by_default(strat_home):
    out = _run(book_record.status())
    assert 'aria-checked="false"' in out and "none while off" in out and "none yet" in out and "0.00 of 200 MB" in out


def test_loading_and_error_states(strat_home):
    assert "Loading" in _run(None)
    out = _run(None, 'BR.err = "server answered 500";')
    assert "server answered 500" in out and "Try again" in out


def test_on_shows_markets_requests_and_the_newest_snapshot(strat_home):
    book_record.set_rule({"on": True, "markets": ["phoenix:BTC", "phoenix:ETH"]}, source="dashboard")
    state.write_json(book_record.STATE_FILE, {"last": {"phoenix:BTC": 1_000, "phoenix:ETH": 2_000}})
    out = _run(book_record.status())
    assert "2 named by you" in out and "at most 52" in out and 'aria-checked="true"' in out
    assert "ETH, at 2000" in out


def test_a_failed_read_a_pause_and_a_broken_file_are_said(strat_home):
    book_record.set_rule({"on": True}, source="dashboard")
    until = time.time() + 600
    state.write_json(book_record.STATE_FILE, {"last_error": "the book read timed out", "paused_until": until})
    out = _run(book_record.status())
    assert "The last read failed: the book read timed out" in out and "<dt>Paused</dt>" in out
    (strat_home / book_record.FILE).write_text("{not json")
    assert "could not be read" in _run(book_record.status())


def test_the_editor_opens_on_demand(strat_home):
    st = book_record.status()
    assert "One snapshot every" not in _run(st)
    out = _run(st, "BR.open = true; brResetEdit();")
    assert "One snapshot every" in out and 'value="200"' in out and "A named list" in out and 'data-brf="markets"' not in out
    assert 'data-brf="markets"' in _run(st, "BR.open = true; brResetEdit(); BR.edit.named = true;")
