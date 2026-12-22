"""Thread-safe local trading state built from Server Events snapshots and transaction events.

The state keeps the currently open positions, active pending orders, account state and
operation history. Snapshots replace the baseline; `transaction_event` payloads only
contain entities created or changed by one transaction, so they are upserted by id and
filtered by state when the desk reads them.
"""
from __future__ import annotations

import copy
import threading
import time

from .audit import TradingAuditLog

ACTIVE_ORDER_STATES = ("pending_new", "placed")
TERMINAL_OPERATION_STATES = ("confirmed", "rejected", "failed")
_EVENT_STATUS_MAP = {"success": "confirmed", "rejected": "rejected", "failed": "failed"}


class TradingState:
    def __init__(self, audit: TradingAuditLog | None = None, *, operation_history: int = 200):
        self._audit = audit
        self._lock = threading.RLock()
        self._positions: dict[str, dict] = {}
        self._orders: dict[str, dict] = {}
        self._account_state: dict | None = None
        self._operations: dict[str, dict] = {}
        self._feed = {
            "connected": False,
            "last_error": None,
            "reconnects": 0,
            "snapshot_at": None,
            "last_event_at": None,
            "account_state_at": None,
        }
        self._version = 0
        self._operation_history = operation_history
        if audit is not None:
            for entry in reversed(audit.list(limit=operation_history)):
                self._remember(entry)

    # -- helpers -----------------------------------------------------------
    def _remember(self, entry: dict) -> None:
        key = entry.get("client_request_id") or (
            f"op-{entry.get('operation_id')}" if entry.get("operation_id") else None
        )
        if key:
            self._operations[key] = dict(entry)

    def _bump(self) -> None:
        self._version += 1

    def _find_operation_locked(self, client_request_id, operation_id) -> dict | None:
        if client_request_id:
            entry = self._operations.get(client_request_id)
            if entry is not None:
                return entry
            for entry in self._operations.values():
                if entry.get("client_request_id") == client_request_id:
                    return entry
        if operation_id:
            for entry in self._operations.values():
                if entry.get("operation_id") == operation_id:
                    return entry
        return None

    def _update_operation_locked(self, client_request_id, operation_id, *, status=None,
                                 error_code=None, error_message=None, error_description=None,
                                 now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        entry = self._find_operation_locked(client_request_id, operation_id)
        if entry is None:
            if not client_request_id and not operation_id:
                return None
            key = client_request_id or f"op-{operation_id}"
            entry = {
                "client_request_id": client_request_id,
                "operation_id": operation_id,
                "request_type": "unknown",
                "request": {},
                "ack": None,
                "status": "pending",
                "error_code": None,
                "error_message": None,
                "error_description": None,
                "created_at": now,
                "updated_at": now,
            }
            self._operations[key] = entry

        fields: dict = {}
        if status is not None:
            current = entry.get("status")
            if status == "pending" and current in TERMINAL_OPERATION_STATES:
                pass  # never downgrade a terminal status back to pending
            elif current != status:
                entry["status"] = status
                fields["status"] = status
        for field, value in (
            ("error_code", error_code),
            ("error_message", error_message),
            ("error_description", error_description),
        ):
            if value is not None:
                entry[field] = value
                fields[field] = value
        if operation_id and not entry.get("operation_id"):
            entry["operation_id"] = operation_id
            fields["operation_id"] = operation_id
        if fields:
            entry["updated_at"] = now
            fields["updated_at"] = now
            if self._audit is not None:
                if entry.get("client_request_id"):
                    self._audit.update_by_client_request_id(entry["client_request_id"], **fields)
                elif operation_id:
                    self._audit.update_by_operation_id(operation_id, **fields)
        return entry

    # -- feed status -------------------------------------------------------
    def set_feed(self, **fields) -> None:
        with self._lock:
            self._feed.update(fields)
            self._bump()

    def bump_reconnects(self) -> None:
        with self._lock:
            self._feed["reconnects"] = int(self._feed.get("reconnects") or 0) + 1
            self._bump()

    def feed_status(self) -> dict:
        with self._lock:
            return dict(self._feed)

    # -- Server Events -----------------------------------------------------
    def apply_snapshot(self, payload: dict, *, now: float | None = None,
                       event_time: str | None = None) -> None:
        now = time.time() if now is None else now
        payload = payload if isinstance(payload, dict) else {}
        with self._lock:
            positions: dict[str, dict] = {}
            for item in payload.get("positions") or []:
                if isinstance(item, dict) and item.get("position_id") is not None:
                    positions[str(item["position_id"])] = copy.deepcopy(item)
            orders: dict[str, dict] = {}
            for item in payload.get("orders") or []:
                if isinstance(item, dict) and item.get("order_id") is not None:
                    orders[str(item["order_id"])] = copy.deepcopy(item)
            self._positions = positions
            self._orders = orders
            if isinstance(payload.get("account_state"), dict):
                self._account_state = copy.deepcopy(payload["account_state"])
            self._feed["snapshot_at"] = now
            if event_time:
                self._feed["last_event_at"] = now
            self._bump()

    @staticmethod
    def _merge_entity(store: dict[str, dict], key: str, item: dict) -> None:
        existing = store.get(key)
        store[key] = {**existing, **copy.deepcopy(item)} if existing else copy.deepcopy(item)

    def apply_transaction(self, event: dict, *, now: float | None = None) -> None:
        now = time.time() if now is None else now
        event = event if isinstance(event, dict) else {}
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        with self._lock:
            for item in payload.get("orders") or []:
                if isinstance(item, dict) and item.get("order_id") is not None:
                    self._merge_entity(self._orders, str(item["order_id"]), item)
            for item in payload.get("positions") or []:
                if isinstance(item, dict) and item.get("position_id") is not None:
                    self._merge_entity(self._positions, str(item["position_id"]), item)
            if isinstance(payload.get("account_state"), dict):
                self._account_state = copy.deepcopy(payload["account_state"])
            self._feed["last_event_at"] = now
            mapped = _EVENT_STATUS_MAP.get(event.get("status"))
            if mapped is not None and (event.get("client_request_id") or event.get("operation_id")):
                self._update_operation_locked(
                    event.get("client_request_id"), event.get("operation_id"),
                    status=mapped,
                    error_code=event.get("error_code"),
                    error_message=event.get("error_message"),
                    error_description=event.get("description"),
                    now=now,
                )
            self._bump()

    def apply_account_state_event(self, event: dict, *, now: float | None = None) -> None:
        now = time.time() if now is None else now
        event = event if isinstance(event, dict) else {}
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        state = payload.get("account_state")
        with self._lock:
            if isinstance(state, dict):
                self._account_state = copy.deepcopy(state)
            self._feed["account_state_at"] = now
            self._feed["last_event_at"] = now
            self._bump()

    # -- operations --------------------------------------------------------
    def record_submission(self, client_request_id: str, request_type: str, request: dict,
                          ack: dict, *, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        ack_status = ack.get("status")
        status = "pending" if ack_status in (None, "accepted") else str(ack_status)
        entry = {
            "client_request_id": client_request_id,
            "operation_id": ack.get("operation_id"),
            "request_type": request_type,
            "request": copy.deepcopy(request or {}),
            "ack": copy.deepcopy(ack),
            "status": status,
            "error_code": None,
            "error_message": None,
            "error_description": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._operations[client_request_id] = entry
            if self._audit is not None:
                self._audit.record(
                    client_request_id, request_type, request or {}, ack=ack, status=status, now=now
                )
            self._bump()
        return copy.deepcopy(entry)

    def record_failure(self, client_request_id: str, request_type: str, request: dict,
                       error_message: str, *, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        entry = {
            "client_request_id": client_request_id,
            "operation_id": None,
            "request_type": request_type,
            "request": copy.deepcopy(request or {}),
            "ack": None,
            "status": "error",
            "error_code": None,
            "error_message": error_message,
            "error_description": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._operations[client_request_id] = entry
            if self._audit is not None:
                self._audit.record(
                    client_request_id, request_type, request or {}, ack=None, status="error",
                    error_message=error_message, now=now,
                )
            self._bump()
        return copy.deepcopy(entry)

    def update_from_operation_status(self, status_payload: dict, *,
                                     now: float | None = None) -> dict | None:
        if not isinstance(status_payload, dict):
            return None
        status = status_payload.get("status")
        if status not in ("pending", "confirmed", "rejected", "failed"):
            return None
        with self._lock:
            entry = self._update_operation_locked(
                status_payload.get("client_request_id"),
                status_payload.get("operation_id"),
                status=status,
                error_code=status_payload.get("error_code"),
                error_message=status_payload.get("error_message"),
                error_description=status_payload.get("description"),
                now=now,
            )
            self._bump()
            return copy.deepcopy(entry) if entry is not None else None

    def operation(self, *, client_request_id: str | None = None,
                  operation_id: str | None = None) -> dict | None:
        with self._lock:
            entry = self._find_operation_locked(client_request_id, operation_id)
            return copy.deepcopy(entry) if entry is not None else None

    def pending_operations(self) -> list[dict]:
        with self._lock:
            pending = [
                copy.deepcopy(entry) for entry in self._operations.values()
                if entry.get("status") == "pending" and entry.get("operation_id")
            ]
        pending.sort(key=lambda item: item.get("created_at") or 0)
        return pending

    # -- read model --------------------------------------------------------
    def has_snapshot(self) -> bool:
        with self._lock:
            return self._feed.get("snapshot_at") is not None

    def snapshot(self) -> dict:
        with self._lock:
            positions = [
                copy.deepcopy(item) for item in self._positions.values()
                if item.get("state", "open") == "open"
            ]
            orders = [
                copy.deepcopy(item) for item in self._orders.values()
                if item.get("state") in ACTIVE_ORDER_STATES
            ]
            operations = sorted(
                (copy.deepcopy(item) for item in self._operations.values()),
                key=lambda item: (item.get("created_at") or 0, item.get("updated_at") or 0),
                reverse=True,
            )[:self._operation_history]
            return {
                "positions": positions,
                "orders": orders,
                "account_state": copy.deepcopy(self._account_state),
                "feed": dict(self._feed),
                "operations": operations,
                "version": self._version,
                "updated_at": time.time(),
            }
