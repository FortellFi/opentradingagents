"""One version, in one place.

The plugin is installed by its plugin.json version, so if that drifts from the code a user
can sit on an old build and never be offered the update. There are three places a version
could live -- dashboard/__init__.py, pyproject.toml and .claude-plugin/plugin.json -- so the
only safe number of hand-edited copies is one. dashboard/__init__.py __version__ is the
source of truth; pyproject.toml reads it (dynamic attr) and these tests pin plugin.json to
it, so none of the three can drift.

ponytail: string checks against pyproject.toml. Python 3.9 has no tomllib and this does not
earn a dependency (see test_packaging.py).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import dashboard

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = (ROOT / "pyproject.toml").read_text()


def test_version_is_sane_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", dashboard.__version__), dashboard.__version__


def test_pyproject_reads_the_version_from_the_code():
    # Not a hard-coded copy that could drift: pyproject must take it from __version__.
    assert 'dynamic = ["version"]' in PYPROJECT
    assert 'version = { attr = "dashboard.__version__" }' in PYPROJECT
    assert not re.search(r'(?m)^version\s*=\s*"', PYPROJECT), "pyproject must not hard-code a version"


def test_plugin_manifest_version_matches_the_code():
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    assert plugin["version"] == dashboard.__version__, (
        "plugin.json version has drifted from dashboard.__version__; a stale plugin.json "
        "version stops installed users from being offered the update"
    )


def test_cli_version_flag_prints_the_version():
    out = subprocess.run([sys.executable, str(ROOT / "bin/opentradingagents"), "--version"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert dashboard.__version__ in out.stdout


def test_readme_version_matches_the_code():
    # The README states the version for readers; pin it so it cannot drift either.
    readme = (ROOT / "README.md").read_text()
    stated = re.findall(r"Version (\d+\.\d+\.\d+)", readme)
    assert stated == [dashboard.__version__], (
        f"README states version {stated}, code is {dashboard.__version__}"
    )


def test_changelog_latest_release_matches_the_code():
    changelog = (ROOT / "CHANGELOG.md").read_text()
    released = re.findall(r"(?m)^## \[(\d+\.\d+\.\d+)\]", changelog)
    assert released and released[0] == dashboard.__version__, (
        f"newest CHANGELOG entry is {released[:1]}, code is {dashboard.__version__}"
    )
