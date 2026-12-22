from decimal import Decimal

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.runner.config import load_runner_settings

ENV_NAMES = (
    "RUNNER_ENABLED", "RUNNER_MODE", "RUNNER_STRATEGIES", "RUNNER_DB_PATH",
    "RUNNER_INTERVAL_S", "RUNNER_LOOKBACK_BARS", "RUNNER_INITIAL_BALANCE",
    "RUNNER_PAPER_CURRENCY", "RUNNER_PAPER_LEVERAGE", "RUNNER_RISK_PER_TRADE_PCT",
    "RUNNER_ATR_PERIOD", "RUNNER_ATR_STOP_MULTIPLIER", "RUNNER_TAKE_PROFIT_RR",
    "RUNNER_REPORT_PATH",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_runner_settings_defaults(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    settings = load_runner_settings(env_file)
    assert settings.enabled is False
    assert settings.mode == "paper"
    assert settings.strategies == ()
    assert settings.db_path == tmp_path / "data" / "runner.sqlite"
    assert settings.report_path == tmp_path / "data" / "runner_report.md"
    assert settings.interval_s == 15.0
    assert settings.lookback_bars == 600
    assert settings.initial_balance == Decimal("3000")
    assert settings.paper_currency == "USD"
    assert settings.paper_leverage == Decimal("2000")
    assert settings.risk_per_trade_pct == Decimal("0.5")
    assert settings.atr_period == 14
    assert settings.atr_stop_multiplier == Decimal("2.0")
    assert settings.take_profit_rr == Decimal("2.0")


def test_runner_settings_file_and_env_overrides(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "RUNNER_ENABLED=yes\n"
        "RUNNER_MODE=SIGNAL\n"
        "RUNNER_STRATEGIES=eurusd:h4:meanrev_rsi/rsi_21_30_80, XAUUSD:H1:trend_sma/sma_50_200\n"
        "RUNNER_DB_PATH=custom/runner.db\n"
        "RUNNER_INTERVAL_S=5\n"
        "RUNNER_LOOKBACK_BARS=800\n"
        "RUNNER_INITIAL_BALANCE=10000\n"
        "RUNNER_PAPER_CURRENCY=eur\n"
        "RUNNER_PAPER_LEVERAGE=500\n"
        "RUNNER_RISK_PER_TRADE_PCT=0.25\n"
        "RUNNER_ATR_PERIOD=21\n"
        "RUNNER_ATR_STOP_MULTIPLIER=1.5\n"
        "RUNNER_TAKE_PROFIT_RR=3\n"
        "RUNNER_REPORT_PATH=reports/runner.md\n",
        encoding="utf-8",
    )
    settings = load_runner_settings(env_file)
    assert settings.enabled is True
    assert settings.mode == "signal"
    assert [spec.key for spec in settings.strategies] == [
        "EURUSD:H4:meanrev_rsi/rsi_21_30_80", "XAUUSD:H1:trend_sma/sma_50_200",
    ]
    assert settings.db_path == tmp_path / "custom" / "runner.db"
    assert settings.interval_s == 5.0
    assert settings.lookback_bars == 800
    assert settings.initial_balance == Decimal("10000")
    assert settings.paper_currency == "EUR"
    assert settings.paper_leverage == Decimal("500")
    assert settings.risk_per_trade_pct == Decimal("0.25")
    assert settings.atr_period == 21
    assert settings.atr_stop_multiplier == Decimal("1.5")
    assert settings.take_profit_rr == Decimal("3")
    assert settings.report_path == tmp_path / "reports" / "runner.md"

    monkeypatch.setenv("RUNNER_MODE", "paper")
    monkeypatch.setenv("RUNNER_ENABLED", "0")
    monkeypatch.setenv("RUNNER_DB_PATH", str(tmp_path / "absolute" / "runner.db"))
    overridden = load_runner_settings(env_file)
    assert overridden.mode == "paper"
    assert overridden.enabled is False
    assert overridden.db_path == tmp_path / "absolute" / "runner.db"


@pytest.mark.parametrize("text, expected", [
    ("RUNNER_MODE=live\n", "RUNNER_MODE"),
    ("RUNNER_ENABLED=maybe\n", "RUNNER_ENABLED"),
    ("RUNNER_INTERVAL_S=0\n", "RUNNER_INTERVAL_S"),
    ("RUNNER_INTERVAL_S=abc\n", "RUNNER_INTERVAL_S"),
    ("RUNNER_LOOKBACK_BARS=10\n", "RUNNER_LOOKBACK_BARS"),
    ("RUNNER_LOOKBACK_BARS=99999\n", "RUNNER_LOOKBACK_BARS"),
    ("RUNNER_INITIAL_BALANCE=0\n", "RUNNER_INITIAL_BALANCE"),
    ("RUNNER_PAPER_CURRENCY=US\n", "RUNNER_PAPER_CURRENCY"),
    ("RUNNER_PAPER_LEVERAGE=-1\n", "RUNNER_PAPER_LEVERAGE"),
    ("RUNNER_RISK_PER_TRADE_PCT=0\n", "RUNNER_RISK_PER_TRADE_PCT"),
    ("RUNNER_ATR_PERIOD=1\n", "RUNNER_ATR_PERIOD"),
    ("RUNNER_ATR_STOP_MULTIPLIER=0\n", "RUNNER_ATR_STOP_MULTIPLIER"),
    ("RUNNER_TAKE_PROFIT_RR=nope\n", "RUNNER_TAKE_PROFIT_RR"),
    ("RUNNER_STRATEGIES=EURUSD:H1:unknown/strategy\n", "Unknown strategy"),
    ("RUNNER_STRATEGIES=EURUSD:M5:trend_sma/sma_50_200\n", "timeframe"),
    ("RUNNER_STRATEGIES=EURUSD:H1\n", "Invalid strategy"),
    ("RUNNER_STRATEGIES=EURUSD:H1:trend_sma/sma_50_200,EURUSD:H1:trend_sma/sma_50_200\n", "Duplicate"),
])
def test_runner_settings_invalid_values(tmp_path, text, expected):
    env_file = tmp_path / ".env"
    env_file.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=expected):
        load_runner_settings(env_file)
