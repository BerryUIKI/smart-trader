from __future__ import annotations

import math

from smart_trader.research.indicators import rolling_max, rolling_min, rolling_std, rsi, sma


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
