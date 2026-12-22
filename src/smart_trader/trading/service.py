"""Trading service: opt-in gate, risk checks, idempotent submissions, audit and reconciliation."""
from __future__ import annotations

import time

from ..exness.errors import ApiError, ConfigError, TransportError, format_api_error
from ..risk.engine import RiskRejected
from .client import TradingClient
from .history import HistoryService
from .state import TradingState
from .validation import (
    build_close_position_params,
    build_modify_order_body,
    build_open_position_body,
    build_pending_order_body,
    new_idempotency_key,
    validate_idempotency_key,
    validate_instrument,
    validate_numeric_id,
)


def _error_summary(error: Exception) -> str:
    if isinstance(error, ApiError):
        return format_api_error(error)
    return str(error)


class TradingService:
    """Desk-facing trading orchestration around `TradingClient`, `TradingState` and risk gates."""

    def __init__(self, session, account_id, catalog, state: TradingState, *, enabled: bool = False,
                 client: TradingClient | None = None, risk=None, history: HistoryService | None = None,
                 poll_interval: float = 1.0, stale_poll_after: float = 1.0,
                 max_polls_per_refresh: int = 3):
        self.session = session
        self.account_id = str(account_id)
        self.catalog = catalog
        self.state = state
        self.enabled = enabled
        self.client = client or TradingClient(session, account_id)
        self.risk = risk
        self.history = history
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

    def _check_risk(self, action: str, payload: dict, source: str = "manual") -> None:
        if self.risk is None:
            return
        decision = self.risk.evaluate(action, payload, source=source)
        if not decision.get("approved"):
            raise RiskRejected(decision)

    # -- submissions -------------------------------------------------------
    def open_position(self, payload: dict, *, idempotency_key: str | None = None,
                      source: str = "manual") -> dict:
        self._require_enabled()
        key = self._key(idempotency_key, "st-open")
        existing = self._existing(key)
        if existing is not None:
            return existing
        conditions = None
        if isinstance(payload, dict) and payload.get("instrument") is not None:
            try:
                instrument = validate_instrument(payload.get("instrument"))
            except ConfigError:
                instrument = None
            if instrument:
                conditions = self._conditions(instrument)
        normalized = build_open_position_body(payload, conditions)
        self._check_risk("open_position", normalized, source)
        return self._submit(
            "open_position", key, normalized,
            lambda: self.client.open_position(normalized, conditions=conditions, idempotency_key=key),
        )

    def place_pending_order(self, payload: dict, *, idempotency_key: str | None = None,
                            source: str = "manual") -> dict:
        self._require_enabled()
        key = self._key(idempotency_key, "st-order")
        existing = self._existing(key)
        if existing is not None:
            return existing
        conditions = None
        raw_type = ""
        if isinstance(payload, dict) and isinstance(payload.get("type"), str):
            raw_type = payload["type"].strip().lower()
        if raw_type in ("limit", "stop"):
            try:
                instrument = validate_instrument(payload.get("instrument"))
            except ConfigError:
                instrument = None
            if instrument:
                conditions = self._conditions(instrument)
        elif raw_type == "sltp" and payload.get("position_id") is not None:
            position_instrument = self._instrument_for_position(str(payload.get("position_id")))
            conditions = self._conditions(position_instrument)
        normalized = build_pending_order_body(payload, conditions)
        action = "sltp_order" if normalized.get("type") == "sltp" else "place_order"
        self._check_risk(action, normalized, source)
        return self._submit(
            "create_order", key, normalized,
            lambda: self.client.place_pending_order(normalized, conditions=conditions, idempotency_key=key),
        )

    def modify_order(self, order_id: str, payload: dict, *, idempotency_key: str | None = None,
                     source: str = "manual") -> dict:
        self._require_enabled()
        order_id = validate_numeric_id(order_id, "order_id")
        key = self._key(idempotency_key, "st-modify")
        existing = self._existing(key)
        if existing is not None:
            return existing
        conditions = self._conditions(self._instrument_for_order(order_id))
        normalized = build_modify_order_body(payload, conditions)
        risk_payload = {**normalized, "order_id": order_id}
        self._check_risk("modify_order", risk_payload, source)
        return self._submit(
            "modify_order", key, normalized,
            lambda: self.client.modify_order(order_id, normalized, conditions=conditions, idempotency_key=key),
        )

    def cancel_order(self, order_id: str, *, idempotency_key: str | None = None,
                     source: str = "manual") -> dict:
        self._require_enabled()
        order_id = validate_numeric_id(order_id, "order_id")
        key = self._key(idempotency_key, "st-cancel")
        existing = self._existing(key)
        if existing is not None:
            return existing
        self._check_risk("cancel_order", {"order_id": order_id}, source)
        return self._submit(
            "cancel_order", key, {"order_id": order_id},
            lambda: self.client.cancel_order(order_id, idempotency_key=key),
        )

    def close_position(self, position_id: str, *, volume=None, price=None, deviation=None,
                       close_by_position_id=None, idempotency_key: str | None = None,
                       source: str = "manual") -> dict:
        self._require_enabled()
        position_id = validate_numeric_id(position_id, "position_id")
        key = self._key(idempotency_key, "st-close")
        existing = self._existing(key)
        if existing is not None:
            return existing
        conditions = self._conditions(self._instrument_for_position(position_id))
        params = build_close_position_params(
            volume=volume, price=price, deviation=deviation,
            close_by_position_id=close_by_position_id, conditions=conditions,
        )
        risk_payload = {"position_id": position_id, **params}
        self._check_risk("close_position", risk_payload, source)
        return self._submit(
            "close_position", key, risk_payload,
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

    # -- reconciliation ----------------------------------------------------
    def reconcile(self, *, days: int | None = None, now: float | None = None) -> dict:
        """Reconcile pending operations, active state and recent history with the API.

        Never raises for API/transport failures: each section reports `ok`/`error`.
        """
        now = time.time() if now is None else now
        checked = 0
        operation_errors: list[str] = []
        for entry in self.state.pending_operations():
            operation_id = entry.get("operation_id")
            try:
                payload = self.client.operation_status(operation_id)
            except (ApiError, TransportError) as error:
                operation_errors.append(f"{operation_id}: {_error_summary(error)}")
                continue
            checked += 1
            self.state.update_from_operation_status(payload)
        summary: dict = {
            "reconciled_at": now,
            "operations": {"checked": checked, "errors": operation_errors},
            "snapshot": {"ok": False},
            "history": {"ok": False},
        }
        try:
            snapshot = self.session.get_json(f"/v1/trading/accounts/{self.account_id}/snapshot")
        except (ApiError, TransportError) as error:
            summary["snapshot"] = {"ok": False, "error": _error_summary(error)}
        else:
            data = snapshot if isinstance(snapshot, dict) else {}
            self.state.apply_snapshot(data, now=now)
            summary["snapshot"] = {
                "ok": True,
                "positions": len(data.get("positions") or []),
                "orders": len(data.get("orders") or []),
            }
        if self.history is None:
            summary["history"] = {"ok": False, "error": "history service not configured"}
        else:
            try:
                result = self.history.refresh(days=days, now=now)
            except (ApiError, TransportError) as error:
                summary["history"] = {"ok": False, "error": _error_summary(error)}
            else:
                summary["history"] = {"ok": True, **result}
        return summary
