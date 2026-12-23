from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.exness.signing import TEST_VECTOR
from smart_trader.live.config import (
    STAGE_CAPS,
    effective_desk_settings,
    effective_intelligence_settings,
    effective_risk_settings,
    effective_runner_settings,
    isolated_paths,
    load_live_profile,
    load_live_settings,
    risk_adjustments,
    static_checks,
)
from smart_trader.live.service import build_live_service


class DummySession:
    def __init__(self):
        self.config = SimpleNamespace(account_id="123456789")
        self.calls = []


BASE_LIVE_ENV = {
    "EXN_API_KEY": "test-api-key",
    "EXN_PRIVATE_KEY": TEST_VECTOR["private_key_hex"],
    "EXN_ACCOUNT_ID": "123456789",
    "EXN_DISCOVERY_BASE_URL": "https://api.exness.com",
    "DESK_HOST": "127.0.0.1",
    "DESK_PORT": "8000",
    "DESK_WATCHLIST": "EURUSD",
    "DESK_DB_PATH": "data/desk.sqlite",
    "DESK_TRADING_ENABLED": "0",
    "RISK_ENABLED": "1",
    "RISK_KILL_SWITCH_FILE": "data/KILL_SWITCH",
    "RISK_REQUIRE_STOP_LOSS": "1",
    "RISK_REQUIRE_TAKE_PROFIT": "1",
    "RISK_MAX_RISK_PER_TRADE_PCT": "1.0",
    "RISK_MAX_POSITIONS": "5",
    "RISK_MAX_POSITIONS_PER_INSTRUMENT": "1",
    "RISK_MAX_PENDING_ORDERS": "10",
    "RISK_MAX_NOTIONAL_RATIO": "5.0",
    "RISK_MAX_MARGIN_RATIO": "0.5",
    "RISK_MAX_DAILY_LOSS_PCT": "3.0",
    "RISK_MAX_QUOTE_AGE_S": "15",
    "RUNNER_ENABLED": "0",
    "RUNNER_MODE": "paper",
    "RUNNER_STRATEGIES": "",
    "RUNNER_DB_PATH": "data/runner.sqlite",
    "RUNNER_REPORT_PATH": "data/runner_report.md",
    "INTEL_ENABLED": "1",
    "INTEL_DB_PATH": "data/intelligence.sqlite",
    "INTEL_REPORT_DIR": "data/intel_reports",
    "INTEL_MODEL_DIR": "data/models",
    "INTEL_LLM_ENABLED": "0",
    "LIVE_STAGE": "1",
    "LIVE_STATE_DIR": "data/live",
    "LIVE_TRADING_ACK": "0",
}


def write_live_env(path: Path, **overrides) -> Path:
    values = {**BASE_LIVE_ENV, **overrides}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    return path


def test_load_live_settings_defaults_overrides_and_validation(tmp_path, monkeypatch):
    for key in list(__import__("os").environ):
        if key.startswith("LIVE_"):
            monkeypatch.delenv(key, raising=False)
    env_path = tmp_path / ".env.real"
    env_path.write_text("", encoding="utf-8")
    default = load_live_settings(env_path, base_dir=tmp_path)
    assert default.stage == 1 and default.stage_name == "observation"
    assert default.caps == STAGE_CAPS[1]
    assert default.state_dir == (tmp_path / "data" / "live").resolve()
    assert default.trading_ack is False
    assert default.require_real_account is True
    assert default.observation_start is None

    custom = tmp_path / "custom.env"
    custom.write_text(
        "\n".join([
            "LIVE_STAGE=2",
            "LIVE_STATE_DIR=state",
            "LIVE_TRADING_ACK=1",
            "LIVE_REQUIRE_REAL_ACCOUNT=0",
            "LIVE_OBSERVATION_START=2026-12-01T00:00:00Z",
            "LIVE_MIN_OBSERVATION_DAYS=7",
            "LIVE_MIN_CLOSED_DEALS=3",
        ]) + "\n",
        encoding="utf-8",
    )
    loaded = load_live_settings(custom, base_dir=tmp_path)
    assert loaded.stage == 2 and loaded.stage_name == "standard"
    assert loaded.state_dir == (tmp_path / "state").resolve()
    assert loaded.trading_ack is True
    assert loaded.require_real_account is False
    assert loaded.observation_start.year == 2026 and loaded.observation_start.month == 12
    assert loaded.min_observation_days == 7 and loaded.min_closed_deals == 3

    for bad_line in (
        "LIVE_STAGE=4",
        "LIVE_STAGE=0",
        "LIVE_TRADING_ACK=maybe",
        "LIVE_OBSERVATION_START=not-a-date",
        "LIVE_MIN_OBSERVATION_DAYS=-1",
    ):
        bad = tmp_path / "bad.env"
        bad.write_text(bad_line + "\n", encoding="utf-8")
        with pytest.raises(ConfigError):
            load_live_settings(bad, base_dir=tmp_path)


def test_load_live_profile_requires_dedicated_file_and_ignores_ambient_env(tmp_path, monkeypatch):
    with pytest.raises(ConfigError, match="not found"):
        load_live_profile(tmp_path / ".env.real")
    env_path = write_live_env(tmp_path / ".env.real")
    write_live_env(tmp_path / ".env")
    with pytest.raises(ConfigError, match="dedicated env file"):
        load_live_profile(tmp_path / ".env")
    # A file literally named .env is rejected even if it contains credentials.

    monkeypatch.setenv("EXN_ACCOUNT_ID", "999999")
    monkeypatch.setenv("DESK_TRADING_ENABLED", "1")
    monkeypatch.setenv("RISK_ENABLED", "0")
    monkeypatch.setenv("RUNNER_MODE", "demo")
    monkeypatch.setenv("LIVE_STAGE", "3")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ambient-key")
    profile = load_live_profile(env_path, base_dir=tmp_path)
    assert profile.config.account_id == "123456789"
    assert profile.desk_settings.trading_enabled is False
    assert profile.risk_settings.enabled is True
    assert profile.runner_settings.mode == "paper"
    assert profile.live.stage == 1
    assert profile.intelligence_settings.llm_api_key is None
    # The ambient variables are restored after the isolated load.
    assert __import__("os").environ["DESK_TRADING_ENABLED"] == "1"
    assert __import__("os").environ["ANTHROPIC_API_KEY"] == "ambient-key"


def test_effective_paths_desk_runner_intel_and_risk_caps(tmp_path):
    env_path = write_live_env(tmp_path / ".env.real")
    profile = load_live_profile(env_path, base_dir=tmp_path)
    paths = isolated_paths(profile.live)
    state = (tmp_path / "data" / "live").resolve()
    assert paths.state_dir == state
    assert paths.desk_db == state / "desk.sqlite"
    assert paths.runner_db == state / "runner.sqlite"
    assert paths.intel_db == state / "intelligence.sqlite"
    assert paths.kill_switch == state / "KILL_SWITCH"
    assert paths.reports_dir == state / "reports"
    assert paths.models_dir == state / "models"
    assert paths.cache_dir == state / ".cache"
    assert paths.access_point_cache == state / ".cache" / "access_point.json"
    assert paths.candles_cache == state / ".cache" / "candles"

    effective_risk = effective_risk_settings(profile)
    caps = STAGE_CAPS[1]
    assert effective_risk.enabled is True
    assert effective_risk.require_stop_loss is True and effective_risk.require_take_profit is True
    assert effective_risk.kill_switch_file == paths.kill_switch
    assert effective_risk.max_risk_per_trade_pct == caps.max_risk_per_trade_pct
    assert effective_risk.max_positions == caps.max_positions
    assert effective_risk.max_pending_orders == caps.max_pending_orders
    assert effective_risk.max_notional_ratio == caps.max_notional_ratio
    assert effective_risk.max_margin_ratio == caps.max_margin_ratio
    assert effective_risk.max_daily_loss_pct == caps.max_daily_loss_pct
    assert effective_risk.max_quote_age_s == caps.max_quote_age_s
    adjustments = risk_adjustments(profile)
    assert any("max_risk_per_trade_pct" in item for item in adjustments)
    assert any("max_positions" in item for item in adjustments)

    strict_env = write_live_env(
        tmp_path / "strict" / ".env.real",
        RISK_MAX_RISK_PER_TRADE_PCT="0.1",
        RISK_MAX_POSITIONS="1",
        RISK_MAX_PENDING_ORDERS="1",
        RISK_MAX_NOTIONAL_RATIO="0.5",
        RISK_MAX_MARGIN_RATIO="0.1",
        RISK_MAX_DAILY_LOSS_PCT="0.5",
        RISK_MAX_QUOTE_AGE_S="5",
    )
    strict = load_live_profile(strict_env, base_dir=strict_env.parent)
    strict_risk = effective_risk_settings(strict)
    assert strict_risk.max_risk_per_trade_pct == Decimal("0.1")
    assert strict_risk.max_positions == 1
    assert strict_risk.max_notional_ratio == Decimal("0.5")
    assert strict_risk.max_quote_age_s == 5.0
    assert risk_adjustments(strict) == []

    zero_env = write_live_env(
        tmp_path / "zero" / ".env.real",
        RISK_MAX_RISK_PER_TRADE_PCT="0",
        RISK_MAX_POSITIONS="0",
        RISK_MAX_PENDING_ORDERS="0",
        RISK_MAX_NOTIONAL_RATIO="0",
        RISK_MAX_MARGIN_RATIO="0",
        RISK_MAX_DAILY_LOSS_PCT="0",
        RISK_MAX_QUOTE_AGE_S="0",
    )
    zero = load_live_profile(zero_env, base_dir=zero_env.parent)
    zero_risk = effective_risk_settings(zero)
    assert zero_risk.max_risk_per_trade_pct == caps.max_risk_per_trade_pct
    assert zero_risk.max_positions == caps.max_positions
    assert zero_risk.max_daily_loss_pct == caps.max_daily_loss_pct
    assert zero_risk.max_quote_age_s == caps.max_quote_age_s
    assert len(risk_adjustments(zero)) >= 6

    assert effective_desk_settings(profile).db_path == paths.desk_db
    assert effective_desk_settings(profile).trading_enabled is False
    assert effective_runner_settings(profile).db_path == paths.runner_db
    assert effective_runner_settings(profile).report_path == paths.reports_dir / "runner_report.md"
    assert effective_intelligence_settings(profile).db_path == paths.intel_db
    assert effective_intelligence_settings(profile).report_dir == paths.reports_dir
    assert effective_intelligence_settings(profile).model_dir == paths.models_dir

    armed_ack = write_live_env(
        tmp_path / "armed" / ".env.real", DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="1",
    )
    armed = load_live_profile(armed_ack, base_dir=armed_ack.parent)
    assert effective_desk_settings(armed).trading_enabled is True
    no_ack = write_live_env(
        tmp_path / "noack" / ".env.real", DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="0",
    )
    assert effective_desk_settings(
        load_live_profile(no_ack, base_dir=no_ack.parent)
    ).trading_enabled is False


def test_static_checks_flag_isolation_runner_risk_trading_and_kill_switch(tmp_path):
    base_env = write_live_env(tmp_path / "base" / ".env.real")
    base = load_live_profile(base_env, base_dir=base_env.parent)
    checks = {item["name"]: item for item in static_checks(base)}
    assert checks["env_file"]["status"] == "pass"
    assert checks["state_isolation"]["status"] == "pass"
    assert checks["runner_mode"]["status"] == "pass"
    assert checks["risk_gates"]["status"] == "pass"
    assert checks["required_exits"]["status"] == "pass"
    assert checks["risk_limits"]["status"] == "warn"
    assert checks["trading_gate"]["status"] == "pass"
    assert "read-only" in checks["trading_gate"]["detail"]
    assert checks["kill_switch"]["status"] == "pass"

    no_ack_env = write_live_env(
        tmp_path / "noack" / ".env.real", DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="0",
    )
    no_ack = {item["name"]: item for item in static_checks(
        load_live_profile(no_ack_env, base_dir=no_ack_env.parent)
    )}
    assert no_ack["trading_gate"]["status"] == "fail"

    ack_only_env = write_live_env(
        tmp_path / "ackonly" / ".env.real", DESK_TRADING_ENABLED="0", LIVE_TRADING_ACK="1",
    )
    ack_only = {item["name"]: item for item in static_checks(
        load_live_profile(ack_only_env, base_dir=ack_only_env.parent)
    )}
    assert ack_only["trading_gate"]["status"] == "warn"

    armed_env = write_live_env(
        tmp_path / "armed" / ".env.real", DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="1",
    )
    armed = {item["name"]: item for item in static_checks(
        load_live_profile(armed_env, base_dir=armed_env.parent)
    )}
    assert armed["trading_gate"]["status"] == "pass"
    assert "armed" in armed["trading_gate"]["detail"]

    unsafe_env = write_live_env(
        tmp_path / "unsafe" / ".env.real",
        RISK_ENABLED="0",
        RISK_REQUIRE_STOP_LOSS="0",
        RUNNER_MODE="demo",
    )
    unsafe = {item["name"]: item for item in static_checks(
        load_live_profile(unsafe_env, base_dir=unsafe_env.parent)
    )}
    assert unsafe["risk_gates"]["status"] == "fail"
    assert unsafe["required_exits"]["status"] == "fail"
    assert unsafe["runner_mode"]["status"] == "fail"

    collision_env = write_live_env(
        tmp_path / "collision" / ".env.real", LIVE_STATE_DIR="data",
    )
    (collision_env.parent / ".env").write_text("EXN_API_KEY=demo\n", encoding="utf-8")
    collision = {item["name"]: item for item in static_checks(
        load_live_profile(collision_env, base_dir=collision_env.parent)
    )}
    assert collision["state_isolation"]["status"] == "fail"
    assert "overlaps" in collision["state_isolation"]["detail"]

    isolated_env = write_live_env(tmp_path / "isolated" / ".env.real")
    sibling = isolated_env.parent / ".env"
    sibling.write_text("DESK_DB_PATH=data/desk.sqlite\n", encoding="utf-8")
    isolated = {item["name"]: item for item in static_checks(
        load_live_profile(isolated_env, base_dir=isolated_env.parent)
    )}
    assert isolated["state_isolation"]["status"] == "pass"

    kill_env_path = write_live_env(tmp_path / "kill" / ".env.real")
    kill_profile = load_live_profile(kill_env_path, base_dir=kill_env_path.parent)
    kill_profile.paths.kill_switch.parent.mkdir(parents=True, exist_ok=True)
    kill_profile.paths.kill_switch.write_text('{"active": true}\n', encoding="utf-8")
    kill = {item["name"]: item for item in static_checks(kill_profile)}
    assert kill["kill_switch"]["status"] == "fail"


def test_build_live_service_uses_isolated_paths_and_refuses_unsafe_profiles(tmp_path):
    env_path = write_live_env(
        tmp_path / "live" / ".env.real",
        DESK_TRADING_ENABLED="1",
        LIVE_TRADING_ACK="1",
    )
    profile = load_live_profile(env_path, base_dir=env_path.parent)
    service = build_live_service(profile, session=DummySession())
    paths = profile.paths
    assert service.store.path == paths.desk_db
    assert service.cache.path == paths.access_point_cache
    assert service.settings.db_path == paths.desk_db
    assert service.settings.trading_enabled is True
    assert service.trading.enabled is True
    assert service.risk_settings.kill_switch_file == paths.kill_switch
    assert service.risk_settings.max_positions == STAGE_CAPS[1].max_positions
    assert service.runner_settings.db_path == paths.runner_db
    assert service.runner_settings.report_path == paths.reports_dir / "runner_report.md"
    assert service.intel_settings.db_path == paths.intel_db
    assert service.intel_settings.report_dir == paths.reports_dir
    assert service.intel_settings.model_dir == paths.models_dir
    assert service.paper.path == paths.runner_db

    for name, overrides in {
        "disabled_risk": {"RISK_ENABLED": "0"},
        "unacked_trading": {"DESK_TRADING_ENABLED": "1", "LIVE_TRADING_ACK": "0"},
        "demo_runner": {"RUNNER_MODE": "demo"},
    }.items():
        sub = tmp_path / name
        sub.mkdir()
        bad_env = write_live_env(sub / ".env.real", **overrides)
        bad = load_live_profile(bad_env, base_dir=sub)
        with pytest.raises(ConfigError, match="Live profile is not ready"):
            build_live_service(bad, session=DummySession())
