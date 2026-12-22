from decimal import Decimal
from pathlib import Path

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.risk.config import RiskSettings, load_risk_settings

RISK_ENV_VARS = (
    "RISK_ENABLED", "RISK_KILL_SWITCH_FILE", "RISK_REQUIRE_STOP_LOSS",
    "RISK_REQUIRE_TAKE_PROFIT", "RISK_MAX_RISK_PER_TRADE_PCT", "RISK_MAX_POSITIONS",
    "RISK_MAX_POSITIONS_PER_INSTRUMENT", "RISK_MAX_PENDING_ORDERS", "RISK_MAX_NOTIONAL_RATIO",
    "RISK_MAX_MARGIN_RATIO", "RISK_MAX_DAILY_LOSS_PCT", "RISK_MAX_QUOTE_AGE_S",
)


def clear_env(monkeypatch):
    for name in RISK_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    settings = load_risk_settings(env_file)
    assert settings.enabled is True
    assert settings.require_stop_loss is True
    assert settings.require_take_profit is True
    assert settings.max_risk_per_trade_pct == Decimal("1.0")
    assert settings.max_positions == 5
    assert settings.max_positions_per_instrument == 1
    assert settings.max_pending_orders == 10
    assert settings.max_notional_ratio == Decimal("5.0")
    assert settings.max_margin_ratio == Decimal("0.5")
    assert settings.max_daily_loss_pct == Decimal("3.0")
    assert settings.max_quote_age_s == 15.0
    assert settings.kill_switch_file == tmp_path / "data" / "KILL_SWITCH"


def test_file_and_environment_overrides(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "RISK_ENABLED=0\n"
        "RISK_REQUIRE_STOP_LOSS=false\n"
        "RISK_REQUIRE_TAKE_PROFIT=off\n"
        "RISK_MAX_RISK_PER_TRADE_PCT=0.5\n"
        "RISK_MAX_POSITIONS=3\n"
        "RISK_MAX_POSITIONS_PER_INSTRUMENT=0\n"
        "RISK_MAX_PENDING_ORDERS=4\n"
        "RISK_MAX_NOTIONAL_RATIO=2.5\n"
        "RISK_MAX_MARGIN_RATIO=0\n"
        "RISK_MAX_DAILY_LOSS_PCT=0\n"
        "RISK_MAX_QUOTE_AGE_S=30\n"
        "RISK_KILL_SWITCH_FILE=custom/KILL\n",
        encoding="utf-8",
    )
    settings = load_risk_settings(env_file)
    assert settings.enabled is False
    assert settings.require_stop_loss is False
    assert settings.require_take_profit is False
    assert settings.max_risk_per_trade_pct == Decimal("0.5")
    assert settings.max_positions == 3
    assert settings.max_positions_per_instrument == 0
    assert settings.max_pending_orders == 4
    assert settings.max_notional_ratio == Decimal("2.5")
    assert settings.max_margin_ratio == Decimal("0")
    assert settings.max_daily_loss_pct == Decimal("0")
    assert settings.max_quote_age_s == 30.0
    assert settings.kill_switch_file == tmp_path / "custom" / "KILL"

    monkeypatch.setenv("RISK_MAX_POSITIONS", "9")
    assert load_risk_settings(env_file).max_positions == 9


@pytest.mark.parametrize("line", [
    "RISK_ENABLED=maybe\n",
    "RISK_REQUIRE_STOP_LOSS=2\n",
    "RISK_MAX_RISK_PER_TRADE_PCT=-1\n",
    "RISK_MAX_RISK_PER_TRADE_PCT=abc\n",
    "RISK_MAX_POSITIONS=-2\n",
    "RISK_MAX_QUOTE_AGE_S=-5\n",
])
def test_invalid_values_raise_config_error(tmp_path, monkeypatch, line):
    clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(line, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_risk_settings(env_file)


def test_settings_defaults_construct_without_env(tmp_path):
    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH")
    assert settings.enabled is True
    assert isinstance(settings.kill_switch_file, Path)
