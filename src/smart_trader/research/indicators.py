"""Small, dependency-free rolling indicators used by the strategy candidates."""
from __future__ import annotations

import math
from collections import deque
from typing import Sequence


def sma(values: Sequence[float], period: int) -> list[float | None]:
    if period < 1:
        raise ValueError("period must be >= 1")
    out: list[float | None] = [None] * len(values)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= period:
            total -= values[i - period]
        if i >= period - 1:
            out[i] = total / period
    return out


def rolling_std(values: Sequence[float], period: int) -> list[float | None]:
    if period < 1:
        raise ValueError("period must be >= 1")
    out: list[float | None] = [None] * len(values)
    total = 0.0
    total_sq = 0.0
    for i, value in enumerate(values):
        total += value
        total_sq += value * value
        if i >= period:
            old = values[i - period]
            total -= old
            total_sq -= old * old
        if i >= period - 1:
            mean = total / period
            variance = max(0.0, total_sq / period - mean * mean)
            out[i] = math.sqrt(variance)
    return out


def _rolling_extreme(values: Sequence[float], period: int, *, maximum: bool) -> list[float | None]:
    if period < 1:
        raise ValueError("period must be >= 1")
    out: list[float | None] = [None] * len(values)
    queue: deque[int] = deque()
    for i, value in enumerate(values):
        while queue and (
            values[queue[-1]] <= value if maximum else values[queue[-1]] >= value
        ):
            queue.pop()
        queue.append(i)
        if queue[0] <= i - period:
            queue.popleft()
        if i >= period - 1:
            out[i] = float(values[queue[0]])
    return out


def rolling_max(values: Sequence[float], period: int) -> list[float | None]:
    return _rolling_extreme(values, period, maximum=True)


def rolling_min(values: Sequence[float], period: int) -> list[float | None]:
    return _rolling_extreme(values, period, maximum=False)


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def rsi(values: Sequence[float], period: int) -> list[float | None]:
    """Wilder RSI. First valid value is at index `period`."""
    if period < 1:
        raise ValueError("period must be >= 1")
    out: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        change = values[i] - values[i - 1]
        if change > 0:
            gains += change
        else:
            losses -= change
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = _rsi_value(avg_gain, avg_loss)
    for i in range(period + 1, len(values)):
        change = values[i] - values[i - 1]
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def ema(values: Sequence[float], period: int) -> list[float | None]:
    """Exponential moving average seeded with the first `period`-value SMA."""
    if period < 1:
        raise ValueError("period must be >= 1")
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    previous = sum(values[:period]) / period
    out[period - 1] = previous
    alpha = 2.0 / (period + 1.0)
    for i in range(period, len(values)):
        previous = alpha * values[i] + (1.0 - alpha) * previous
        out[i] = previous
    return out


def macd(
    values: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """MACD line, signal line, and histogram; all None until enough history exists."""
    if fast < 1 or slow <= fast or signal < 1:
        raise ValueError("require fast >= 1, slow > fast, and signal >= 1")
    fast_line = ema(values, fast)
    slow_line = ema(values, slow)
    macd_line = [
        None if f is None or s is None else f - s
        for f, s in zip(fast_line, slow_line)
    ]
    valid_start = slow - 1
    compact = [value for value in macd_line[valid_start:] if value is not None]
    signal_compact = ema(compact, signal)
    signal_line: list[float | None] = [None] * len(values)
    for offset, value in enumerate(signal_compact):
        if value is not None:
            signal_line[valid_start + offset] = value
    histogram = [
        None if m is None or s is None else m - s
        for m, s in zip(macd_line, signal_line)
    ]
    return macd_line, signal_line, histogram


def stochastic(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
    period: int, smooth: int = 1,
) -> list[float | None]:
    """Stochastic %K with optional simple smoothing; values are in [0, 100]."""
    if period < 1 or smooth < 1:
        raise ValueError("period and smooth must be >= 1")
    if not (len(highs) == len(lows) == len(closes)):
        raise ValueError("highs, lows, and closes must have the same length")
    highest = rolling_max(highs, period)
    lowest = rolling_min(lows, period)
    raw: list[float | None] = [None] * len(closes)
    for i, close in enumerate(closes):
        high, low = highest[i], lowest[i]
        if high is None or low is None:
            continue
        span = high - low
        raw[i] = 50.0 if span <= 0.0 else (close - low) / span * 100.0
    if smooth == 1:
        return raw
    out: list[float | None] = [None] * len(closes)
    start = period - 1
    for i in range(start + smooth - 1, len(closes)):
        window = raw[i - smooth + 1:i + 1]
        if all(value is not None for value in window):
            out[i] = sum(window) / smooth
    return out


def average_true_range(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], period: int,
) -> list[float | None]:
    """Simple moving average of true ranges. The first TR uses high - low."""
    if period < 1:
        raise ValueError("period must be >= 1")
    if not (len(highs) == len(lows) == len(closes)):
        raise ValueError("highs, lows, and closes must have the same length")
    n = len(closes)
    out: list[float | None] = [None] * n
    if n == 0:
        return out
    ranges: list[float] = []
    for i in range(n):
        if i == 0:
            ranges.append(max(0.0, highs[i] - lows[i]))
            continue
        high_low = highs[i] - lows[i]
        prev_close = closes[i - 1]
        ranges.append(max(high_low, abs(highs[i] - prev_close), abs(lows[i] - prev_close)))
    total = 0.0
    for i, value in enumerate(ranges):
        total += value
        if i >= period:
            total -= ranges[i - period]
        if i >= period - 1:
            out[i] = total / period
    return out
