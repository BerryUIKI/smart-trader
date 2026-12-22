import time

import pytest

from smart_trader.exness.errors import ApiError, ConfigError, TransportError
from smart_trader.trading.audit import TradingAuditLog
from smart_trader.trading.service import TradingService
from smart_trader.trading.state import TradingState

CONDITIONS = {
    "point_digits": 5,
    "volume_min": "0.01",
    "volume_max": "200",
    "volume_step": "0.01",
}


class FakeSession:
    def __init__(self, responder=None):
        self.calls = []
        self.responder = responder

    def request_json(self, method, path_with_query, *, body=None, idempotency_key=""):
        self.calls.append({
            "method": method,
            "path": path_with_query,
            "body": body,
            "idempotency_key": idempotency_key,
        })
        if self.responder is not None:
            return self.responder(method, path_with_query, body, idempotency_key)
        if method == "GET":
            return {
                "operation_id": path_with_query.rsplit("/", 1)[-1], "status": "confirmed",
                "request_type": "open_position", "created_at": "t", "updated_at": "t",
            }
        return {"status": "accepted", "operation_id": "9001", "client_request_id": idempotency_key}


class FakeCatalog:
    def __init__(self, conditions_by_symbol=None):
        self.conditions_by_symbol = conditions_by_symbol or {}
        self.calls = []

    def conditions(self, instrument, refresh=False):
        self.calls.append(instrument)
        return dict(self.conditions_by_symbol.get(instrument, CONDITIONS))


def make_service(tmp_path, *, enabled=True, responder=None, poll_interval=0.0, stale_poll_after=0.0):
    session = FakeSession(responder)
    catalog = FakeCatalog({"XAUUSD": {"point_digits": 3, "volume_min": "0.01", "volume_max": "200", "volume_step": "0.01"}})
    audit = TradingAuditLog(tmp_path / "audit.sqlite")
    state = TradingState(audit)
    service = TradingService(
        session, "123456", catalog, state, enabled=enabled, poll_interval=poll_interval,
        stale_poll_after=stale_poll_after,
    )
    return service, session, catalog, state, audit


def test_disabled_service_blocks_all_submissions(tmp_path):
    service, session, _, _, _ = make_service(tmp_path, enabled=False)
    payloads = [
        lambda: service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"}),
        lambda: service.place_pending_order({"type": "limit", "instrument": "EURUSD", "side": "buy",
                                             "volume": "0.01", "price": "1.0"}),
        lambda: service.modify_order("55", {"price": "1.1"}),
        lambda: service.cancel_order("55"),
        lambda: service.close_position("77"),
    ]
    for call in payloads:
        with pytest.raises(ConfigError, match="Trading is disabled"):
            call()
    assert session.calls == []
    assert service.state_snapshot()["enabled"] is False


def test_open_position_submits_and_records_operation(tmp_path):
    service, session, catalog, state, _ = make_service(tmp_path)
    result = service.open_position({"instrument": "eurusd", "side": "buy", "volume": 0.01})
    assert result["status"] == "pending"
    assert result["operation_id"] == "9001"
    assert result["request_type"] == "open_position"
    assert result["duplicate"] is False
    call = session.calls[0]
    assert call["method"] == "POST"
    assert call["path"] == "/v1/trading/accounts/123456/positions"
    assert call["body"] == {"instrument": "EURUSD", "side": "buy", "volume": "0.01"}
    assert call["idempotency_key"] == result["client_request_id"]
    assert catalog.calls == ["EURUSD"]
    assert state.snapshot()["operations"][0]["client_request_id"] == result["client_request_id"]


def test_duplicate_idempotency_key_returns_existing_result(tmp_path):
    service, session, _, _, _ = make_service(tmp_path)
    first = service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
                                  idempotency_key="fixed-key-1")
    second = service.open_position({"instrument": "XAUUSD", "side": "sell", "volume": "0.02"},
                                   idempotency_key="fixed-key-1")
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert second["client_request_id"] == "fixed-key-1"
    assert second["operation_id"] == "9001"
    assert len(session.calls) == 1


def test_local_validation_error_is_not_submitted_or_audited(tmp_path):
    service, session, _, state, audit = make_service(tmp_path)
    with pytest.raises(ConfigError, match="below the instrument minimum"):
        service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.001"})
    assert session.calls == []
    assert state.snapshot()["operations"] == []
    assert audit.list() == []


def test_sync_error_is_audited_and_same_key_can_retry(tmp_path):
    def failing(method, path, body, key):
        raise ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")

    service, session, _, state, _ = make_service(tmp_path, responder=failing)
    with pytest.raises(ApiError):
        service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
                              idempotency_key="retry-key-1")
    op = state.operation(client_request_id="retry-key-1")
    assert op["status"] == "error"
    assert "HTTP 503" in op["error_message"]

    session.responder = lambda method, path, body, key: {"status": "accepted", "operation_id": "9002"}
    result = service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
                                   idempotency_key="retry-key-1")
    assert result["duplicate"] is False
    assert result["operation_id"] == "9002"
    assert len(session.calls) == 2


def test_place_limit_and_sltp_orders(tmp_path):
    service, session, catalog, state, _ = make_service(tmp_path)
    result = service.place_pending_order({
        "type": "limit", "instrument": "EURUSD", "side": "sell", "volume": "0.02",
        "price": "1.2", "stop_loss_price": "1.25",
    })
    assert result["request_type"] == "create_order"
    call = session.calls[0]
    assert call["method"] == "POST"
    assert call["path"] == "/v1/trading/accounts/123456/orders"
    assert call["body"] == {
        "instrument": "EURUSD", "side": "sell", "type": "limit", "volume": "0.02",
        "price": "1.2", "stop_loss_price": "1.25",
    }

    state.apply_snapshot({
        "positions": [{"position_id": "77", "instrument": "XAUUSD", "direction": "buy",
                       "volume": "0.01", "state": "open"}],
        "orders": [],
    }, now=1.0)
    service.place_pending_order({"type": "sltp", "position_id": "77", "stop_loss_price": "2500"})
    call = session.calls[1]
    assert call["body"] == {"position_id": "77", "type": "sltp", "stop_loss_price": "2500"}
    assert "XAUUSD" in catalog.calls


def test_modify_cancel_and_close_use_state_context(tmp_path):
    service, session, catalog, state, _ = make_service(tmp_path)
    state.apply_snapshot({
        "positions": [{"position_id": "77", "instrument": "EURUSD", "direction": "buy",
                       "volume": "0.10", "state": "open"}],
        "orders": [{"order_id": "55", "order_type": "limit", "state": "placed",
                    "instrument": "EURUSD", "direction": "buy", "volume": "0.10", "price": "1.05"}],
    }, now=1.0)

    modified = service.modify_order("55", {"price": "1.08", "take_profit_price": None})
    call = session.calls[-1]
    assert call["method"] == "PATCH"
    assert call["path"] == "/v1/trading/accounts/123456/orders/55"
    assert call["body"] == {"price": "1.08", "take_profit_price": None}
    assert modified["request_type"] == "modify_order"
    assert catalog.calls[-1] == "EURUSD"

    service.cancel_order("55")
    assert session.calls[-1]["method"] == "DELETE"
    assert session.calls[-1]["path"] == "/v1/trading/accounts/123456/orders/55"

    service.close_position("77", volume="0.05")
    call = session.calls[-1]
    assert call["method"] == "DELETE"
    assert call["path"].startswith("/v1/trading/accounts/123456/positions/77?")
    assert "volume=0.05" in call["path"]
    assert call["body"] is None
    assert catalog.calls[-1] == "EURUSD"


def test_operation_status_updates_state(tmp_path):
    service, session, _, state, audit = make_service(tmp_path)
    submitted = service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"})
    session.responder = lambda method, path, body, key: {
        "operation_id": "9001", "status": "confirmed", "request_type": "open_position",
        "created_at": "t", "updated_at": "t",
    }
    result = service.operation_status("9001")
    assert result["operation_id"] == "9001"
    assert result["status"] == "confirmed"
    call = session.calls[-1]
    assert call["method"] == "GET"
    assert call["path"] == "/v1/trading/accounts/123456/operations/9001"
    assert call["idempotency_key"] == ""
    assert state.operation(operation_id="9001")["status"] == "confirmed"
    assert audit.get(client_request_id=submitted["client_request_id"])["status"] == "confirmed"


def test_refresh_pending_operations_polls_due_entries_with_throttle(tmp_path):
    service, session, _, state, _ = make_service(tmp_path, poll_interval=10.0, stale_poll_after=0.0)
    submitted = service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"})
    assert submitted["status"] == "pending"
    session.responder = lambda method, path, body, key: {
        "operation_id": "9001", "status": "confirmed", "request_type": "open_position",
        "client_request_id": submitted["client_request_id"],
    }
    base = time.time() + 5.0
    assert service.refresh_pending_operations(now=base) == 1
    assert state.operation(operation_id="9001")["status"] == "confirmed"
    # Poll interval throttles immediate re-polling.
    assert service.refresh_pending_operations(now=base + 1.0) == 0
    assert state.snapshot()["operations"][0]["status"] == "confirmed"


def test_refresh_pending_operations_ignores_transport_errors(tmp_path):
    service, session, _, state, _ = make_service(tmp_path)
    service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"})

    def failing_get(method, path, body, key):
        raise TransportError("connection reset")

    session.responder = failing_get
    before = len(session.calls)
    assert service.refresh_pending_operations(now=time.time() + 5.0) == 0
    assert len(session.calls) == before + 1
    assert state.operation(operation_id="9001")["status"] == "pending"


def test_state_snapshot_reports_enabled_flag_and_operations(tmp_path):
    service, _, _, _, _ = make_service(tmp_path, poll_interval=60.0, stale_poll_after=60.0)
    service.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.01"})
    snapshot = service.state_snapshot()
    assert snapshot["enabled"] is True
    assert "positions" in snapshot and "orders" in snapshot and "feed" in snapshot
    assert snapshot["operations"][0]["status"] == "pending"
