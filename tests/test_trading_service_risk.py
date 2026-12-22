import time

import pytest

from smart_trader.exness.errors import ApiError, ConfigError, TransportError
from smart_trader.risk.audit import RiskAuditLog
from smart_trader.risk.config import RiskSettings
from smart_trader.risk.engine import RiskEngine, RiskRejected
from smart_trader.trading.audit import TradingAuditLog
from smart_trader.trading.history import HistoryService, TradingHistoryStore
from smart_trader.trading.service import TradingService
from smart_trader.trading.state import TradingState

CONDITIONS = {
    "point_digits": 5,
    "volume_min": "0.01",
    "volume_max": "200",
    "volume_step": "0.01",
    "base_currency": "EUR",
    "quote_currency": "USD",
    "margin_currency": "EUR",
    "calc_mode": "forex",
    "contract_size": "100000",
    "margin_percent": "1",
    "trade_mode": "enabled",
}


class FakeCatalog:
    def __init__(self, conditions=None):
        self.conditions_by_symbol = conditions or {}
        self.calls = []

    def conditions(self, instrument, refresh=False):
        self.calls.append(instrument)
        if instrument in self.conditions_by_symbol:
            return dict(self.conditions_by_symbol[instrument])
        return dict(CONDITIONS)


class FakeSession:
    def __init__(self, responder=None):
        self.calls = []
        self.responder = responder

    def request_json(self, method, path_with_query, *, body=None, idempotency_key=""):
        self.calls.append({
            "method": method, "path": path_with_query, "body": body,
            "idempotency_key": idempotency_key,
        })
        if self.responder is not None:
            return self.responder(method, path_with_query, body, idempotency_key)
        if method == "GET":
            return {"operation_id": path_with_query.rsplit("/", 1)[-1], "status": "confirmed"}
        return {"status": "accepted", "operation_id": "9001", "client_request_id": idempotency_key}


class FakeRisk:
    def __init__(self, decision=None):
        self.calls = []
        self.decision = decision or {"approved": True, "reasons": [], "metrics": {}}

    def evaluate(self, action, payload=None, *, source="manual"):
        self.calls.append((action, payload, source))
        return dict(self.decision)


def make_service(tmp_path, *, risk=None, history=None, responder=None, catalog=None):
    session = FakeSession(responder)
    catalog = catalog or FakeCatalog()
    audit = TradingAuditLog(tmp_path / "trading.sqlite")
    state = TradingState(audit)
    service = TradingService(
        session, "123456", catalog, state, enabled=True, risk=risk, history=history,
        poll_interval=0.0, stale_poll_after=0.0,
    )
    return service, session, catalog, state


def test_approved_risk_decision_is_recorded_and_forwarded(tmp_path):
    risk = FakeRisk()
    service, session, catalog, state = make_service(tmp_path, risk=risk)
    result = service.open_position({
        "instrument": "eurusd", "side": "buy", "volume": 0.01,
        "stop_loss_price": "1.0900", "take_profit_price": "1.1200",
    }, source="strategy:trend")
    assert result["status"] == "pending"
    action, payload, source = risk.calls[0]
    assert action == "open_position"
    assert payload == {
        "instrument": "EURUSD", "side": "buy", "volume": "0.01",
        "stop_loss_price": "1.09", "take_profit_price": "1.12",
    }
    assert source == "strategy:trend"
    call = session.calls[0]
    assert call["body"] == payload
    assert call["idempotency_key"] == result["client_request_id"]
    assert len(state.snapshot()["operations"]) == 1


def test_rejected_risk_decision_blocks_submission(tmp_path):
    risk = FakeRisk({
        "approved": False, "reasons": ["Stop loss is required", "Risk per trade 2.00% exceeds the 1.00% limit"],
        "metrics": {"risk_per_trade_pct": "2"},
    })
    service, session, _, state = make_service(tmp_path, risk=risk)
    with pytest.raises(RiskRejected) as excinfo:
        service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"})
    assert session.calls == []
    assert state.snapshot()["operations"] == []
    error = excinfo.value
    assert error.decision["reasons"][0] == "Stop loss is required"
    assert "Stop loss is required" in str(error)
    assert len(risk.calls) == 1


def test_risk_action_names_for_each_operation(tmp_path):
    risk = FakeRisk()
    service, session, _, _ = make_service(tmp_path, risk=risk)

    service.place_pending_order({
        "type": "limit", "instrument": "EURUSD", "side": "buy", "volume": "0.01",
        "price": "1.08", "stop_loss_price": "1.07", "take_profit_price": "1.12",
    })
    assert risk.calls[-1][0] == "place_order"
    assert risk.calls[-1][1]["type"] == "limit"

    service.place_pending_order({"type": "sltp", "position_id": "77", "stop_loss_price": "1.05"})
    assert risk.calls[-1][0] == "sltp_order"
    assert risk.calls[-1][1] == {"position_id": "77", "type": "sltp", "stop_loss_price": "1.05"}

    service.modify_order("55", {"price": "1.06"})
    assert risk.calls[-1][0] == "modify_order"
    assert risk.calls[-1][1] == {"price": "1.06", "order_id": "55"}

    service.cancel_order("55")
    assert risk.calls[-1][0] == "cancel_order"
    assert risk.calls[-1][1] == {"order_id": "55"}

    service.close_position("77", volume="0.05")
    assert risk.calls[-1][0] == "close_position"
    assert risk.calls[-1][1] == {"position_id": "77", "volume": "0.05"}

    assert [call["method"] for call in session.calls] == ["POST", "POST", "PATCH", "DELETE", "DELETE"]


def test_local_validation_failure_skips_risk_check(tmp_path):
    risk = FakeRisk()
    service, session, _, _ = make_service(tmp_path, risk=risk)
    with pytest.raises(ConfigError):
        service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.001",
                               "stop_loss_price": "1.09", "take_profit_price": "1.12"})
    assert risk.calls == []
    assert session.calls == []


def test_duplicate_idempotency_key_skips_risk_and_submission(tmp_path):
    risk = FakeRisk()
    service, session, _, _ = make_service(tmp_path, risk=risk)
    payload = {"instrument": "EURUSD", "side": "buy", "volume": "0.01",
               "stop_loss_price": "1.09", "take_profit_price": "1.12"}
    first = service.open_position(payload, idempotency_key="dup-key-1")
    second = service.open_position(payload, idempotency_key="dup-key-1")
    assert first["duplicate"] is False and second["duplicate"] is True
    assert len(risk.calls) == 1
    assert len(session.calls) == 1


def real_risk_engine(tmp_path, session):
    settings = RiskSettings(kill_switch_file=tmp_path / "KILL_SWITCH")

    def account_provider():
        return {
            "account": {
                "account_id": "123456", "currency": "USD", "leverage": "2000",
                "trade_mode": "enabled", "account_status": "active",
            },
            "account_state": {"balance": "10000", "equity": "10000", "used_margin": "0", "leverage": "2000"},
            "positions": [], "orders": [],
        }

    now = time.time()

    def quotes_provider():
        return {"EURUSD": {"bid": 1.1, "ask": 1.1002, "spread": 0.0002, "received_at": now}}

    state = TradingState(TradingAuditLog(tmp_path / "trading.sqlite"))
    return RiskEngine(
        settings, catalog=FakeCatalog(), quotes_provider=quotes_provider, state=state,
        account_provider=account_provider, audit=RiskAuditLog(tmp_path / "risk.sqlite"),
    )


def test_real_risk_engine_gates_service_submission(tmp_path):
    session = FakeSession()
    risk = real_risk_engine(tmp_path, session)
    audit = TradingAuditLog(tmp_path / "trading.sqlite")
    service = TradingService(
        session, "123456", FakeCatalog(), TradingState(audit), enabled=True, risk=risk,
    )
    with pytest.raises(RiskRejected) as excinfo:
        service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"})
    assert "Stop loss is required" in str(excinfo.value)
    assert session.calls == []

    result = service.open_position({
        "instrument": "EURUSD", "side": "buy", "volume": "0.01",
        "stop_loss_price": "1.0900", "take_profit_price": "1.1200",
    })
    assert result["status"] == "pending"
    assert len(session.calls) == 1
    decisions = risk.audit.list()
    assert len(decisions) == 2
    assert decisions[0]["approved"] is True
    assert decisions[1]["approved"] is False


HISTORY_LIMITS = {
    "limits": {
        "rest": {
            "methods": [
                {"api_operation_id": "getDealsHistory", "limits": {"history_range_days": 30, "history_age_days": 30}},
                {"api_operation_id": "getOrdersHistory", "limits": {"history_range_days": 30, "history_age_days": 30}},
            ]
        }
    }
}


class ReconSession(FakeSession):
    def __init__(self):
        super().__init__()
        self.get_calls = []
        self.fail_snapshot = False
        self.fail_history = False
        self.fail_operations = False
        self.snapshot = {
            "positions": [{"position_id": "1", "instrument": "EURUSD", "direction": "buy",
                           "volume": "0.01", "state": "open"}],
            "orders": [],
            "account_state": {"balance": "10000", "equity": "10000", "used_margin": "0"},
        }

    def request_json(self, method, path_with_query, *, body=None, idempotency_key=""):
        self.calls.append({"method": method, "path": path_with_query})
        if "/operations/" in path_with_query:
            if self.fail_operations:
                raise ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
            return {"operation_id": "9001", "status": "confirmed", "request_type": "open_position",
                    "client_request_id": "key-1"}
        return {"status": "accepted", "operation_id": "9002"}

    def get_json(self, path_with_query):
        self.get_calls.append(path_with_query)
        if "/snapshot" in path_with_query:
            if self.fail_snapshot:
                raise ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
            return dict(self.snapshot)
        if "/limits" in path_with_query:
            return HISTORY_LIMITS
        if "/history/accounts/123456/deals" in path_with_query:
            if self.fail_history:
                raise TransportError("history down")
            return {"items": [{"event_time": "2026-12-22T10:00:00Z",
                               "deal": {"deal_id": "501", "type": "open", "instrument": "EURUSD"}}],
                    "has_more": False}
        if "/history/accounts/123456/orders" in path_with_query:
            return {"items": [], "has_more": False}
        raise AssertionError(f"unexpected path: {path_with_query}")


def make_recon_service(tmp_path, *, with_history=True):
    session = ReconSession()
    store = TradingHistoryStore(tmp_path / "history.sqlite")
    history = HistoryService(session, "123456", store, request_interval=0.0) if with_history else None
    audit = TradingAuditLog(tmp_path / "trading.sqlite")
    state = TradingState(audit)
    service = TradingService(session, "123456", FakeCatalog(), state, enabled=True, history=history)
    state.record_submission("key-1", "open_position", {}, {"status": "accepted", "operation_id": "9001"}, now=1.0)
    return service, session, state, history


def test_reconcile_polls_operations_applies_snapshot_and_syncs_history(tmp_path):
    service, session, state, history = make_recon_service(tmp_path)
    summary = service.reconcile(days=7, now=1_800_000_000.0)
    assert summary["reconciled_at"] == 1_800_000_000.0
    assert summary["operations"] == {"checked": 1, "errors": []}
    assert summary["snapshot"] == {"ok": True, "positions": 1, "orders": 0}
    assert summary["history"]["ok"] is True
    assert summary["history"]["deals"]["fetched"] == 1
    assert summary["history"]["deals"]["saved"] == 1
    assert summary["history"]["orders"]["fetched"] == 0
    assert state.operation(operation_id="9001")["status"] == "confirmed"
    assert state.has_snapshot() is True
    assert state.snapshot()["positions"][0]["position_id"] == "1"
    assert history.list_deals(10)[0]["deal"]["deal_id"] == "501"
    assert any("/snapshot" in path for path in session.get_calls)


def test_reconcile_reports_section_errors_without_raising(tmp_path):
    service, session, state, _ = make_recon_service(tmp_path)
    session.fail_snapshot = True
    session.fail_history = True
    session.fail_operations = True
    summary = service.reconcile(days=7, now=1_800_000_000.0)
    assert summary["operations"]["checked"] == 0
    assert summary["operations"]["errors"] and "9001" in summary["operations"]["errors"][0]
    assert summary["snapshot"]["ok"] is False
    assert "503" in summary["snapshot"]["error"]
    assert summary["history"]["ok"] is False
    assert "history down" in summary["history"]["error"]
    assert state.operation(operation_id="9001")["status"] == "pending"


def test_reconcile_without_history_service_reports_error(tmp_path):
    service, _, _, _ = make_recon_service(tmp_path, with_history=False)
    summary = service.reconcile(now=1_800_000_000.0)
    assert summary["history"] == {"ok": False, "error": "history service not configured"}
    assert summary["snapshot"]["ok"] is True
