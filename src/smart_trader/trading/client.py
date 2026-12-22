"""Trading REST client: submits order/position mutations and polls operation status.

Every mutating call is signed with a non-empty idempotency key (sent as both the
`EXN-IDEMPOTENCY-KEY` header and the signed `idempotency_key` field). The Exness API
answers accepted mutations with HTTP 202 and an ACK; the final result is delivered
later through the Server Events `transaction_event` stream or the operation status
endpoint.
"""
from __future__ import annotations

import urllib.parse

from ..exness.session import ExnessSession
from .validation import (
    build_close_position_params,
    build_modify_order_body,
    build_open_position_body,
    build_pending_order_body,
    new_idempotency_key,
    validate_idempotency_key,
    validate_numeric_id,
)


class TradingClient:
    """Stateless trading endpoint wrapper around an `ExnessSession`."""

    def __init__(self, session: ExnessSession, account_id: str):
        self.session = session
        self.account_id = str(account_id)

    def _path(self, suffix: str) -> str:
        return f"/v1/trading/accounts/{self.account_id}{suffix}"

    @staticmethod
    def _key(idempotency_key: str | None, prefix: str) -> str:
        return validate_idempotency_key(idempotency_key) if idempotency_key else new_idempotency_key(prefix)

    def _submit(self, method: str, path: str, body: dict | None, key: str,
                request_type: str) -> dict:
        ack = self.session.request_json(method, path, body=body, idempotency_key=key)
        return {
            "ack": ack,
            "client_request_id": key,
            "request_type": request_type,
            "request": body if body is not None else {},
        }

    def open_position(self, payload: dict, *, conditions: dict | None = None,
                      idempotency_key: str | None = None) -> dict:
        key = self._key(idempotency_key, "st-open")
        body = build_open_position_body(payload, conditions)
        return self._submit("POST", self._path("/positions"), body, key, "open_position")

    def place_pending_order(self, payload: dict, *, conditions: dict | None = None,
                            idempotency_key: str | None = None) -> dict:
        key = self._key(idempotency_key, "st-order")
        body = build_pending_order_body(payload, conditions)
        return self._submit("POST", self._path("/orders"), body, key, "create_order")

    def modify_order(self, order_id: str, payload: dict, *, conditions: dict | None = None,
                     idempotency_key: str | None = None) -> dict:
        order_id = validate_numeric_id(order_id, "order_id")
        key = self._key(idempotency_key, "st-modify")
        body = build_modify_order_body(payload, conditions)
        return self._submit("PATCH", self._path(f"/orders/{order_id}"), body, key, "modify_order")

    def cancel_order(self, order_id: str, *, idempotency_key: str | None = None) -> dict:
        order_id = validate_numeric_id(order_id, "order_id")
        key = self._key(idempotency_key, "st-cancel")
        return self._submit("DELETE", self._path(f"/orders/{order_id}"), None, key, "cancel_order")

    def close_position(self, position_id: str, *, volume=None, price=None, deviation=None,
                       close_by_position_id=None, conditions: dict | None = None,
                       idempotency_key: str | None = None) -> dict:
        position_id = validate_numeric_id(position_id, "position_id")
        key = self._key(idempotency_key, "st-close")
        params = build_close_position_params(
            volume=volume, price=price, deviation=deviation,
            close_by_position_id=close_by_position_id, conditions=conditions,
        )
        query = urllib.parse.urlencode(params)
        path = self._path(f"/positions/{position_id}") + (f"?{query}" if query else "")
        return self._submit("DELETE", path, None, key, "close_position")

    def operation_status(self, operation_id: str) -> dict:
        operation_id = validate_numeric_id(operation_id, "operation_id")
        return self.session.request_json("GET", self._path(f"/operations/{operation_id}"))
