"""SQLite storage for the instrument catalog, cached conditions and candles."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS instruments (
    instrument TEXT PRIMARY KEY,
    fetched_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS instrument_conditions (
    instrument TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    fetched_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS candles (
    instrument TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    price_type TEXT NOT NULL,
    ts_open INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL,
    PRIMARY KEY (instrument, timeframe, price_type, ts_open)
);
"""


class Store:
    """Small SQLite wrapper; every operation uses a short-lived connection in WAL mode."""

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

    # -- instruments -----------------------------------------------------
    def save_instruments(self, instruments: list[str], fetched_at: int | None = None) -> None:
        now = int(time.time() if fetched_at is None else fetched_at)
        with self._connect() as conn:
            conn.execute("DELETE FROM instruments")
            conn.executemany(
                "INSERT OR REPLACE INTO instruments (instrument, fetched_at) VALUES (?, ?)",
                [(name, now) for name in instruments],
            )

    def list_instruments(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT instrument FROM instruments ORDER BY instrument").fetchall()
        return [row[0] for row in rows]

    # -- instrument conditions --------------------------------------------
    def save_conditions(self, instrument: str, payload: dict, fetched_at: int | None = None) -> None:
        now = int(time.time() if fetched_at is None else fetched_at)
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO instrument_conditions (instrument, payload, fetched_at) VALUES (?, ?, ?)",
                (instrument, json.dumps(payload, ensure_ascii=False), now),
            )

    def get_conditions(self, instrument: str, max_age_s: float | None = None) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload, fetched_at FROM instrument_conditions WHERE instrument = ?", (instrument,)
            ).fetchone()
        if row is None:
            return None
        payload, fetched_at = row
        if max_age_s is not None and (time.time() - fetched_at) > max_age_s:
            return None
        try:
            data = json.loads(payload)
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    # -- candles -----------------------------------------------------------
    def upsert_candles(self, instrument: str, timeframe: str, candles: list[dict],
                       price_type: str = "bid") -> int:
        """Insert or update candles; each item needs ts/open/high/low/close and optional volume."""
        rows = [
            (
                instrument, timeframe, price_type, int(c["ts"]),
                float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]),
                None if c.get("volume") is None else float(c["volume"]),
            )
            for c in candles
        ]
        if not rows:
            return 0
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO candles (instrument, timeframe, price_type, ts_open, open, high, low, close, volume)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(instrument, timeframe, price_type, ts_open) DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume
                """,
                rows,
            )
        return len(rows)

    def last_candle_ts(self, instrument: str, timeframe: str, price_type: str = "bid") -> int | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT MAX(ts_open) FROM candles WHERE instrument = ? AND timeframe = ? AND price_type = ?",
                (instrument, timeframe, price_type),
            ).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def first_candle_ts(self, instrument: str, timeframe: str, price_type: str = "bid") -> int | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT MIN(ts_open) FROM candles WHERE instrument = ? AND timeframe = ? AND price_type = ?",
                (instrument, timeframe, price_type),
            ).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def get_candles(self, instrument: str, timeframe: str, limit: int = 500,
                    price_type: str = "bid") -> list[dict]:
        """Return up to `limit` most recent candles in ascending time order."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT ts_open, open, high, low, close, volume FROM candles
                WHERE instrument = ? AND timeframe = ? AND price_type = ?
                ORDER BY ts_open DESC LIMIT ?
                """,
                (instrument, timeframe, price_type, int(limit)),
            ).fetchall()
        rows.reverse()
        return [{"t": int(r[0]), "o": r[1], "h": r[2], "l": r[3], "c": r[4], "v": r[5]} for r in rows]
