from __future__ import annotations

import math

from smart_trader.research.indicators import (
    average_true_range,
    ema,
    macd,
    rolling_max,
    rolling_min,
    rolling_std,
    rsi,
    sma,
    stochastic,
)


def test_sma_and_rolling_std() -> None:
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert sma(values, 3) == [None, None, 2.0, 3.0, 4.0]
    std = rolling_std(values, 3)
    assert std[0] is None and std[1] is None
    assert math.isclose(std[2], math.sqrt(2.0 / 3.0), rel_tol=1e-12)
    assert math.isclose(std[4], math.sqrt(2.0 / 3.0), rel_tol=1e-12)


def test_rolling_extremes() -> None:
    values = [2.0, 1.0, 3.0, 2.0, 5.0]
    assert rolling_max(values, 3) == [None, None, 3.0, 3.0, 5.0]
    assert rolling_min(values, 3) == [None, None, 1.0, 1.0, 2.0]


def test_rsi_handles_monotonic_series() -> None:
    up = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    down = [6.0, 5.0, 4.0, 3.0, 2.0, 1.0]
    assert rsi(up, 3)[3:] == [100.0, 100.0, 100.0]
    assert rsi(down, 3)[3:] == [0.0, 0.0, 0.0]


def test_rsi_needs_period_changes() -> None:
    values = [1.0, 2.0, 1.5, 2.5, 2.0, 3.0]
    result = rsi(values, 3)
    assert result[0] is None and result[1] is None and result[2] is None
    assert result[3] is not None
    assert all(value is not None and 0.0 <= value <= 100.0 for value in result[3:])


def test_ema_macd_and_stochastic() -> None:
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    ema_values = ema(values, 3)
    assert ema_values[:2] == [None, None]
    assert math.isclose(ema_values[2], 2.0)
    assert math.isclose(ema_values[3], 3.0)
    assert math.isclose(ema_values[5], 5.0)

    rising = [float(value) for value in range(1, 60)]
    macd_line, signal_line, histogram = macd(rising, fast=5, slow=10, signal=4)
    assert macd_line[9] is not None and signal_line[12] is not None
    assert histogram[12] is not None
    assert all(
        histogram[i] >= 0.0 for i in range(12, len(rising))
    )

    highs = [3.0, 4.0, 5.0, 6.0, 7.0]
    lows = [1.0, 2.0, 3.0, 4.0, 5.0]
    closes = [2.0, 4.0, 3.0, 6.0, 5.0]
    k = stochastic(highs, lows, closes, 3)
    assert k[:2] == [None, None]
    assert math.isclose(k[2], 50.0)
    assert math.isclose(k[3], 100.0)
    assert math.isclose(k[4], 50.0)
    smoothed = stochastic(highs, lows, closes, 3, smooth=2)
    assert smoothed[:3] == [None, None, None]
    assert math.isclose(smoothed[3], 75.0)
    assert math.isclose(smoothed[4], 75.0)


def test_average_true_range_includes_gaps() -> None:
    highs = [10.0, 12.0, 11.0]
    lows = [8.0, 9.0, 10.0]
    closes = [9.0, 11.0, 10.5]
    atr = average_true_range(highs, lows, closes, 2)
    # TR: 2.0, max(3.0, 3.0, 0.0) = 3.0, max(1.0, 0.0, 1.0) = 1.0
    assert atr[0] is None
    assert math.isclose(atr[1], 2.5)
    assert math.isclose(atr[2], 2.0)
