"""Each strategy can name its own candle source, including one the user wrote."""
import pytest

from dashboard import dashboard, data, state

LOCAL = '''
def candles(symbol, timeframe, bars):
    return [[1_700_000_000 + i * 3600, 10, 11, 9, 10.5, 1] for i in range(bars)]

def forming(symbol, timeframe):
    return {"ts": 1_700_100_000_000, "open": 10, "high": 12, "low": 9, "close": 11.5, "volume": 1}
'''


@pytest.fixture
def local_source(strat_home):
    (strat_home / "data").mkdir(parents=True, exist_ok=True)
    (strat_home / "data" / "mysource.py").write_text(LOCAL)
    return "mysource"


def test_a_user_written_source_is_listed_and_loads(local_source):
    assert local_source in data.sources()
    candles = data.load(local_source, "ANY", "1h", 5, closed_only=False)
    assert len(candles) == 5 and candles[0]["close"] == 10.5
    assert candles[0]["ts"] == 1_700_000_000_000          # seconds are converted to ms
    assert data.forming(local_source, "ANY", "1h")["close"] == 11.5


def test_unknown_source_names_the_ones_that_exist():
    with pytest.raises(ValueError, match="binance"):
        data.load("nope", "BTCUSDT", "1h", 10)


def test_strategy_data_wins_over_the_config_default(strategy_factory, local_source):
    s = strategy_factory(name="own-source", extra_front=f"data: {local_source}\n")
    assert s.data == local_source
    assert dashboard.strategy_source(s, state.load_config()) == local_source


def test_config_default_is_used_when_the_strategy_says_nothing(strategy_factory):
    s = strategy_factory(name="no-source")
    assert s.data is None
    assert dashboard.strategy_source(s, state.load_config()) == "binance"


def test_a_source_without_a_stream_is_polled_not_streamed(strategy_factory, local_source, monkeypatch):
    s = strategy_factory(name="polled", extra_front=f"data: {local_source}\n")
    monkeypatch.setattr(dashboard.spec, "get", lambda name: s)
    state.write_json(dashboard.ACTIVE, [{"strategy": "polled", "symbol": "TESTUSDT", "activated_at": 0}])
    live = dashboard.Live(state.load_config())
    live.sync_active()
    assert live._streams_key == ""                                  # nothing to stream
    assert (local_source, "TESTUSDT", "1h") in live._poll           # polled instead
    assert live.candles[(local_source, "TESTUSDT", "1h")]           # history was fetched


def _connect(strat_home, name, conn):
    state.write_json("connections.json", {name: conn})


def test_trading_on_a_venue_switches_the_data_to_that_venue(strategy_factory, strat_home):
    """A stop is an absolute price: the venue that has to fill it supplies the candles."""
    s = strategy_factory(name="venue-data")                      # no data: of its own
    cfg = state.load_config()
    _connect(strat_home, "fortell", {"kind": "fortell", "leverage": 1})
    entry = {"strategy": "venue-data", "symbol": "BTCUSDT",
             "trade": {"connection": "fortell", "mode": "ask"}}
    assert dashboard.strategy_source(s, cfg, entry) == "fortell"
    assert dashboard.strategy_source(s, cfg, None) == "binance"   # config default when not trading


def test_trading_off_does_not_change_the_data_source(strategy_factory, strat_home):
    s = strategy_factory(name="venue-off")
    _connect(strat_home, "fortell", {"kind": "fortell", "leverage": 1})
    entry = {"strategy": "venue-off", "symbol": "BTCUSDT",
             "trade": {"connection": "fortell", "mode": "off"}}
    assert dashboard.strategy_source(s, state.load_config(), entry) == "binance"


def test_an_explicit_data_wins_but_is_flagged(strategy_factory, strat_home, local_source):
    s = strategy_factory(name="pinned", extra_front=f"data: {local_source}\n")
    _connect(strat_home, "fortell", {"kind": "fortell", "leverage": 1})
    entry = {"strategy": "pinned", "symbol": "BTCUSDT",
             "trade": {"connection": "fortell", "mode": "ask"}}
    assert dashboard.strategy_source(s, state.load_config(), entry) == local_source
    assert "orders go to fortell" in dashboard.source_mismatch(s, entry)
