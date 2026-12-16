"""行情相关的纯函数：周期表、K 线时间区间、/limits 解析。"""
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
    """返回 [from, to)：以当前周期整点边界为 to，向前数 count 根 K 线。

    now 是 Unix 秒（默认当前时间），用于测试注入。
    """
    try:
        step = TIMEFRAME_SECONDS[timeframe]
    except KeyError:
        raise ConfigError(f"不支持的 timeframe: {timeframe!r}，可选: {' '.join(TIMEFRAME_SECONDS)}") from None
    if count < 1:
        raise ConfigError("K 线根数必须 >= 1")
    now_s = int(time.time() if now is None else now)
    end = now_s - (now_s % step)
    start = end - count * step
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return (
        datetime.fromtimestamp(start, timezone.utc).strftime(fmt),
        datetime.fromtimestamp(end, timezone.utc).strftime(fmt),
    )


def find_max_candles(limits_json: dict) -> int | None:
    """从 /limits 响应里找 getCandleHistory 的 max_candles_per_request。"""
    try:
        methods = limits_json["limits"]["rest"]["methods"]
    except (KeyError, TypeError):
        return None
    for method in methods:
        if isinstance(method, dict) and method.get("api_operation_id") == "getCandleHistory":
            value = (method.get("limits") or {}).get("max_candles_per_request")
            if isinstance(value, int) and value > 0:
                return value
    return None
