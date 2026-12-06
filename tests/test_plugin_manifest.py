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
