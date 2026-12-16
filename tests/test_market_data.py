from datetime import datetime, timezone

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.exness.market_data import candle_range, find_max_candles


def epoch(text: str) -> float:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def test_candle_range_m15_aligned():
    now = epoch("2026-12-16T07:42:10Z")
    assert candle_range("M15", 20, now=now) == ("2026-12-16T02:30:00Z", "2026-12-16T07:30:00Z")


def test_candle_range_exact_boundary():
    now = epoch("2026-12-16T07:30:00Z")
    assert candle_range("H1", 2, now=now) == ("2026-12-16T05:00:00Z", "2026-12-16T07:00:00Z")


def test_candle_range_d1_crosses_midnight():
    now = epoch("2026-12-16T00:00:01Z")
    assert candle_range("D1", 3, now=now) == ("2026-12-13T00:00:00Z", "2026-12-16T00:00:00Z")


def test_candle_range_rejects_bad_input():
    with pytest.raises(ConfigError):
        candle_range("M7", 1, now=0)
    with pytest.raises(ConfigError):
        candle_range("M1", 0, now=0)


def test_find_max_candles():
    limits = {"limits": {"rest": {"methods": [
        {"api_operation_id": "openPosition", "limits": {}},
        {"api_operation_id": "getCandleHistory", "limits": {"max_candles_per_request": 5}},
    ]}}}
    assert find_max_candles(limits) == 5


def test_find_max_candles_missing_or_invalid():
    assert find_max_candles({}) is None
    assert find_max_candles({"limits": {"rest": {"methods": [
        {"api_operation_id": "getCandleHistory", "limits": {"max_candles_per_request": 0}},
    ]}}}) is None
    assert find_max_candles({"limits": {"rest": {"methods": "nope"}}}) is None
