"""``init --force`` resets config.yaml to the shipped defaults but keeps every section that
guards trading. Proven by a fault-injection run: it kept the limits but silently reset the paper
gate, the pass rules and the execution guards. Temporary home only."""
import pytest

from dashboard import state


def test_force_keeps_the_paper_gate_the_rules_and_the_execution_guards():
    state.init_config()
    state.set_config_path("promotion.paper_days_min", 60)
    state.set_config_path("execution.max_slippage_pct", 0.05)
    state.set_rule("sharpe_min", 1.5)
    state.set_limit("max_total_loss_usd", 250.0)
    state.init_config(force=True)
    c = state.load_config()
    assert c["promotion"]["paper_days_min"] == 60
    assert c["execution"]["max_slippage_pct"] == 0.05
    assert c["rules"]["sharpe_min"] == 1.5
    assert c["limits"]["max_total_loss_usd"] == 250.0
    assert c["data"] == state.DEFAULT_CONFIG["data"]          # the rest is reset


@pytest.mark.parametrize("section", ["promotion", "rules", "execution"])
def test_force_refuses_a_section_it_cannot_keep(section):
    state.init_config()
    p = state.config_path()
    p.write_text(p.read_text() + f"\n{section}: not-a-mapping\n")
    with pytest.raises(ValueError):
        state.init_config(force=True)
    assert "not-a-mapping" in p.read_text()                   # the file was left as it was
