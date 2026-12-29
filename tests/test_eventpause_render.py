"""The "No new trades around big news" card on Your profile, rendered in node over what the server
itself says (``events.status``), so a renamed field breaks the test and not only the page. No
network, no DOM."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard import events

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _state(*names):
    """Lines of state.js as they are, so what these tests see over the link is what the page does."""
    src = _module("state").splitlines()
    return "\n".join(next(x for x in src if x.startswith(f"const {n} = ")) for n in names)


def _fix(**over):
    return {"event_pause": events.status(), "now": events.now_status(), "held_recently": [], **over}


HARNESS = """
const el = {innerHTML: "", contains: () => false};
const document = {querySelector: () => el, addEventListener: () => {}, activeElement: null};
__UTIL__
const itip = t => `<i>${esc(t)}</i>`, getJSON = async () => ({}), post = async () => ({});
const ecDay = d => d, S = {remote: __REMOTE__};
__STATE__
__EP__
EP.data = __FIX__;
if (EP.data) epReset();
__DO__
process.stdout.write(typeof out === "undefined" ? epCard() : JSON.stringify(out));
"""


def _run(fix, do="", remote=None):
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__EP__", _module("eventpause"))
          .replace("__FIX__", json.dumps(fix)).replace("__DO__", do)
          .replace("__REMOTE__", json.dumps(remote)).replace("__STATE__", _state("remoteCan", "hereOnly")))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_off_by_default_with_nothing_else_to_set(strat_home):
    out = _run(_fix())
    assert 'data-epon="0" aria-pressed="true"' in out and 'data-epon="1" aria-pressed="false"' in out
    assert "from 4 hours before to 1 hour after" in out
    assert "Open trades, stops, targets and exits are never touched" in out
    assert "data-epkind" not in out and re.search(r"data-epsave disabled", out)
    assert not re.search("[\u00b7\u2022\u2014]", out)


def test_on_shows_the_releases_the_hours_the_markets_and_the_rule_for_missing_dates(strat_home):
    events.set_rule({"on": True}, source="dashboard", page=True)
    out = _run(_fix())
    for name in ("US consumer prices (CPI)", "US jobs report", "Fed rate decision (FOMC)", "Every market", "US stocks"):
        assert name in out
    assert 'data-epf="before_hours" value="4"' in out and 'data-epf="after_hours" value="1"' in out
    assert "Dates are known to 2027-12-03" in out and "or when they cannot be read, new trades are held" in out
    assert "Not proven to help" in out and "--event-compare" in out


def test_what_is_sent(strat_home):
    send = "const out = [epDirty(), epWrong(), epBody()];"
    assert json.loads(_run(_fix(), send)) == [False, "", {"on": False}]
    on = json.loads(_run(_fix(), "EP.edit.on = true; EP.edit.before_hours = '6'; EP.edit.classes = ['crypto'];" + send))
    assert on == [True, "", {"on": True, "kinds": list(events.KINDS), "before_hours": 6, "after_hours": 1,
                             "classes": ["crypto"]}]
    events.set_rule(on[2], source="dashboard", page=True)   # the server takes exactly that
    assert events.load_rule()["rule"]["classes"] == ["crypto"]
    every = json.loads(_run(_fix(), "EP.edit.classes = null;" + send))
    assert every[0] is True and every[2]["classes"] == "all"


@pytest.mark.parametrize("edit,words", [("EP.edit.before_hours = ''", "from 0 to 72"), ("EP.edit.after_hours = 'x'", "from 0 to 72"),
                                        ("EP.edit.before_hours = '80'", "from 0 to 72"), ("EP.edit.kinds = []", "Pick at least one"),
                                        ("EP.edit.before_hours = EP.edit.after_hours = '0'", "hold nothing")])
def test_a_number_that_cannot_be_saved_says_so_and_keeps_save_off(edit, words, strat_home):
    out = _run(_fix(), f"EP.edit.on = true; {edit};")
    assert words in out and re.search(r"data-epsave disabled", out)


def test_a_hold_now_a_damaged_setting_loading_and_error(strat_home):
    (strat_home / events.RULE_FILE).write_text("{broken")
    out = _run(_fix(now={"held_now": True, "says": "No new entries <now>", "calendar_ends": [{"says": "The dates end soon."}]}))
    assert "could not be read" in out and "No new entries &lt;now&gt;" in out and "The dates end soon." in out
    assert not re.search(r"data-epsave disabled", out)            # saving mends it
    assert "Loading" in _run(None)
    err = _run(None, 'EP.err = "no <answer>";')
    assert "data-epretry" in err and "no &lt;answer&gt;" in err
