"""SQLite audit log for submitted trading operations.

Every trading request accepted locally is recorded by its client request id (the
idempotency key echoed by the API). The log lets the desk show operation history
and lets operation status updates be correlated by `client_request_id` or
`operation_id`. It never stores credentials or signed headers.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS trading_operations (
    client_request_id TEXT PRIMARY KEY,
    operation_id TEXT,
    request_type TEXT NOT NULL,
    request_json TEXT NOT NULL,
    ack_json TEXT,
    status TEXT NOT NULL,
    error_code INTEGER,
    error_message TEXT,
    error_description TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trading_operations_operation_id
    ON trading_operations(operation_id);
"""

_UPDATABLE = ("operation_id", "status", "error_code", "error_message", "error_description", "updated_at")


def _loads(text) -> dict:
    if not text:
        return {}
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


class TradingAuditLog:
    """Small SQLite log with short-lived connections (WAL), safe to call from several threads."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(self.path.parent) not in ("", "."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _row_to_dict(row) -> dict:
        return {
            "client_request_id": row[0],
            "operation_id": row[1],
            "request_type": row[2],
            "request": _loads(row[3]),
            "ack": _loads(row[4]),
            "status": row[5],
            "error_code": row[6],
            "error_message": row[7],
            "error_description": row[8],
            "created_at": row[9],
            "updated_at": row[10],
        }

    def record(self, client_request_id: str, request_type: str, request: dict, *,
               ack: dict | None = None, status: str = "pending", error_code=None,
               error_message=None, error_description=None, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO trading_operations (
                    client_request_id, operation_id, request_type, request_json, ack_json,
                    status, error_code, error_message, error_description, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(client_request_id) DO UPDATE SET
                    operation_id = COALESCE(excluded.operation_id, trading_operations.operation_id),
                    request_type = excluded.request_type,
                    request_json = excluded.request_json,
                    ack_json = excluded.ack_json,
                    status = excluded.status,
                    error_code = excluded.error_code,
                    error_message = excluded.error_message,
                    error_description = excluded.error_description,
                    updated_at = excluded.updated_at
                """,
                (
                    client_request_id,
                    (ack or {}).get("operation_id"),
                    request_type,
                    json.dumps(request or {}, ensure_ascii=False),
                    json.dumps(ack, ensure_ascii=False) if ack is not None else None,
                    status,
                    error_code,
                    error_message,
                    error_description,
                    now,
                    now,
                ),
            )
        return self.get(client_request_id=client_request_id) or {}

    def get(self, *, client_request_id: str | None = None, operation_id: str | None = None) -> dict | None:
        with self._connect() as conn:
            if client_request_id:
                row = conn.execute(
                    "SELECT client_request_id, operation_id, request_type, request_json, ack_json, "
                    "status, error_code, error_message, error_description, created_at, updated_at "
                    "FROM trading_operations WHERE client_request_id = ?",
                    (client_request_id,),
                ).fetchone()
            elif operation_id:
                row = conn.execute(
                    "SELECT client_request_id, operation_id, request_type, request_json, ack_json, "
                    "status, error_code, error_message, error_description, created_at, updated_at "
                    "FROM trading_operations WHERE operation_id = ? ORDER BY created_at DESC LIMIT 1",
                    (operation_id,),
                ).fetchone()
            else:
                return None
        return self._row_to_dict(row) if row is not None else None

    def _update(self, column: str, value: str, fields: dict) -> int:
        updates = {k: v for k, v in fields.items() if k in _UPDATABLE}
        if not updates:
            return 0
        assignments = ", ".join(f"{key} = ?" for key in updates)
        params = list(updates.values()) + [value]
        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE trading_operations SET {assignments} WHERE {column} = ?", params
            )
            return cursor.rowcount

    def update_by_client_request_id(self, client_request_id: str, **fields) -> int:
        fields.setdefault("updated_at", time.time())
        return self._update("client_request_id", client_request_id, fields)

    def update_by_operation_id(self, operation_id: str, **fields) -> int:
        fields.setdefault("updated_at", time.time())
        return self._update("operation_id", operation_id, fields)

    def list(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT client_request_id, operation_id, request_type, request_json, ack_json, "
                "status, error_code, error_message, error_description, created_at, updated_at "
                "FROM trading_operations ORDER BY created_at DESC, updated_at DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]
