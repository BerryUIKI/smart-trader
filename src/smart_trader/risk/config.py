"""Risk-gate settings loaded from the environment over `.env`.

Numeric limits set to 0 are disabled. All monetary and ratio limits use Decimal.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..exness.config import load_env_file
from ..exness.errors import ConfigError

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off", ""}


@dataclass(frozen=True)
class RiskSettings:
    enabled: bool = True
    kill_switch_file: Path = Path("data/KILL_SWITCH")
    require_stop_loss: bool = True
    require_take_profit: bool = True
    max_risk_per_trade_pct: Decimal = Decimal("1.0")
    max_positions: int = 5
    max_positions_per_instrument: int = 1
    max_pending_orders: int = 10
    max_notional_ratio: Decimal = Decimal("5.0")
    max_margin_ratio: Decimal = Decimal("0.5")
    max_daily_loss_pct: Decimal = Decimal("3.0")
    max_quote_age_s: float = 15.0


def _value(values: dict, name: str, default: str) -> str:
    env_value = os.environ.get(name)
    if env_value is not None and env_value.strip() != "":
        return env_value.strip()
    return (values.get(name) or default).strip()


def _bool(values: dict, name: str, default: bool) -> bool:
    raw = _value(values, name, "1" if default else "0").lower()
    if raw in _TRUTHY:
        return True
    if raw in _FALSY:
        return False
    raise ConfigError(f"{name} must be a boolean (1/0, true/false, yes/no, on/off), got {raw!r}")


def _decimal(values: dict, name: str, default: Decimal) -> Decimal:
    raw = _value(values, name, str(default))
    try:
        number = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ConfigError(f"{name} must be a non-negative decimal number, got {raw!r}") from None
    if not number.is_finite() or number < 0:
        raise ConfigError(f"{name} must be a non-negative decimal number, got {raw!r}")
    return number


def _int(values: dict, name: str, default: int) -> int:
    raw = _value(values, name, str(default))
    try:
        number = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a non-negative integer, got {raw!r}") from None
    if number < 0:
        raise ConfigError(f"{name} must be a non-negative integer, got {raw!r}")
    return number


def _float(values: dict, name: str, default: float) -> float:
    raw = _value(values, name, str(default))
    try:
        number = float(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a non-negative number, got {raw!r}") from None
    if number < 0:
        raise ConfigError(f"{name} must be a non-negative number, got {raw!r}")
    return number


def load_risk_settings(env_file: Path, base_dir: Path | None = None) -> RiskSettings:
    values = load_env_file(env_file)
    kill_raw = _value(values, "RISK_KILL_SWITCH_FILE", "data/KILL_SWITCH")
    kill_path = Path(kill_raw).expanduser()
    if not kill_path.is_absolute():
        kill_path = (base_dir or env_file.parent or Path.cwd()) / kill_path
    return RiskSettings(
        enabled=_bool(values, "RISK_ENABLED", True),
        kill_switch_file=kill_path,
        require_stop_loss=_bool(values, "RISK_REQUIRE_STOP_LOSS", True),
        require_take_profit=_bool(values, "RISK_REQUIRE_TAKE_PROFIT", True),
        max_risk_per_trade_pct=_decimal(values, "RISK_MAX_RISK_PER_TRADE_PCT", Decimal("1.0")),
        max_positions=_int(values, "RISK_MAX_POSITIONS", 5),
        max_positions_per_instrument=_int(values, "RISK_MAX_POSITIONS_PER_INSTRUMENT", 1),
        max_pending_orders=_int(values, "RISK_MAX_PENDING_ORDERS", 10),
        max_notional_ratio=_decimal(values, "RISK_MAX_NOTIONAL_RATIO", Decimal("5.0")),
        max_margin_ratio=_decimal(values, "RISK_MAX_MARGIN_RATIO", Decimal("0.5")),
        max_daily_loss_pct=_decimal(values, "RISK_MAX_DAILY_LOSS_PCT", Decimal("3.0")),
        max_quote_age_s=_float(values, "RISK_MAX_QUOTE_AGE_S", 15.0),
    )
