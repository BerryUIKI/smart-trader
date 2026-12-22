"""Pure market-data helpers: timeframe table, candle time range, /limits parsing."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from .errors import ConfigError

TIMEFRAME_SECONDS = {
    "S1": 1, "S5": 5, "S15": 15,
    "M1": 60, "M3": 180, "M5": 300, "M10": 600, "M15": 900, "M30": 1800,
    "H1": 3600, "H2": 7200, "H4": 14400,
    "D1": 86400, "W1": 604800, "MN": 2592000,
}


def candle_range(timeframe: str, count: int, now: float | None = None) -> tuple[str, str]:
    """Return [from, to): `to` is the current timeframe boundary and the range reaches back
    `count` candles from it.

    now is Unix seconds (defaults to the current time) and exists for test injection.
    """
    try:
        step = TIMEFRAME_SECONDS[timeframe]
    except KeyError:
        raise ConfigError(f"Unsupported timeframe: {timeframe!r}. Available: {' '.join(TIMEFRAME_SECONDS)}") from None
    if count < 1:
        raise ConfigError("candle count must be >= 1")
    now_s = int(time.time() if now is None else now)
    end = now_s - (now_s % step)
    start = end - count * step
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return (
        datetime.fromtimestamp(start, timezone.utc).strftime(fmt),
        datetime.fromtimestamp(end, timezone.utc).strftime(fmt),
    )


def find_max_candles(limits_json: dict) -> int | None:
    """Find getCandleHistory's max_candles_per_request in a /limits response."""
    limits = find_operation_limits(limits_json, "getCandleHistory")
    value = limits.get("max_candles_per_request")
    return value if isinstance(value, int) and value > 0 else None


def find_operation_limits(limits_json: dict, api_operation_id: str) -> dict:
    """Return the request-shape constants (`limits`) for one REST operation, or {}."""
    try:
        methods = limits_json["limits"]["rest"]["methods"]
    except (KeyError, TypeError):
        return {}
    for method in methods:
        if isinstance(method, dict) and method.get("api_operation_id") == api_operation_id:
            limits = method.get("limits")
            return limits if isinstance(limits, dict) else {}
    return {}
