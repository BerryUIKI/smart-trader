from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from smart_trader.data.candles import CandleService, format_utc, parse_candle_time
from smart_trader.data.store import Store
from smart_trader.exness.errors import ConfigError


def epoch(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())


def parse_query(path_with_query: str):
    parts = urlsplit(path_with_query)
    return parts.path, {key: values[0] for key, values in parse_qs(parts.query).items()}


class FakeConfig:
    account_id = "123456"


class FakeSession:
    def __init__(self, handler):
        self.config = FakeConfig()
        self.handler = handler
        self.calls = []

    def get_json(self, path_with_query):
        self.calls.append(path_with_query)
        return self.handler(path_with_query)


def make_handler(extra_boundary: bool = False, closes: dict | None = None):
    closes = {} if closes is None else closes

    def handler(path_with_query):
        path, query = parse_query(path_with_query)
        if path.endswith("/limits"):
            return {"limits": {"rest": {"methods": [
                {"api_operation_id": "getCandleHistory", "limits": {"max_candles_per_request": 5}},
            ]}}}
        assert path.endswith("/candles"), path
        start = epoch(query["from"])
        end = epoch(query["to"])
        step = 3600  # H1 test data
        candles = []
        moment = start
        while moment < end:
            candles.append({
                "time": format_utc(moment).replace("Z", "+00:00"),
                "open": 1.0, "high": 1.1, "low": 0.9,
                "close": closes.get(moment, 1.05),
                "volume": 100.0,
            })
            moment += step
        if extra_boundary:
            candles.append({
                "time": format_utc(end), "open": 9.0, "high": 9.0, "low": 9.0, "close": 9.0, "volume": 9.0,
            })
        return {"candles": candles}

    return handler


def candle_calls(session):
    return [call for call in session.calls if "/candles?" in call]


def test_backfill_splits_by_max_candles_and_stores_ascending(tmp_path):
    now = epoch("2026-12-16T07:42:10Z")
    session = FakeSession(make_handler())
    store = Store(tmp_path / "desk.sqlite")
    service = CandleService(session, store, sync_min_interval=0.0)

    inserted = service.sync("EURUSD", "H1", bars=10, now=now)
    assert inserted == 10
    calls = candle_calls(session)
    assert len(calls) == 2  # 10 bars / max 5 candles per request

    _, first = parse_query(calls[0])
    _, second = parse_query(calls[1])
    assert first == {
        "instrument": "EURUSD", "timeframe": "H1", "price_type": "bid",
        "from": "2026-12-15T22:00:00Z", "to": "2026-12-16T03:00:00Z",
    }
    assert second == {
        "instrument": "EURUSD", "timeframe": "H1", "price_type": "bid",
        "from": "2026-12-16T03:00:00Z", "to": "2026-12-16T08:00:00Z",
    }

    rows = store.get_candles("EURUSD", "H1", limit=100)
    assert len(rows) == 10
    assert rows[0]["t"] == epoch("2026-12-15T22:00:00Z")
    assert rows[-1]["t"] == epoch("2026-12-16T07:00:00Z")
    assert [row["t"] for row in rows] == sorted(row["t"] for row in rows)

    # /limits is fetched once and cached on the service.
    service.sync("EURUSD", "H1", bars=5, now=now)
    assert sum(1 for call in session.calls if call.endswith("/limits")) == 1


def test_backfill_filters_extra_boundary_candles_from_server(tmp_path):
    now = epoch("2026-12-16T07:42:10Z")
    session = FakeSession(make_handler(extra_boundary=True))
    store = Store(tmp_path / "desk.sqlite")
    service = CandleService(session, store, sync_min_interval=0.0)

    assert service.sync("EURUSD", "H1", bars=10, now=now) == 10
    rows = store.get_candles("EURUSD", "H1", limit=100)
    assert len(rows) == 10
    assert rows[-1]["t"] == epoch("2026-12-16T07:00:00Z")


def test_incremental_sync_starts_from_last_stored_bar_and_refreshes_it(tmp_path):
    t0 = epoch("2026-12-16T07:42:10Z")
    closes: dict[int, float] = {}
    session = FakeSession(make_handler(closes=closes))
    store = Store(tmp_path / "desk.sqlite")
    service = CandleService(session, store, sync_min_interval=0.0)
    service.sync("EURUSD", "H1", bars=5, now=t0)  # 03:00..07:00
    session.calls.clear()

    t1 = epoch("2026-12-16T09:10:00Z")
    closes[epoch("2026-12-16T07:00:00Z")] = 1.23  # the previous in-progress bar is now final
    closes[epoch("2026-12-16T08:00:00Z")] = 1.22
    closes[epoch("2026-12-16T09:00:00Z")] = 1.21

    inserted = service.sync("EURUSD", "H1", bars=5, now=t1)
    assert inserted == 3  # 07:00 refresh + 08:00 + 09:00
    calls = candle_calls(session)
    assert len(calls) == 1
    _, query = parse_query(calls[0])
    assert query["from"] == "2026-12-16T07:00:00Z"
    assert query["to"] == "2026-12-16T10:00:00Z"

    rows = store.get_candles("EURUSD", "H1", limit=100)
    by_ts = {row["t"]: row for row in rows}
    assert by_ts[epoch("2026-12-16T07:00:00Z")]["c"] == 1.23
    assert by_ts[epoch("2026-12-16T08:00:00Z")]["c"] == 1.22
    assert by_ts[epoch("2026-12-16T09:00:00Z")]["c"] == 1.21
    assert len(rows) == 7


def test_sync_is_throttled_unless_deeper_history_is_requested(tmp_path):
    now = epoch("2026-12-16T07:42:10Z")
    session = FakeSession(make_handler())
    store = Store(tmp_path / "desk.sqlite")
    service = CandleService(session, store, sync_min_interval=60.0)

    assert service.sync("EURUSD", "H1", bars=6, now=now) == 6
    calls_after_first = len(session.calls)
    assert service.sync("EURUSD", "H1", bars=6, now=now) == 0
    assert len(session.calls) == calls_after_first

    assert service.sync("EURUSD", "H1", bars=12, now=now) == 12  # deeper history is not throttled
    assert len(session.calls) > calls_after_first


def test_fetch_returns_most_recent_bars_from_store(tmp_path):
    now = epoch("2026-12-16T07:42:10Z")
    session = FakeSession(make_handler())
    store = Store(tmp_path / "desk.sqlite")
    service = CandleService(session, store, sync_min_interval=0.0)
    service.sync("EURUSD", "H1", bars=10, now=now)

    rows = service.fetch("EURUSD", "H1", bars=3, refresh=False)
    assert len(rows) == 3
    assert rows[-1]["t"] == epoch("2026-12-16T07:00:00Z")


def test_invalid_timeframe_and_count_raise_config_error(tmp_path):
    service = CandleService(FakeSession(make_handler()), Store(tmp_path / "desk.sqlite"))
    with pytest.raises(ConfigError):
        service.sync("EURUSD", "M7", bars=5, now=0)
    with pytest.raises(ConfigError):
        service.sync("EURUSD", "H1", bars=0, now=0)


def test_parse_and_format_candle_time():
    assert parse_candle_time("2026-12-16T07:00:00+00:00") == epoch("2026-12-16T07:00:00Z")
    assert parse_candle_time("2026-12-16T07:00:00Z") == epoch("2026-12-16T07:00:00Z")
    assert format_utc(epoch("2026-12-16T07:00:00Z")) == "2026-12-16T07:00:00Z"
