"""SQLite store for strategy runner state, demo position mapping, decision audit and metadata."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runner_strategy_state (
    strategy TEXT PRIMARY KEY,
    instrument TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    family TEXT NOT NULL,
    name TEXT NOT NULL,
    last_bar_ts INTEGER,
    last_signal TEXT,
    last_action TEXT,
    last_error TEXT,
    last_run_at REAL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runner_positions (
    strategy TEXT PRIMARY KEY,
    instrument TEXT NOT NULL,
    position_id TEXT,
    side TEXT,
    volume TEXT,
    client_request_id TEXT,
    operation_id TEXT,
    status TEXT NOT NULL,
    opened_bar_ts INTEGER,
    opened_at REAL,
    closed_at REAL,
    detail TEXT,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runner_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    strategy TEXT NOT NULL,
    instrument TEXT,
    timeframe TEXT,
    bar_ts INTEGER,
    signal TEXT,
    action TEXT NOT NULL,
    volume TEXT,
    price TEXT,
    stop_loss TEXT,
    take_profit TEXT,
    approved INTEGER NOT NULL,
    reasons TEXT NOT NULL,
    mode TEXT NOT NULL,
    reference TEXT,
    details TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runner_decisions_ts ON runner_decisions(ts);
CREATE TABLE IF NOT EXISTS runner_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

_DECISION_COLUMNS = (
    "id, ts, strategy, instrument, timeframe, bar_ts, signal, action, volume, price, "
    "stop_loss, take_profit, approved, reasons, mode, reference, details"
)


def _loads(text, default):
    if not text:
        return default
    try:
        value = json.loads(text)
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


class RunnerStore:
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

    # -- strategy state ----------------------------------------------------
    def save_strategy_state(self, strategy: str, *, instrument: str, timeframe: str, family: str,
                            name: str, last_bar_ts: int | None, last_signal, last_action: str | None,
                            last_error: str | None, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runner_strategy_state (
                    strategy, instrument, timeframe, family, name, last_bar_ts, last_signal,
                    last_action, last_error, last_run_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(strategy) DO UPDATE SET
                    instrument = excluded.instrument,
                    timeframe = excluded.timeframe,
                    family = excluded.family,
                    name = excluded.name,
                    last_bar_ts = excluded.last_bar_ts,
                    last_signal = excluded.last_signal,
                    last_action = excluded.last_action,
                    last_error = excluded.last_error,
                    last_run_at = excluded.last_run_at,
                    updated_at = excluded.updated_at
                """,
                (
                    strategy, instrument, timeframe, family, name, last_bar_ts,
                    None if last_signal is None else str(last_signal),
                    last_action, last_error, now, now,
                ),
            )

    def state_for(self, strategy: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT strategy, instrument, timeframe, family, name, last_bar_ts, last_signal, "
                "last_action, last_error, last_run_at, updated_at "
                "FROM runner_strategy_state WHERE strategy = ?",
                (strategy,),
            ).fetchone()
        if row is None:
            return None
        keys = (
            "strategy", "instrument", "timeframe", "family", "name", "last_bar_ts", "last_signal",
            "last_action", "last_error", "last_run_at", "updated_at",
        )
        return dict(zip(keys, row))

    def list_strategy_states(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT strategy FROM runner_strategy_state ORDER BY strategy"
            ).fetchall()
        return [state for state in (self.state_for(row[0]) for row in rows) if state is not None]

    # -- demo runner positions ----------------------------------------------
    def set_position(self, strategy: str, *, instrument: str | None = None, position_id: str | None = None,
                     side: str | None = None, volume: str | None = None,
                     client_request_id: str | None = None, operation_id: str | None = None,
                     status: str, opened_bar_ts: int | None = None, opened_at: float | None = None,
                     closed_at: float | None = None, detail: str | None = None,
                     now: float | None = None) -> None:
        now = time.time() if now is None else now
        existing = self.get_position(strategy) or {}
        instrument = instrument if instrument is not None else existing.get("instrument") or ""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runner_positions (
                    strategy, instrument, position_id, side, volume, client_request_id,
                    operation_id, status, opened_bar_ts, opened_at, closed_at, detail, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(strategy) DO UPDATE SET
                    instrument = COALESCE(NULLIF(excluded.instrument, ''), runner_positions.instrument),
                    position_id = COALESCE(excluded.position_id, runner_positions.position_id),
                    side = COALESCE(excluded.side, runner_positions.side),
                    volume = COALESCE(excluded.volume, runner_positions.volume),
                    client_request_id = COALESCE(excluded.client_request_id, runner_positions.client_request_id),
                    operation_id = COALESCE(excluded.operation_id, runner_positions.operation_id),
                    status = excluded.status,
                    opened_bar_ts = COALESCE(excluded.opened_bar_ts, runner_positions.opened_bar_ts),
                    opened_at = COALESCE(excluded.opened_at, runner_positions.opened_at),
                    closed_at = COALESCE(excluded.closed_at, runner_positions.closed_at),
                    detail = COALESCE(excluded.detail, runner_positions.detail),
                    updated_at = excluded.updated_at
                """,
                (
                    strategy, instrument, position_id, side, volume, client_request_id,
                    operation_id, status, opened_bar_ts, opened_at, closed_at, detail, now,
                ),
            )

    def get_position(self, strategy: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT strategy, instrument, position_id, side, volume, client_request_id, "
                "operation_id, status, opened_bar_ts, opened_at, closed_at, detail, updated_at "
                "FROM runner_positions WHERE strategy = ?",
                (strategy,),
            ).fetchone()
        if row is None:
            return None
        keys = (
            "strategy", "instrument", "position_id", "side", "volume", "client_request_id",
            "operation_id", "status", "opened_bar_ts", "opened_at", "closed_at", "detail", "updated_at",
        )
        return dict(zip(keys, row))

    def list_positions(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT strategy FROM runner_positions ORDER BY strategy").fetchall()
        return [row for row in (self.get_position(item[0]) for item in rows) if row is not None]

    # -- decision audit ----------------------------------------------------
    def record_decision(self, *, strategy: str, instrument: str | None, timeframe: str | None,
                        bar_ts: int | None, signal, action: str, approved: bool, reasons: list[str],
                        mode: str, volume: str | None = None, price: str | None = None,
                        stop_loss: str | None = None, take_profit: str | None = None,
                        reference: str | None = None, details: dict | None = None,
                        now: float | None = None) -> dict:
        ts = time.time() if now is None else now
        reasons_list = [str(reason) for reason in (reasons or [])]
        details_dict = details if isinstance(details, dict) else {}
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO runner_decisions (
                    ts, strategy, instrument, timeframe, bar_ts, signal, action, volume, price,
                    stop_loss, take_profit, approved, reasons, mode, reference, details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts, strategy, instrument, timeframe, bar_ts,
                    None if signal is None else str(signal),
                    action, volume, price, stop_loss, take_profit,
                    1 if approved else 0, json.dumps(reasons_list, ensure_ascii=False),
                    mode, reference, json.dumps(details_dict, ensure_ascii=False),
                ),
            )
            decision_id = cursor.lastrowid
        return {
            "id": decision_id, "ts": ts, "strategy": strategy, "instrument": instrument,
            "timeframe": timeframe, "bar_ts": bar_ts,
            "signal": None if signal is None else str(signal),
            "action": action, "volume": volume, "price": price, "stop_loss": stop_loss,
            "take_profit": take_profit, "approved": bool(approved), "reasons": reasons_list,
            "mode": mode, "reference": reference, "details": details_dict,
        }

    def _decision_row(self, row) -> dict:
        return {
            "id": row[0], "ts": row[1], "strategy": row[2], "instrument": row[3],
            "timeframe": row[4], "bar_ts": row[5], "signal": row[6], "action": row[7],
            "volume": row[8], "price": row[9], "stop_loss": row[10], "take_profit": row[11],
            "approved": bool(row[12]), "reasons": _loads(row[13], []), "mode": row[14],
            "reference": row[15], "details": _loads(row[16], {}),
        }

    def list_decisions(self, limit: int = 100, strategy: str | None = None) -> list[dict]:
        query = f"SELECT {_DECISION_COLUMNS} FROM runner_decisions"
        params: list = []
        if strategy:
            query += " WHERE strategy = ?"
            params.append(strategy)
        query += " ORDER BY ts DESC, id DESC LIMIT ?"
        params.append(max(1, int(limit)))
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._decision_row(row) for row in rows]

    def decision_counts(self) -> dict:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(approved), 0) FROM runner_decisions"
            ).fetchone()
        total = int(row[0] or 0)
        approved = int(row[1] or 0)
        return {"total": total, "approved": approved, "rejected": total - approved}

    # -- metadata ----------------------------------------------------------
    def get_meta(self, key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM runner_meta WHERE key = ?", (key,)).fetchone()
        return None if row is None else row[0]

    def set_meta(self, key: str, value: str | None) -> None:
        with self._connect() as conn:
            if value is None:
                conn.execute("DELETE FROM runner_meta WHERE key = ?", (key,))
            else:
                conn.execute(
                    "INSERT INTO runner_meta (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, str(value)),
                )

    def reset(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM runner_strategy_state")
            conn.execute("DELETE FROM runner_positions")
            conn.execute("DELETE FROM runner_decisions")
            conn.execute("DELETE FROM runner_meta")
