"""The plugin's own metadata: these break at install time, where nothing else looks."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_plugin_metadata_is_consistent():
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    hooks = json.loads((ROOT / "hooks/hooks.json").read_text())

    assert plugin["name"] in [p["name"] for p in market["plugins"]], "manifests disagree on the plugin name"

    for skill in sorted((ROOT / "skills").iterdir()):
        head = (skill / "SKILL.md").read_text().split("---")[1]
        name = next(l.split(": ", 1)[1].strip() for l in head.splitlines() if l.startswith("name:"))
        assert name == skill.name, f"{skill.name}/SKILL.md says name: {name}"

    for entry in hooks["hooks"]["SessionStart"]:
        for h in entry["hooks"]:
            path = ROOT / h["command"].strip('"').replace("${CLAUDE_PLUGIN_ROOT}/", "")
            assert path.exists(), f"hook {path} is missing"
            assert os.access(path, os.X_OK), f"hook {path} is not executable"


def test_no_skill_tells_an_agent_to_put_the_cli_in_a_shell_variable():
    """`CLI="python3 path"; $CLI stages` works in bash and fails in zsh, the macOS default:
    zsh does not split a variable into words, so it looks for a program named
    "python3 path". Agents copy the skill's example literally, so the example must not be
    an assignment."""
    import re
    for skill in sorted((ROOT / "skills").iterdir()):
        text = (skill / "SKILL.md").read_text()
        assert not re.search(r'^\s*`?CLI="[^"]*\s', text, re.M), \
            f"{skill.name}/SKILL.md assigns a multi-word command to CLI"
