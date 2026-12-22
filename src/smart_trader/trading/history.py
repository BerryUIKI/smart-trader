"""Trading history: local SQLite cache plus cursor-paginated Exness history sync.

History endpoints return closed orders and deals in ascending `event_time` order with
opaque `next_cursor` pagination. Each request window must fit the account's
`history_age_days` / `history_range_days` constants from `/limits`, and a cursor
cannot be combined with filters other than `limit`.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.parse
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from ..exness.errors import ApiError, TransportError
from ..exness.market_data import find_operation_limits

MAX_PAGE_LIMIT = 200
DEFAULT_PAGE_LIMIT = 200
DEFAULT_MAX_PAGES = 50
DEFAULT_REQUEST_INTERVAL_S = 0.55
INCREMENTAL_OVERLAP_S = 300.0
FALLBACK_HISTORY_AGE_DAYS = 30
FALLBACK_HISTORY_RANGE_DAYS = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders_history (
    order_id TEXT PRIMARY KEY,
    event_time TEXT,
    event_ts REAL,
    state TEXT,
    instrument TEXT,
    payload TEXT NOT NULL,
    fetched_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_history_event_ts ON orders_history(event_ts);
CREATE TABLE IF NOT EXISTS deals_history (
    deal_id TEXT PRIMARY KEY,
    event_time TEXT,
    event_ts REAL,
    type TEXT,
    instrument TEXT,
    position_id TEXT,
    order_id TEXT,
    payload TEXT NOT NULL,
    fetched_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_deals_history_event_ts ON deals_history(event_ts);
"""


def _parse_iso(text) -> float | None:
    if not isinstance(text, str) or not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _loads(text, default):
    if not text:
        return default
    try:
        value = json.loads(text)
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


class TradingHistoryStore:
    """SQLite cache of historical orders and deals (keyed by Exness ids)."""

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

    def save_orders(self, items: list[dict], now: float | None = None) -> int:
        now = time.time() if now is None else now
        rows = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("order"), dict):
                continue
            order = item["order"]
            order_id = order.get("order_id")
            if order_id is None:
                continue
            rows.append((
                str(order_id), item.get("event_time"),
                _parse_iso(item.get("event_time")), order.get("state"), order.get("instrument"),
                json.dumps(item, ensure_ascii=False), now,
            ))
        if not rows:
            return 0
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO orders_history (order_id, event_time, event_ts, state, instrument, payload, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(order_id) DO UPDATE SET "
                "event_time = excluded.event_time, event_ts = excluded.event_ts, state = excluded.state, "
                "instrument = excluded.instrument, payload = excluded.payload, fetched_at = excluded.fetched_at",
                rows,
            )
        return len(rows)

    def save_deals(self, items: list[dict], now: float | None = None) -> int:
        now = time.time() if now is None else now
        rows = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("deal"), dict):
                continue
            deal = item["deal"]
            deal_id = deal.get("deal_id")
            if deal_id is None:
                continue
            rows.append((
                str(deal_id), item.get("event_time"), _parse_iso(item.get("event_time")),
                deal.get("type"), deal.get("instrument"),
                None if deal.get("position_id") is None else str(deal.get("position_id")),
                None if deal.get("order_id") is None else str(deal.get("order_id")),
                json.dumps(item, ensure_ascii=False), now,
            ))
        if not rows:
            return 0
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO deals_history (deal_id, event_time, event_ts, type, instrument, "
                "position_id, order_id, payload, fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(deal_id) DO UPDATE SET event_time = excluded.event_time, "
                "event_ts = excluded.event_ts, type = excluded.type, instrument = excluded.instrument, "
                "position_id = excluded.position_id, order_id = excluded.order_id, "
                "payload = excluded.payload, fetched_at = excluded.fetched_at",
                rows,
            )
        return len(rows)

    def _list(self, table: str, limit: int) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT payload FROM {table} ORDER BY event_ts DESC, event_time DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [_loads(row[0], {}) for row in rows]

    def list_orders(self, limit: int = 100) -> list[dict]:
        return self._list("orders_history", limit)

    def list_deals(self, limit: int = 100) -> list[dict]:
        return self._list("deals_history", limit)

    def max_event_ts(self, kind: str) -> float | None:
        table = "deals_history" if kind == "deals" else "orders_history"
        with self._connect() as conn:
            row = conn.execute(f"SELECT MAX(event_ts) FROM {table}").fetchone()
        return None if row is None or row[0] is None else float(row[0])


class HistoryService:
    """Fetches orders/deals history in valid windows and stores it locally."""

    def __init__(self, session, account_id: str, store: TradingHistoryStore, *,
                 page_limit: int = DEFAULT_PAGE_LIMIT, max_pages: int = DEFAULT_MAX_PAGES,
                 request_interval: float = DEFAULT_REQUEST_INTERVAL_S):
        self.session = session
        self.account_id = str(account_id)
        self.store = store
        self.page_limit = max(1, min(int(page_limit), MAX_PAGE_LIMIT))
        self.max_pages = max(1, int(max_pages))
        self.request_interval = request_interval
        self._limits: dict[str, dict] = {}
        self._pace_lock = threading.Lock()
        self._last_request_at = 0.0

    def _pace(self) -> None:
        if self.request_interval <= 0:
            return
        with self._pace_lock:
            wait = self.request_interval - (time.monotonic() - self._last_request_at)
            if wait > 0:
                time.sleep(wait)
            self._last_request_at = time.monotonic()

    def _load_limits(self) -> dict[str, dict]:
        if not self._limits:
            try:
                data = self.session.get_json(f"/v1/configuration/accounts/{self.account_id}/limits")
            except (ApiError, TransportError):
                data = {}
            self._limits = {
                "deals": find_operation_limits(data, "getDealsHistory"),
                "orders": find_operation_limits(data, "getOrdersHistory"),
            }
        return self._limits

    def _window_params(self, kind: str, days: int | None) -> tuple[int, int]:
        limits = self._load_limits().get(kind) or {}
        age_days = int(limits.get("history_age_days") or FALLBACK_HISTORY_AGE_DAYS)
        range_days = int(limits.get("history_range_days") or FALLBACK_HISTORY_RANGE_DAYS)
        age_days = max(1, age_days)
        range_days = max(1, min(range_days, age_days))
        requested = age_days if days is None else max(1, min(int(days), age_days))
        return requested, range_days

    def _fetch_window(self, kind: str, from_iso: str, to_iso: str) -> tuple[list[dict], int]:
        path = f"/v1/history/accounts/{self.account_id}/{kind}"
        items: list[dict] = []
        pages = 0
        next_cursor: str | None = None
        while pages < self.max_pages:
            if next_cursor:
                query = urllib.parse.urlencode({"cursor": next_cursor, "limit": str(self.page_limit)})
            else:
                query = urllib.parse.urlencode({"from": from_iso, "to": to_iso, "limit": str(self.page_limit)})
            self._pace()
            data = self.session.get_json(f"{path}?{query}")
            pages += 1
            batch = data.get("items") if isinstance(data, dict) else None
            if isinstance(batch, list):
                items.extend(item for item in batch if isinstance(item, dict))
            next_cursor = data.get("next_cursor") if isinstance(data, dict) else None
            if not isinstance(next_cursor, str) or not next_cursor or not data.get("has_more"):
                break
        return items, pages

    def _refresh(self, kind: str, *, days: int | None, incremental: bool, now: float) -> dict:
        requested_days, range_days = self._window_params(kind, days)
        now_s = int(now)
        age_cutoff = now_s - requested_days * 86400
        start = age_cutoff
        if incremental:
            last = self.store.max_event_ts(kind)
            if last is not None:
                start = max(start, int(last - INCREMENTAL_OVERLAP_S))
        start = min(start, now_s)
        windows: list[tuple[int, int]] = []
        cursor = start
        while cursor < now_s and len(windows) < self.max_pages:
            end = min(now_s, cursor + range_days * 86400)
            windows.append((cursor, end))
            cursor = end
        all_items: list[dict] = []
        pages = 0
        for window_start, window_end in windows:
            items, window_pages = self._fetch_window(kind, _iso(window_start), _iso(window_end))
            all_items.extend(items)
            pages += window_pages
        saved = self.store.save_deals(all_items, now=now) if kind == "deals" else self.store.save_orders(all_items, now=now)
        return {
            "fetched": len(all_items),
            "saved": saved,
            "pages": pages,
            "windows": len(windows),
            "from": _iso(start) if windows else None,
            "to": _iso(now_s) if windows else None,
        }

    def refresh_deals(self, *, days: int | None = None, incremental: bool = True,
                      now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return self._refresh("deals", days=days, incremental=incremental, now=now)

    def refresh_orders(self, *, days: int | None = None, incremental: bool = True,
                       now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return self._refresh("orders", days=days, incremental=incremental, now=now)

    def refresh(self, *, days: int | None = None, incremental: bool = True,
                now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return {
            "deals": self.refresh_deals(days=days, incremental=incremental, now=now),
            "orders": self.refresh_orders(days=days, incremental=incremental, now=now),
        }

    def list_deals(self, limit: int = 100) -> list[dict]:
        return self.store.list_deals(limit if limit > 0 else 100)

    def list_orders(self, limit: int = 100) -> list[dict]:
        return self.store.list_orders(limit if limit > 0 else 100)
