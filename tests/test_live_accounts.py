"""The cached, rate-limited live-account reader (dashboard/live_accounts.py).

All offline: a fake adapter that counts its calls and never touches the network, so the
interval, the error handling and the shape of the state payload are checked without a venue.
"""
from dashboard import state
from dashboard.live_accounts import LiveAccountReader


class FakeAdapter:
    def __init__(self):
        self.balance_calls = 0
        self.loss_room_calls = 0
        self.summary_calls = 0
        self.balance_value = 96.01
        self.loss_room_value = 2.01
        self.summary_value = None       # None -> reader falls back to balance()/loss_room()
        self.raise_balance = False
        self.raise_summary = False

    def account_summary(self, symbol=None):
        self.summary_calls += 1
        if self.raise_summary:
            raise RuntimeError("summary unavailable")
        return self.summary_value

    def balance(self, symbol):
        self.balance_calls += 1
        if self.raise_balance:
            raise RuntimeError("429 rate limited")
        return self.balance_value

    def loss_room(self):
        self.loss_room_calls += 1
        return self.loss_room_value


class FakeTrader:
    def __init__(self, adapter, names=("acct",)):
        self._adapter = adapter
        self._names = list(names)

    def connections(self):
        return {n: {} for n in self._names}

    def adapter(self, name):
        if name not in self._names:
            raise KeyError(name)
        return self._adapter


def _reader(adapter, names=("acct",), interval=60.0):
    clock = [1000.0]
    r = LiveAccountReader(FakeTrader(adapter, names), interval=interval, now=lambda: clock[0])
    return r, clock


def test_reads_respect_the_interval():
    ad = FakeAdapter()
    r, clock = _reader(ad)
    r.refresh_due()
    assert ad.balance_calls == 1              # one burst
    r.refresh_due()
    assert ad.balance_calls == 1              # still fresh: no second read
    clock[0] += 59
    r.refresh_due()
    assert ad.balance_calls == 1              # 59s < 60s: still no read
    clock[0] += 2
    r.refresh_due()
    assert ad.balance_calls == 2              # past the interval: read again


def test_an_error_is_cached_and_not_retried_in_a_loop():
    ad = FakeAdapter()
    ad.raise_balance = True
    r, clock = _reader(ad)
    r.refresh_due()
    entry = r.public_snapshot()["acct"]
    assert entry["balance"] is None
    assert entry["error"] and "429" in entry["error"]
    assert isinstance(entry["as_of"], int)
    r.refresh_due()
    r.refresh_due()
    assert ad.balance_calls == 1              # the failing venue is not hammered
    clock[0] += 61
    r.refresh_due()
    assert ad.balance_calls == 2              # but it IS retried once the interval is up


def test_state_payload_carries_the_fields():
    ad = FakeAdapter()
    r, _ = _reader(ad)
    r.refresh_due()
    entry = r.public_snapshot()["acct"]
    assert set(entry) >= {"balance", "loss_room", "as_of", "error"}
    assert entry["balance"] == 96.01
    assert entry["loss_room"] == 2.01
    assert entry["error"] is None


def test_account_summary_is_one_burst_and_is_sanitized():
    ad = FakeAdapter()
    ad.summary_value = {"equity_usd": 96.01, "loss_room_usd": 2.01, "capital_usd": 100,
                        "label": "Evaluation", "account_id": "9XYV", "api_key": "secret"}
    r, _ = _reader(ad)
    r.refresh_due()
    entry = r.public_snapshot()["acct"]
    # the summary already carried balance and loss room, so no extra per-field calls
    assert ad.summary_calls == 1 and ad.balance_calls == 0 and ad.loss_room_calls == 0
    assert entry["balance"] == 96.01 and entry["loss_room"] == 2.01
    # keys and account identifiers never reach the page
    assert "account_id" not in entry["summary"]
    assert "api_key" not in entry["summary"]
    assert entry["summary"]["capital_usd"] == 100


def test_a_venue_with_no_loss_room_reports_none_without_an_extra_call():
    ad = FakeAdapter()
    ad.summary_value = {"equity_usd": 500.0, "loss_room_usd": None}
    r, _ = _reader(ad)
    r.refresh_due()
    entry = r.public_snapshot()["acct"]
    assert entry["balance"] == 500.0
    assert entry["loss_room"] is None
    assert ad.loss_room_calls == 0            # the summary settled it; no second line hit


def test_a_removed_connection_drops_out_of_the_cache():
    ad = FakeAdapter()
    trader = FakeTrader(ad, names=("acct",))
    r = LiveAccountReader(trader, interval=60.0, now=lambda: 1000.0)
    r.refresh_due()
    assert "acct" in r.public_snapshot()
    trader._names = []                        # the user removed the connection
    r.refresh_due()
    assert r.public_snapshot() == {}


def test_a_missing_adapter_is_an_error_not_a_crash():
    # connection listed but adapter() raises (keys gone): shown as an error, not a traceback
    class BrokenTrader(FakeTrader):
        def adapter(self, name):
            raise RuntimeError("the keys are missing from the keychain; reconnect it")

    r = LiveAccountReader(BrokenTrader(FakeAdapter()), interval=60.0, now=lambda: 1000.0)
    r.refresh_due()
    entry = r.public_snapshot()["acct"]
    assert entry["balance"] is None and entry["error"] and "keychain" in entry["error"]


def test_the_dashboard_state_exposes_live_accounts():
    from dashboard import dashboard
    live = dashboard.Live(state.load_config())
    ad = FakeAdapter()
    live.accounts = LiveAccountReader(FakeTrader(ad), now=lambda: 1000.0)
    live.accounts.refresh_due()
    la = live.snapshot()["trading"]["live_accounts"]
    assert la["acct"]["balance"] == 96.01
    assert la["acct"]["loss_room"] == 2.01
    assert la["acct"]["error"] is None
