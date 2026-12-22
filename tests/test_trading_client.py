import re
import urllib.parse

import pytest

from smart_trader.exness.errors import ConfigError
from smart_trader.trading.client import TradingClient

CONDITIONS = {
    "point_digits": 5,
    "volume_min": "0.01",
    "volume_max": "200",
    "volume_step": "0.01",
}


class FakeSession:
    def __init__(self, ack=None):
        self.calls = []
        self.ack = ack if ack is not None else {"status": "accepted", "operation_id": "9001"}

    def request_json(self, method, path_with_query, *, body=None, idempotency_key=""):
        self.calls.append({
            "method": method,
            "path": path_with_query,
            "body": body,
            "idempotency_key": idempotency_key,
        })
        if method == "GET":
            return {"operation_id": "9001", "status": "confirmed"}
        return dict(self.ack)


def make_client():
    session = FakeSession()
    return TradingClient(session, "123456"), session


def test_open_position_posts_signed_body_and_idempotency_key():
    client, session = make_client()
    result = client.open_position({
        "instrument": "eurusd", "side": "buy", "volume": 0.01,
        "stop_loss_price": "1.0700", "comment": "test",
    }, conditions=CONDITIONS)
    call = session.calls[0]
    assert call["method"] == "POST"
    assert call["path"] == "/v1/trading/accounts/123456/positions"
    assert call["body"] == {
        "instrument": "EURUSD", "side": "buy", "volume": "0.01",
        "stop_loss_price": "1.07", "comment": "test",
    }
    assert re.fullmatch(r"[A-Za-z0-9._~-]{5,128}", call["idempotency_key"])
    assert call["idempotency_key"].startswith("st-open-")
    assert result["client_request_id"] == call["idempotency_key"]
    assert result["request_type"] == "open_position"
    assert result["request"] == call["body"]
    assert result["ack"]["operation_id"] == "9001"


def test_explicit_idempotency_key_is_reused():
    client, session = make_client()
    result = client.open_position(
        {"instrument": "EURUSD", "side": "sell", "volume": "0.01"},
        conditions=CONDITIONS, idempotency_key="my-key-123",
    )
    assert session.calls[0]["idempotency_key"] == "my-key-123"
    assert result["client_request_id"] == "my-key-123"


def test_place_pending_order_and_sltp():
    client, session = make_client()
    result = client.place_pending_order({
        "type": "limit", "instrument": "EURUSD", "side": "buy", "volume": "0.02", "price": "1.08",
    }, conditions=CONDITIONS)
    call = session.calls[0]
    assert call["method"] == "POST"
    assert call["path"] == "/v1/trading/accounts/123456/orders"
    assert call["body"]["type"] == "limit"
    assert result["request_type"] == "create_order"
    assert call["idempotency_key"].startswith("st-order-")

    client.place_pending_order({"type": "sltp", "position_id": "77", "stop_loss_price": "1.05"})
    assert session.calls[1]["body"] == {"position_id": "77", "type": "sltp", "stop_loss_price": "1.05"}


def test_modify_cancel_and_close_requests():
    client, session = make_client()
    modified = client.modify_order("55", {"price": "1.09", "take_profit_price": None}, conditions=CONDITIONS)
    call = session.calls[-1]
    assert call["method"] == "PATCH"
    assert call["path"] == "/v1/trading/accounts/123456/orders/55"
    assert call["body"] == {"price": "1.09", "take_profit_price": None}
    assert call["idempotency_key"].startswith("st-modify-")
    assert modified["request_type"] == "modify_order"

    cancelled = client.cancel_order("55", idempotency_key="cancel-key-1")
    call = session.calls[-1]
    assert call["method"] == "DELETE"
    assert call["path"] == "/v1/trading/accounts/123456/orders/55"
    assert call["body"] is None
    assert call["idempotency_key"] == "cancel-key-1"
    assert cancelled["request_type"] == "cancel_order"

    client.close_position("77", volume="0.5", price="1.1000", conditions=CONDITIONS)
    call = session.calls[-1]
    assert call["method"] == "DELETE"
    parts = urllib.parse.urlsplit(call["path"])
    assert parts.path == "/v1/trading/accounts/123456/positions/77"
    assert urllib.parse.parse_qs(parts.query) == {"volume": ["0.5"], "price": ["1.1"]}
    assert call["idempotency_key"].startswith("st-close-")

    client.close_position("77")
    assert session.calls[-1]["path"] == "/v1/trading/accounts/123456/positions/77"


def test_operation_status_is_plain_get():
    client, session = make_client()
    payload = client.operation_status("9001")
    call = session.calls[0]
    assert call["method"] == "GET"
    assert call["path"] == "/v1/trading/accounts/123456/operations/9001"
    assert call["body"] is None
    assert call["idempotency_key"] == ""
    assert payload["status"] == "confirmed"


def test_invalid_ids_and_payloads_fail_before_any_request():
    client, session = make_client()
    with pytest.raises(ConfigError):
        client.cancel_order("abc")
    with pytest.raises(ConfigError):
        client.modify_order("../orders", {"price": "1.1"})
    with pytest.raises(ConfigError):
        client.close_position("77", volume="0")
    with pytest.raises(ConfigError):
        client.operation_status("1" * 21)
    with pytest.raises(ConfigError):
        client.open_position({"instrument": "EURUSD", "side": "buy", "volume": "0.001"}, conditions=CONDITIONS)
    assert session.calls == []
