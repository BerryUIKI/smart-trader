from smart_trader.trading.audit import TradingAuditLog


def test_record_get_update_and_list(tmp_path):
    audit = TradingAuditLog(tmp_path / "audit.sqlite")
    entry = audit.record(
        "key-1", "open_position", {"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
        ack={"status": "accepted", "operation_id": "9001"}, now=100.0,
    )
    assert entry["status"] == "pending"
    assert entry["operation_id"] == "9001"
    assert entry["request"] == {"instrument": "EURUSD", "side": "buy", "volume": "0.01"}
    assert entry["ack"] == {"status": "accepted", "operation_id": "9001"}
    assert entry["created_at"] == 100.0

    by_key = audit.get(client_request_id="key-1")
    by_operation = audit.get(operation_id="9001")
    assert by_key == by_operation
    assert audit.get() is None
    assert audit.get(client_request_id="missing") is None

    assert audit.update_by_client_request_id("key-1", status="confirmed") == 1
    updated = audit.get(client_request_id="key-1")
    assert updated["status"] == "confirmed"
    assert updated["created_at"] == 100.0  # created_at is preserved

    assert audit.update_by_operation_id(
        "9001", status="rejected", error_code=5005,
        error_message="TRADING_RULE_INVALID_PRICE_LEVELS", error_description="Adjust price levels.",
    ) == 1
    rejected = audit.get(operation_id="9001")
    assert rejected["status"] == "rejected"
    assert rejected["error_code"] == 5005
    assert rejected["error_message"] == "TRADING_RULE_INVALID_PRICE_LEVELS"
    assert rejected["error_description"] == "Adjust price levels."
    assert rejected["updated_at"] > 100.0


def test_record_failure_and_ordering(tmp_path):
    audit = TradingAuditLog(tmp_path / "audit.sqlite")
    audit.record("key-a", "open_position", {"instrument": "EURUSD"}, ack={"status": "accepted", "operation_id": "1"}, now=10.0)
    audit.record("key-b", "create_order", {"instrument": "XAUUSD"}, ack=None, status="error",
                 error_message="HTTP 503", now=20.0)
    audit.record("key-c", "cancel_order", {"order_id": "5"}, ack={"status": "accepted", "operation_id": "2"}, now=30.0)

    items = audit.list()
    assert [item["client_request_id"] for item in items] == ["key-c", "key-b", "key-a"]
    assert items[1]["status"] == "error"
    assert items[1]["error_message"] == "HTTP 503"
    assert items[1]["ack"] == {}
    assert len(audit.list(limit=2)) == 2


def test_audit_persists_across_instances(tmp_path):
    path = tmp_path / "audit.sqlite"
    audit = TradingAuditLog(path)
    audit.record("key-persist", "close_position", {"position_id": "77"},
                 ack={"status": "accepted", "operation_id": "42"}, now=50.0)
    reopened = TradingAuditLog(path)
    entry = reopened.get(client_request_id="key-persist")
    assert entry["operation_id"] == "42"
    assert entry["status"] == "pending"
    assert entry["request_type"] == "close_position"
