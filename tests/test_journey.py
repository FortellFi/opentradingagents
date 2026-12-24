"""The optional post-Live journey hook: generic in the core, read in the cached account burst.

The core knows nothing about any venue's extra steps. It validates and caps what an adapter
hands back, and a bad or raising adapter hides only the extra steps. No real venue is named
here; a later change implements it for one.
"""
from dashboard import adapters, live_accounts
from dashboard.adapters import fake


# ---------------------------------------------------------------- sanitize_journey
def test_none_is_the_default_and_a_non_list_is_dropped():
    assert adapters.sanitize_journey(None) is None
    assert adapters.sanitize_journey("nope") is None
    assert adapters.sanitize_journey({"name": "x"}) is None


def test_a_valid_journey_is_kept_capped_and_cleaned():
    out = adapters.sanitize_journey([
        {"id": "pass", "name": "Pass the evaluation", "state": "now", "says": "x" * 500},
        {"name": "Claim it", "state": "weird"},     # unknown state -> next
        {"name": ""},                               # no name -> dropped
        {"not": "a step"},                          # not usable -> dropped
    ])
    assert [s["id"] for s in out] == ["pass", "claim-it"]
    assert out[0]["state"] == "now" and len(out[0]["says"]) <= 160
    assert out[1]["state"] == "next"


def test_too_many_steps_are_capped():
    many = [{"name": f"step {i}", "state": "next"} for i in range(50)]
    assert len(adapters.sanitize_journey(many)) <= 8


def test_control_characters_cannot_ride_into_the_page():
    out = adapters.sanitize_journey([{"name": "line\none\ttwo", "state": "done"}])
    assert "\n" not in out[0]["name"] and "\t" not in out[0]["name"]


# ---------------------------------------------------------------- the base and fake adapters
def test_the_base_adapter_has_no_journey():
    assert adapters.BaseAdapter.journey(object.__new__(adapters.BaseAdapter)) is None


def test_the_fake_adapter_can_return_a_test_journey():
    fake.reset()
    a = fake.FakeAdapter({"kind": "fake"}, {})
    assert a.journey() is None
    fake.BOOK["journey"] = [{"name": "Pass it", "state": "now"}]
    assert adapters.sanitize_journey(a.journey())[0]["name"] == "Pass it"


# ---------------------------------------------------------------- the reader never breaks
class _Trader:
    def __init__(self, ad):
        self._ad = ad

    def connections(self):
        return {"demo": {"kind": "fake"}}

    def adapter(self, name):
        return self._ad


def _read(ad):
    r = live_accounts.LiveAccountReader(_Trader(ad))
    r.refresh_due()
    return r.public_snapshot()["demo"]


def test_a_valid_journey_reaches_the_snapshot():
    fake.reset(balance=100.0)
    fake.BOOK["journey"] = [{"name": "Pass it", "state": "now", "says": "halfway there"}]
    entry = _read(fake.FakeAdapter({"kind": "fake"}, {}))
    assert entry["journey"][0]["name"] == "Pass it"
    assert entry["balance"] == 100.0


def test_no_journey_is_simply_none_in_the_snapshot():
    fake.reset(balance=100.0)
    entry = _read(fake.FakeAdapter({"kind": "fake"}, {}))
    assert entry["journey"] is None


def test_a_raising_journey_hides_the_steps_and_nothing_else():
    fake.reset(balance=100.0)
    fake.BOOK["journey"] = "boom"      # the fake raises
    entry = _read(fake.FakeAdapter({"kind": "fake"}, {}))
    assert entry["journey"] is None
    assert entry["balance"] == 100.0 and entry["error"] is None    # the balance still read fine


# ---------------------------------------------------------------- goal chips on a catalog entry
def test_goal_chips_are_validated_and_capped():
    out = adapters.sanitize_goals([
        {"label": "Pass it", "example": "Trade my evaluation and pass it", "kind": "trade"},
        {"label": "x", "example": ""},                 # no example -> dropped
        {"label": "Bad kind", "example": "do a thing", "kind": "gamble"},  # kind dropped
    ])
    assert out[0]["kind"] == "trade"
    assert out[1]["label"] == "Bad kind" and out[1]["kind"] is None
    assert adapters.sanitize_goals("nope") is None
