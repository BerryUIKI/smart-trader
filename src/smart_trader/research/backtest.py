"""Event-driven, no-lookahead backtest for a single instrument.

Signals are generated after bar i closes and executed at bar i+1's open.
OHLC is the bid/ask midpoint; crossing the spread is charged whenever the
position changes. No swap/financing or commission is modeled unless added
through the cost assumptions in the report.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from .data import Bar

# Standard trading-hour annualization factors (252 sessions).
PERIODS_PER_YEAR = {
    "S1": 252 * 24 * 3600,
    "S5": 252 * 24 * 12 * 60,
    "S15": 252 * 24 * 240,
    "M1": 252 * 24 * 60,
    "M3": 252 * 24 * 20,
    "M5": 252 * 24 * 12,
    "M10": 252 * 24 * 6,
    "M15": 252 * 24 * 4,
    "M30": 252 * 24 * 2,
    "H1": 252 * 24,
    "H2": 252 * 12,
    "H4": 252 * 6,
    "D1": 252,
    "W1": 52,
    "MN": 12,
}


@dataclass(frozen=True, slots=True)
class Trade:
    entry_time: datetime
    exit_time: datetime
    direction: int
    entry_price: float
    exit_price: float
    return_pct: float


@dataclass
class BacktestResult:
    times: list[datetime]
    returns: list[float]
    equity: list[float]
    trades: list[Trade]
    exposure: float
    periods_per_year: float


def _half_spread(bar: Bar) -> float:
    mid_open = (bar.bid_open + bar.ask_open) / 2.0
    if mid_open <= 0.0:
        return 0.0
    return max(0.0, (bar.ask_open - bar.bid_open) / (2.0 * mid_open))


def run_backtest(
    bars: Sequence[Bar],
    signals: Sequence[float],
    start_idx: int = 0,
    end_idx: int | None = None,
    *,
    periods_per_year: float = PERIODS_PER_YEAR["H1"],
) -> BacktestResult:
    n = len(bars)
    if len(signals) != n:
        raise ValueError("bars and signals must have the same length")
    if end_idx is None:
        end_idx = n
    start_idx = max(0, min(n, int(start_idx)))
    end_idx = max(start_idx, min(n, int(end_idx)))
    if end_idx <= start_idx:
        return BacktestResult([], [], [], [], 0.0, periods_per_year)

    times: list[datetime] = []
    returns: list[float] = []
    equity_curve: list[float] = []
    trades: list[Trade] = []
    equity = 1.0
    position = 0.0
    exposed_bars = 0

    # (direction, entry_price, entry_half_spread, entry_time)
    open_trade: tuple[int, float, float, datetime] | None = None

    for i in range(start_idx, end_idx):
        bar = bars[i]
        mid_open = (bar.bid_open + bar.ask_open) / 2.0
        if mid_open <= 0.0:
            mid_open = bar.open
        half = _half_spread(bar)
        target = 0.0 if i == 0 else max(-1.0, min(1.0, float(signals[i - 1])))

        old_position = 0.0 if i == start_idx else position
        gap_return = 0.0
        if i > start_idx and bars[i - 1].close > 0.0:
            gap_return = old_position * (mid_open / bars[i - 1].close - 1.0)

        if old_position != target:
            # Close the existing trade before opening a new one (including flips).
            if open_trade is not None and old_position != 0.0:
                direction, entry_price, entry_half, entry_time = open_trade
                trade_return = (direction * (mid_open / entry_price - 1.0)
                                - entry_half - half)
                trades.append(Trade(entry_time, bar.time, direction, entry_price,
                                    mid_open, trade_return))
                open_trade = None
            if target != 0.0 and open_trade is None:
                direction = 1 if target > 0.0 else -1
                open_trade = (direction, mid_open, half, bar.time)

        turnover_cost = abs(target - old_position) * half
        intra_return = target * (bar.close / mid_open - 1.0) if mid_open > 0.0 else 0.0
        growth = (1.0 + gap_return) * (1.0 - turnover_cost) * (1.0 + intra_return)
        equity *= growth

        position = target
        if position != 0.0:
            exposed_bars += 1
        times.append(bar.time)
        returns.append(growth - 1.0)
        equity_curve.append(equity)

    if open_trade is not None and times:
        last_bar = bars[end_idx - 1]
        direction, entry_price, entry_half, entry_time = open_trade
        exit_price = last_bar.close
        last_half = _half_spread(last_bar)
        trade_return = direction * (exit_price / entry_price - 1.0) - entry_half - last_half
        trades.append(Trade(entry_time, last_bar.time, direction, entry_price,
                            exit_price, trade_return))

    exposure = exposed_bars / len(times) if times else 0.0
    return BacktestResult(times, returns, equity_curve, trades, exposure, periods_per_year)


def compute_metrics(result: BacktestResult) -> dict[str, float | int]:
    n = len(result.returns)
    if n == 0:
        return {
            "total_return": 0.0, "cagr": 0.0, "volatility": 0.0, "sharpe": 0.0,
            "sortino": 0.0, "max_drawdown": 0.0, "calmar": 0.0, "win_rate": 0.0,
            "profit_factor": 0.0, "num_trades": 0, "exposure": 0.0,
            "avg_trade_return": 0.0,
        }

    final_equity = result.equity[-1]
    total_return = final_equity - 1.0
    if len(result.times) >= 2:
        years = (result.times[-1] - result.times[0]).total_seconds() / (365.25 * 86400.0)
    else:
        years = n / result.periods_per_year
    if years <= 0.0:
        years = n / result.periods_per_year
    cagr = final_equity ** (1.0 / years) - 1.0 if final_equity > 0.0 else -1.0

    mean_return = sum(result.returns) / n
    variance = (sum((r - mean_return) ** 2 for r in result.returns) / (n - 1)) if n > 1 else 0.0
    std = math.sqrt(max(0.0, variance))
    annualizer = math.sqrt(result.periods_per_year)
    sharpe = mean_return / std * annualizer if std > 0.0 else 0.0
    volatility = std * annualizer

    downside = [r for r in result.returns if r < 0.0]
    downside_deviation = math.sqrt(sum(r * r for r in downside) / n) if downside else 0.0
    sortino = mean_return / downside_deviation * annualizer if downside_deviation > 0.0 else 0.0

    peak = 1.0
    max_drawdown = 0.0
    for value in result.equity:
        peak = max(peak, value)
        drawdown = value / peak - 1.0
        if drawdown < max_drawdown:
            max_drawdown = drawdown
    calmar = cagr / abs(max_drawdown) if max_drawdown < 0.0 else 0.0

    trade_returns = [trade.return_pct for trade in result.trades]
    wins = [r for r in trade_returns if r > 0.0]
    gross_profit = sum(wins)
    gross_loss = -sum(r for r in trade_returns if r < 0.0)
    if gross_loss > 0.0:
        profit_factor = gross_profit / gross_loss
    elif gross_profit > 0.0:
        profit_factor = float("inf")
    else:
        profit_factor = 0.0

    return {
        "total_return": total_return,
        "cagr": cagr,
        "volatility": volatility,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": max_drawdown,
        "calmar": calmar,
        "win_rate": len(wins) / len(trade_returns) if trade_returns else 0.0,
        "profit_factor": profit_factor,
        "num_trades": len(trade_returns),
        "exposure": result.exposure,
        "avg_trade_return": sum(trade_returns) / len(trade_returns) if trade_returns else 0.0,
    }
