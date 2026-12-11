"""The onboarding interview: one definition, answered from the chat or the dashboard."""
import pytest

from dashboard import state


def test_there_are_six_steps(strat_home):
    o = state.onboarding()
    assert o["steps"] == 6
    # seven answers across six steps: capital and the floor are asked together, because
    # "how much have you got" and "when do we stop" are one conversation
    assert len(o["questions"]) == 7
    assert [q["key"] for q in o["questions"] if q["step"] == 6] == ["capital", "max_total_loss_usd"]


def test_nothing_is_answered_to_begin_with(strat_home):
    o = state.onboarding()
    assert o["onboarded"] is False
    assert o["missing"] == ["experience", "trader_type", "venues", "rules",
                            "risk_per_trade_usd", "capital", "max_total_loss_usd"]


def test_an_answer_lands_where_it_belongs_without_the_caller_knowing(strat_home):
    """The chat and the page both just hand over an answer. Which store it goes to is this
    module's business, which is what keeps the two from drifting."""
    state.answer("experience", "some")
    assert state.profile()["experience"] == "some"
    state.answer("risk_per_trade_usd", 25)
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 25.0
    state.answer("capital", 1000)
    assert state.load_config()["account"]["starting_equity_usd"] == 1000.0
    state.answer("rules", {"sharpe_min": 1.4, "trades_min": 40})
    cfg = state.load_config()["rules"]
    assert cfg["sharpe_min"] == 1.4 and cfg["trades_min"] == 40
    assert cfg["max_drawdown_pct"] == 15.0          # untouched rules keep their value


def test_answering_everything_finishes_onboarding(strat_home):
    for k, v in (("experience", "pro"), ("trader_type", "swing"), ("venues", ["fortell"]),
                 ("rules", {"sharpe_min": 1.1}), ("risk_per_trade_usd", 10),
                 ("capital", 500), ("max_total_loss_usd", 50)):
        state.answer(k, v)
    o = state.onboarding()
    assert o["missing"] == []
    assert o["onboarded"] is True
    assert o["answers"]["venues"] == ["fortell"]


def test_the_floor_is_part_of_the_interview(strat_home):
    """It is the only value that blocks trading, and the mock never asked for it. Onboarding
    has to end with the user able to actually trade."""
    assert "max_total_loss_usd" in state.onboarding()["missing"]
    state.answer("max_total_loss_usd", 200)
    assert state.load_config()["limits"]["max_total_loss_usd"] == 200.0
    assert "max_total_loss_usd" not in state.onboarding()["missing"]


def test_choosing_the_shipped_number_still_counts_as_choosing(strat_home):
    """Whether a question has been answered is recorded, not guessed from the value. Someone
    who wants exactly the default must not be asked again forever."""
    default = state.DEFAULT_CONFIG["account"]["starting_equity_usd"]
    assert "capital" in state.onboarding()["missing"]
    state.answer("capital", default)
    o = state.onboarding()
    assert "capital" not in o["missing"]
    assert o["answers"]["capital"] == default


@pytest.mark.parametrize("key,value,err", [
    ("experience", "expert", "must be one of"),
    ("trader_type", "hodler", "must be one of"),
    ("venues", ["binance", "robinhood"], "unknown robinhood"),
    ("venues", [], "must be a list"),
    ("risk_per_trade_usd", "lots", "must be an amount"),
    ("risk_per_trade_usd", -5, "more than zero"),
    ("capital", 0, "more than zero"),
    ("rules", {"make_me_rich": 2}, "unknown rule"),
    ("rules", "tight", "must be given as a mapping"),
    ("favourite_colour", "blue", "unknown onboarding question"),
])
def test_bad_answers_are_refused(strat_home, key, value, err):
    with pytest.raises(ValueError, match=err):
        state.answer(key, value)


def test_several_venues_can_be_chosen(strat_home):
    state.answer("venues", "binance,fortell")       # as the CLI passes it
    assert state.profile()["venues"] == ["binance", "fortell"]


def test_the_questions_say_which_ones_the_chat_fills_in(strat_home):
    """The page shows those pre-filled for confirmation rather than asking again."""
    from_chat = [q["key"] for q in state.onboarding()["questions"] if q["from_chat"]]
    assert from_chat == ["experience", "trader_type", "capital"]


def test_every_question_is_asked_in_plain_words(strat_home):
    for q in state.onboarding()["questions"]:
        assert q["ask"].endswith("?"), q["key"]
        assert q["why"], q["key"]
        assert "sharpe" not in q["ask"].lower(), q["key"]


# ----------------------------------------------------------------- the two places

def test_the_chat_and_the_page_answer_the_same_interview(api):
    """Answered in one, visible in the other. That is the whole requirement: a user who
    starts in the chat and opens the dashboard sees their own answers, not a blank form."""
    state.answer("experience", "none")                      # as the chat would
    status, out = api("/api/profile")
    assert status == 200
    assert out["answers"]["experience"] == "none"
    assert "experience" not in out["missing"]

    status, out = api("/api/profile", {"answers": {"trader_type": "day",
                                                   "max_total_loss_usd": 150}})   # as the page would
    assert status == 200
    assert state.profile()["trader_type"] == "day"          # visible to the chat
    assert state.load_config()["limits"]["max_total_loss_usd"] == 150.0
    assert out["missing"] == ["venues", "rules", "risk_per_trade_usd", "capital"]


def test_the_page_gets_the_questions_not_just_the_answers(api):
    """It renders the six steps from these, so the wording cannot differ between the two."""
    _, out = api("/api/profile")
    keys = [q["key"] for q in out["questions"]]
    assert keys[0] == "experience" and out["steps"] == 6
    exp = out["questions"][0]
    assert [o[0] for o in exp["options"]] == ["none", "some", "pro"]


def test_a_bad_answer_from_the_page_is_refused_and_changes_nothing(api):
    status, out = api("/api/profile", {"answers": {"experience": "expert"}})
    assert status == 400 and "must be one of" in out["error"]
    assert state.profile().get("experience") is None


def test_the_first_run_screen_is_served_and_owns_no_class_the_page_already_uses():
    """The first-run gate is markup in the page and one module beside it.

    The class check is not fussiness: this screen's card has a footer, and the first
    `.foot` in the document is the page's legal disclaimer, which another module reads
    by that selector. Two of them and the disclaimer silently moves into this card."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "dashboard"
    page = (root / "dashboard.html").read_text()
    assert 'id="firstrun"' in page and 'id="frCard"' in page
    assert page.count('class="foot"') == 1
    js = (root / "static" / "onboard.js").read_text()
    assert "openFirstRun" in js and "missing" in js
