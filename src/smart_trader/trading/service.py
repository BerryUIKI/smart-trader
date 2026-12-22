"""Trading service: opt-in gate, idempotent submissions, audit and operation reconciliation."""
from __future__ import annotations

import time

from ..exness.errors import ApiError, ConfigError, TransportError, format_api_error
from .client import TradingClient
from .state import TradingState
from .validation import new_idempotency_key, validate_idempotency_key


class TradingService:
    """Desk-facing trading orchestration around `TradingClient` and `TradingState`."""

    def __init__(self, session, account_id, catalog, state: TradingState, *, enabled: bool = False,
                 client: TradingClient | None = None, poll_interval: float = 1.0,
                 stale_poll_after: float = 1.0, max_polls_per_refresh: int = 3):
        self.session = session
        self.account_id = str(account_id)
        self.catalog = catalog
        self.state = state
        self.enabled = enabled
        self.client = client or TradingClient(session, account_id)
        self.poll_interval = poll_interval
        self.stale_poll_after = stale_poll_after
        self.max_polls_per_refresh = max_polls_per_refresh
        self._last_refresh = 0.0

    # -- helpers -----------------------------------------------------------
    def _require_enabled(self) -> None:
        if not self.enabled:
            raise ConfigError(
                "Trading is disabled on this desk. Set DESK_TRADING_ENABLED=1 to submit orders."
            )

    def _conditions(self, instrument: str | None) -> dict | None:
        if not instrument:
            return None
        return self.catalog.conditions(instrument)

    @staticmethod
    def _key(idempotency_key: str | None, prefix: str) -> str:
        return validate_idempotency_key(idempotency_key) if idempotency_key else new_idempotency_key(prefix)

    @staticmethod
    def _view(entry: dict, *, duplicate: bool = False) -> dict:
        return {
            "client_request_id": entry.get("client_request_id"),
            "operation_id": entry.get("operation_id"),
            "status": entry.get("status"),
            "request_type": entry.get("request_type"),
            "request": entry.get("request"),
            "error_code": entry.get("error_code"),
            "error_message": entry.get("error_message"),
            "error_description": entry.get("error_description"),
            "created_at": entry.get("created_at"),
            "updated_at": entry.get("updated_at"),
            "duplicate": duplicate,
        }

    def _existing(self, key: str) -> dict | None:
        entry = self.state.operation(client_request_id=key)
        if entry is not None and entry.get("status") != "error":
            return self._view(entry, duplicate=True)
        return None

    def _submit(self, request_type: str, key: str, request_preview: dict, call) -> dict:
        try:
            result = call()
        except (ApiError, TransportError) as error:
            message = format_api_error(error) if isinstance(error, ApiError) else str(error)
            self.state.record_failure(key, request_type, request_preview, message)
            raise
        entry = self.state.record_submission(key, request_type, result["request"], result["ack"])
        return self._view(entry, duplicate=False)

    def _instrument_for_position(self, position_id: str) -> str | None:
        for item in self.state.snapshot().get("positions", []):
            if str(item.get("position_id")) == str(position_id):
                instrument = item.get("instrument")
                return str(instrument) if instrument else None
        return None

    def _instrument_for_order(self, order_id: str) -> str | None:
        for item in self.state.snapshot().get("orders", []):
            if str(item.get("order_id")) == str(order_id):
                instrument = item.get("instrument")
                return str(instrument) if instrument else None
        return None

    # -- submissions -------------------------------------------------------
    def open_position(self, payload: dict, *, idempotency_key: str | None = None) -> dict:
        self._require_enabled()
        key = self._key(idempotency_key, "st-open")
        existing = self._existing(key)
        if existing is not None:
            return existing
        instrument = payload.get("instrument") if isinstance(payload, dict) else None
        conditions = None
        if isinstance(instrument, str) and instrument.strip():
            conditions = self._conditions(instrument.strip().upper())
        return self._submit(
            "open_position", key, payload if isinstance(payload, dict) else {},
            lambda: self.client.open_position(payload, conditions=conditions, idempotency_key=key),
        )

    def place_pending_order(self, payload: dict, *, idempotency_key: str | None = None) -> dict:
        self._require_enabled()
        key = self._key(idempotency_key, "st-order")
        existing = self._existing(key)
        if existing is not None:
            return existing
        conditions = None
        if isinstance(payload, dict):
            order_type = str(payload.get("type") or "").strip().lower()
            instrument = payload.get("instrument")
            if order_type in ("limit", "stop") and isinstance(instrument, str) and instrument.strip():
                conditions = self._conditions(instrument.strip().upper())
            elif order_type == "sltp" and payload.get("position_id") is not None:
                position_instrument = self._instrument_for_position(str(payload.get("position_id")))
                conditions = self._conditions(position_instrument)
        return self._submit(
            "create_order", key, payload if isinstance(payload, dict) else {},
            lambda: self.client.place_pending_order(payload, conditions=conditions, idempotency_key=key),
        )

    def modify_order(self, order_id: str, payload: dict, *, idempotency_key: str | None = None) -> dict:
        self._require_enabled()
        key = self._key(idempotency_key, "st-modify")
        existing = self._existing(key)
        if existing is not None:
            return existing
        conditions = self._conditions(self._instrument_for_order(str(order_id)))
        preview = {"order_id": str(order_id), **(payload if isinstance(payload, dict) else {})}
        return self._submit(
            "modify_order", key, preview,
            lambda: self.client.modify_order(order_id, payload, conditions=conditions, idempotency_key=key),
        )

    def cancel_order(self, order_id: str, *, idempotency_key: str | None = None) -> dict:
        self._require_enabled()
        key = self._key(idempotency_key, "st-cancel")
        existing = self._existing(key)
        if existing is not None:
            return existing
        preview = {"order_id": str(order_id)}
        return self._submit(
            "cancel_order", key, preview,
            lambda: self.client.cancel_order(order_id, idempotency_key=key),
        )

    def close_position(self, position_id: str, *, volume=None, price=None, deviation=None,
                       close_by_position_id=None, idempotency_key: str | None = None) -> dict:
        self._require_enabled()
        key = self._key(idempotency_key, "st-close")
        existing = self._existing(key)
        if existing is not None:
            return existing
        conditions = self._conditions(self._instrument_for_position(str(position_id)))
        preview = {
            "position_id": str(position_id),
            "volume": volume, "price": price, "deviation": deviation,
            "close_by_position_id": close_by_position_id,
        }
        preview = {k: v for k, v in preview.items() if v is not None}
        return self._submit(
            "close_position", key, preview,
            lambda: self.client.close_position(
                position_id, volume=volume, price=price, deviation=deviation,
                close_by_position_id=close_by_position_id, conditions=conditions,
                idempotency_key=key,
            ),
        )

    # -- operation status --------------------------------------------------
    def operation_status(self, operation_id: str) -> dict:
        payload = self.client.operation_status(operation_id)
        entry = self.state.update_from_operation_status(payload)
        if entry is None:
            entry = {
                "client_request_id": payload.get("client_request_id"),
                "operation_id": payload.get("operation_id", operation_id),
                "request_type": payload.get("request_type"),
                "request": {},
                "status": payload.get("status"),
                "error_code": payload.get("error_code"),
                "error_message": payload.get("error_message"),
                "error_description": payload.get("description"),
                "created_at": payload.get("created_at"),
                "updated_at": payload.get("updated_at"),
            }
        return self._view(entry, duplicate=False)

    def refresh_pending_operations(self, now: float | None = None) -> int:
        """Poll due pending operations (GET operation status) as a recovery path for missed events."""
        now = time.time() if now is None else now
        if now - self._last_refresh < self.poll_interval:
            return 0
        self._last_refresh = now
        pending = self.state.pending_operations()
        polled = 0
        for entry in pending[:self.max_polls_per_refresh]:
            last_activity = entry.get("updated_at") or entry.get("created_at") or 0
            if now - last_activity < self.stale_poll_after:
                continue
            try:
                payload = self.client.operation_status(entry["operation_id"])
            except (ApiError, TransportError):
                continue
            self.state.update_from_operation_status(payload)
            polled += 1
        return polled

    def state_snapshot(self) -> dict:
        self.refresh_pending_operations()
        snapshot = self.state.snapshot()
        snapshot["enabled"] = self.enabled
        return snapshot
