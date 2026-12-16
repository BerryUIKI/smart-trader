from __future__ import annotations

import urllib.parse
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from smart_trader.research.data import (
    Bar,
    align_down,
    fetch_candles,
    format_time,
    load_bars,
    parse_time,
    save_bars,
)


def test_bar_csv_roundtrip(tmp_path) -> None:
    bars = [
        Bar(
            time=datetime(2024, 1, 1, tzinfo=timezone.utc),
            open=100.0, high=101.0, low=99.0, close=100.5, volume=12.0,
            bid_open=99.9, ask_open=100.1,
        ),
        Bar(
            time=datetime(2024, 1, 1, 1, tzinfo=timezone.utc),
            open=100.5, high=102.0, low=100.0, close=101.5, volume=15.0,
            bid_open=100.4, ask_open=100.6,
        ),
    ]
    path = tmp_path / "EURUSD_H1.csv"
    save_bars(path, bars)
    loaded = load_bars(path)
    assert loaded == bars


def test_align_down_and_time_format() -> None:
    value = parse_time("2024-01-01T10:37:12Z")
    aligned = align_down(value, 3600)
    assert format_time(aligned) == "2024-01-01T10:00:00Z"
    assert parse_time("2024-01-01T10:00:00+00:00") == aligned


class _FakeClient:
    def __init__(self) -> None:
        self.paths: list[str] = []

    def request_json(self, base_url: str, method: str, path_with_query: str) -> dict:
        self.paths.append(path_with_query)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(path_with_query).query)
        start = parse_time(query["from"][0])
        end = parse_time(query["to"][0])
        candles = []
        current = start
        # Intentionally include the exact `to` boundary to verify half-open filtering.
        while current <= end:
            if current < start + timedelta(days=1):
                candles.append({
                    "time": current.isoformat(),
                    "bid": {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5},
                    "ask": {"open": 100.2, "high": 101.2, "low": 99.2, "close": 100.7},
                    "volume": 10.0,
                })
            current += timedelta(hours=1)
        return {"candles": candles}


def test_fetch_candles_paginates_and_filters_half_open_range() -> None:
    client = _FakeClient()
    config = SimpleNamespace(account_id="123")
    start = datetime(2024, 1, 1, 0, tzinfo=timezone.utc)
    end = datetime(2024, 1, 1, 5, tzinfo=timezone.utc)
    bars = fetch_candles(
        client, config, "https://ap.example", "EURUSD", "H1", start, end,
        max_candles=2, min_interval=0.0,
    )
    assert len(client.paths) == 3
    assert [bar.time.hour for bar in bars] == [0, 1, 2, 3, 4]
    assert all(bar.bid_open == 100.0 and bar.ask_open == 100.2 for bar in bars)
    assert bars[0].open == 100.1
    assert bars[0].close == 100.6
    assert "price_type=both" in client.paths[0]
    assert "account_id" not in client.paths[0]  # path is /v1/market-data/accounts/123/...
    assert "/accounts/123/candles" in client.paths[0]
