"""No test may reach the real app home of the person who runs the tests (conftest.py)."""
import os
import tempfile
from pathlib import Path

import pytest

from dashboard import state


def _inside(p, folder):
    return os.path.realpath(p).startswith(os.path.realpath(folder) + os.sep)


def test_undo_falls_back_to_a_throwaway_home(monkeypatch, strat_home):
    assert state.home() == strat_home
    monkeypatch.undo()          # also undoes the home that conftest set for this test
    assert state.home() != strat_home and _inside(state.home(), tempfile.gettempdir())
    state.write_json("written-after-undo.json", {})
    assert not (Path.home() / ".opentradingagents" / "written-after-undo.json").exists()


@pytest.mark.parametrize("how", ["unset", "real"])
def test_a_real_home_is_refused(monkeypatch, tmp_path_factory, how):
    elsewhere = Path(os.path.realpath(os.sep)) / "nobody" / "home"     # never made, only named
    if how == "unset":
        monkeypatch.delenv("OPENTRADINGAGENTS_HOME")
        monkeypatch.setattr(state.Path, "home", staticmethod(lambda: elsewhere))
    else:
        monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(elsewhere / ".opentradingagents"))
    with pytest.raises(AssertionError, match="outside a temporary folder"):
        state.home()
