"""The journal lines for the Auto ideas events, rendered in node with the real claudeLine,
so the Activity list and the agent actions read as proper sentences, not raw words."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the helper")


def _lift(name: str, src: str) -> str:
    at = src.index(f"export function {name}(")
    depth = 0
    j = src.index("{", at)
    while j < len(src):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[at + len("export "):j + 1]
        j += 1
    raise AssertionError(f"{name} never closes")


def _run(event: dict) -> str:
    desk = (STATIC / "desk.js").read_text()
    util = re.sub(r"^export ", "", re.sub(r"^import .*;$", "", (STATIC / "util.js").read_text(), flags=re.M), flags=re.M)
    claude = _lift("claudeLine", desk)
    harness = (
        f"{util}\n"
        "const caIcon = t => `<i class=\"${t}\"></i>`;\n"
        "const caKw = (w, t) => `<b class=\"${t}\">${w}</b>`;\n"
        f"{claude}\n"
        f"console.log(claudeLine({json.dumps(event)}));"
    )
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


def test_a_tested_idea_names_itself_with_a_pass_or_fail_tag_and_its_reason():
    passed = _run({"event": "auto_idea", "strategy": "round-number-stop-run", "symbol": "BTCUSDT",
                   "result": "pass", "says": "Met every rule."})
    assert "Auto idea" in passed and "round-number-stop-run" in passed
    assert "Pass" in passed and "Met every rule." in passed
    failed = _run({"event": "auto_idea", "strategy": "box-fade", "result": "fail", "says": "Only 34 trades, 80 needed."})
    assert "Auto idea" in failed and "Fail" in failed and "Only 34 trades, 80 needed." in failed
    unf = _run({"event": "auto_idea", "strategy": "gap-go", "result": "unfinished", "says": "The price source is busy."})
    assert "Auto idea" in unf and "Unfinished" in unf
    # not the raw fallback: that read "auto idea BTCUSDT round-number-stop-run" (symbol, no tag)
    assert "BTCUSDT" not in passed and "Auto idea" in passed


def test_reading_the_code_is_a_proper_line():
    html = _run({"event": "auto_idea_read", "strategy": "round-number-stop-run", "code": "ab12"})
    assert "Read the code" in html and "round-number-stop-run" in html


def test_auto_ideas_set_reads_as_on_off_paused_resumed_run_or_settings():
    assert "Auto ideas on" in _run({"event": "auto_ideas_set", "changed": {"on": True}})
    assert "Auto ideas off" in _run({"event": "auto_ideas_set", "changed": {"on": False}})
    assert "Auto ideas paused" in _run({"event": "auto_ideas_set", "changed": {"paused": True}})
    assert "Auto ideas resumed" in _run({"event": "auto_ideas_set", "changed": {"paused": False}})
    assert "ran one now" in _run({"event": "auto_ideas_set", "changed": {"run": "now"}})
    assert "settings changed" in _run({"event": "auto_ideas_set", "changed": {"every_hours": 4}})


def test_a_hostile_reason_is_escaped():
    html = _run({"event": "auto_idea", "strategy": "x", "result": "fail", "says": "<img src=x onerror=1>"})
    assert "<img" not in html


def test_a_second_build_reads_as_a_measuring_line_not_a_pass_or_fail():
    same = _run({"event": "second_build", "strategy": "sample-trend", "symbol": "BTCUSDT",
                 "state": "same", "says": "Both builds entered together.", "id": "sb-1"})
    assert "Second build" in same and "sample-trend" in same
    assert "same build" in same and "Both builds entered together." in same
    differ = _run({"event": "second_build", "strategy": "box-fade", "state": "differ",
                   "says": "The second built a wider stop."})
    assert "builds differ" in differ and "The second built a wider stop." in differ
    nb = _run({"event": "second_build", "strategy": "gap-go", "state": "not_built",
               "says": "The words did not pin the exit."})
    assert "could not rebuild" in nb
    # not the raw fallback ("second build" lower-case with the symbol dangling)
    assert "Second build" in same
