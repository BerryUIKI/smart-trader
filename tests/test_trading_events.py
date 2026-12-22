import json
import threading
import time

from websockets.sync.server import serve

from smart_trader.exness.signing import TEST_VECTOR, load_signing_key
from smart_trader.trading.audit import TradingAuditLog
from smart_trader.trading.events import EventsFeed
from smart_trader.trading.state import TradingState


def make_state(tmp_path) -> TradingState:
    return TradingState(TradingAuditLog(tmp_path / "audit.sqlite"))


def make_feed(port: int, state: TradingState) -> EventsFeed:
    return EventsFeed(
        f"http://127.0.0.1:{port}", "/v1/server-events/accounts/123456/ws/events",
        api_key="k", private_key=load_signing_key(TEST_VECTOR["private_key_hex"]),
        state=state, reconnect_base=0.05, reconnect_max=0.1,
    )


def wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_events_feed_subscribes_and_applies_events(tmp_path):
    received = []
    subscribed = threading.Event()

    def handler(connection):
        assert connection.subprotocol == "exness-ws-protocol"
        messages = [json.loads(connection.recv(timeout=5)), json.loads(connection.recv(timeout=5))]
        received.extend(messages)
        subscribed.set()
        connection.send(json.dumps({"id": messages[0].get("id"), "code": 200}))
        connection.send(json.dumps({
            "event_type": "trading_state_snapshot",
            "payload": {
                "positions": [
                    {"position_id": "1", "instrument": "EURUSD", "direction": "buy",
                     "volume": "0.10", "state": "open", "create_time": "t"},
                ],
                "orders": [],
                "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0", "leverage": "2000"},
            },
        }))
        connection.send(json.dumps({
            "event_type": "transaction_event", "operation_id": "501", "client_request_id": "key-live",
            "status": "rejected", "error_code": 5005,
            "error_message": "TRADING_RULE_INVALID_PRICE_LEVELS", "payload": {},
        }))
        connection.send(json.dumps({
            "event_type": "account_state_event", "event_time": "2026-12-22T10:00:00Z",
            "payload": {"account_state": {"balance": "3000", "equity": "3010", "used_margin": "0"}},
        }))
        try:
            connection.recv(timeout=10)  # keep the connection open until the client stops
        except Exception:
            pass

    server = serve(handler, "127.0.0.1", 0, subprotocols=["exness-ws-protocol"])
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state = make_state(tmp_path)
    state.record_submission(
        "key-live", "create_order", {"instrument": "EURUSD"},
        {"status": "accepted", "operation_id": "501"}, now=1.0,
    )
    feed = make_feed(port, state)
    feed.start()
    try:
        assert subscribed.wait(5), "feed never subscribed"
        assert wait_until(lambda: state.has_snapshot()
                          and state.snapshot()["account_state"]["equity"] == "3010"
                          and state.operation(client_request_id="key-live")["status"] == "rejected")
        snapshot = state.snapshot()
        assert [p["position_id"] for p in snapshot["positions"]] == ["1"]
        assert snapshot["account_state"]["equity"] == "3010"
        assert snapshot["feed"]["connected"] is True
        assert snapshot["feed"]["last_error"] is None
        assert snapshot["feed"]["account_state_at"] is not None
        op = state.operation(client_request_id="key-live")
        assert op["error_code"] == 5005
        assert op["error_message"] == "TRADING_RULE_INVALID_PRICE_LEVELS"
    finally:
        feed.stop()
        server.shutdown()
        thread.join(timeout=5)

    events = sorted(message["subscribe"]["event"] for message in received)
    assert events == ["account_state", "transactions"]
    assert all(message["id"].startswith("smarttrader-events-") for message in received)


def test_events_feed_resubscribes_after_disconnect(tmp_path):
    hits: list[int] = []

    def handler(connection):
        index = len(hits)
        hits.append(index)
        for _ in range(2):
            try:
                json.loads(connection.recv(timeout=5))
            except Exception:
                return
        connection.send(json.dumps({
            "event_type": "trading_state_snapshot",
            "payload": {
                "positions": [],
                "orders": [],
                "account_state": {
                    "balance": "3000" if index == 0 else "3001",
                    "equity": "3000", "used_margin": "0",
                },
            },
        }))
        # Returning closes the connection, which should trigger a reconnect and a new subscription.

    server = serve(handler, "127.0.0.1", 0, subprotocols=["exness-ws-protocol"])
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state = make_state(tmp_path)
    feed = make_feed(port, state)
    feed.start()
    try:
        assert wait_until(lambda: len(hits) >= 2)
        assert wait_until(lambda: (state.snapshot()["account_state"] or {}).get("balance") == "3001")
        assert state.snapshot()["feed"]["reconnects"] >= 1
    finally:
        feed.stop()
        server.shutdown()
        thread.join(timeout=5)
