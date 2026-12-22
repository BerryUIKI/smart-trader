from smart_trader.trading.audit import TradingAuditLog
from smart_trader.trading.state import TradingState


def make_state(tmp_path):
    audit = TradingAuditLog(tmp_path / "audit.sqlite")
    return TradingState(audit), audit


def test_record_submission_is_visible_and_audited(tmp_path):
    state, audit = make_state(tmp_path)
    entry = state.record_submission(
        "key-1", "open_position", {"instrument": "EURUSD"},
        {"status": "accepted", "operation_id": "10"}, now=100.0,
    )
    assert entry["status"] == "pending"
    assert entry["operation_id"] == "10"
    snapshot = state.snapshot()
    assert snapshot["positions"] == []
    assert snapshot["orders"] == []
    assert snapshot["operations"][0]["client_request_id"] == "key-1"
    assert audit.get(client_request_id="key-1")["status"] == "pending"


def test_snapshot_sets_baseline_and_filters_inactive_entities(tmp_path):
    state, _ = make_state(tmp_path)
    state.apply_snapshot({
        "positions": [
            {"position_id": "1", "instrument": "EURUSD", "direction": "buy", "volume": "0.10", "state": "open"},
            {"position_id": "2", "instrument": "XAUUSD", "direction": "sell", "volume": "0.01", "state": "closed"},
        ],
        "orders": [
            {"order_id": "11", "order_type": "limit", "state": "placed", "instrument": "EURUSD",
             "direction": "buy", "volume": "0.10", "price": "1.05"},
            {"order_id": "12", "order_type": "limit", "state": "cancelled", "instrument": "EURUSD",
             "direction": "buy", "volume": "0.10", "price": "1.05"},
            {"order_id": "13", "order_type": "limit", "state": "pending_new", "instrument": "EURUSD",
             "direction": "sell", "volume": "0.20", "price": "1.20"},
        ],
        "account_state": {"balance": "3000", "equity": "3001", "used_margin": "10", "leverage": "2000"},
    }, now=200.0)
    snapshot = state.snapshot()
    assert [p["position_id"] for p in snapshot["positions"]] == ["1"]
    assert [o["order_id"] for o in snapshot["orders"]] == ["11", "13"]
    assert snapshot["account_state"]["balance"] == "3000"
    assert snapshot["feed"]["snapshot_at"] == 200.0
    assert state.has_snapshot() is True


def test_transaction_event_opens_position_and_confirms_operation(tmp_path):
    state, audit = make_state(tmp_path)
    state.record_submission(
        "key-open", "open_position", {"instrument": "EURUSD"},
        {"status": "accepted", "operation_id": "501"}, now=100.0,
    )
    state.apply_transaction({
        "event_type": "transaction_event",
        "operation_id": "501",
        "client_request_id": "key-open",
        "status": "success",
        "payload": {
            "orders": [
                {"order_id": "21", "order_type": "market", "state": "filled", "instrument": "EURUSD",
                 "direction": "buy", "volume": "0.01", "price": "1.1000"},
            ],
            "positions": [
                {"position_id": "31", "instrument": "EURUSD", "direction": "buy", "volume": "0.01",
                 "state": "open", "open_price": "1.1000"},
            ],
            "account_state": {"balance": "3000", "equity": "2998", "used_margin": "5", "leverage": "2000"},
        },
    }, now=101.0)
    snapshot = state.snapshot()
    assert [p["position_id"] for p in snapshot["positions"]] == ["31"]
    assert snapshot["orders"] == []  # filled orders are not active orders
    assert snapshot["account_state"]["used_margin"] == "5"
    assert snapshot["feed"]["last_event_at"] == 101.0
    assert state.operation(client_request_id="key-open")["status"] == "confirmed"
    assert audit.get(client_request_id="key-open")["status"] == "confirmed"


def test_partial_close_updates_then_full_close_removes_position(tmp_path):
    state, _ = make_state(tmp_path)
    state.apply_snapshot({
        "positions": [
            {"position_id": "31", "instrument": "EURUSD", "direction": "buy", "volume": "0.10", "state": "open"},
        ],
        "orders": [],
    }, now=10.0)
    state.apply_transaction({
        "event_type": "transaction_event", "status": "success",
        "payload": {"positions": [{"position_id": "31", "volume": "0.04", "state": "open"}]},
    }, now=11.0)
    snapshot = state.snapshot()
    assert snapshot["positions"][0]["volume"] == "0.04"
    assert snapshot["positions"][0]["instrument"] == "EURUSD"  # unchanged fields survive

    state.apply_transaction({
        "event_type": "transaction_event", "status": "success",
        "payload": {"positions": [{"position_id": "31", "volume": "0", "state": "closed"}]},
    }, now=12.0)
    assert state.snapshot()["positions"] == []


def test_cancelled_order_leaves_active_orders(tmp_path):
    state, _ = make_state(tmp_path)
    state.apply_snapshot({
        "positions": [],
        "orders": [{"order_id": "11", "order_type": "limit", "state": "placed", "instrument": "EURUSD"}],
    }, now=10.0)
    state.record_submission("key-cancel", "cancel_order", {"order_id": "11"},
                            {"status": "accepted", "operation_id": "600"}, now=11.0)
    state.apply_transaction({
        "event_type": "transaction_event", "operation_id": "600", "client_request_id": "key-cancel",
        "status": "success",
        "payload": {"orders": [{"order_id": "11", "order_type": "limit", "state": "cancelled"}]},
    }, now=12.0)
    assert state.snapshot()["orders"] == []
    assert state.operation(client_request_id="key-cancel")["status"] == "confirmed"


def test_rejected_event_correlates_by_operation_id_and_stores_error(tmp_path):
    state, audit = make_state(tmp_path)
    state.record_submission(
        "key-rej", "create_order", {"instrument": "EURUSD"},
        {"status": "accepted", "operation_id": "700"}, now=10.0,
    )
    state.apply_transaction({
        "event_type": "transaction_event", "operation_id": "700", "client_request_id": None,
        "status": "rejected", "error_code": 5005,
        "error_message": "TRADING_RULE_INVALID_PRICE_LEVELS",
        "description": "Adjust the price levels and retry.", "payload": {},
    }, now=11.0)
    op = state.operation(operation_id="700")
    assert op["status"] == "rejected"
    assert op["error_code"] == 5005
    assert op["error_message"] == "TRADING_RULE_INVALID_PRICE_LEVELS"
    assert op["error_description"] == "Adjust the price levels and retry."
    assert audit.get(client_request_id="key-rej")["status"] == "rejected"
    assert audit.get(client_request_id="key-rej")["error_code"] == 5005


def test_failed_event_for_unknown_operation_creates_orphan_entry(tmp_path):
    state, _ = make_state(tmp_path)
    state.apply_transaction({
        "event_type": "transaction_event", "operation_id": "4242", "status": "failed",
        "error_code": 6000, "error_message": "SYSTEM_TEMPORARY_UNAVAILABLE", "payload": {},
    }, now=5.0)
    op = state.operation(operation_id="4242")
    assert op is not None
    assert op["status"] == "failed"
    assert op["error_message"] == "SYSTEM_TEMPORARY_UNAVAILABLE"


def test_polled_operation_status_never_downgrades_terminal_state(tmp_path):
    state, audit = make_state(tmp_path)
    state.record_submission(
        "key-poll", "cancel_order", {"order_id": "11"},
        {"status": "accepted", "operation_id": "900"}, now=50.0,
    )
    assert state.update_from_operation_status(
        {"operation_id": "900", "status": "pending", "client_request_id": "key-poll"}, now=51.0
    )["status"] == "pending"
    assert state.update_from_operation_status(
        {"operation_id": "900", "status": "confirmed", "client_request_id": "key-poll"}, now=52.0
    )["status"] == "confirmed"
    entry = state.update_from_operation_status(
        {"operation_id": "900", "status": "pending", "client_request_id": "key-poll"}, now=53.0
    )
    assert entry["status"] == "confirmed"
    assert audit.get(client_request_id="key-poll")["status"] == "confirmed"
    assert state.update_from_operation_status({"status": "confirmed"}) is None


def test_account_state_event_updates_floating_state(tmp_path):
    state, _ = make_state(tmp_path)
    state.apply_account_state_event({
        "event_type": "account_state_event", "event_time": "2026-12-22T10:00:00Z",
        "payload": {"account_state": {"balance": "3000", "equity": "3025.5", "used_margin": "0"}},
    }, now=300.0)
    snapshot = state.snapshot()
    assert snapshot["account_state"]["equity"] == "3025.5"
    assert snapshot["feed"]["account_state_at"] == 300.0
    assert snapshot["feed"]["last_event_at"] == 300.0


def test_failed_submission_is_recorded_and_history_survives_restart(tmp_path):
    state, audit = make_state(tmp_path)
    state.record_failure("key-fail", "open_position", {"instrument": "EURUSD"}, "HTTP 503", now=10.0)
    assert state.operation(client_request_id="key-fail")["status"] == "error"
    assert audit.get(client_request_id="key-fail")["status"] == "error"
    restarted = TradingState(audit)
    assert restarted.operation(client_request_id="key-fail")["error_message"] == "HTTP 503"
    assert [op["client_request_id"] for op in restarted.snapshot()["operations"]] == ["key-fail"]
