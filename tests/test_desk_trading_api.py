from fastapi.testclient import TestClient

from smart_trader.desk.app import create_app
from smart_trader.exness.errors import ApiError, ConfigError


class FakeConfig:
    account_id = "123456"


class FakeTradingService:
    def __init__(self):
        self.config = FakeConfig()
        self.calls = []
        self.error = None
        self.state_payload = {
            "enabled": True,
            "positions": [{"position_id": "77", "instrument": "EURUSD", "state": "open"}],
            "orders": [],
            "account_state": {"balance": "3000", "equity": "3000", "used_margin": "0"},
            "feed": {"connected": True, "snapshot_at": 1.0, "last_error": None},
            "operations": [],
            "version": 3,
            "updated_at": 2.0,
        }
        self.submission = {
            "client_request_id": "key-1", "operation_id": "9001", "status": "pending",
            "request_type": "open_position", "request": {}, "error_code": None,
            "error_message": None, "error_description": None,
            "created_at": 1.0, "updated_at": 1.0, "duplicate": False,
        }

    def start(self):
        pass

    def stop(self):
        pass

    def trading_state_payload(self):
        return dict(self.state_payload)

    def _result(self, name, args):
        self.calls.append((name, args))
        if self.error is not None:
            raise self.error
        return dict(self.submission)

    def trading_open_position(self, payload, idempotency_key=None):
        return self._result("open_position", (payload, idempotency_key))

    def trading_place_order(self, payload, idempotency_key=None):
        return self._result("place_order", (payload, idempotency_key))

    def trading_modify_order(self, order_id, payload, idempotency_key=None):
        return self._result("modify_order", (order_id, payload, idempotency_key))

    def trading_cancel_order(self, order_id, idempotency_key=None):
        return self._result("cancel_order", (order_id, idempotency_key))

    def trading_close_position(self, position_id, volume=None, price=None, deviation=None,
                               close_by_position_id=None, idempotency_key=None):
        return self._result("close_position", (
            position_id, volume, price, deviation, close_by_position_id, idempotency_key,
        ))

    def trading_operation_status(self, operation_id):
        return self._result("operation_status", (operation_id,))


def test_trading_state_endpoint():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        response = client.get("/api/trading/state")
        assert response.status_code == 200
        body = response.json()
        assert body["enabled"] is True
        assert body["positions"][0]["position_id"] == "77"
        assert body["feed"]["connected"] is True


def test_open_position_and_pending_order_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        opened = client.post(
            "/api/trading/positions",
            json={"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
            headers={"Idempotency-Key": "client-key-1"},
        )
        assert opened.status_code == 202
        assert opened.json()["operation_id"] == "9001"
        assert service.calls[0] == (
            "open_position",
            ({"instrument": "EURUSD", "side": "buy", "volume": "0.01"}, "client-key-1"),
        )

        pending = client.post(
            "/api/trading/orders",
            json={"type": "limit", "instrument": "EURUSD", "side": "buy", "volume": "0.01", "price": "1.05"},
        )
        assert pending.status_code == 202
        assert service.calls[1][0] == "place_order"
        assert service.calls[1][1][1] is None


def test_modify_cancel_close_and_operation_status_routes():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        modified = client.patch(
            "/api/trading/orders/55",
            json={"stop_loss_price": None},
            headers={"Idempotency-Key": "modify-key-1"},
        )
        assert modified.status_code == 202
        assert service.calls[-1] == ("modify_order", ("55", {"stop_loss_price": None}, "modify-key-1"))

        cancelled = client.delete("/api/trading/orders/55")
        assert cancelled.status_code == 202
        assert service.calls[-1] == ("cancel_order", ("55", None))

        closed = client.delete(
            "/api/trading/positions/77",
            params={"volume": "0.05", "price": "1.1", "deviation": "2", "close_by_position_id": "88"},
            headers={"Idempotency-Key": "close-key-1"},
        )
        assert closed.status_code == 202
        assert service.calls[-1] == (
            "close_position", ("77", "0.05", "1.1", "2", "88", "close-key-1")
        )

        status = client.get("/api/trading/operations/9001")
        assert status.status_code == 200
        assert service.calls[-1] == ("operation_status", ("9001",))


def test_trading_error_mapping():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        service.error = ConfigError("Trading is disabled on this desk.")
        disabled = client.post(
            "/api/trading/positions",
            json={"instrument": "EURUSD", "side": "buy", "volume": "0.01"},
        )
        assert disabled.status_code == 400
        assert "Trading is disabled" in disabled.json()["error"]

        service.error = ApiError(503, 2, "SYSTEM_TEMPORARY_UNAVAILABLE")
        upstream = client.delete("/api/trading/orders/55")
        assert upstream.status_code == 502
        assert "HTTP 503" in upstream.json()["error"]

        missing = client.post("/api/trading/orders", json={})
        assert missing.status_code == 502


def test_trading_websocket_pushes_state():
    service = FakeTradingService()
    app = create_app(service)
    with TestClient(app) as client:
        with client.websocket_connect("/ws/trading") as websocket:
            message = websocket.receive_json()
            assert message["type"] == "trading_state"
            assert message["enabled"] is True
            assert message["positions"][0]["position_id"] == "77"
