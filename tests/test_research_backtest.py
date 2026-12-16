from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from smart_trader.research.backtest import compute_metrics, run_backtest
from smart_trader.research.data import Bar


def _bar(hour: int, open_: float, close: float, *, bid_open: float | None = None,
         ask_open: float | None = None) -> Bar:
    return Bar(
        time=datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(hours=hour),
        open=open_,
        high=max(open_, close),
        low=min(open_, close),
        close=close,
        volume=100.0,
        bid_open=open_ if bid_open is None else bid_open,
        ask_open=open_ if ask_open is None else ask_open,
    )


def test_signal_executes_at_next_open_without_lookahead() -> None:
    bars = [
        _bar(0, 100.0, 100.0),
        _bar(1, 100.0, 110.0),
        _bar(2, 110.0, 110.0),
        _bar(3, 110.0, 110.0),
    ]
    result = run_backtest(bars, [1.0, 0.0, 0.0, 0.0], periods_per_year=252.0)
    # Bar 0 has no signal yet; entry happens at bar 1 open and exit at bar 2 open.
    assert math.isclose(result.returns[0], 0.0, abs_tol=1e-12)
    assert math.isclose(result.returns[1], 0.10, rel_tol=1e-12)
    assert math.isclose(result.equity[-1], 1.10, rel_tol=1e-12)
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.direction == 1
    assert math.isclose(trade.return_pct, 0.10, rel_tol=1e-12)
    assert trade.entry_time == bars[1].time
    assert trade.exit_time == bars[2].time


def test_short_position_profits_when_price_falls() -> None:
    bars = [
        _bar(0, 100.0, 100.0),
        _bar(1, 100.0, 90.0),
        _bar(2, 90.0, 90.0),
    ]
    result = run_backtest(bars, [-1.0, -1.0, -1.0], periods_per_year=252.0)
    assert math.isclose(result.returns[1], 0.10, rel_tol=1e-12)
    assert math.isclose(result.equity[-1], 1.10, rel_tol=1e-12)
    assert result.trades[0].direction == -1


def test_spread_is_charged_on_entry_and_exit() -> None:
    bars = [
        _bar(0, 100.5, 100.5, bid_open=100.0, ask_open=101.0),
        _bar(1, 100.5, 100.5, bid_open=100.0, ask_open=101.0),
        _bar(2, 100.5, 100.5, bid_open=100.0, ask_open=101.0),
        _bar(3, 100.5, 100.5, bid_open=100.0, ask_open=101.0),
    ]
    result = run_backtest(bars, [1.0, 1.0, 0.0, 0.0], periods_per_year=252.0)
    half_spread = (101.0 - 100.0) / (2.0 * 100.5)
    expected = (1.0 - half_spread) ** 2
    assert math.isclose(result.equity[-1], expected, rel_tol=1e-12)
    assert result.trades[0].return_pct < 0.0
    assert result.exposure == 0.5


def test_metrics_include_drawdown_and_trade_stats() -> None:
    bars = [
        _bar(0, 100.0, 100.0),
        _bar(1, 100.0, 110.0),
        _bar(2, 110.0, 121.0),
        _bar(3, 121.0, 110.0),
    ]
    result = run_backtest(bars, [1.0, 1.0, 1.0, 0.0], periods_per_year=252.0)
    metrics = compute_metrics(result)
    assert metrics["total_return"] > 0.0
    assert metrics["num_trades"] == 1
    assert metrics["win_rate"] == 1.0
    assert metrics["max_drawdown"] < 0.0
    assert metrics["exposure"] == 0.75
