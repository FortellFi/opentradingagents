"""Item 75: the UI build fingerprint that drives the 'new changes are live' reload toast."""
from pathlib import Path

from dashboard import dashboard as dash


def _mk(base):
    (base / "static").mkdir()
    (base / "static" / "app.js").write_text("console.log(1)\n")
    (base / "dashboard.html").write_text("<!doctype html>\n")
    (base / "dashboard.py").write_text("x = 1\n")


def test_fingerprint_is_stable_and_changes_when_a_ui_file_changes(tmp_path):
    _mk(tmp_path)
    fp1 = dash._compute_ui_fingerprint(tmp_path)
    assert fp1 and isinstance(fp1, str) and len(fp1) == 16
    assert dash._compute_ui_fingerprint(tmp_path) == fp1          # unchanged files -> same fingerprint
    (tmp_path / "static" / "app.js").write_text("console.log(2) // bigger\n")   # size changes
    assert dash._compute_ui_fingerprint(tmp_path) != fp1          # a changed UI file -> new fingerprint
    # a new file also changes it
    fp2 = dash._compute_ui_fingerprint(tmp_path)
    (tmp_path / "static" / "desk.js").write_text("// new\n")
    assert dash._compute_ui_fingerprint(tmp_path) != fp2


def test_fingerprint_is_cached_briefly(tmp_path, monkeypatch):
    dash._UI_FP["fp"] = ""                                        # clear the cache
    fp = dash.ui_fingerprint()
    assert fp and dash.ui_fingerprint() == fp                     # second call hits the cache


def test_state_payload_carries_the_ui_build(api):
    status, body = api("/api/state")
    assert status == 200
    assert isinstance(body.get("ui_build"), str) and body["ui_build"]
