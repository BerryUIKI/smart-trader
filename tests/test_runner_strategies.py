from decimal import Decimal
from functools import partial

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.research.strategies import sma_cross_signals
from smart_trader.runner.strategies import (
    StrategySpec,
    average_true_range,
    closed_bars,
    compute_volume,
    deterministic_key,
    latest_signal,
    load_strategy_specs,
    parse_strategy_item,
    signal_direction,
    stop_prices,
)

CONDITIONS = {"volume_min": "0.01", "volume_step": "0.01", "volume_max": "5", "point_digits": 5}


def bar(ts: int, close: float, *, high: float | None = None, low: float | None = None) -> dict:
    return {
        "t": ts, "o": close, "h": high if high is not None else close + 0.002,
        "l": low if low is not None else close - 0.002, "c": close, "v": 100.0,
    }


def test_parse_strategy_item_and_load_specs():
    spec = parse_strategy_item(" eurusd : h4 : meanrev_rsi/rsi_21_30_80 ")
    assert spec.symbol == "EURUSD"
    assert spec.timeframe == "H4"
    assert spec.family == "meanrev_rsi"
    assert spec.name == "rsi_21_30_80"
    assert spec.label == "meanrev_rsi/rsi_21_30_80"
    assert spec.key == "EURUSD:H4:meanrev_rsi/rsi_21_30_80"
    assert spec.params["period"] == 21
    assert spec.signal_fn is not None

    specs = load_strategy_specs(["EURUSD:H1:trend_sma/sma_10_50", "", "XAUUSD:D1:breakout_donchian/donchian_20_10"])
    assert [item.key for item in specs] == [
        "EURUSD:H1:trend_sma/sma_10_50", "XAUUSD:D1:breakout_donchian/donchian_20_10",
    ]
    assert load_strategy_specs([]) == ()

    for bad in ("EURUSD:trend_sma/sma_10_50", "EURUSD:H1:trend_sma", "EURUSD:H1:nope/nope"):
        with pytest.raises(ConfigError):
            parse_strategy_item(bad)
    with pytest.raises(ConfigError, match="timeframe"):
        parse_strategy_item("EURUSD:M5:trend_sma/sma_10_50")
    with pytest.raises(ConfigError, match="Duplicate"):
        load_strategy_specs(["EURUSD:H1:trend_sma/sma_10_50", "eurusd:H1:trend_sma/sma_10_50"])


def test_closed_bars_drops_in_progress_and_sorts():
    now = 10_800.0
    step = 3600
    candles = [
        bar(step * 1, 1.10), bar(step * 2, 1.11), bar(step * 3, 1.12),  # 3*3600 + 3600 = 14400 > now
    ]
    result = closed_bars(candles, "H1", now)
    assert [item.time.timestamp() for item in result] == [3600, 7200]
    assert result[0].close == 1.10
    assert result[0].bid_open == result[0].ask_open == 1.10

    # Exactly at the close boundary the bar counts as closed.
    assert len(closed_bars(candles, "H1", step * 4)) == 3
    assert closed_bars([{"bad": 1}, bar(3600, 1.1)], "H1", now)[0].close == 1.1
    with pytest.raises(ConfigError):
        closed_bars(candles, "M7", now)


def test_latest_signal_and_direction():
    spec = StrategySpec(
        "EURUSD", "H1", "trend_sma", "sma_3_5", {"fast": 3, "slow": 5},
        partial(sma_cross_signals, fast=3, slow=5),
    )
    now = 20 * 3600 + 1
    rising = closed_bars([bar(i * 3600 + 3600, 1.0 + i * 0.01) for i in range(8)], "H1", now)
    assert latest_signal(spec, rising) == 1.0
    assert signal_direction(latest_signal(spec, rising)) == 1
    falling = closed_bars([bar(i * 3600 + 3600, 1.2 - i * 0.01) for i in range(8)], "H1", now)
    assert latest_signal(spec, falling) == -1.0
    assert signal_direction(latest_signal(spec, falling)) == -1
    short = closed_bars([bar(3600, 1.0), bar(7200, 1.1)], "H1", now)
    assert latest_signal(spec, short) == 0.0
    assert signal_direction(0.0) == 0
    assert signal_direction("invalid") == 0
    assert latest_signal(StrategySpec("EURUSD", "H1", "x", "y"), rising) == 0.0


def test_average_true_range():
    now = 100_000.0
    bars = closed_bars([
        bar(3600, 10.0, high=11.0, low=9.0),   # range 2
        bar(7200, 12.0, high=13.0, low=10.5),  # TR max(2.5, 3, 0.5) = 3
        bar(10800, 11.0, high=12.0, low=9.5),  # TR max(2.5, 0, 2.5) = 2.5
    ], "H1", now)
    assert average_true_range(bars, 2) == pytest.approx((3.0 + 2.5) / 2)
    assert average_true_range(bars, 3) is None  # needs period + 1 bars
    flat = closed_bars([bar(3600, 10.0, high=10.0, low=10.0), bar(7200, 10.0, high=10.0, low=10.0)], "H1", now)
    assert average_true_range(flat, 1) is None


def test_stop_prices_buy_and_sell_with_quantization():
    atr = Decimal("0.001")
    entry = Decimal("1.100254")
    buy = stop_prices("buy", entry, atr, stop_multiplier=Decimal("2"),
                      reward_ratio=Decimal("2"), point_digits=5)
    assert buy is not None
    sl, tp = buy
    assert Decimal(sl) < entry < Decimal(tp)
    assert sl == "1.09825"  # 1.100254 - 0.002 = 1.098254 rounded half up to 5 digits
    assert tp == "1.10425"  # 1.100254 + 0.004 = 1.104254 rounded half up to 5 digits
    sell = stop_prices("sell", entry, atr, stop_multiplier=Decimal("2"),
                       reward_ratio=Decimal("2"), point_digits=5)
    assert sell is not None
    sl_s, tp_s = sell
    assert sl_s == "1.10225"
    assert tp_s == "1.09625"
    assert Decimal(tp_s) < entry < Decimal(sl_s)

    # With 2 fractional digits a 0.001 ATR cannot place valid stops around the entry.
    assert stop_prices("buy", Decimal("1.10"), atr, stop_multiplier=Decimal("2"),
                       reward_ratio=Decimal("2"), point_digits=2) is None
    assert stop_prices("buy", Decimal("0"), atr, stop_multiplier=Decimal("2"),
                       reward_ratio=Decimal("2"), point_digits=5) is None
    assert stop_prices("hold", Decimal("1.1"), atr, stop_multiplier=Decimal("2"),
                       reward_ratio=Decimal("2"), point_digits=5) is None


def test_compute_volume_respects_risk_step_and_bounds():
    # 10000 equity * 0.5% = 50 USD risk; 0.01 lots * 100000 * 0.0025 = 2.5 USD per 0.01 lot
    volume = compute_volume(
        equity=Decimal("10000"), risk_pct=Decimal("0.5"), stop_distance=Decimal("0.0025"),
        contract_size=Decimal("100000"), quote_rate=Decimal("1"), conditions=CONDITIONS,
    )
    assert volume == Decimal("0.2")
    # Below the minimum volume -> None
    assert compute_volume(
        equity=Decimal("100"), risk_pct=Decimal("0.5"), stop_distance=Decimal("0.01"),
        contract_size=Decimal("100000"), quote_rate=Decimal("1"), conditions=CONDITIONS,
    ) is None
    # Step alignment and max cap
    aligned = compute_volume(
        equity=Decimal("10000"), risk_pct=Decimal("1"), stop_distance=Decimal("0.013"),
        contract_size=Decimal("100000"), quote_rate=Decimal("1"), conditions=CONDITIONS,
    )
    assert aligned == Decimal("0.07")  # 7.69 lots floor-aligned to 0.01
    capped = compute_volume(
        equity=Decimal("1000000"), risk_pct=Decimal("50"), stop_distance=Decimal("0.002"),
        contract_size=Decimal("100000"), quote_rate=Decimal("1"), conditions=CONDITIONS,
    )
    assert capped == Decimal("5")
    assert compute_volume(
        equity=Decimal("0"), risk_pct=Decimal("1"), stop_distance=Decimal("0.01"),
        contract_size=Decimal("100000"), quote_rate=Decimal("1"), conditions=CONDITIONS,
    ) is None


def test_deterministic_key_is_stable_and_valid():
    key = deterministic_key("EURUSD:H1:trend_sma/sma_10_50", 1_800_000_000, "open:buy")
    assert key == deterministic_key("EURUSD:H1:trend_sma/sma_10_50", 1_800_000_000, "open:buy")
    assert key != deterministic_key("EURUSD:H1:trend_sma/sma_10_50", 1_800_000_001, "open:buy")
    assert key != deterministic_key("EURUSD:H1:trend_sma/sma_10_50", 1_800_000_000, "open:sell")
    assert key.startswith("run-") and len(key) == 36
    assert all(char.isalnum() or char in "._~-" for char in key)
