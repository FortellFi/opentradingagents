"""The onboarding interview: one definition, answered from the chat or the dashboard."""
import pytest

from dashboard import state


def test_there_are_seven_steps_and_the_goal_is_first(strat_home):
    o = state.onboarding()
    # The goal was added as the first question, so the six money/profile questions moved to
    # steps 2..7. One question per step. Step 7 is the floor alone (the "starting capital"
    # question was removed long ago because nothing read account.starting_equity_usd).
    assert o["steps"] == 7
    assert len(o["questions"]) == 7
    assert [q["key"] for q in o["questions"] if q["step"] == 1] == ["goal"]
    assert [q["key"] for q in o["questions"] if q["step"] == 7] == ["max_total_loss_usd"]


def test_only_the_goal_is_asked_until_a_kind_is_chosen(strat_home):
    """The goal decides which other questions apply, so before it is answered it is the only
    thing missing. A beginner is never faced with six questions they have no context for."""
    o = state.onboarding()
    assert o["onboarded"] is False
    assert o["missing"] == ["goal"]


@pytest.mark.no_per_trade_choice
def test_the_goal_kind_shapes_which_questions_apply(strat_home):
    """The goal kind still shapes which questions APPLY (what the profile page shows), even though
    only the goal blocks setup now. learn and test apply no venue or money; trade applies them all."""
    state.answer("goal", {"kind": "learn", "text": "show me how it works"})
    applies = {q["key"]: q["applies"] for q in state.onboarding()["questions"]}
    assert applies["experience"] and applies["trader_type"] and applies["rules"]
    assert not applies["venues"] and not applies["risk_per_trade_usd"] and not applies["max_total_loss_usd"]
    state.answer("goal", {"kind": "trade", "text": "grow my account"})
    applies = {q["key"]: q["applies"] for q in state.onboarding()["questions"]}
    assert all(applies[k] for k in ("experience", "trader_type", "venues", "rules",
                                    "risk_per_trade_usd", "max_total_loss_usd"))
    # the moved questions no longer block setup: the goal alone finishes onboarding
    assert state.onboarding()["missing"] == []


def test_only_the_goal_blocks_setup_but_the_rest_still_apply(strat_home):
    """The short start: experience, trader type, pass rules, the venue and the two money
    questions moved out of what blocks setup, so a trade goal finishes on the goal alone -- but each
    still comes back applying for its goal, so Settings and the profile page still show it."""
    state.answer("goal", {"kind": "trade", "text": "grow it"})
    o = state.onboarding()
    assert o["missing"] == [] and o["onboarded"] is True
    applies = {q["key"]: q["applies"] for q in o["questions"]}
    for k in ("experience", "trader_type", "venues", "rules", "risk_per_trade_usd", "max_total_loss_usd"):
        assert applies[k] is True, k


def test_the_moved_questions_are_still_answerable_with_the_same_effect(strat_home):
    """Moving a question out of setup must not change where its answer lands or what it does."""
    state.answer("goal", {"kind": "trade", "text": "grow it"})
    state.answer("experience", "pro")
    state.answer("trader_type", "swing")
    state.answer("venues", ["fortell"])
    state.answer("rules", {"sharpe_min": 1.4})
    state.answer("risk_per_trade_usd", 25)
    state.answer("max_total_loss_usd", 300, from_dashboard=True)
    p = state.profile()
    assert p["experience"] == "pro" and p["trader_type"] == "swing" and p["venues"] == ["fortell"]
    cfg = state.load_config()
    assert cfg["rules"]["sharpe_min"] == 1.4
    assert cfg["limits"]["max_risk_per_trade_usd"] == 25.0
    assert cfg["limits"]["max_total_loss_usd"] == 300.0


def test_a_goal_is_free_text_plus_a_kind_and_the_text_is_kept_as_data(strat_home):
    state.answer("goal", {"kind": "trade", "text": "  pass my <eval> account  "})
    p = state.profile()
    assert p["goal_kind"] == "trade"
    assert p["goal"] == "pass my <eval> account"            # trimmed; the markup is kept verbatim as data
    o = state.onboarding()
    assert o["answers"]["goal"] == {"text": "pass my <eval> account", "kind": "trade"}


def test_a_goal_longer_than_the_cap_is_trimmed(strat_home):
    state.answer("goal", {"kind": "learn", "text": "x" * 5000})
    assert len(state.profile()["goal"]) == state.GOAL_MAX_LEN


def test_a_bad_goal_kind_is_refused(strat_home):
    with pytest.raises(ValueError, match="goal_kind must be one of"):
        state.answer("goal", {"kind": "gamble", "text": "to the moon"})
    assert state.profile().get("goal_kind") is None


def test_an_answer_lands_where_it_belongs_without_the_caller_knowing(strat_home):
    """The chat and the page both just hand over an answer. Which store it goes to is this
    module's business, which is what keeps the two from drifting."""
    state.answer("experience", "some")
    assert state.profile()["experience"] == "some"
    state.answer("risk_per_trade_usd", 25)
    assert state.load_config()["limits"]["max_risk_per_trade_usd"] == 25.0
    state.answer("rules", {"sharpe_min": 1.4, "trades_min": 40})
    cfg = state.load_config()["rules"]
    assert cfg["sharpe_min"] == 1.4 and cfg["trades_min"] == 40
    assert cfg["max_drawdown_pct"] == 15.0          # untouched rules keep their value


def test_answering_everything_finishes_onboarding(strat_home):
    for k, v in (("goal", {"kind": "trade", "text": "grow it"}),
                 ("experience", "pro"), ("trader_type", "swing"), ("venues", ["fortell"]),
                 ("rules", {"sharpe_min": 1.1}), ("risk_per_trade_usd", 10),
                 ("max_total_loss_usd", 50)):
        state.answer(k, v, from_dashboard=True)   # from_dashboard lets the first floor through
    o = state.onboarding()
    assert o["missing"] == []
    assert o["onboarded"] is True
    assert o["answers"]["venues"] == ["fortell"]


def test_a_learn_goal_finishes_without_the_money_questions(strat_home):
    """learn is set up once it can build something to watch: no venue, no risk, no floor."""
    for k, v in (("goal", {"kind": "learn", "text": "just curious"}),
                 ("experience", "none"), ("trader_type", "agent"), ("rules", {"sharpe_min": 1.0})):
        state.answer(k, v)
    o = state.onboarding()
    assert o["missing"] == [] and o["onboarded"] is True
    # the money questions still come back, flagged as not applying, so the page can say
    # "asked when you trade" rather than nag
    applies = {q["key"]: q["applies"] for q in o["questions"]}
    assert applies["max_total_loss_usd"] is False and applies["risk_per_trade_usd"] is False
    assert applies["rules"] is True


def test_the_floor_is_optional_in_setup_but_still_settable(strat_home):
    """The floor moved out of what blocks setup (it is confirmed when you connect), but it is still
    offered on screen one and still writes the real limit. It is never defaulted: live is gated on it
    at the connect door, the go-live door and at order time, not by onboarding."""
    state.answer("goal", {"kind": "trade", "text": "trade it"})
    assert "max_total_loss_usd" not in state.onboarding()["missing"]
    assert state.onboarding()["onboarded"] is True       # the goal alone finishes setup now
    state.answer("max_total_loss_usd", 200, from_dashboard=True)
    assert state.load_config()["limits"]["max_total_loss_usd"] == 200.0


@pytest.mark.no_per_trade_choice
def test_choosing_the_shipped_number_still_counts_as_choosing(strat_home):
    """Whether a question has been answered is recorded, not guessed from the value. Someone
    who wants exactly the default must not be asked again forever."""
    state.answer("goal", {"kind": "trade", "text": "trade it"})
    default = state.DEFAULT_CONFIG["limits"]["max_risk_per_trade_usd"]
    assert state.per_trade_chosen() is False
    # a CLI/chat tighten writes the number but is not the user's choice, so it does not unlock live
    state.answer("risk_per_trade_usd", default)
    assert state.per_trade_chosen() is False
    # the same answer from the dashboard page is the choice, and it unlocks live
    state.answer("risk_per_trade_usd", default, from_dashboard=True)
    o = state.onboarding()
    assert o["answers"]["risk_per_trade_usd"] == default
    assert state.per_trade_chosen() is True


@pytest.mark.no_per_trade_choice
def test_a_tighten_records_the_answer_and_the_flag_in_one_write(strat_home):
    """The answer and the live-gate flag go down together, so no step ever leaves 'answered' holding
    the key without the flag (which per_trade_chosen would read as an old answer and unlock live on a
    tighten). A first answer from the CLI stores the flag explicitly False, not absent."""
    state.answer("goal", {"kind": "trade", "text": "grow"})
    state.answer("risk_per_trade_usd", 20)                 # CLI/chat tighten (from_dashboard False)
    p = state.read_json("profile.json", {})
    assert "risk_per_trade_usd" in p["answered"]           # the answer is recorded
    assert p["per_trade_chosen"] is False                  # and the flag is stored explicitly, not missing
    assert state.per_trade_chosen() is False               # so the tighten does not unlock live


@pytest.mark.no_per_trade_choice
def test_other_profile_writes_do_not_drop_the_per_trade_flag(strat_home):
    """Each profile writer takes one lock across processes, so interleaved writes keep both the
    answer/flag and the other fields; neither is lost to a stale copy."""
    state.mark_per_trade_chosen()                          # page choice: flag True, answer recorded
    state.set_profile(notes="prefers slow strategies")     # another writer
    state.answer("goal", {"kind": "trade", "text": "g"})   # another writer, marks 'goal' answered
    p = state.read_json("profile.json", {})
    assert p["per_trade_chosen"] is True and "risk_per_trade_usd" in p["answered"]
    assert p.get("notes") == "prefers slow strategies" and "goal" in p["answered"]
    assert state.per_trade_chosen() is True


@pytest.mark.parametrize("key,value,err", [
    ("experience", "expert", "must be one of"),
    ("trader_type", "hodler", "must be one of"),
    # venues is a soft "where would you like to trade" preference, not a money control, but it must
    # still be a venue the app really knows (the display tiles, every id behind /api/exchanges, or
    # "later"), so a slug the app does not know is refused.
    ("venues", ["binance", "madeupvenue"], "is not a venue the app knows"),
    ("venues", [], "must be a list"),
    ("risk_per_trade_usd", "lots", "must be an amount"),
    ("risk_per_trade_usd", -5, "more than zero"),
    ("max_total_loss_usd", 0, "more than zero"),
    ("rules", {"make_me_rich": 2}, "unknown rule"),
    ("rules", "tight", "must be given as a mapping"),
    ("favourite_colour", "blue", "unknown onboarding question"),
])
def test_bad_answers_are_refused(strat_home, key, value, err):
    with pytest.raises(ValueError, match=err):
        state.answer(key, value)


@pytest.mark.parametrize("picked", [["bybit"], ["okx"], ["later"], ["binance", "fortell"]])
def test_known_venues_are_accepted(strat_home, picked):
    """The onboarding venue screen offers the display tiles plus every venue the app can connect.
    Each of those is a valid soft preference; "later" is a real "decide later" answer."""
    state.answer("venues", picked)
    assert state.onboarding()["answers"]["venues"] == [v.lower() for v in picked]


def test_several_venues_can_be_chosen(strat_home):
    state.answer("venues", "binance,fortell")       # as the CLI passes it
    assert state.profile()["venues"] == ["binance", "fortell"]


def test_the_questions_say_which_ones_the_chat_fills_in(strat_home):
    """The page shows those pre-filled for confirmation rather than asking again."""
    from_chat = [q["key"] for q in state.onboarding()["questions"] if q["from_chat"]]
    assert from_chat == ["goal", "experience", "trader_type"]


def test_every_question_is_asked_in_plain_words(strat_home):
    for q in state.onboarding()["questions"]:
        assert q["ask"].endswith("?"), q["key"]
        assert q["why"], q["key"]
        assert "sharpe" not in q["ask"].lower(), q["key"]


# ----------------------------------------------------------------- the two places

@pytest.mark.no_per_trade_choice
def test_the_chat_and_the_page_answer_the_same_interview(api):
    """Answered in one, visible in the other. That is the whole requirement: a user who
    starts in the chat and opens the dashboard sees their own answers, not a blank form."""
    state.answer("goal", {"kind": "trade", "text": "grow it"})   # a trade goal asks everything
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
    assert out["missing"] == []          # only the goal blocks setup now, and it is answered


def test_the_page_gets_the_questions_not_just_the_answers(api):
    """It renders the six steps from these, so the wording cannot differ between the two."""
    _, out = api("/api/profile")
    keys = [q["key"] for q in out["questions"]]
    assert keys[0] == "goal" and keys[1] == "experience" and out["steps"] == 7
    goal = out["questions"][0]
    assert [k[0] for k in goal["kinds"]] == ["learn", "test", "trade"]
    exp = out["questions"][1]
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
    # the gate opens the three screens and keys on the goal being set (onboarded), not a list of
    # missing questions -- the goal is now the only blocking question.
    assert "openFirstRun" in js and "shouldOpenFirstRun" in js and "onboarded" in js


# ---- who the first-run screen is for ------------------------------------------------------
@pytest.mark.no_per_trade_choice
def test_a_truly_new_user_is_not_returning(strat_home):
    assert state.onboarding()["returning"] is False
    # and stays new while they answer, goal first, so a reload half way still shows the screen
    state.answer("goal", {"kind": "trade", "text": "grow it"})
    state.answer("experience", "some")
    assert state.onboarding()["returning"] is False


def test_a_profile_made_before_the_goal_question_is_already_onboarded(strat_home):
    state.write_json("profile.json", {"experience": "pro", "answered": ["experience"], "onboarded_at": 1})
    o = state.onboarding()
    assert o["returning"] is True and "goal" in o["missing"]
    # setting a goal later does not turn them back into a new user
    state.answer("goal", {"kind": "trade", "text": "grow it"})
    assert state.onboarding()["returning"] is True


def test_any_deployment_is_already_onboarded(strat_home):
    state.write_json("deployments.json", [{"strategy": "sample-trend", "symbol": "ZEPHUSDT",
                                           "mode": "paper", "since": 1}])
    assert state.onboarding()["returning"] is True


def test_a_connection_with_strategies_is_already_onboarded(strat_home):
    state.write_json("connections.json", {"demo-exchange": {"kind": "fake"}})
    state.write_json("deployments.json", [{"strategy": "sample-trend", "symbol": "ZEPHUSDT", "mode": "live",
                                           "venue": "demo-exchange", "approval": "ask", "since": 1}])
    assert state.onboarding()["returning"] is True
