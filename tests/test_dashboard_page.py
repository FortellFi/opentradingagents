"""The dashboard is one HTML file with no build step, so nothing catches a typo in its
JavaScript: one syntax error stops the whole script and every button in the page goes
dead at once, with no error anywhere the server can see."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[1] / "dashboard" / "dashboard.html"


def scripts() -> str:
    return "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", PAGE.read_text(), re.S))


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to parse the page's JavaScript")
def test_the_pages_javascript_parses(tmp_path):
    js = tmp_path / "page.js"
    js.write_text(scripts())
    r = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, f"the dashboard's JavaScript does not parse:\n{r.stderr}"


def test_the_page_has_its_script_and_mount_point():
    html = PAGE.read_text()
    assert "<script" in html and len(scripts()) > 1000
    assert 'id="app"' in html or "<body" in html
