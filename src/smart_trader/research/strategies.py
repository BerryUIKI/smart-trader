"""Technical strategy candidates and their parameter grid.

Signals are positions desired *after* a bar closes, in [-1, 1]. The backtest
engine executes them at the next bar's open, so no signal can use future data.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import Callable, Sequence

from .data import Bar
from .indicators import macd, rolling_max, rolling_min, rolling_std, rsi, sma, stochastic


@dataclass(frozen=True)
class Candidate:
    family: str
    name: str
    params: dict[str, int | float]
    signal_fn: Callable[[Sequence[Bar]], list[float]]

    @property
    def label(self) -> str:
        return f"{self.family}/{self.name}"


def _closes(bars: Sequence[Bar]) -> list[float]:
    return [bar.close for bar in bars]


def sma_cross_signals(bars: Sequence[Bar], *, fast: int, slow: int) -> list[float]:
    closes = _closes(bars)
    fast_line = sma(closes, fast)
    slow_line = sma(closes, slow)
    signals: list[float] = []
    for i in range(len(bars)):
        f, s = fast_line[i], slow_line[i]
        if f is None or s is None:
            signals.append(0.0)
        else:
            signals.append(1.0 if f > s else -1.0)
    return signals


def donchian_breakout_signals(bars: Sequence[Bar], *, entry: int, exit: int) -> list[float]:
    highs = [bar.high for bar in bars]
    lows = [bar.low for bar in bars]
    entry_high = rolling_max(highs, entry)
    entry_low = rolling_min(lows, entry)
    exit_high = rolling_max(highs, exit)
    exit_low = rolling_min(lows, exit)
    position = 0.0
    signals: list[float] = []
    for i, bar in enumerate(bars):
        if i == 0 or entry_high[i - 1] is None or exit_high[i - 1] is None:
            signals.append(0.0)
            continue
        if position == 0.0:
            if bar.close > entry_high[i - 1]:
                position = 1.0
            elif bar.close < entry_low[i - 1]:
                position = -1.0
        elif position > 0.0:
            if bar.close < exit_low[i - 1]:
                position = 0.0
        else:
            if bar.close > exit_high[i - 1]:
                position = 0.0
        signals.append(position)
    return signals


def bollinger_mean_reversion_signals(
    bars: Sequence[Bar], *, window: int, entry_z: float, exit_z: float
) -> list[float]:
    closes = _closes(bars)
    mean = sma(closes, window)
    std = rolling_std(closes, window)
    position = 0.0
    signals: list[float] = []
    for i, close in enumerate(closes):
        m, s = mean[i], std[i]
        if m is None or s is None or s == 0.0:
            signals.append(position)
            continue
        z = (close - m) / s
        if position == 0.0:
            if z <= -entry_z:
                position = 1.0
            elif z >= entry_z:
                position = -1.0
        elif position > 0.0:
            if z >= exit_z:
                position = 0.0
        else:
            if z <= -exit_z:
                position = 0.0
        signals.append(position)
    return signals


def rsi_mean_reversion_signals(
    bars: Sequence[Bar], *, period: int, low: float, high: float
) -> list[float]:
    closes = _closes(bars)
    rsi_values = rsi(closes, period)
    position = 0.0
    signals: list[float] = []
    for value in rsi_values:
        if value is None:
            signals.append(0.0)
            continue
        if position == 0.0:
            if value <= low:
                position = 1.0
            elif value >= high:
                position = -1.0
        elif position > 0.0:
            if value >= 50.0:
                position = 0.0
        else:
            if value <= 50.0:
                position = 0.0
        signals.append(position)
    return signals


def ts_momentum_signals(
    bars: Sequence[Bar], *, lookback: int, threshold_bps: float
) -> list[float]:
    closes = _closes(bars)
    threshold = threshold_bps / 10_000.0
    position = 0.0
    signals: list[float] = []
    for i, close in enumerate(closes):
        if i < lookback or closes[i - lookback] == 0.0:
            signals.append(0.0)
            continue
        ret = close / closes[i - lookback] - 1.0
        if ret > threshold:
            position = 1.0
        elif ret < -threshold:
            position = -1.0
        signals.append(position)
    return signals


def macd_trend_signals(
    bars: Sequence[Bar], *, fast: int, slow: int, signal: int,
) -> list[float]:
    macd_line, signal_line, _ = macd(_closes(bars), fast=fast, slow=slow, signal=signal)
    position = 0.0
    signals: list[float] = []
    for line, signal_value in zip(macd_line, signal_line):
        if line is None or signal_value is None:
            signals.append(0.0)
            continue
        if line > signal_value:
            position = 1.0
        elif line < signal_value:
            position = -1.0
        signals.append(position)
    return signals


def stochastic_mean_reversion_signals(
    bars: Sequence[Bar], *, period: int, smooth: int, low: float, high: float,
) -> list[float]:
    values = stochastic(
        [bar.high for bar in bars], [bar.low for bar in bars], _closes(bars),
        period, smooth,
    )
    position = 0.0
    signals: list[float] = []
    for value in values:
        if value is None:
            signals.append(0.0)
            continue
        if position == 0.0:
            if value <= low:
                position = 1.0
            elif value >= high:
                position = -1.0
        elif position > 0.0:
            if value >= 50.0:
                position = 0.0
        else:
            if value <= 50.0:
                position = 0.0
        signals.append(position)
    return signals


def buy_and_hold_signals(bars: Sequence[Bar]) -> list[float]:
    return [1.0] * len(bars)


def build_candidates() -> list[Candidate]:
    candidates: list[Candidate] = []

    for fast in (10, 20, 50):
        for slow in (50, 100, 200):
            if fast < slow:
                candidates.append(Candidate(
                    "trend_sma", f"sma_{fast}_{slow}", {"fast": fast, "slow": slow},
                    partial(sma_cross_signals, fast=fast, slow=slow),
                ))

    for entry in (20, 50, 100):
        for exit in (10, 20, 40):
            if exit < entry:
                candidates.append(Candidate(
                    "breakout_donchian", f"donchian_{entry}_{exit}",
                    {"entry": entry, "exit": exit},
                    partial(donchian_breakout_signals, entry=entry, exit=exit),
                ))

    for window in (20, 50, 100):
        for entry_z in (1.5, 2.0, 2.5):
            for exit_z in (0.0, 0.5):
                candidates.append(Candidate(
                    "meanrev_bollinger", f"bollinger_{window}_{entry_z}_{exit_z}",
                    {"window": window, "entry_z": entry_z, "exit_z": exit_z},
                    partial(bollinger_mean_reversion_signals,
                            window=window, entry_z=entry_z, exit_z=exit_z),
                ))

    for period in (7, 14, 21):
        for low in (20.0, 25.0, 30.0):
            for high in (70.0, 75.0, 80.0):
                candidates.append(Candidate(
                    "meanrev_rsi", f"rsi_{period}_{low:g}_{high:g}",
                    {"period": period, "low": low, "high": high},
                    partial(rsi_mean_reversion_signals, period=period, low=low, high=high),
                ))

    for lookback in (24, 48, 120, 240, 480):
        for threshold_bps in (0, 10, 25):
            candidates.append(Candidate(
                "momentum_ts", f"momentum_{lookback}_{threshold_bps}",
                {"lookback": lookback, "threshold_bps": threshold_bps},
                partial(ts_momentum_signals, lookback=lookback, threshold_bps=threshold_bps),
            ))

    for fast in (8, 12):
        for slow in (21, 26):
            for signal in (5, 9):
                candidates.append(Candidate(
                    "trend_macd", f"macd_{fast}_{slow}_{signal}",
                    {"fast": fast, "slow": slow, "signal": signal},
                    partial(macd_trend_signals, fast=fast, slow=slow, signal=signal),
                ))

    for period in (14,):
        for smooth in (3,):
            for low in (20.0, 25.0):
                for high in (75.0, 80.0):
                    candidates.append(Candidate(
                        "meanrev_stochastic", f"stoch_{period}_{smooth}_{low:g}_{high:g}",
                        {"period": period, "smooth": smooth, "low": low, "high": high},
                        partial(
                            stochastic_mean_reversion_signals, period=period, smooth=smooth,
                            low=low, high=high,
                        ),
                    ))

    return candidates
