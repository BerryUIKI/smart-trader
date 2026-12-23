from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from smart_trader.exness.signing import TEST_VECTOR
from smart_trader.live.config import load_live_profile
from smart_trader.live.observation import evaluate_observation
from smart_trader.live.preflight import summarize_account
from smart_trader.live.report import build_live_report
from smart_trader.live.status import build_status
from smart_trader.risk.audit import RiskAuditLog
from smart_trader.trading.audit import TradingAuditLog
from smart_trader.trading.history import TradingHistoryStore

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc).timestamp()
OBS_START = "2026-11-01T00:00:00Z"
DAY_START = datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc).timestamp()


def write_live_env(path: Path, **overrides) -> Path:
    values = {
        "EXN_API_KEY": "test-api-key",
        "EXN_PRIVATE_KEY": TEST_VECTOR["private_key_hex"],
        "EXN_ACCOUNT_ID": "123456789",
        "EXN_DISCOVERY_BASE_URL": "https://api.exness.com",
        "LIVE_STATE_DIR": "data/live",
        "DESK_TRADING_ENABLED": "1",
        "LIVE_TRADING_ACK": "1",
        "LIVE_OBSERVATION_START": OBS_START,
        "LIVE_MIN_OBSERVATION_DAYS": "14",
        "LIVE_MIN_CLOSED_DEALS": "2",
    }
    values.update(overrides)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    return path


def make_profile(tmp_path, name="live", **overrides):
    env_path = write_live_env(tmp_path / name / ".env.real", **overrides)
    return load_live_profile(env_path, base_dir=env_path.parent)


REAL_DETAILS = {
    "account_id": "123456789",
    "account_type": "Raw Spread",
    "is_demo": False,
    "settings": {
        "currency": "USD", "leverage": "200", "trade_mode": "enabled",
        "account_status": "active",
    },
}
SNAPSHOT = {
    "account_state": {"balance": "1000", "equity": "1010", "used_margin": "50"},
    "positions": [
        {"position_id": "7", "instrument": "EURUSD", "direction": "buy",
         "volume": "0.01", "open_price": "1.1000", "profit": "10"},
    ],
    "orders": [],
}


class StubAudit:
    def __init__(self, items):
        self.items = items

    def list(self, limit=50):
        return list(self.items)[:limit]


class StubRiskAudit:
    def __init__(self, items):
        self.items = items

    def list(self, limit=50):
        return list(self.items)[:limit]


class StubHistory:
    def __init__(self, items):
        self.items = items

    def list_deals(self, limit=100):
        return list(self.items)[:limit]


def populate_live_db(profile):
    paths = profile.paths
    paths.desk_db.parent.mkdir(parents=True, exist_ok=True)
    audit = TradingAuditLog(paths.desk_db)
    risk_audit = RiskAuditLog(paths.desk_db)
    history = TradingHistoryStore(paths.desk_db)
    audit.record(
        "live-key-open", "open_position",
        {"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
        ack={"operation_id": "9001"}, status="confirmed", now=NOW - 7200,
    )
    audit.record(
        "live-key-close", "close_position",
        {"position_id": "77", "volume": "0.01"},
        ack={"operation_id": "9002"}, status="confirmed", now=NOW - 3600,
    )
    risk_audit.record(
        action="open_position", source="manual", instrument="EURUSD", side="buy",
        volume="0.01", approved=True, now=NOW - 7300,
    )
    risk_audit.record(
        action="open_position", source="manual", instrument="EURUSD", side="buy",
        volume="0.01", approved=False, reasons=["max positions reached", "daily loss"],
        now=NOW - 3500,
    )
    history.save_deals([
        {
            "event_time": "2026-12-23T09:00:00Z",
            "deal": {"deal_id": "1", "type": "open", "instrument": "EURUSD",
                     "direction": "buy", "volume": "0.01", "price": "1.1000"},
        },
        {
            "event_time": "2026-12-23T10:00:00Z",
            "deal": {"deal_id": "2", "type": "close", "instrument": "EURUSD",
                     "direction": "buy", "volume": "0.01", "price": "1.1020",
                     "profit": {"amount": "5.5"}},
        },
        {
            "event_time": "2026-12-23T11:00:00Z",
            "deal": {"deal_id": "3", "type": "close", "instrument": "EURUSD",
                     "direction": "sell", "volume": "0.01", "price": "1.0980",
                     "profit": {"amount": "-1.5"}},
        },
    ], now=NOW)


def test_observation_period_metrics_and_ready_to_scale(tmp_path):
    profile = make_profile(tmp_path)
    populate_live_db(profile)
    observation = evaluate_observation(profile, now=NOW)
    assert observation["stage"] == {"number": 1, "name": "observation"}
    assert observation["next_stage"] == {"number": 2, "name": "standard"}
    assert observation["observation_started_at"] == "2026-11-01T00:00:00Z"
    assert observation["observation_days"] > 14
    metrics = observation["metrics"]
    assert metrics["operations_total"] == 2
    assert metrics["operations_confirmed"] == 2
    assert metrics["operations_errors"] == 0
    assert metrics["closed_deals"] == 2
    assert metrics["deals_total"] == 3
    assert metrics["realized_pnl"] == 4.0
    assert metrics["risk_approved"] == 1 and metrics["risk_rejected"] == 1
    assert metrics["risk_top_reasons"]["max positions reached"] == 1
    checks = {item["name"]: item for item in observation["checks"]}
    assert all(item["ok"] for item in observation["checks"])
    assert checks["observation_period"]["ok"] is True
    assert checks["closed_deals"]["ok"] is True
    assert checks["profile_safety"]["ok"] is True
    assert observation["all_checks_passed"] is True
    assert observation["ready_to_scale"] is True
    assert "LIVE_STAGE=2" in observation["recommended_action"]


def test_observation_derives_start_from_first_operation_and_fails_blocking_checks(tmp_path):
    profile = make_profile(tmp_path, "start", LIVE_OBSERVATION_START="", LIVE_MIN_OBSERVATION_DAYS="1")
    first_op = NOW - 2 * 86400
    audit = StubAudit([
        {"status": "confirmed", "created_at": first_op + 10},
        {"status": "pending", "created_at": first_op + 20},
        {"status": "failed", "created_at": first_op + 30},
    ])
    risk_audit = StubRiskAudit([
        {"approved": True, "ts": first_op, "reasons": []},
        {"approved": False, "ts": first_op, "reasons": ["quote stale"]},
    ])
    history = StubHistory([
        {"deal": {"type": "close", "profit": {"amount": "1.25"}}},
        {"deal": {"type": "open"}},
    ])
    observation = evaluate_observation(
        profile, now=NOW, audit=audit, risk_audit=risk_audit, history=history,
    )
    assert observation["observation_started_at"] is not None
    assert observation["observation_days"] == 2.0
    checks = {item["name"]: item for item in observation["checks"]}
    assert checks["observation_period"]["ok"] is True
    assert checks["closed_deals"]["ok"] is False
    assert checks["operation_errors"]["ok"] is False
    assert checks["pending_operations"]["ok"] is False
    assert observation["ready_to_scale"] is False
    assert "pending_operations" in observation["recommended_action"]
    assert observation["metrics"]["realized_pnl"] == 1.25

    empty = evaluate_observation(profile, now=NOW, audit=StubAudit([]), history=StubHistory([]))
    empty_checks = {item["name"]: item for item in empty["checks"]}
    assert empty["observation_started_at"] is None
    assert empty_checks["observation_period"]["ok"] is False
    assert empty_checks["closed_deals"]["ok"] is False

    max_profile = make_profile(
        tmp_path, "max", LIVE_STAGE="3", LIVE_MIN_CLOSED_DEALS="0",
    )
    max_obs = evaluate_observation(
        profile=max_profile, now=NOW, audit=StubAudit([]),
        risk_audit=StubRiskAudit([]), history=StubHistory([]),
    )
    assert max_obs["at_max_stage"] is True
    assert max_obs["next_stage"] is None
    assert max_obs["ready_to_scale"] is False
    assert "Maximum live stage" in max_obs["recommended_action"]


def test_build_status_reports_isolation_risk_and_trading_state(tmp_path):
    profile = make_profile(tmp_path)
    populate_live_db(profile)
    status = build_status(profile, now=NOW)
    assert status["profile"] == "live"
    assert status["state_dir"] == str(profile.live.state_dir)
    assert status["stage"]["number"] == 1
    assert status["stage"]["next_stage"] == {"number": 2, "name": "standard"}
    assert status["trading"] == {
        "configured_enabled": True,
        "ack": True,
        "effective_enabled": True,
        "read_only": False,
    }
    assert status["runner"]["live_execution"] is False
    assert status["risk"]["effective"]["max_positions"] == 1
    assert status["risk"]["configured"]["max_positions"] == 5
    assert status["risk"]["adjustments"]
    assert status["caps"]["max_risk_per_trade_pct"] == "0.25"
    assert status["observation"]["ready_to_scale"] is True
    assert status["ok"] is True

    fresh = make_profile(tmp_path, "fresh")
    fresh_status = build_status(fresh, now=NOW)
    assert fresh_status["observation"]["observation_started_at"] == OBS_START
    assert not fresh.paths.desk_db.exists()


def test_daily_live_report_contains_sections_metrics_and_no_raw_ids(tmp_path):
    profile = make_profile(tmp_path)
    populate_live_db(profile)
    account = summarize_account(REAL_DETAILS, SNAPSHOT)
    result = build_live_report(
        profile, account_provider=lambda: account, now=NOW,
    )
    assert result["kind"] == "live_daily_report"
    assert result["day"] == "2026-12-23"
    assert result["account_error"] is None
    content = result["content_md"]
    assert "# SmartTrader Live Daily Report" in content
    assert "## Live safety checks" in content
    assert "## Risk limits (effective live stage caps)" in content
    assert "## Observation and scaling" in content
    assert "## Account and exposure" in content
    assert "## Trading activity" in content
    assert "Trading gate: ARMED" in content
    assert "*****6789" in content
    assert "123456789" not in content
    assert "position_id" not in content
    assert "deal_id" not in content
    assert "client_request_id" not in content
    assert "max positions reached" in content
    assert "Realized P&L from cached close deals: 4.0" in content
    assert "LIVE_STAGE=2" in content
    assert "not investment advice" in content
    path = profile.paths.reports_dir / "live_2026-12-23.md"
    assert result["path"] == str(path)
    assert path.read_text(encoding="utf-8") == content
    assert result["metrics"]["operations_confirmed"] == 2
    assert result["metrics"]["operations_today"] == 2
    assert result["metrics"]["risk_rejected_today"] == 1
    assert result["metrics"]["closed_deals"] == 2
    assert result["metrics"]["realized_pnl"] == 4.0
    assert result["status"]["observation"]["ready_to_scale"] is True


def test_daily_live_report_handles_offline_and_account_error(tmp_path):
    profile = make_profile(tmp_path)
    populate_live_db(profile)
    offline = build_live_report(profile, now=NOW)
    assert offline["account"] is None and offline["account_error"] is None
    assert "Account snapshot not included" in offline["content_md"]
    assert "## Trading activity" in offline["content_md"]

    def failing_account():
        raise RuntimeError("account API unavailable")

    failed = build_live_report(profile, account_provider=failing_account, now=NOW)
    assert failed["account"] is None
    assert failed["account_error"] == "RuntimeError: account API unavailable"
    assert "RuntimeError: account API unavailable" in failed["content_md"]
    assert (profile.paths.reports_dir / "live_2026-12-23.md").exists()
