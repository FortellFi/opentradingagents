import math
import textwrap

import pytest


@pytest.fixture(autouse=True)
def strat_home(tmp_path, monkeypatch):
    home = tmp_path / ".opentradingagents"
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(home))
    home.mkdir(parents=True, exist_ok=True)
    # trading is blocked until a total loss limit is chosen; tests choose one
    (home / "config.yaml").write_text("limits:\n  max_total_loss_usd: 1000.0\n")
    return home


def make_candles(n=400, start=100.0, tf_ms=3_600_000, wave=True):
    out, price = [], start
    for i in range(n):
        drift = 0.6 * math.sin(i / 15.0) if wave else 0.1
        o = price
        c = max(1.0, o + drift)
        out.append({"ts": i * tf_ms, "open": o, "high": max(o, c) + 0.5, "low": min(o, c) - 0.5,
                    "close": c, "volume": 1.0})
        price = c
    return out


@pytest.fixture
def candles():
    return make_candles()


@pytest.fixture
def strategy_factory(tmp_path, monkeypatch):
    """Create a throwaway strategy folder from a signal body."""
    def make(name="t-strategy", body="return {'action': 'hold'}", mode="algo", risk=None, lookback=50,
             skill=False, extra="", extra_front=""):
        folder = tmp_path / "strategies" / name
        folder.mkdir(parents=True)
        risk = risk or {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
        risk_yaml = "\n".join(f"  {k}: {str(v).lower() if isinstance(v, bool) else v}" for k, v in risk.items())
        (folder / "strategy.md").write_text(
            f"---\nname: {name}\nmode: {mode}\nmarkets: [TESTUSDT]\ntimeframe: 1h\nlookback: {lookback}\n"
            f"params: {{}}\nrisk:\n{risk_yaml}\n{extra_front}---\n\nA throwaway strategy for the tests.\n")
        (folder / "signal.py").write_text(
            textwrap.dedent(extra) + "\ndef generate(candles, params, position):\n    " + body + "\n")
        if skill:
            (folder / "SKILL.md").write_text("# review\n")
        monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
        from dashboard.spec import load_strategy
        return load_strategy(folder)
    return make


@pytest.fixture
def built(strategy_factory):
    """A runnable strategy that exists only for this test. The repo ships ideas, not code,
    so nothing here may depend on a repo strategy having a signal.py."""
    return strategy_factory(name="a-built-one")
