"""The share command: the report, its redaction, the issue URL, built_from and the offer
memory. Plus a sanity check on the issue form that mirrors the report by hand."""
import urllib.parse
from pathlib import Path

import pytest

from dashboard import __version__, share, spec, state

TEMPLATE = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE" / "strategy_result.yml"

# A failed backtest run, as `backtest` would have recorded it. Numbers are invented.
RUN = {
    "symbols": ["BTCUSDT"], "timeframe": "1h", "data_source": "phoenix",
    "params": {"stop_atr": 1.5, "target_r": 3.0},
    "from_ts": 1_704_067_200_000, "to_ts": 1_735_689_600_000,
    "costs": {"fee_bps": 3.5, "slippage_bps": 1.0},
    "metrics": {"return_pct": -4.2, "max_drawdown_pct": 11.0, "sharpe": 0.3,
                "profit_factor": 1.1, "win_rate": 0.41, "trades": 120},
    "out_of_sample": {"return_pct": -2.1, "trades": 30},
    "verdict": "fail", "missed": ["profit_factor_min"],
    "says": ["Wins outweigh losses by 1.1x, under the 1.2x you asked for."],
    "changed_from_previous": [], "version": "0.1.0",
}


def _strategy_with_run(strategy_factory, built_from="[1-2-3-reversal, value-area]"):
    s = strategy_factory(name="mean-revert-btc", extra_front=f"built_from: {built_from}\n")
    base = {k: v for k, v in RUN.items() if k != "changed_from_previous"}
    state.record_run("mean-revert-btc", changed_from_previous=["first run"], **base)
    state.record_run("mean-revert-btc", changed_from_previous=["widened the stop to 2 ATR"], **base)
    # the run we share is the latest; the two above are its "what was tried" history
    state.record_run("mean-revert-btc", changed_from_previous=["tightened target to 2R"], **base)
    return s


def test_report_from_a_run_has_all_fields(strategy_factory):
    _strategy_with_run(strategy_factory)
    res = share.build("mean-revert-btc", state.load_config(), symbol="BTCUSDT")
    r = res["report"]
    # every field the issue asks for is present and carries its value
    assert "**Result:** Failed" in r
    assert "1.1x" in r  # the rule it failed on
    assert "**Stage:** Backtest" in r
    assert "1-2-3-reversal" in r and "value-area" in r  # built_from
    assert "BTCUSDT / 1h / phoenix" in r  # market / timeframe / data source
    assert "stop_atr: 1.5" in r and "target_r: 3.0" in r  # settings
    assert "2024-01-01 to 2025-01-01, 120 trades" in r  # period + trades
    assert "fee 3.5 bps, slippage 1.0 bps" in r  # costs, per side
    assert "-4.2%" in r and "11.0%" in r and "0.3" in r and "41.0%" in r  # performance
    assert "untuned period" in r and "-2.1%" in r  # most recent 30%
    assert "widened the stop to 2 ATR" in r  # what was tried
    assert "Why it failed" in r
    # the plugin version is read, not pinned: every release bumps it (see CHANGELOG)
    assert f"Plugin version {__version__}" in r
    assert res["label"] == "strategy-result"
    assert res["url_truncated"] is False


def test_the_note_is_shown_and_a_missing_one_is_a_placeholder(strategy_factory):
    _strategy_with_run(strategy_factory)
    cfg = state.load_config()
    with_note = share.build("mean-revert-btc", cfg, symbol="BTCUSDT",
                            note="fees ate every edge after costs")
    assert "fees ate every edge after costs" in with_note["report"]
    without = share.build("mean-revert-btc", cfg, symbol="BTCUSDT")
    assert "_(not filled in)_" in without["report"]


def _fake_secrets():
    """Secret-shaped values assembled at run time, so no secret-shaped literal is ever
    written into a source file (which would trip a secret scanner, even fabricated)."""
    import random
    import string
    rng = random.Random(1234)  # deterministic, so a failure is reproducible
    b58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    hex_ = "0123456789abcdef"
    # a provider-style live key: a short prefix plus a long random alnum body (letters+digits)
    api_key = "sk_" + "live_" + "x7" + "".join(rng.choice(string.ascii_lowercase + string.digits)
                                               for _ in range(22))
    evm = "0x" + "".join(rng.choice(hex_) for _ in range(40))
    sol = "".join(rng.choice(b58) for _ in range(44))
    acct_digits = "".join(rng.choice(string.digits) for _ in range(9))
    return api_key, evm, sol, acct_digits


def test_redaction_removes_secrets_home_paths_connection_and_account_data():
    api_key, evm, sol, acct_digits = _fake_secrets()
    note = (
        "ran from /Users/jdoe/.opentradingagents/strategies/x, "
        f"key {api_key}, wallet {evm}, sol {sol}, "
        f"on my binance-main connection, account {acct_digits}, "
        "balance $12,500.50, email me@example.com"
    )
    out = share.redact(note, secrets=["binance-main"])
    assert "jdoe" not in out
    assert "/Users/" not in out and ".opentradingagents" not in out
    assert api_key not in out
    assert evm not in out
    assert sol not in out
    assert "binance-main" not in out
    assert acct_digits not in out
    assert "12,500" not in out
    assert "me@example.com" not in out
    # it still reads as a sentence, with the markers in place
    assert "<redacted" in out


def test_the_whole_report_passes_a_planted_note_through_redaction(strategy_factory):
    _strategy_with_run(strategy_factory)
    _, evm, _, _ = _fake_secrets()
    res = share.build("mean-revert-btc", state.load_config(), symbol="BTCUSDT",
                      note=f"lost it all on {evm} for $9,999")
    assert evm not in res["report"]
    assert "$9,999" not in res["report"]


def _plant_connection():
    """A connection with the identity fields the adapters store, so _secrets_from_env has
    something private to scrub. Account id/label are built so #9XYV-style ids appear."""
    from dashboard import trader
    state.write_json(trader.CONNECTIONS, {
        "my-prop-eval": {
            "kind": "fortell", "exchange": "fortell", "adapter": "fortell", "testnet": True,
            "account_label": "Eval $100 · #9XYV", "account_id": "#9XYV",
            "capital_usd": 100.0, "baseline_equity": 100.0,
        }
    })


def test_a_secret_in_every_user_derived_field_is_removed_from_report_and_url(strategy_factory):
    _plant_connection()
    conn = "my-prop-eval"
    acct = "#9XYV"
    # a run whose EVERY free-text / user-derived field carries one of the planted secrets
    run = dict(RUN)
    run["symbols"] = [acct]                 # -> market, and the title
    run["data_source"] = conn               # -> data source
    run["params"] = {"note": conn}          # -> settings
    run["says"] = [f"failed on {conn}"]     # -> result text
    run["changed_from_previous"] = [f"tried {acct}"]  # -> what was tried
    strategy_factory(name="leaky", extra_front="built_from: [" + conn + "]\n")
    state.record_run("leaky", **{k: v for k, v in run.items() if k != "changed_from_previous"},
                     changed_from_previous=["first"])
    state.record_run("leaky", **run)
    res = share.build("leaky", state.load_config(), note=f"my own words about {conn} and {acct}")
    report, url = res["report"], res["url"]
    body = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["body"][0]
    title = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["title"][0]
    for leak in (conn, acct, "9XYV", "Eval $100"):
        assert leak not in report, f"{leak!r} leaked into the report"
        assert leak not in url, f"{leak!r} leaked into the URL (encoded form)"
        assert leak not in body, f"{leak!r} leaked into the decoded URL body"
        assert leak not in title, f"{leak!r} leaked into the title"


def test_secret_registry_collects_connection_identity_fields():
    _plant_connection()
    secrets = share._secrets_from_env(state.load_config())
    # name, account id/label, and the size are all collected
    assert "my-prop-eval" in secrets
    assert "#9XYV" in secrets
    assert "Eval $100 · #9XYV" in secrets
    # the size is a bare number: as a literal it would blank every 100 in the report, so it
    # is left to the dollar-amount pattern instead
    assert "100.0" not in secrets and "100" not in secrets and "$100" not in secrets
    # and the venue name is the data source, and must NOT be scrubbed
    assert "fortell" not in secrets


def test_labels_are_split_into_id_like_tokens_but_not_plain_words():
    toks = share._expand_secret_tokens(["Eval $100 · #9XYV"])
    assert "#9XYV" in toks and "9XYV" in toks     # the id, with and without its marker
    assert "$100" not in toks and "100" not in toks  # a bare number is never a literal
    assert "Eval" not in toks                     # a plain word is not redacted everywhere


def _plant_named_connections(**conns):
    from dashboard import trader
    state.write_json(trader.CONNECTIONS, conns)


@pytest.mark.parametrize("name,venue", [("binance", "binance"), ("Phoenix", "phoenix")])
def test_a_connection_named_after_its_venue_leaves_the_venue_in_the_report(strategy_factory,
                                                                            name, venue):
    _plant_named_connections(**{name: {"kind": "ccxt" if venue == "binance" else venue,
                                       "exchange": venue, "testnet": True}})
    secrets = share._secrets_from_env(state.load_config())
    assert all(s.lower() != venue for s in secrets)
    run = dict(RUN)
    run["data_source"] = venue
    strategy_factory(name="venue-named")
    state.record_run("venue-named", **run)
    res = share.build("venue-named", state.load_config(), note=f"traded it on {venue}")
    assert f"BTCUSDT / 1h / {venue}" in res["report"]   # market / timeframe / data source
    assert f"traded it on {venue}" in res["report"]
    # and redact() itself never blanks a known venue, even when handed one as a secret
    assert share.redact(f"data from {name}", secrets=[name]) == f"data from {name}"


def test_an_account_size_never_blanks_numbers_in_the_report(strategy_factory):
    _plant_connection()   # label "Eval $100 · #9XYV", capital 100.0, baseline 100.0
    secrets = share._secrets_from_env(state.load_config())
    text = "Eval $100 · #9XYV made return 100.4%, PF 1.100, params: length=100, dd 1003"
    out = share.redact(text, secrets)
    assert "#9XYV" not in out and "9XYV" not in out
    assert "return 100.4%" in out
    assert "PF 1.100" in out
    assert "params: length=100" in out
    assert "dd 1003" in out
    # the id alone is still caught, wherever it appears on its own
    assert "9XYV" not in share.redact("acct #9XYV and 9XYV", secrets)
    # and the same holds through the whole report: settings and performance survive
    run = dict(RUN)
    run["params"] = {"length": 100}
    run["metrics"] = dict(RUN["metrics"], return_pct=100.4, profit_factor=1.1, trades=100)
    strategy_factory(name="sized")
    state.record_run("sized", **run)
    r = share.build("sized", state.load_config(), note="the $100 account was #9XYV")["report"]
    assert "length: 100" in r and "100.4%" in r and "100 trades" in r
    assert "#9XYV" not in r and "$100" not in r


def test_a_private_connection_name_is_redacted_only_as_a_whole_word():
    secrets = ["my-main-acct"]
    out = share.redact("ran on my-main-acct today; MY-MAIN-ACCT again", secrets)
    assert "my-main-acct" not in out.lower()
    assert out.count("<redacted>") == 2
    # not inside a longer word
    assert share.redact("see my-main-acctx and xmy-main-acct", secrets) == \
        "see my-main-acctx and xmy-main-acct"
    # a short non-venue name does not eat the middle of other words either
    assert share.redact("alpha alphabet", ["alpha"]) == "<redacted> alphabet"


def test_a_numeric_account_id_is_redacted_alone_but_not_inside_other_numbers():
    # an id field keeps its number as a literal; the size field next to it does not
    _plant_named_connections(
        main={"kind": "fortell", "exchange": "fortell", "account_id": "48213",
              "capital_usd": 100.0},
        side={"kind": "fortell", "exchange": "fortell", "account_id": "#77120"},
    )
    secrets = share._secrets_from_env(state.load_config())
    assert "48213" in secrets
    assert "#77120" in secrets and "77120" in secrets   # a one-piece id, with or without its mark
    assert "100.0" not in secrets and "100" not in secrets
    out = share.redact("account 48213, then (48213). id=48213 and acct_48213 77120", secrets)
    assert "48213" not in out and "77120" not in out
    assert out.count("<redacted>") == 5
    # never a piece of a longer number, a decimal or a percentage
    untouched = "dd 148213, r 48213.4%, f 0.48213, n 482130, s 1,48213, 1003, 100.4%"
    assert share.redact(untouched, secrets) == untouched


def test_underscores_and_hyphens_separate_a_short_secret():
    secrets = ["acct"]
    for text in ("acct_main", "main_acct", "main-acct", "acct"):
        assert "acct" not in share.redact(text, secrets), text
    # but it is still not found inside a longer word
    assert share.redact("account acctx xacct", secrets) == "account acctx xacct"


def _fake_id(n=10):
    """An 8+ character letters-and-digits id, built at run time (no id literal in source)."""
    import random
    import string
    rng = random.Random(99)
    body = "".join(rng.choice(string.ascii_uppercase + string.digits) for _ in range(n - 2))
    return "Q" + body + "7"


def test_a_long_letters_and_digits_id_is_redacted_even_inside_another_token():
    ident = _fake_id()
    _plant_named_connections(acct={"kind": "fortell", "exchange": "fortell",
                                   "account_id": ident})
    secrets = share._secrets_from_env(state.load_config())
    for text in (f"x{ident}y", f"sub_{ident.lower()}_2", f"{ident}"):
        out = share.redact(text, secrets)
        assert ident.lower() not in out.lower(), text
        assert "<redacted>" in out


def test_euro_and_pound_amounts_are_redacted_like_dollars():
    out = share.redact("sizes €2,500.00, £1,000 and $50; return 100.4%", [])
    assert "2,500" not in out and "1,000" not in out and "50;" not in out
    assert "€<redacted>" in out and "£<redacted>" in out and "$<redacted>" in out
    assert "return 100.4%" in out   # a bare percentage is not money


def test_issue_url_is_well_formed_and_percent_encoded(strategy_factory):
    _strategy_with_run(strategy_factory)
    res = share.build("mean-revert-btc", state.load_config(), symbol="BTCUSDT")
    url = res["url"]
    assert url.startswith("https://github.com/FortellFi/opentradingagents/issues/new?")
    # nothing raw that would break a URL
    assert " " not in url and "\n" not in url
    assert "%20" in url  # a space WAS encoded, not dropped
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert q["labels"] == ["strategy-result"]
    assert q["body"][0] == res["report"]  # decodes back to the exact report
    assert q["title"][0] == res["title"]


def test_a_very_long_report_truncates_the_url_but_not_the_report(strategy_factory):
    _strategy_with_run(strategy_factory)
    long_note = "why it failed. " * 2000
    res = share.build("mean-revert-btc", state.load_config(), symbol="BTCUSDT", note=long_note)
    assert res["url_truncated"] is True
    assert len(res["url"]) <= share.MAX_URL + 200
    import urllib.parse as _u
    body = _u.parse_qs(_u.urlparse(res["url"]).query)["body"][0]
    assert "report truncated" in body
    # the printed report still has the whole note
    assert res["report"].count("why it failed.") >= 2000


def test_built_from_validation_warns_on_unknown_slugs_but_does_not_error(strategy_factory):
    s = strategy_factory(name="bf-strategy",
                         extra_front="built_from: [1-2-3-reversal, not-a-real-slug-xyz]\n")
    assert s.built_from == ["1-2-3-reversal", "not-a-real-slug-xyz"]
    assert any("not-a-real-slug-xyz" in w for w in s.warnings)
    assert all("1-2-3-reversal" not in w for w in s.warnings)  # the real one is not flagged


def test_built_from_must_be_a_list(strategy_factory):
    with pytest.raises(spec.SpecError, match="built_from"):
        strategy_factory(name="bf-bad", extra_front="built_from: vwap\n")


def test_never_ask_preference_is_respected():
    k1 = share.share_key("s", "BTCUSDT", 2, False)
    k2 = share.share_key("s", "ETHUSDT", None, True)
    assert state.should_offer_share(k1) is True
    state.remember_share_decline(k1)
    assert state.should_offer_share(k1) is False  # that result is remembered
    assert state.should_offer_share(k2) is True   # a different result still offers
    state.set_never_ask(True)
    assert state.should_offer_share(k2) is False  # off everywhere


def test_issue_template_yaml_is_sane():
    # A GitHub issue form needs a real YAML parser. dashboard.miniyaml is for strategy
    # metadata and cannot read one, so without PyYAML this check is skipped, not faked.
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load(TEMPLATE.read_text())
    assert doc["name"] == "Strategy result"
    assert "strategy-result" in doc["labels"]
    ids = {b.get("id") for b in doc["body"] if isinstance(b, dict)}
    # the same fields the report carries, so a hand report matches a generated one
    for field in ("result", "stage", "built_from", "market", "settings", "period",
                  "costs", "performance", "recent", "tried", "why", "version"):
        assert field in ids, f"issue form is missing the {field!r} field"
