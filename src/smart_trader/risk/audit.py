"""SQLite audit log for pre-trade risk decisions plus small persistent risk state.

Every evaluated risk decision (approved or rejected) is stored with its reasons and
metrics so the desk can show why an order was blocked. The state table holds the
day-start account anchor used by the daily loss gate. No credentials are stored.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS risk_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    source TEXT NOT NULL,
    action TEXT NOT NULL,
    instrument TEXT,
    side TEXT,
    volume TEXT,
    approved INTEGER NOT NULL,
    reasons TEXT NOT NULL,
    metrics TEXT NOT NULL,
    request TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_risk_decisions_ts ON risk_decisions(ts);
CREATE TABLE IF NOT EXISTS risk_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at REAL NOT NULL
);
"""


def _loads(text, default):
    if not text:
        return default
    try:
        value = json.loads(text)
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


class RiskAuditLog:
    """Small SQLite log with short-lived connections (WAL)."""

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
            "id": row[0],
            "ts": row[1],
            "source": row[2],
            "action": row[3],
            "instrument": row[4],
            "side": row[5],
            "volume": row[6],
            "approved": bool(row[7]),
            "reasons": _loads(row[8], []),
            "metrics": _loads(row[9], {}),
            "request": _loads(row[10], {}),
        }

    def record(self, *, action: str, source: str = "manual", instrument: str | None = None,
               side: str | None = None, volume: str | None = None, approved: bool,
               reasons: list | None = None, metrics: dict | None = None,
               request: dict | None = None, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO risk_decisions (ts, source, action, instrument, side, volume, approved, "
                "reasons, metrics, request) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    now, source, action, instrument, side, volume, 1 if approved else 0,
                    json.dumps(reasons or [], ensure_ascii=False),
                    json.dumps(metrics or {}, ensure_ascii=False),
                    json.dumps(request or {}, ensure_ascii=False),
                ),
            )
            decision_id = cursor.lastrowid
        return {
            "id": decision_id, "ts": now, "source": source, "action": action,
            "instrument": instrument, "side": side, "volume": volume,
            "approved": bool(approved), "reasons": list(reasons or []),
            "metrics": dict(metrics or {}), "request": dict(request or {}),
        }

    def list(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, ts, source, action, instrument, side, volume, approved, "
                "reasons, metrics, request FROM risk_decisions ORDER BY ts DESC, id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_state(self, key: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM risk_state WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        return _loads(row[0], {}) or None

    def set_state(self, key: str, value: dict, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO risk_state (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (key, json.dumps(value, ensure_ascii=False), now),
            )
