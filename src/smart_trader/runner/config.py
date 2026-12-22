"""Strategy runner settings loaded from the environment over `.env`."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..exness.config import load_env_file
from ..exness.errors import ConfigError
from .strategies import StrategySpec, load_strategy_specs

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off", ""}
MODES = ("paper", "demo", "signal")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


@dataclass(frozen=True)
class RunnerSettings:
    enabled: bool = False
    mode: str = "paper"
    strategies: tuple[StrategySpec, ...] = ()
    db_path: Path = Path("data/runner.sqlite")
    interval_s: float = 15.0
    lookback_bars: int = 600
    initial_balance: Decimal = Decimal("3000")
    paper_currency: str = "USD"
    paper_leverage: Decimal = Decimal("2000")
    risk_per_trade_pct: Decimal = Decimal("0.5")
    atr_period: int = 14
    atr_stop_multiplier: Decimal = Decimal("2.0")
    take_profit_rr: Decimal = Decimal("2.0")
    report_path: Path = Path("data/runner_report.md")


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


def _decimal(values: dict, name: str, default: Decimal, *, allow_zero: bool = False) -> Decimal:
    raw = _value(values, name, str(default))
    try:
        number = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ConfigError(f"{name} must be a decimal number, got {raw!r}") from None
    if not number.is_finite() or number < 0 or (not allow_zero and number == 0):
        kind = "non-negative decimal" if allow_zero else "positive decimal"
        raise ConfigError(f"{name} must be a {kind} number, got {raw!r}")
    return number


def _int(values: dict, name: str, default: int, *, minimum: int, maximum: int | None = None) -> int:
    raw = _value(values, name, str(default))
    try:
        number = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from None
    if number < minimum or (maximum is not None and number > maximum):
        bound = f"between {minimum} and {maximum}" if maximum is not None else f">= {minimum}"
        raise ConfigError(f"{name} must be {bound}, got {number}")
    return number


def _float(values: dict, name: str, default: float, *, minimum: float, allow_equal: bool = False) -> float:
    raw = _value(values, name, str(default))
    try:
        number = float(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ConfigError(f"{name} must be a finite number, got {raw!r}")
    if number < minimum or (not allow_equal and number == minimum):
        bound = f">= {minimum:g}" if allow_equal else f"> {minimum:g}"
        raise ConfigError(f"{name} must be {bound}, got {raw!r}")
    return number


def _path(values: dict, name: str, default: str, base_dir: Path) -> Path:
    raw = _value(values, name, default)
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = base_dir / path
    return path


def load_runner_settings(env_file: Path, base_dir: Path | None = None) -> RunnerSettings:
    values = load_env_file(env_file)
    base = Path(base_dir or env_file.parent or Path.cwd())
    mode = _value(values, "RUNNER_MODE", "paper").lower()
    if mode not in MODES:
        raise ConfigError(f"RUNNER_MODE must be one of {', '.join(MODES)}, got {mode!r}")
    raw_strategies = _value(values, "RUNNER_STRATEGIES", "")
    items = [item for item in raw_strategies.split(",") if item.strip()]
    strategies = load_strategy_specs(items)
    currency = _value(values, "RUNNER_PAPER_CURRENCY", "USD").upper()
    if not CURRENCY_RE.fullmatch(currency):
        raise ConfigError(f"RUNNER_PAPER_CURRENCY must be a 3-letter currency code, got {currency!r}")
    return RunnerSettings(
        enabled=_bool(values, "RUNNER_ENABLED", False),
        mode=mode,
        strategies=strategies,
        db_path=_path(values, "RUNNER_DB_PATH", "data/runner.sqlite", base),
        interval_s=_float(values, "RUNNER_INTERVAL_S", 15.0, minimum=0.0),
        lookback_bars=_int(values, "RUNNER_LOOKBACK_BARS", 600, minimum=50, maximum=5000),
        initial_balance=_decimal(values, "RUNNER_INITIAL_BALANCE", Decimal("3000")),
        paper_currency=currency,
        paper_leverage=_decimal(values, "RUNNER_PAPER_LEVERAGE", Decimal("2000")),
        risk_per_trade_pct=_decimal(values, "RUNNER_RISK_PER_TRADE_PCT", Decimal("0.5")),
        atr_period=_int(values, "RUNNER_ATR_PERIOD", 14, minimum=2, maximum=500),
        atr_stop_multiplier=_decimal(values, "RUNNER_ATR_STOP_MULTIPLIER", Decimal("2.0")),
        take_profit_rr=_decimal(values, "RUNNER_TAKE_PROFIT_RR", Decimal("2.0")),
        report_path=_path(values, "RUNNER_REPORT_PATH", "data/runner_report.md", base),
    )
