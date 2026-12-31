"""Preferred model per kind (dashboard/static/agentmodels.js), rendered in node against the shape
/api/agent-models serves. No network, no DOM paint: the page's own amBody runs over a fixture, with
the shared picker (modelpick.js) inlined so each kind's field is a real picker trigger. Proves the
one-line truth is shown, each kind's label and covers, the default trigger, "last used" (and "not
recorded" where nothing maps), the mismatch note, that a hostile label is escaped, that only a set
kind keeps a "Use default" reset, and that a read-only link shows no editor."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_bookcheck_render import _state   # state.js's own remoteCan and hereOnly

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _fix():
    return {
        "truth": "This app never runs an AI model. Your agent does.",
        "if_cannot_choose": "If you cannot start a helper on the preferred model, carry on and say so once.",
        "default_text": "whatever my agent uses", "max_len": 80,
        "seen_models": ["model-x", "model-a"],
        "kinds": [
            {"key": "design", "label": "Designing and judging strategies",
             "covers": "Choosing an idea, setting its rules, judging a result.",
             "preferred": "model-a", "preferred_text": "model-a", "is_default": False,
             "records_none": False, "set_at": 1699990000,
             "last_used": {"model": "model-x", "at": 1700000000}, "mismatch": True},
            {"key": "build", "label": "Building and testing ideas",
             "covers": "Writing the strategy's code, running backtests, starting paper.",
             "preferred": None, "preferred_text": "whatever my agent uses", "is_default": True,
             "records_none": False, "set_at": None, "last_used": None, "mismatch": False},
            {"key": "lookup", "label": "Quick lookups",
             "covers": "Small checks, such as the indicator library.",
             "preferred": None, "preferred_text": "whatever my agent uses", "is_default": True,
             "records_none": True, "set_at": None, "last_used": None, "mismatch": False},
        ],
        "problem": None,
    }


HARNESS = """
const el = {innerHTML: ""};
const document = {querySelector: () => el, getElementById: () => el, addEventListener: () => {},
  createElement: () => ({}), body: {appendChild: () => {}}};
__UTIL__
const info = (t, l) => "";
const getJSON = async () => ({});
const post = async () => ({});
const showToast = () => {};
const S = {remote: __REMOTE__};
__STATE__
__MP__
__AM__
AM.data = __FIX__; AM.loading = false;
amPaint();
process.stdout.write(el.innerHTML);
"""


def _run(remote="null", fix=None):
    js = (HARNESS.replace("__UTIL__", _module("util"))
          .replace("__MP__", _module("agentmarks") + "\n" + _module("modelpick"))
          .replace("__AM__", _module("agentmodels"))
          .replace("__FIX__", json.dumps(fix or _fix()))
          .replace("__STATE__", _state("remoteCan", "hereOnly")).replace("__REMOTE__", remote))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_truth_shown_and_the_line_for_the_agent_stays_in_the_command():
    out = _run()
    assert "never runs an AI model" in out
    assert "carry on and say so once" not in out   # written for the agent: `agent models` says it


def test_each_kind_label_and_covers():
    out = _run()
    assert "Designing and judging strategies" in out
    assert "Choosing an idea, setting its rules" in out
    assert "Quick lookups" in out


def test_title_not_duplicated_in_body():
    out = _run()
    assert "Preferred models" not in out   # the card header owns the title; the body does not repeat it


def test_default_kind_shows_the_default_in_a_picker_trigger():
    out = _run()
    assert out.count('data-mp-open="am-build"') == 1       # the default kind has an openable picker
    assert "whatever my agent uses" in out                 # its trigger shows the default
    assert 'data-mp-open="am-design"' in out               # the set kind's value is in its trigger
    assert ">model-a<" in out


def test_no_save_button_only_use_default_when_set():
    out = _run()
    assert "data-amsave" not in out        # saving happens on choosing, no Save button
    # "Use default" appears only for the set kind (design), not the default kinds
    assert out.count("data-amreset") == 1


def test_gentle_mismatch_one_line():
    out = _run()
    assert "You asked for model-a. Last used: model-x" in out
    assert "asked for model-a, last used" not in out   # not the old two-part phrasing


def test_records_none_and_not_recorded():
    out = _run()
    assert "The app does not record these." in out   # Quick lookups
    assert "Last used not recorded." in out          # a kind with events but nothing yet (build)


def test_hostile_label_is_escaped():
    fix = _fix()
    fix["kinds"][0]["preferred"] = '<script>alert(1)</script>'
    fix["kinds"][0]["preferred_text"] = '<script>alert(1)</script>'
    fix["kinds"][0]["mismatch"] = False
    out = _run(fix=fix)
    assert "<script>alert(1)</script>" not in out
    assert "&lt;script&gt;" in out


@pytest.mark.parametrize("remote", ['{"access":"read"}', '{"access":"full","allow_keys":true}'])
def test_the_link_shows_no_editor_and_says_where_to_change_it(remote):
    out = _run(remote=remote)              # the server takes a change from this computer only, at every level
    assert out.count("To change it: use the computer that runs the dashboard.") == 1
    assert "To change it" not in _run() and "data-amreset" not in out
    assert "data-mp-open" not in out       # no openable picker on a read-only link
    assert "mp-rovalue" in out             # the value is shown read-only instead
