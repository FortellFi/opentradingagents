"""The journal line for a data-source change (item 8), rendered in node with the real claudeLine.

A `data_source` journal row used to fall through to the generic branch and read only "data source".
It now says what happened, from what the row holds: "Switched on US Treasury rates", or, when the
source id is unknown, a plain "Switched on a data source" (never a bare "data source").
"""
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
        "const caKw = (w, t) => `<b class=\"${t}\">${w}</b>`;\n"  # trim and esc come from util.js above
        f"{claude}\n"
        f"console.log(claudeLine({json.dumps(event)}));"
    )
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


def test_known_source_on_and_off_say_what_changed():
    assert "Switched on" in _run({"event": "data_source", "source": "us-treasury", "change": "on"})
    assert "US Treasury rates" in _run({"event": "data_source", "source": "us-treasury", "change": "on"})
    assert "Switched off" in _run({"event": "data_source", "source": "sec-edgar", "change": "off"})
    assert "SEC company filings" in _run({"event": "data_source", "source": "sec-edgar", "change": "off"})


def test_contact_change_is_named():
    html = _run({"event": "data_source", "source": "sec-edgar", "change": "contact"})
    assert "contact" in html and "SEC company filings" in html


def test_unknown_source_never_reads_a_bare_data_source():
    html = _run({"event": "data_source", "source": "", "change": "on"})
    assert "Switched on a" in html and "data source" in html
    # a never-bare line: the words "data source" only ever appear inside the full sentence
    assert html.strip() != "data source"


def test_hostile_source_id_is_escaped():
    html = _run({"event": "data_source", "source": "<img src=x onerror=1>", "change": "on"})
    assert "<img" not in html
