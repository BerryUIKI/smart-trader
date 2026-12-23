from __future__ import annotations

import json
from pathlib import Path

from smart_trader.exness.errors import ApiError, TransportError
from smart_trader.exness.signing import TEST_VECTOR
from smart_trader.live.config import load_live_profile
from smart_trader.live.preflight import (
    mask_account_id,
    run_preflight,
    summarize_account,
)

NOW = 1_800_000_000.0


def write_live_env(path: Path, **overrides) -> Path:
    values = {
        "EXN_API_KEY": "test-api-key",
        "EXN_PRIVATE_KEY": TEST_VECTOR["private_key_hex"],
        "EXN_ACCOUNT_ID": "123456789",
        "EXN_DISCOVERY_BASE_URL": "https://api.exness.com",
        "LIVE_STATE_DIR": "data/live",
    }
    values.update(overrides)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    return path


class FakeSession:
    def __init__(self, details=None, snapshot=None, errors=None, connect_error=None):
        self.details = details
        self.snapshot = snapshot
        self.errors = dict(errors or {})
        self.connect_error = connect_error
        self.calls = []
        self.from_cache = False

    def connect(self, refresh=False):
        self.calls.append(("CONNECT",))
        if self.connect_error is not None:
            raise self.connect_error
        return "https://ap.example"

    def get_json(self, path):
        self.calls.append(("GET", path))
        for suffix, error in self.errors.items():
            if path.endswith(suffix):
                raise error
        if path.endswith("/account"):
            return self.details
        if path.endswith("/snapshot"):
            return self.snapshot
        raise AssertionError(f"unexpected path: {path}")


REAL_DETAILS = {
    "account_id": "123456789",
    "account_type": "Raw Spread",
    "is_demo": False,
    "settings": {
        "currency": "USD", "leverage": "200", "margin_call_level": "60",
        "stopout_level": "0", "trade_mode": "enabled", "account_status": "active",
    },
}
DEMO_DETAILS = {**REAL_DETAILS, "is_demo": True}
SNAPSHOT = {
    "account_state": {
        "balance": "1000", "equity": "1010", "used_margin": "50", "leverage": "200",
    },
    "positions": [
        {"position_id": "7", "instrument": "EURUSD", "direction": "buy", "volume": "0.01",
         "open_price": "1.1000", "profit": "10"},
    ],
    "orders": [
        {"order_id": "8", "instrument": "EURUSD", "order_type": "limit", "direction": "buy",
         "volume": "0.01", "price": "1.0500", "state": "placed"},
    ],
}


def profile_for(tmp_path, name="live", **overrides):
    env_path = write_live_env(tmp_path / name / ".env.real", **overrides)
    return load_live_profile(env_path, base_dir=env_path.parent)


def checks_by_name(result):
    return {item["name"]: item for item in result["checks"]}


def test_preflight_offline_passes_safe_profiles_and_marks_warnings(tmp_path):
    read_only = profile_for(tmp_path, "read")
    result = run_preflight(read_only, check_account=False, clock=lambda: NOW)
    assert result["ok"] is True
    assert result["profile"] == "live"
    assert result["checked_at"] == NOW
    assert result["account"] is None
    assert result["account_id_masked"] == "*****6789"
    checks = checks_by_name(result)
    assert checks["risk_limits"]["status"] == "warn"
    assert checks["trading_gate"]["status"] == "pass"
    assert "read-only" in checks["trading_gate"]["detail"]
    assert "account_connection" not in checks

    armed = profile_for(
        tmp_path, "armed", DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="1",
    )
    result = run_preflight(armed, check_account=False, clock=lambda: NOW)
    assert result["ok"] is True
    assert "armed" in checks_by_name(result)["trading_gate"]["detail"]

    unsafe = profile_for(tmp_path, "unsafe", RISK_ENABLED="0")
    result = run_preflight(unsafe, check_account=False, clock=lambda: NOW)
    assert result["ok"] is False
    assert checks_by_name(result)["risk_gates"]["status"] == "fail"


def test_preflight_readonly_account_checks_pass_real_account(tmp_path):
    profile = profile_for(
        tmp_path, "armed", DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="1",
    )
    session = FakeSession(REAL_DETAILS, SNAPSHOT)
    result = run_preflight(profile, session=session, clock=lambda: NOW)
    assert result["ok"] is True
    checks = checks_by_name(result)
    for name in (
        "account_connection", "account_details", "account_identity", "account_is_demo",
        "account_trade_mode", "account_status", "account_snapshot",
    ):
        assert checks[name]["status"] == "pass", (name, checks[name])
    assert "real account" in checks["account_is_demo"]["detail"]
    account = result["account"]
    assert account["account_id_masked"] == "*****6789"
    assert account["is_demo"] is False
    assert account["free_margin"] == "960"
    assert account["margin_level"] == "2020.00"
    assert account["position_count"] == 1 and account["order_count"] == 1
    assert account["positions"][0]["instrument"] == "EURUSD"
    assert "position_id" not in account["positions"][0]
    assert "123456789" not in json.dumps(result)
    assert session.calls == [
        ("CONNECT",),
        ("GET", "/v1/configuration/accounts/123456789/account"),
        ("GET", "/v1/trading/accounts/123456789/snapshot"),
    ]


def test_preflight_detects_demo_account_identity_and_trading_status(tmp_path):
    armed = profile_for(
        tmp_path, "armed", DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="1",
    )
    result = run_preflight(armed, session=FakeSession(DEMO_DETAILS, SNAPSHOT), clock=lambda: NOW)
    assert result["ok"] is False
    assert checks_by_name(result)["account_is_demo"]["status"] == "fail"

    demo_allowed = profile_for(
        tmp_path, "demo_allowed",
        DESK_TRADING_ENABLED="1", LIVE_TRADING_ACK="1", LIVE_REQUIRE_REAL_ACCOUNT="0",
    )
    result = run_preflight(
        demo_allowed, session=FakeSession(DEMO_DETAILS, SNAPSHOT), clock=lambda: NOW,
    )
    assert result["ok"] is True
    assert checks_by_name(result)["account_is_demo"]["status"] == "warn"

    wrong_identity = {**REAL_DETAILS, "account_id": "987654321"}
    result = run_preflight(
        armed, session=FakeSession(wrong_identity, SNAPSHOT), clock=lambda: NOW,
    )
    assert result["ok"] is False
    assert checks_by_name(result)["account_identity"]["status"] == "fail"

    disabled_settings = {
        **REAL_DETAILS,
        "settings": {**REAL_DETAILS["settings"], "trade_mode": "trading_disabled",
                     "account_status": "close_only"},
    }
    result = run_preflight(
        armed, session=FakeSession(disabled_settings, SNAPSHOT), clock=lambda: NOW,
    )
    assert result["ok"] is False
    checks = checks_by_name(result)
    assert checks["account_trade_mode"]["status"] == "fail"
    assert checks["account_status"]["status"] == "fail"

    read_only = profile_for(tmp_path, "read")
    result = run_preflight(
        read_only, session=FakeSession(disabled_settings, SNAPSHOT), clock=lambda: NOW,
    )
    assert result["ok"] is True
    checks = checks_by_name(result)
    assert checks["account_trade_mode"]["status"] == "warn"
    assert checks["account_status"]["status"] == "warn"

    missing_demo = {key: value for key, value in REAL_DETAILS.items() if key != "is_demo"}
    result = run_preflight(
        read_only, session=FakeSession(missing_demo, SNAPSHOT), clock=lambda: NOW,
    )
    assert result["ok"] is False
    assert checks_by_name(result)["account_is_demo"]["status"] == "fail"


def test_preflight_reports_connection_and_api_failures_as_checks(tmp_path):
    profile = profile_for(tmp_path, "live")
    session = FakeSession(
        REAL_DETAILS, SNAPSHOT, connect_error=TransportError("network down"),
    )
    result = run_preflight(profile, session=session, clock=lambda: NOW)
    assert result["ok"] is False
    assert checks_by_name(result)["account_connection"]["status"] == "fail"
    assert session.calls == [("CONNECT",)]

    session = FakeSession(
        REAL_DETAILS, SNAPSHOT, errors={"/account": ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")},
    )
    result = run_preflight(profile, session=session, clock=lambda: NOW)
    assert result["ok"] is False
    checks = checks_by_name(result)
    assert checks["account_details"]["status"] == "fail"
    assert checks["account_snapshot"]["status"] == "pass"
    assert result["account"] is None

    session = FakeSession(
        REAL_DETAILS, SNAPSHOT, errors={"/snapshot": ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")},
    )
    result = run_preflight(profile, session=session, clock=lambda: NOW)
    assert result["ok"] is False
    checks = checks_by_name(result)
    assert checks["account_details"]["status"] == "pass"
    assert checks["account_snapshot"]["status"] == "fail"
    assert result["account"] is None


def test_mask_and_summarize_helpers():
    assert mask_account_id("123456789") == "*****6789"
    assert mask_account_id("1234") == "****"
    assert mask_account_id("") == "—"
    summary = summarize_account({"account_id": "123456789", "is_demo": False}, {})
    assert summary["account_id_masked"] == "*****6789"
    assert summary["free_margin"] is None and summary["margin_level"] is None
