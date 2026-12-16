"""INSTALL.md must name the marketplace and plugin exactly as the manifests do, so the
install instructions can never drift from what Claude Code actually keys an install by."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_install_doc_matches_the_manifests():
    install = (ROOT / "INSTALL.md").read_text()
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())

    market_name = market["name"]
    plugin_name = plugin["name"]
    install_id = f"{plugin_name}@{market_name}"

    assert plugin_name in [p["name"] for p in market["plugins"]], \
        "manifests disagree on the plugin name"
    assert market_name in install, \
        f"INSTALL.md does not mention the marketplace name {market_name!r}"
    assert install_id in install, \
        f"INSTALL.md does not use the install id {install_id!r} (plugin@marketplace)"


def test_install_doc_points_agents_at_agents_md():
    """Every non-plugin path leans on AGENTS.md; the file and the pointers must agree."""
    install = (ROOT / "INSTALL.md").read_text()
    assert "AGENTS.md" in install

    # The pointer files we ship for Gemini CLI and GitHub Copilot must send agents to
    # AGENTS.md, and must not duplicate its content.
    gemini = (ROOT / "GEMINI.md").read_text()
    copilot = (ROOT / ".github/copilot-instructions.md").read_text()
    assert "AGENTS.md" in gemini
    assert "AGENTS.md" in copilot
