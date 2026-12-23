from __future__ import annotations

from datetime import datetime, timedelta, timezone

from smart_trader.research.data import Bar
from smart_trader.research.strategies import build_candidates, buy_and_hold_signals


def _bars(count: int = 220) -> list[Bar]:
    bars: list[Bar] = []
    price = 100.0
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    for i in range(count):
        drift = 0.08 if (i // 25) % 2 == 0 else -0.07
        wave = 0.35 * ((i % 17) - 8) / 8.0
        open_price = price
        close_price = max(1.0, price + drift + wave)
        price = close_price
        bars.append(Bar(
            time=start + timedelta(hours=i),
            open=open_price,
            high=max(open_price, close_price) + 0.05,
            low=min(open_price, close_price) - 0.05,
            close=close_price,
            volume=1.0,
            bid_open=open_price - 0.01,
            ask_open=open_price + 0.01,
        ))
    return bars


def test_candidate_grid_is_complete() -> None:
    candidates = build_candidates()
    families = {candidate.family for candidate in candidates}
    assert families == {
        "trend_sma", "trend_macd", "breakout_donchian", "meanrev_bollinger",
        "meanrev_rsi", "meanrev_stochastic", "momentum_ts",
    }
    assert len(candidates) == 87
    assert len({candidate.label for candidate in candidates}) == len(candidates)


def test_all_candidates_are_causal_and_return_valid_positions() -> None:
    full = _bars()
    prefix = full[:140]
    for candidate in build_candidates():
        full_signals = candidate.signal_fn(full)
        prefix_signals = candidate.signal_fn(prefix)
        assert len(full_signals) == len(full)
        assert prefix_signals == full_signals[:len(prefix)], candidate.label
        assert all(signal in (-1.0, 0.0, 1.0) for signal in full_signals), candidate.label


def test_buy_and_hold_benchmark() -> None:
    bars = _bars(10)
    assert buy_and_hold_signals(bars) == [1.0] * 10
