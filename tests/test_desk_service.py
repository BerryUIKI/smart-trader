from dataclasses import replace
from datetime import datetime, timezone
import time
from pathlib import Path

import pytest

from smart_trader.data.store import Store
from smart_trader.desk.config import DeskSettings, load_desk_settings
from smart_trader.desk.service import DeskService
from smart_trader.exness.config import Config
from smart_trader.exness.errors import ApiError, ConfigError
from smart_trader.exness.signing import TEST_VECTOR, load_signing_key
from smart_trader.intelligence.config import IntelligenceSettings
from smart_trader.risk.config import RiskSettings
from smart_trader.runner.config import RunnerSettings
from smart_trader.runner.strategies import load_strategy_specs


class FakeConfig:
    account_id = "123456"


class FakeSession:
    def __init__(self, responses=None):
        self.config = FakeConfig()
        self.responses = dict(responses or {})
        self.calls = []
        self.access_point = "https://ap.example"

    def connect(self, refresh=False):
        return self.access_point

    def get_json(self, path_with_query):
        self.calls.append(path_with_query)
        for suffix, value in self.responses.items():
            if suffix in path_with_query:
                if isinstance(value, Exception):
                    raise value
                return value
        raise AssertionError(f"unexpected path: {path_with_query}")


def make_service(tmp_path, responses, *, ttl=0.0, risk_settings=None, runner_settings=None,
                 intelligence_settings=None):
    session = FakeSession(responses)
    settings = DeskSettings(
        db_path=tmp_path / "desk.sqlite",
        watchlist=("EURUSD",),
        account_cache_ttl=ttl,
        conditions_ttl=3600.0,
    )
    config = Config(
        api_key="k",
        private_key=load_signing_key(TEST_VECTOR["private_key_hex"]),
        account_id="123456",
        discovery_base_url="https://api.exness.com",
        env_file=tmp_path / ".env",
    )
    store = Store(settings.db_path)
    risk_settings = risk_settings or RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH")
    runner_settings = runner_settings or RunnerSettings(
        db_path=tmp_path / "runner.sqlite", report_path=tmp_path / "runner_report.md",
    )
    intelligence_settings = intelligence_settings or IntelligenceSettings(
        db_path=tmp_path / "intelligence.sqlite",
        report_dir=tmp_path / "intel_reports",
        model_dir=tmp_path / "models",
        market_timeframe="H1",
    )
    service = DeskService(
        config, settings, store=store, session=session, risk_settings=risk_settings,
        runner_settings=runner_settings, intelligence_settings=intelligence_settings,
    )
    return service, session, store


ACCOUNT_RESPONSE = {
    "account_id": "123456",
    "account_type": "Standard",
    "is_demo": True,
    "settings": {
        "currency": "USD", "leverage": "2000", "margin_call_level": "60",
        "stopout_level": "0", "trade_mode": "enabled", "account_status": "active",
    },
}


def test_account_summary_computes_derived_values(tmp_path):
    service, session, _ = make_service(tmp_path, {
        "/123456/account": ACCOUNT_RESPONSE,
        "/snapshot": {
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0", "leverage": "2000"},
            "orders": [], "positions": [],
        },
    })
    summary = service.account_summary()
    assert summary["account"]["is_demo"] is True
    assert summary["account"]["currency"] == "USD"
    assert summary["account"]["leverage"] == "2000"
    assert summary["derived"] == {"free_margin": "3000", "margin_level": None}
    assert summary["positions"] == []
    assert summary["stale"] is False

    # The account-details call is cached; the snapshot is re-fetched when the TTL is 0.
    service.account_summary()
    assert sum(1 for call in session.calls if call.endswith("/account")) == 1
    assert sum(1 for call in session.calls if call.endswith("/snapshot")) == 2


def test_account_summary_with_used_margin(tmp_path):
    service, _, _ = make_service(tmp_path, {
        "/123456/account": ACCOUNT_RESPONSE,
        "/snapshot": {
            "account_state": {"balance": "3000", "equity": "3100", "used_margin": "200", "leverage": "2000"},
            "orders": [{"order_id": "1"}], "positions": [{"position_id": "2"}],
        },
    })
    summary = service.account_summary()
    assert summary["derived"] == {"free_margin": "2900", "margin_level": "1550.00"}
    assert summary["orders"] == [{"order_id": "1"}]
    assert summary["positions"] == [{"position_id": "2"}]


def test_account_summary_returns_stale_cache_on_error(tmp_path):
    service, session, _ = make_service(tmp_path, {
        "/123456/account": ACCOUNT_RESPONSE,
        "/snapshot": {
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0", "leverage": "2000"},
            "orders": [], "positions": [],
        },
    })
    service.account_summary()
    session.responses["/snapshot"] = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
    stale = service.account_summary()
    assert stale["stale"] is True
    assert "503" in stale["error"]
    assert stale["account_state"]["balance"] == "3000"


def test_candles_payload_rejects_bad_input(tmp_path):
    service, _, _ = make_service(tmp_path, {})
    with pytest.raises(ConfigError):
        service.candles_payload("eur usd", "H1")
    with pytest.raises(ConfigError):
        service.candles_payload("EURUSD", "M7")
    with pytest.raises(ConfigError):
        service.candles_payload("EURUSD", "H1", bars=0)


def test_instruments_payload_populates_and_caches_conditions(tmp_path):
    service, session, _ = make_service(tmp_path, {
        "/instruments?": {"instruments": ["EURUSD", "XAUUSD"]},
        "/conditions": {"instrument": "EURUSD", "point_digits": 5, "volume_min": "0.01"},
    })
    payload = service.instruments_payload()
    assert payload["instruments"] == ["EURUSD", "XAUUSD"]
    assert payload["watchlist"] == ["EURUSD"]
    assert payload["conditions"]["EURUSD"]["point_digits"] == 5
    calls_after_first = len(session.calls)
    service.instruments_payload()
    assert len(session.calls) == calls_after_first  # both list and conditions come from SQLite


def test_load_desk_settings_defaults_and_overrides(tmp_path, monkeypatch):
    for name in ("DESK_HOST", "DESK_PORT", "DESK_WATCHLIST", "DESK_DB_PATH", "DESK_TRADING_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    settings = load_desk_settings(env_file)
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert "EURUSD" in settings.watchlist and "XAUUSD" in settings.watchlist
    assert settings.db_path == tmp_path / "data" / "desk.sqlite"
    assert settings.trading_enabled is False

    env_file.write_text(
        "DESK_PORT=8123\nDESK_WATCHLIST= eurusd , xauusd,eurusd \nDESK_DB_PATH=custom/desk.db\n"
        "DESK_TRADING_ENABLED=true\n",
        encoding="utf-8",
    )
    settings = load_desk_settings(env_file)
    assert settings.port == 8123
    assert settings.watchlist == ("EURUSD", "XAUUSD")
    assert settings.db_path == tmp_path / "custom" / "desk.db"
    assert settings.trading_enabled is True

    env_file.write_text("DESK_TRADING_ENABLED=off\n", encoding="utf-8")
    assert load_desk_settings(env_file).trading_enabled is False

    monkeypatch.setenv("DESK_PORT", "9000")
    assert load_desk_settings(env_file).port == 9000

    monkeypatch.delenv("DESK_PORT", raising=False)
    env_file.write_text("DESK_PORT=abc\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_desk_settings(env_file)

    env_file.write_text("DESK_PORT=70000\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_desk_settings(env_file)

    env_file.write_text("DESK_TRADING_ENABLED=maybe\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="DESK_TRADING_ENABLED"):
        load_desk_settings(env_file)


def test_start_filters_watchlist_to_available_instruments(tmp_path):
    service, _, _ = make_service(tmp_path, {
        "/instruments?": {"instruments": ["EURUSD", "XAUUSD"]},
    })
    service.settings = replace(service.settings, watchlist=("EURUSD", "NOTREAL"))
    service.start()
    try:
        assert service.watchlist == ["EURUSD"]
    finally:
        service.stop()


def test_risk_status_and_kill_switch(tmp_path):
    service, _, _ = make_service(tmp_path, {
        "/123456/account": ACCOUNT_RESPONSE,
        "/snapshot": {
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0", "leverage": "2000"},
            "orders": [], "positions": [],
        },
    })
    status = service.risk_status()
    assert status["enabled"] is True
    assert status["kill_switch"]["active"] is False
    assert status["limits"]["require_stop_loss"] is True
    assert status["limits"]["require_take_profit"] is True
    assert status["metrics"]["equity"] == "3000"
    assert status["metrics"]["open_positions"] == 0
    assert status["decisions"] == []

    activated = service.set_kill_switch(True, "manual test")
    assert activated["kill_switch"]["active"] is True
    assert activated["kill_switch"]["reason"] == "manual test"
    assert (tmp_path / "KILL_SWITCH").exists()

    deactivated = service.set_kill_switch(False)
    assert deactivated["kill_switch"]["active"] is False
    assert not (tmp_path / "KILL_SWITCH").exists()


def test_trading_history_and_reconcile_payloads(tmp_path):
    service, _, _ = make_service(tmp_path, {
        "/snapshot": {
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0"},
            "orders": [], "positions": [],
        },
        "/limits": {
            "limits": {
                "rest": {
                    "methods": [
                        {"api_operation_id": "getDealsHistory",
                         "limits": {"history_range_days": 30, "history_age_days": 30}},
                        {"api_operation_id": "getOrdersHistory",
                         "limits": {"history_range_days": 30, "history_age_days": 30}},
                    ]
                }
            }
        },
        "/history/accounts/123456/deals": {
            "items": [{"event_time": "2026-12-22T10:00:00Z",
                       "deal": {"deal_id": "501", "type": "open", "instrument": "EURUSD"}}],
            "has_more": False,
        },
        "/history/accounts/123456/orders": {"items": [], "has_more": False},
    })
    service.history.request_interval = 0.0
    assert service.trading_history() == {"kind": "deals", "items": [], "count": 0}
    with pytest.raises(ConfigError):
        service.trading_history("bogus")
    with pytest.raises(ConfigError):
        service.trading_history("deals", 501)
    with pytest.raises(ConfigError):
        service.trading_history("orders", 0)

    summary = service.trading_reconcile(days=7)
    assert summary["snapshot"] == {"ok": True, "positions": 0, "orders": 0}
    assert summary["history"]["ok"] is True
    assert summary["history"]["deals"]["fetched"] == 1
    assert summary["history"]["deals"]["saved"] == 1
    assert service.trading_history("deals")["count"] == 1
    assert service.trading_history("deals")["items"][0]["deal"]["deal_id"] == "501"
    assert service.trading_history("orders") == {"kind": "orders", "items": [], "count": 0}


def hourly_candles(count=70):
    step = 3600
    now_s = int(time.time())
    current_open = now_s - (now_s % step)
    last_closed_open = current_open - step
    start, end = 1.05, 1.10
    delta = (end - start) / (count - 1)
    candles = []
    for index in range(count):
        close = start + delta * index
        open_price = close - delta
        ts = last_closed_open - (count - 1 - index) * step
        candles.append({
            "time": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "open": f"{open_price:.6f}",
            "high": f"{close + 0.0005:.6f}",
            "low": f"{open_price - 0.0005:.6f}",
            "close": f"{close:.6f}",
            "volume": "100",
        })
    return candles


def test_runner_status_manual_run_report_and_reset(tmp_path):
    conditions = {
        "instrument": "EURUSD", "base_currency": "EUR", "quote_currency": "USD",
        "margin_currency": "EUR", "calc_mode": "forex", "contract_size": "100000",
        "margin_percent": "1", "point_digits": 5, "volume_min": "0.01",
        "volume_step": "0.01", "volume_max": "100", "trade_mode": "enabled",
    }
    runner_settings = RunnerSettings(
        enabled=False, mode="paper",
        strategies=load_strategy_specs(["EURUSD:H1:trend_sma/sma_10_50"]),
        db_path=tmp_path / "runner.sqlite",
        report_path=tmp_path / "runner_report.md",
        lookback_bars=200,
    )
    service, _, _ = make_service(tmp_path, {
        "/instruments?": {"instruments": ["EURUSD"]},
        "/conditions": conditions,
        "/limits": {"limits": {"rest": {"methods": [
            {"api_operation_id": "getCandleHistory", "limits": {"max_candles_per_request": 1000}},
        ]}}},
        "/candles?": {"candles": hourly_candles()},
    }, runner_settings=runner_settings)
    service.quotes.update_tick({"instrument": "EURUSD", "bid": 1.1000, "ask": 1.1002})

    status = service.runner_status()
    assert status["mode"] == "paper" and status["enabled"] is False
    assert len(status["strategies"]) == 1
    assert status["paper"]["stats"]["equity"] == "3000"
    assert status["paper"]["stats"]["trades"] == 0

    summary = service.runner_run()
    assert summary["evaluated"] == 1
    assert summary["errors"] == []
    decision = summary["actions"][0]
    assert decision["action"] == "open" and decision["approved"] is True
    assert decision["volume"] == "0.04"

    status = service.runner_status()
    assert len(status["positions"]) == 1
    assert status["positions"][0]["instrument"] == "EURUSD"
    assert status["positions"][0]["side"] == "buy"
    assert status["strategies"][0]["last_action"] == "open"

    report = service.runner_report()
    assert (tmp_path / "runner_report.md").exists()
    assert report["path"] == str(tmp_path / "runner_report.md")
    assert "## Paper account (simulated)" in report["markdown"]
    assert "trend_sma/sma_10_50" in report["markdown"]

    reset = service.runner_reset()
    assert reset["positions"] == []
    assert service.runner_status()["decisions"] == []
    assert service.runner_status()["paper"]["stats"]["trades"] == 0


def test_intelligence_status_brief_review_and_reports(tmp_path):
    service, _, store = make_service(tmp_path, {
        "/123456/account": ACCOUNT_RESPONSE,
        "/snapshot": {
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0", "leverage": "2000"},
            "orders": [], "positions": [],
        },
    })
    rows = []
    for item in hourly_candles(70):
        ts = int(datetime.fromisoformat(item["time"].replace("Z", "+00:00")).timestamp())
        rows.append({
            "ts": ts, "open": float(item["open"]), "high": float(item["high"]),
            "low": float(item["low"]), "close": float(item["close"]),
            "volume": float(item["volume"]),
        })
    store.upsert_candles("EURUSD", "H1", rows)

    status = service.intelligence_status()
    assert status["enabled"] is True
    assert status["advisory_only"] is True
    assert status["reports"]["total"] == 0
    assert status["models"] == []
    assert status["llm"]["enabled"] is False

    brief = service.intelligence_brief(use_llm=False)
    assert brief["kind"] == "daily_brief"
    assert brief["mode"] == "deterministic"
    assert "EURUSD" in brief["content_md"]
    assert "Advisory only." in brief["content_md"]
    assert brief["context"]["account"]["equity"] == "3000"
    assert "account_id" not in brief["context"]["account"]
    assert brief["context"]["markets"][0]["instrument"] == "EURUSD"
    path = tmp_path / "intel_reports" / f"{brief['context']['day']}_daily_brief.md"
    assert path.exists()
    assert brief["path"] == str(path)

    listed = service.intelligence_reports(kind="daily_brief", limit=5, include_content=False)
    assert listed["count"] == 1
    assert "content_md" not in listed["reports"][0]

    review = service.intelligence_review(limit=10, use_llm=False)
    assert review["kind"] == "trade_review"
    assert review["mode"] == "deterministic"
    assert "Summary metrics" in review["content_md"]
    assert service.intelligence_reports()["count"] == 2
    assert service.intelligence_status()["reports"]["trade_review"] == 1

    with pytest.raises(ConfigError, match="INTEL_LLM_ENABLED"):
        service.intelligence_brief(use_llm=True)
    with pytest.raises(ConfigError, match="timeframe"):
        service.intelligence_review(timeframe="M7")
    with pytest.raises(ConfigError, match="kind"):
        service.intelligence_reports(kind="bogus")
