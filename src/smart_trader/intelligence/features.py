"""Causal feature extraction and forward-return labels for the ML research pipeline.

Every feature for bar ``i`` uses only bars ``0..i``. Labels look forward from the
close of bar ``i`` and are only used during training inside the training window;
samples whose label would extend past the training window are excluded.
"""
from __future__ import annotations

import math
from typing import Sequence

from ..research.data import Bar
from ..research.indicators import (
    average_true_range,
    rolling_max,
    rolling_min,
    rolling_std,
    rsi,
    sma,
)

FEATURE_NAMES = (
    "ret_1",
    "ret_4",
    "ret_24",
    "sma_gap_20",
    "sma_gap_50",
    "volatility_20",
    "rsi_14",
    "bollinger_z_20",
    "atr_pct_14",
    "range_pos_20",
    "volume_ratio_20",
    "candle_body",
)
CLASSES = (-1, 0, 1)


def _finite(value: float | None) -> bool:
    return value is not None and math.isfinite(value)


def build_feature_rows(bars: Sequence[Bar]) -> list[list[float] | None]:
    """Return one feature vector per bar (None until all indicators are available)."""
    n = len(bars)
    closes = [float(bar.close) for bar in bars]
    highs = [float(bar.high) for bar in bars]
    lows = [float(bar.low) for bar in bars]
    opens = [float(bar.open) for bar in bars]
    volumes = [float(bar.volume or 0.0) for bar in bars]

    sma20 = sma(closes, 20)
    sma50 = sma(closes, 50)
    std20 = rolling_std(closes, 20)
    rsi14 = rsi(closes, 14)
    atr14 = average_true_range(highs, lows, closes, 14)
    high20 = rolling_max(highs, 20)
    low20 = rolling_min(lows, 20)
    vol20 = sma(volumes, 20)

    returns = [0.0] * n
    for i in range(1, n):
        previous = closes[i - 1]
        returns[i] = closes[i] / previous - 1.0 if previous > 0.0 else 0.0
    volatility20 = rolling_std(returns, 20)

    rows: list[list[float] | None] = [None] * n
    for i in range(n):
        close = closes[i]
        s20, s50, sd20 = sma20[i], sma50[i], std20[i]
        if (
            i < 49 or i < 24 or i < 20 or close <= 0.0
            or s20 is None or s50 is None or sd20 is None
            or rsi14[i] is None or atr14[i] is None or high20[i] is None or low20[i] is None
            or vol20[i] is None or volatility20[i] is None
        ):
            continue
        previous_close = closes[i - 1]
        ret1 = close / previous_close - 1.0 if previous_close > 0.0 else 0.0
        ret4 = close / closes[i - 4] - 1.0 if closes[i - 4] > 0.0 else 0.0
        ret24 = close / closes[i - 24] - 1.0 if closes[i - 24] > 0.0 else 0.0
        vol_ratio = volumes[i] / vol20[i] - 1.0 if vol20[i] > 0.0 else 0.0
        candle_body = (close - opens[i]) / opens[i] if opens[i] > 0.0 else 0.0
        band_z = (close - s20) / sd20 if sd20 > 1e-12 else 0.0
        atr_pct = atr14[i] / close if close > 0.0 else 0.0
        span = high20[i] - low20[i]
        range_pos = (close - low20[i]) / span - 0.5 if span > 1e-12 else 0.0
        row = [
            ret1,
            ret4,
            ret24,
            close / s20 - 1.0 if s20 > 0.0 else 0.0,
            close / s50 - 1.0 if s50 > 0.0 else 0.0,
            volatility20[i],
            (rsi14[i] - 50.0) / 50.0,
            band_z,
            atr_pct,
            range_pos,
            vol_ratio,
            candle_body,
        ]
        if all(math.isfinite(value) for value in row):
            rows[i] = row
    return rows


def forward_return(bars: Sequence[Bar], index: int, horizon: int) -> float | None:
    if horizon < 1 or index < 0 or index + horizon >= len(bars):
        return None
    start = float(bars[index].close)
    end = float(bars[index + horizon].close)
    if start <= 0.0:
        return None
    return end / start - 1.0


def label_for_index(
    bars: Sequence[Bar], index: int, *, horizon: int = 1, label_threshold_bps: float = 5.0,
) -> int | None:
    """Return -1, 0, or 1 from the forward close-to-close return over `horizon` bars."""
    change = forward_return(bars, index, horizon)
    if change is None:
        return None
    threshold = float(label_threshold_bps) / 10_000.0
    if change > threshold:
        return 1
    if change < -threshold:
        return -1
    return 0


def training_samples(
    bars: Sequence[Bar],
    start_idx: int,
    end_idx: int,
    *,
    horizon: int = 1,
    label_threshold_bps: float = 5.0,
    feature_rows: Sequence[Sequence[float] | None] | None = None,
) -> list[tuple[list[float], int]]:
    """Collect (features, label) samples whose features and labels lie inside [start_idx, end_idx)."""
    rows = build_feature_rows(bars) if feature_rows is None else feature_rows
    start_idx = max(0, int(start_idx))
    end_idx = min(len(bars), int(end_idx))
    samples: list[tuple[list[float], int]] = []
    for i in range(start_idx, end_idx):
        if i + horizon >= end_idx:
            break
        features = rows[i] if i < len(rows) else None
        if features is None:
            continue
        label = label_for_index(
            bars, i, horizon=horizon, label_threshold_bps=label_threshold_bps,
        )
        if label is None:
            continue
        samples.append((list(features), label))
    return samples
