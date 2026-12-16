import time

from smart_trader.data.store import Store


def test_store_instruments_roundtrip(tmp_path):
    store = Store(tmp_path / "nested" / "desk.sqlite")
    assert store.list_instruments() == []
    store.save_instruments(["XAUUSD", "EURUSD", "BTCUSD"], fetched_at=100)
    assert store.list_instruments() == ["BTCUSD", "EURUSD", "XAUUSD"]
    store.save_instruments(["EURUSD"], fetched_at=200)
    assert store.list_instruments() == ["EURUSD"]


def test_store_conditions_cache_and_ttl(tmp_path):
    store = Store(tmp_path / "desk.sqlite")
    assert store.get_conditions("EURUSD") is None
    store.save_conditions("EURUSD", {"point_digits": 5, "volume_min": "0.01"}, fetched_at=int(time.time()))
    assert store.get_conditions("EURUSD") == {"point_digits": 5, "volume_min": "0.01"}
    assert store.get_conditions("EURUSD", max_age_s=3600) is not None
    store.save_conditions("EURUSD", {"point_digits": 5}, fetched_at=int(time.time()) - 100)
    assert store.get_conditions("EURUSD", max_age_s=50) is None


def test_store_candles_upsert_read_and_last_ts(tmp_path):
    store = Store(tmp_path / "desk.sqlite")
    rows = [
        {"ts": 100, "open": 1.0, "high": 1.2, "low": 0.9, "close": 1.1, "volume": 10.0},
        {"ts": 200, "open": 1.1, "high": 1.3, "low": 1.0, "close": 1.2, "volume": None},
    ]
    assert store.upsert_candles("EURUSD", "H1", rows) == 2
    assert store.last_candle_ts("EURUSD", "H1") == 200
    assert store.first_candle_ts("EURUSD", "H1") == 100
    assert store.last_candle_ts("EURUSD", "H4") is None
    assert store.first_candle_ts("EURUSD", "H4") is None
    assert store.get_candles("EURUSD", "H1") == [
        {"t": 100, "o": 1.0, "h": 1.2, "l": 0.9, "c": 1.1, "v": 10.0},
        {"t": 200, "o": 1.1, "h": 1.3, "l": 1.0, "c": 1.2, "v": None},
    ]

    # Upsert overwrites an existing bar (e.g. the in-progress candle when it closes).
    store.upsert_candles("EURUSD", "H1", [
        {"ts": 200, "open": 1.1, "high": 1.4, "low": 1.0, "close": 1.35, "volume": 5.0},
    ])
    assert store.get_candles("EURUSD", "H1", limit=1) == [
        {"t": 200, "o": 1.1, "h": 1.4, "l": 1.0, "c": 1.35, "v": 5.0},
    ]
    assert store.upsert_candles("EURUSD", "H1", []) == 0

    # Separate price types are stored independently.
    store.upsert_candles(
        "EURUSD", "H1",
        [{"ts": 300, "open": 2.0, "high": 2.0, "low": 2.0, "close": 2.0}],
        price_type="ask",
    )
    assert store.get_candles("EURUSD", "H1", price_type="ask") == [
        {"t": 300, "o": 2.0, "h": 2.0, "l": 2.0, "c": 2.0, "v": None},
    ]
    assert store.last_candle_ts("EURUSD", "H1") == 200
