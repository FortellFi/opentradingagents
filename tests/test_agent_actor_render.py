"""Who a journal row is credited to, and that a data-source change never makes a false agent.

A ``data_source`` journal row keeps the DATA SOURCE id in ``source`` (so its wording still works) and
records who changed it in ``by``. The page must read ``by`` (through the shared ``actorOf``), never the
data source id, so:
  - the Agents roster never grows a phantom "Other agent" card from data-source rows;
  - a data-source change an agent made joins that agent's card;
  - a change made on the page / over the remote link, or an old row that never recorded who, makes no
    card at all, yet the row is still an action that shows in the feed (isClaudeAction stays true).

The real ``actorOf`` / ``isClaudeAction`` (desk.js), ``agentRoster`` (desk-v3.js) and ``agentBrand`` (agentmarks.js)
are lifted and run in node, so a change in either file is exercised here, not just on the live page.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the helpers")


def _balanced(src: str, marker: str, opener: str, closer: str) -> str:
    at = src.index(marker)
    depth, j = 0, src.index(opener, at)
    while j < len(src):
        if src[j] == opener:
            depth += 1
        elif src[j] == closer:
            depth -= 1
            if depth == 0:
                return src[at:j + 1]
        j += 1
    raise AssertionError(f"{marker!r} never closes")


def _strip(src: str) -> str:
    """One module, ready to inline: its imports and the word ``export`` dropped."""
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _harness(journal: list) -> str:
    desk = (STATIC / "desk.js").read_text()
    v3 = (STATIC / "desk-v3.js").read_text()
    rule = re.search(r"const RULE_SOURCES = new Set\(\[[^\]]*\]\);", desk).group(0)
    actor = re.search(r"export const actorOf = [^;]*;", desk).group(0)[len("export "):]
    is_claude = _balanced(desk, "export const isClaudeAction = e => {", "{", "}")[len("export "):] + ";"
    marks = _strip((STATIC / "agentmarks.js").read_text())      # the logos, AGENT_MARKS and agentBrand
    how_generic = _balanced(v3, "const AGENT_HOW_GENERIC = [", "[", "]") + ";"
    how = _balanced(v3, "const AGENT_HOW = {", "{", "}") + ";"
    defs = re.search(r"const AGENT_DEFS = AGENT_MARKS\.map\([^;]*;", v3).group(0)
    roster = _balanced(v3, "function agentRoster(){", "{", "}")
    return "\n".join([
        "const NAME_NOTE = '';",     # referenced by the (unrendered) connect steps in AGENT_HOW
        "const esc = s => String(s == null ? '' : s);",
        "const ago = () => 'now';",
        "const lessonsButton = () => '';",
        "const EMPTY_ICONS = {spark: ''};",
        "const emptyState = () => '';",
        f"const JOURNAL = {json.dumps(journal)};",
        "const tr = () => ({journal: JOURNAL});",
        rule, actor, is_claude, marks, how_generic, how, defs, roster,
        # names seen in each roster card, in order
        "const html = agentRoster();",
        "const names = [...html.matchAll(/class=\\\"agent-id\\\"><b>([^<]*)<\\/b>/g)].map(m => m[1]);",
        "console.log(JSON.stringify({names, claude: JOURNAL.map(isClaudeAction), "
        "actors: JOURNAL.map(actorOf), brand: JOURNAL.map(e => agentBrand(actorOf(e)).name)}));",
    ])


def _run(journal: list) -> dict:
    p = subprocess.run(["node", "--input-type=module", "-e", _harness(journal)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip())


def test_data_source_rows_make_no_phantom_agent_card():
    journal = [
        {"at": 10, "event": "backtest", "source": "claude", "strategy": "atr-breakout"},
        {"at": 20, "event": "data_source", "source": "us-treasury", "change": "on", "by": "dashboard"},
        {"at": 30, "event": "data_source", "source": "sec-edgar", "change": "on"},   # old row, no actor
    ]
    out = _run(journal)
    # only the real agent is a card; no "Other agent" / "us-treasury" / "sec-edgar" card
    assert out["names"] == ["Claude Code"]
    assert "Other agent" not in out["names"] and "us-treasury" not in out["names"]


def test_an_agents_data_source_change_joins_that_agent():
    journal = [
        {"at": 10, "event": "data_source", "source": "us-treasury", "change": "on", "by": "claude-code"},
    ]
    out = _run(journal)
    assert out["names"] == ["Claude Code"]        # the change is credited to the agent that made it
    assert out["brand"] == ["Claude Code"]


def test_rows_stay_actions_and_are_credited_correctly():
    journal = [
        {"at": 10, "event": "data_source", "source": "us-treasury", "change": "on", "by": "dashboard"},
        {"at": 20, "event": "data_source", "source": "sec-edgar", "change": "off"},          # old row
        {"at": 30, "event": "data_source", "source": "us-treasury", "change": "on", "by": "grokbot"},
    ]
    out = _run(journal)
    # every data-source row is still an action shown in the feed (nothing disappears)
    assert out["claude"] == [True, True, True]
    # the actor is read from `by`, never the data source id
    assert out["actors"] == ["dashboard", "", "grokbot"]
    # credited to the user, to no one, and to the agent, in that order; never "Other agent"
    assert out["brand"] == ["You", "Not recorded", "GrokBot"]
    assert "Other agent" not in out["brand"]


def test_non_data_source_rows_are_unchanged():
    journal = [
        {"at": 10, "event": "deployment", "event_kind": "live", "source": "claude"},
        {"at": 20, "event": "trade_settings", "source": "dashboard", "mode": "auto"},   # the user, not an agent
        {"at": 30, "event": "limits_set", "source": "rule"},                             # the switch-off rule
    ]
    out = _run(journal)
    assert out["claude"] == [True, False, False]
