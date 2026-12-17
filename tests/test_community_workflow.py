"""The community workflow runs contributor strategy code, so pin its two safety properties:
it never runs on `pull_request_target` (which exposes secrets to fork code), and its token is
read-only. Plain string checks: the core has no YAML dependency on system Python."""
import re
from pathlib import Path

WF = (Path(__file__).resolve().parents[1] / ".github/workflows/community.yml").read_text()
CODE = "\n".join(l.split("#", 1)[0] for l in WF.splitlines())  # ignore comments


def test_never_runs_on_pull_request_target():
    assert "pull_request_target" not in CODE


def test_token_is_read_only():
    assert re.search(r"(?m)^permissions:\n  contents: read\s*$", CODE), "need top-level permissions: contents: read"
    assert "write" not in CODE
