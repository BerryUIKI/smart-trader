"""Strategy specifications: parse runner config, compute closed-bar signals, ATR stops and sizing."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from functools import lru_cache
from typing import Callable, Sequence

from ..exness.errors import ConfigError
from ..exness.market_data import TIMEFRAME_SECONDS
from ..research.data import Bar
from ..research.strategies import Candidate, build_candidates
from ..risk.pricing import dec, num
from ..trading.validation import validate_instrument

RUNNER_TIMEFRAMES = ("H1", "H4", "D1")
MAX_STRATEGIES = 50


@dataclass(frozen=True)
class StrategySpec:
    symbol: str
    timeframe: str
    family: str
    name: str
    params: dict = field(default_factory=dict, compare=False, hash=False)
    signal_fn: Callable[[Sequence[Bar]], list[float]] | None = field(default=None, compare=False, hash=False)

    @property
    def label(self) -> str:
        return f"{self.family}/{self.name}"

    @property
    def key(self) -> str:
        return f"{self.symbol}:{self.timeframe}:{self.label}"


@lru_cache(maxsize=1)
def candidate_registry() -> dict[str, Candidate]:
    return {candidate.label: candidate for candidate in build_candidates()}


def parse_strategy_item(item: str) -> StrategySpec:
    text = (item or "").strip()
    parts = [part.strip() for part in text.split(":")]
    if len(parts) != 3 or not all(parts):
        raise ConfigError(
            f"Invalid strategy {item!r}: expected SYMBOL:TIMEFRAME:FAMILY/NAME, "
            "for example EURUSD:H4:meanrev_rsi/rsi_21_30_80"
        )
    symbol = validate_instrument(parts[0])
    timeframe = parts[1].upper()
    if timeframe not in RUNNER_TIMEFRAMES:
        raise ConfigError(
            f"Invalid strategy {item!r}: timeframe must be one of {', '.join(RUNNER_TIMEFRAMES)}"
        )
    strategy = parts[2].lower()
    registry = candidate_registry()
    candidate = registry.get(strategy)
    if candidate is None:
        families = ", ".join(sorted({label.split("/", 1)[0] for label in registry}))
        raise ConfigError(
            f"Unknown strategy {strategy!r} in {item!r}; families: {families}. "
            "Use FAMILY/NAME, for example trend_sma/sma_50_200 or meanrev_rsi/rsi_21_30_80"
        )
    return StrategySpec(
        symbol=symbol,
        timeframe=timeframe,
        family=candidate.family,
        name=candidate.name,
        params=dict(candidate.params),
        signal_fn=candidate.signal_fn,
    )


def load_strategy_specs(items: Sequence[str]) -> tuple[StrategySpec, ...]:
    specs: list[StrategySpec] = []
    seen: set[str] = set()
    for item in items:
        if not str(item or "").strip():
            continue
        spec = parse_strategy_item(str(item))
        if spec.key in seen:
            raise ConfigError(f"Duplicate strategy configuration: {spec.key}")
        seen.add(spec.key)
        specs.append(spec)
    if len(specs) > MAX_STRATEGIES:
        raise ConfigError(f"At most {MAX_STRATEGIES} strategies can be configured")
    return tuple(specs)


def closed_bars(candles: Sequence[dict], timeframe: str, now: float) -> list[Bar]:
    """Convert stored bid candles into research Bars, keeping only closed candles."""
    step = TIMEFRAME_SECONDS.get(timeframe)
    if step is None:
        raise ConfigError(f"Unsupported timeframe: {timeframe!r}")
    bars: list[Bar] = []
    for row in candles or []:
        if not isinstance(row, dict):
            continue
        try:
            ts_open = int(row["t"])
            open_price = float(row["o"])
            high = float(row["h"])
            low = float(row["l"])
            close = float(row["c"])
            volume = float(row.get("v") or 0.0)
        except (KeyError, TypeError, ValueError):
            continue
        if ts_open + step > now:
            continue  # still forming or future
        bars.append(Bar(
            time=datetime.fromtimestamp(ts_open, timezone.utc),
            open=open_price, high=high, low=low, close=close, volume=volume,
            bid_open=open_price, ask_open=open_price,
        ))
    bars.sort(key=lambda bar: bar.time)
    return bars


def signal_direction(value) -> int:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    if number > 0.0:
        return 1
    if number < 0.0:
        return -1
    return 0


def latest_signal(spec: StrategySpec, bars: Sequence[Bar]) -> float:
    if not bars or spec.signal_fn is None:
        return 0.0
    signals = spec.signal_fn(bars)
    if not signals:
        return 0.0
    return float(signals[-1])


def average_true_range(bars: Sequence[Bar], period: int) -> float | None:
    """Simple average of the last `period` true ranges; needs at least `period + 1` bars."""
    if period < 1 or len(bars) < period + 1:
        return None
    ranges: list[float] = []
    for index in range(1, len(bars)):
        bar = bars[index]
        previous_close = bars[index - 1].close
        true_range = max(
            bar.high - bar.low,
            abs(bar.high - previous_close),
            abs(bar.low - previous_close),
        )
        ranges.append(true_range)
    window = ranges[-period:]
    value = sum(window) / len(window)
    return value if value > 0.0 else None


def _price_text(value: Decimal, point_digits) -> str:
    if isinstance(point_digits, int) and not isinstance(point_digits, bool) and point_digits >= 0:
        quantum = Decimal(1).scaleb(-point_digits)
        value = value.quantize(quantum, rounding=ROUND_HALF_UP)
    return num(value) or "0"


def stop_prices(side: str, entry: Decimal, atr_value: Decimal, *, stop_multiplier: Decimal,
                reward_ratio: Decimal, point_digits=None) -> tuple[str, str] | None:
    """ATR-based stop-loss and take-profit prices quantized to the instrument precision."""
    if side not in ("buy", "sell") or entry <= 0 or atr_value <= 0:
        return None
    distance = atr_value * stop_multiplier
    if distance <= 0:
        return None
    if side == "buy":
        sl, tp = entry - distance, entry + distance * reward_ratio
    else:
        sl, tp = entry + distance, entry - distance * reward_ratio
    if sl <= 0 or tp <= 0:
        return None
    sl_text = _price_text(sl, point_digits)
    tp_text = _price_text(tp, point_digits)
    sl_d, tp_d = dec(sl_text), dec(tp_text)
    if sl_d is None or tp_d is None:
        return None
    if side == "buy" and not (sl_d < entry < tp_d):
        return None
    if side == "sell" and not (tp_d < entry < sl_d):
        return None
    return sl_text, tp_text


def compute_volume(*, equity: Decimal, risk_pct: Decimal, stop_distance: Decimal,
                   contract_size: Decimal, quote_rate: Decimal, conditions: dict) -> Decimal | None:
    """Position size from risk budget and stop distance, rounded down to volume_step."""
    if equity <= 0 or risk_pct <= 0 or stop_distance <= 0 or contract_size <= 0 or quote_rate <= 0:
        return None
    risk_amount = equity * risk_pct / Decimal("100")
    per_unit_risk = stop_distance * contract_size * quote_rate
    if per_unit_risk <= 0:
        return None
    raw = risk_amount / per_unit_risk
    min_volume = dec(conditions.get("volume_min"))
    step = dec(conditions.get("volume_step"))
    max_volume = dec(conditions.get("volume_max"))
    if min_volume is None or min_volume <= 0:
        min_volume = Decimal("0.01")
    if step is None or step <= 0:
        step = min_volume
    if raw < min_volume:
        return None
    units = ((raw - min_volume) / step).to_integral_value(rounding=ROUND_FLOOR)
    volume = min_volume + step * units
    if max_volume is not None and max_volume > 0 and volume > max_volume:
        if max_volume < min_volume:
            return None
        max_units = ((max_volume - min_volume) / step).to_integral_value(rounding=ROUND_FLOOR)
        volume = min_volume + step * max_units
    if volume <= 0:
        return None
    return volume


def deterministic_key(spec_key: str, bar_ts: int, action: str) -> str:
    """Stable idempotency key for one strategy/bar/action intent."""
    digest = hashlib.sha256(f"{spec_key}|{int(bar_ts)}|{action}".encode("utf-8")).hexdigest()[:32]
    return f"run-{digest}"
