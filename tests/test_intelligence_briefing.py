from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.intelligence.config import IntelligenceSettings
from smart_trader.intelligence.llm import (
    BRIEF_SYSTEM_PROMPT,
    REVIEW_SYSTEM_PROMPT,
    LLMError,
)
from smart_trader.intelligence.service import IntelligenceService
from smart_trader.intelligence.store import IntelligenceStore
from smart_trader.risk.audit import RiskAuditLog
from smart_trader.runner.store import RunnerStore
from smart_trader.trading.audit import TradingAuditLog
from smart_trader.trading.history import TradingHistoryStore

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc).timestamp()


class FakePaper:
    def stats(self, now=None):
        return {
            "currency": "USD", "initial_balance": "3000", "balance": "3010",
            "equity": "3020", "used_margin": "15", "free_margin": "3005",
            "unrealized_pnl": "10", "realized_pnl": "10", "total_return_pct": "0.67",
            "max_drawdown_pct": "-0.40", "trades": 2, "open_positions": 1,
            "wins": 1, "losses": 1, "win_rate_pct": "50", "profit_factor": "1.5",
        }

    def positions(self):
        return [{
            "position_id": "P1", "strategy": "EURUSD:H1:test/custom", "instrument": "EURUSD",
            "side": "buy", "volume": "0.04", "entry_price": "1.1000",
            "stop_loss_price": "1.0900", "take_profit_price": "1.1200",
            "unrealized_profit": "10.0", "opened_at": NOW - 7200,
        }]

    def closed_positions(self, limit=100):
        return [{
            "position_id": "P2", "strategy": "EURUSD:H1:test/custom", "instrument": "EURUSD",
            "side": "sell", "volume": "0.02", "entry_price": "1.1000",
            "exit_price": "1.0900", "profit": "10.0", "close_reason": "signal",
            "opened_at": NOW - 10800, "closed_at": NOW - 3600,
        }]


class FakeState:
    def snapshot(self):
        return {
            "positions": [{
                "position_id": "900", "instrument": "EURUSD", "direction": "buy",
                "volume": "0.04", "open_price": "1.1000", "stop_loss_price": "1.0900",
                "take_profit_price": "1.1200", "profit": "2.0", "state": "open",
            }],
            "orders": [{
                "order_id": "901", "instrument": "EURUSD", "order_type": "limit",
                "direction": "sell", "volume": "0.01", "price": "1.1300",
                "stop_loss_price": "1.1400", "take_profit_price": "1.1000",
                "state": "placed",
            }],
            "feed": {"connected": True, "snapshot_at": NOW - 10, "last_error": None},
        }


class FakeLLM:
    def __init__(self, text="## Summary from fake LLM\n\nFake narrative.", error=None):
        self.text = text
        self.error = error
        self.calls = []

    def complete(self, *, system, prompt):
        self.calls.append({"system": system, "prompt": prompt})
        if self.error is not None:
            raise self.error
        return {
            "text": self.text, "model": "claude-opus-5-6",
            "stop_reason": "end_turn", "usage": {"input_tokens": 25, "output_tokens": 12},
        }


def _candles(count=90):
    step = 3600
    current_open = int(NOW // step) * step
    rows = []
    price = 1.0700
    for i in range(count + 1):
        when = current_open - (count - i) * step
        price = 1.0700 + 0.01 * (i / (count + 1)) + 0.0015 * ((i % 7) - 3)
        open_price = price - 0.0005
        rows.append({
            "t": when, "o": open_price, "h": price + 0.0008, "l": price - 0.0008,
            "c": price, "v": 100.0 + i,
        })
    return rows


def _account():
    return {
        "account": {
            "account_id": "SECRET-ACCOUNT", "account_type": "Standard", "is_demo": True,
            "currency": "USD", "leverage": "2000",
        },
        "account_state": {"balance": "3000", "equity": "3010", "used_margin": "15", "leverage": "2000"},
        "derived": {"free_margin": "2995", "margin_level": "20066.67"},
        "stale": False,
    }


def build_service(tmp_path, *, settings=None, llm=None, account=None, kill_switch=None,
                  with_data=True):
    db_path = tmp_path / "desk.sqlite"
    trading_audit = TradingAuditLog(db_path)
    risk_audit = RiskAuditLog(db_path)
    history_store = TradingHistoryStore(db_path)
    runner_store = RunnerStore(tmp_path / "runner.sqlite")
    if with_data:
        trading_audit.record(
            "key-open", "create_order",
            {"instrument": "EURUSD", "side": "buy", "type": "market", "volume": "0.04"},
            ack={"operation_id": "9001"}, status="confirmed", now=NOW - 3600,
        )
        trading_audit.record(
            "key-pending", "create_order",
            {"instrument": "EURUSD", "side": "sell", "type": "limit", "volume": "0.01", "price": "1.13"},
            ack={"operation_id": "9002"}, status="pending", now=NOW - 1800,
        )
        risk_audit.record(
            action="open_position", source="strategy:EURUSD:H1:test/custom",
            instrument="EURUSD", side="buy", volume="0.04", approved=True,
            metrics={"equity": "3000"}, request={"instrument": "EURUSD"}, now=NOW - 1700,
        )
        risk_audit.record(
            action="open_position", source="strategy:EURUSD:H1:test/custom",
            instrument="EURUSD", side="buy", volume="0.04", approved=False,
            reasons=["quote is stale"], metrics={"equity": "3000"},
            request={"instrument": "EURUSD"}, now=NOW - 1600,
        )
        runner_store.record_decision(
            strategy="EURUSD:H1:test/custom", instrument="EURUSD", timeframe="H1",
            bar_ts=int(NOW) - 7200, signal="1", action="open", approved=True, reasons=[],
            mode="paper", volume="0.04", price="1.1002", stop_loss="1.0900",
            take_profit="1.1200", reference="P1", now=NOW - 1500,
        )
        runner_store.record_decision(
            strategy="EURUSD:H1:test/custom", instrument="EURUSD", timeframe="H1",
            bar_ts=int(NOW) - 3600, signal="0", action="hold", approved=False,
            reasons=["kill switch active"], mode="paper", now=NOW - 1200,
        )
        history_store.save_deals([{
            "event_time": "2026-12-23T10:00:00Z",
            "deal": {
                "deal_id": "501", "type": "buy", "instrument": "EURUSD",
                "direction": "buy", "volume": "0.01", "price": "1.1000",
                "profit": {"amount": "2.5"}, "commission": "0", "swap": "0",
            },
        }], now=NOW - 2000)
    settings = settings or IntelligenceSettings(
        db_path=tmp_path / "intelligence.sqlite",
        report_dir=tmp_path / "reports",
        model_dir=tmp_path / "models",
        lookback_bars=120,
        market_timeframe="H1",
    )
    if account is None:
        account_provider = _account
    elif callable(account):
        account_provider = account
    else:
        account_provider = lambda: account
    service = IntelligenceService(
        settings,
        store=IntelligenceStore(settings.db_path),
        trading_audit=trading_audit,
        risk_audit=risk_audit,
        runner_store=runner_store,
        history_store=history_store,
        paper=FakePaper(),
        trading_state=FakeState(),
        account_provider=account_provider,
        quotes_provider=lambda: {
            "quotes": {"EURUSD": {"bid": 1.1, "ask": 1.1002, "spread": 0.0002, "received_at": NOW - 1}},
        },
        risk_status_provider=lambda: {"kill_switch": kill_switch or {"active": False, "reason": None}},
        candles_provider=lambda instrument, timeframe, limit: (
            _candles(limit) if instrument == "EURUSD" else []
        ),
        watchlist=("EURUSD",),
        llm=llm,
        clock=lambda: NOW,
    )
    return service


def test_deterministic_daily_brief_context_report_and_storage(tmp_path):
    service = build_service(tmp_path)
    result = service.daily_brief(use_llm=False)
    assert result["kind"] == "daily_brief"
    assert result["mode"] == "deterministic"
    assert result["model"] is None
    assert result["llm_error"] is None
    content = result["content_md"]
    assert "# SmartTrader Daily Brief" in content
    assert "## Account and exposure" in content
    assert "## Activity today (UTC)" in content
    assert "## Market context" in content
    assert "EURUSD" in content
    assert "quote is stale" in content
    assert "## Suggested follow-ups" in content
    assert "Advisory only." in content

    context = result["context"]
    assert context["day"] == "2026-12-23"
    assert context["account"]["equity"] == "3010"
    assert "account_id" not in context["account"]
    assert json.dumps(result).find("SECRET-ACCOUNT") == -1
    assert context["risk_today"]["approved"] == 1
    assert context["risk_today"]["rejected"] == 1
    assert context["runner_today"]["approved"] == 1
    assert context["runner_today"]["rejected"] == 1
    assert len(context["operations_today"]) == 2
    assert context["markets"][0]["instrument"] == "EURUSD"
    assert context["markets"][0]["bars"] == 120  # the in-progress 12:00 bar was filtered out
    assert context["markets"][0]["last_bar_time"] == "2026-12-23T11:00:00Z"
    assert context["markets"][0]["rsi_14"] is not None
    assert context["quotes"][0]["instrument"] == "EURUSD"

    suggestions = result["suggestions"]
    assert any("pending" in item.lower() for item in suggestions)
    assert any("rejection" in item.lower() for item in suggestions)
    path = tmp_path / "reports" / "2026-12-23_daily_brief.md"
    assert result["path"] == str(path)
    assert path.read_text(encoding="utf-8") == content

    status = service.status()
    assert status["enabled"] is True and status["advisory_only"] is True
    assert status["reports"]["total"] == 1
    assert status["reports"]["daily_brief"] == 1
    assert status["reports"]["latest_brief"]["id"] == result["id"]
    assert "content_md" not in status["reports"]["latest_brief"]
    listed = service.reports(kind="daily_brief", limit=5)
    assert listed["count"] == 1
    assert listed["reports"][0]["content_md"] == content


def test_deterministic_trade_review_aggregates_sources(tmp_path):
    service = build_service(tmp_path)
    result = service.trade_review(limit=25, use_llm=False)
    assert result["kind"] == "trade_review"
    assert result["mode"] == "deterministic"
    content = result["content_md"]
    assert "# SmartTrader Trade Review" in content
    assert "## Summary metrics" in content
    assert "Recent closed paper trades" in content
    assert "Cached demo deals" in content
    assert "Risk-gate decisions" in content
    assert "EURUSD" in content
    assert "quote is stale" in content
    assert "Advisory only." in content

    metrics = result["context"]["metrics"]
    assert metrics["operations_total"] == 2
    assert metrics["operations_confirmed"] == 1
    assert metrics["operations_pending"] == 1
    assert metrics["risk_approved"] == 1
    assert metrics["risk_rejected"] == 1
    assert metrics["runner_approved"] == 1
    assert metrics["runner_rejected"] == 1
    assert metrics["paper_closed_trades"] == 2
    assert metrics["demo_deals"] == 1
    assert result["context"]["paper"]["closed_trades"][0]["close_reason"] == "signal"
    assert result["context"]["risk"]["reasons"] == {"quote is stale": 1}
    assert result["context"]["deals"][0]["profit"] == "2.5"
    assert any("pending" in item.lower() for item in result["suggestions"])
    assert any("quote is stale" in item for item in result["suggestions"])
    assert (tmp_path / "reports").glob("*_trade_review.md")
    assert service.status()["reports"]["total"] == 1


def test_brief_handles_unavailable_account_and_market_errors(tmp_path):
    def failing_account():
        raise RuntimeError("account API down")

    service = build_service(
        tmp_path, account=failing_account,
        kill_switch={"active": True, "reason": "manual stop"},
    )
    result = service.daily_brief(use_llm=False)
    assert result["context"]["account"] is None
    assert "account API down" in result["context"]["account_error"]
    assert result["context"]["kill_switch"] == {"active": True, "reason": "manual stop"}
    assert any("kill switch" in item.lower() for item in result["suggestions"])
    assert "Account snapshot unavailable" in result["content_md"]


def test_disabled_and_llm_gating(tmp_path):
    disabled = IntelligenceSettings(
        enabled=False, db_path=tmp_path / "i.sqlite",
        report_dir=tmp_path / "reports", model_dir=tmp_path / "models",
    )
    service = build_service(tmp_path, settings=disabled)
    assert service.status()["enabled"] is False
    with pytest.raises(ConfigError, match="INTEL_ENABLED"):
        service.daily_brief(use_llm=False)
    with pytest.raises(ConfigError, match="INTEL_ENABLED"):
        service.trade_review(limit=5, use_llm=False)

    service = build_service(tmp_path, llm=FakeLLM())
    with pytest.raises(ConfigError, match="INTEL_LLM_ENABLED"):
        service.daily_brief(use_llm=True)
    with pytest.raises(ConfigError, match="limit"):
        service.trade_review(limit=0, use_llm=False)
    with pytest.raises(ConfigError, match="timeframe"):
        service.daily_brief(use_llm=False, timeframe="M7")
    with pytest.raises(ConfigError, match="kind"):
        service.reports(kind="unknown")
    with pytest.raises(ConfigError, match="limit"):
        service.reports(limit=0)


def test_llm_daily_brief_and_review_with_sensitive_context_redaction(tmp_path):
    fake = FakeLLM("## LLM Summary\n\nRead-only observation.")
    settings = IntelligenceSettings(
        db_path=tmp_path / "intelligence.sqlite",
        report_dir=tmp_path / "reports",
        model_dir=tmp_path / "models",
        llm_enabled=True, llm_api_key="super-secret-key",
    )
    service = build_service(tmp_path, settings=settings, llm=fake)
    result = service.daily_brief(use_llm=None)
    assert result["mode"] == "llm"
    assert result["model"] == "claude-opus-5-6"
    assert result["llm_error"] is None
    assert result["content_md"].startswith("## LLM Summary")
    assert "Advisory only." in result["content_md"]
    assert result["metrics"]["llm_usage"] == {"input_tokens": 25, "output_tokens": 12}
    call = fake.calls[-1]
    assert call["system"] == BRIEF_SYSTEM_PROMPT
    assert "cannot place" in call["system"].lower()
    assert "2026-12-23" in call["prompt"]
    assert "super-secret-key" not in call["prompt"]
    assert "SECRET-ACCOUNT" not in call["prompt"]
    assert "position_id" not in call["prompt"]
    assert "operation_id" not in call["prompt"]

    review = service.trade_review(limit=10, use_llm=None)
    assert review["mode"] == "llm"
    assert review["content_md"].startswith("## LLM Summary")
    assert fake.calls[-1]["system"] == REVIEW_SYSTEM_PROMPT
    assert "trade_review" in fake.calls[-1]["prompt"]

    deterministic = service.trade_review(limit=10, use_llm=False)
    assert deterministic["mode"] == "deterministic"
    assert len(fake.calls) == 2


def test_llm_failure_falls_back_to_deterministic_report(tmp_path):
    fake = FakeLLM(error=LLMError("upstream unavailable"))
    settings = IntelligenceSettings(
        db_path=tmp_path / "intelligence.sqlite",
        report_dir=tmp_path / "reports",
        model_dir=tmp_path / "models",
        llm_enabled=True,
    )
    service = build_service(tmp_path, settings=settings, llm=fake)
    result = service.daily_brief(use_llm=None)
    assert result["mode"] == "deterministic"
    assert result["model"] is None
    assert result["llm_error"] == "LLMError: upstream unavailable"
    assert result["content_md"].startswith("# SmartTrader Daily Brief")
    assert result["content_md"].endswith("\n")
    assert "Advisory only." in result["content_md"]
    assert service.status()["llm"]["enabled"] is True
    assert service.status()["llm"]["available"] is True
