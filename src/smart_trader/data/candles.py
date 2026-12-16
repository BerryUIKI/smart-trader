"""Candle backfill, incremental sync and reads."""
from __future__ import annotations

import threading
import time
import urllib.parse
from datetime import datetime, timezone

from ..exness.errors import ConfigError
from ..exness.market_data import TIMEFRAME_SECONDS, find_max_candles
from ..exness.session import ExnessSession
from .store import Store

# Default history depth per timeframe (number of candles, including the in-progress one).
DEFAULT_BACKFILL_BARS = {"H1": 720, "H4": 1080, "D1": 1095}
DEFAULT_OTHER_BARS = 500
FALLBACK_MAX_CANDLES = 1000  # used when /limits cannot be read
SYNC_MIN_INTERVAL_S = 10.0
CANDLE_REQUEST_INTERVAL_S = 0.55  # the API allows 2 candle requests per second


def parse_candle_time(value: str) -> int:
    """Parse an API candle timestamp (ISO-8601, `Z` or `+00:00`) into Unix seconds."""
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp())


def format_utc(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CandleService:
    """Backfills and incrementally refreshes candles in the local store."""

    def __init__(self, session: ExnessSession, store: Store, *, max_candles: int | None = None,
                 sync_min_interval: float = SYNC_MIN_INTERVAL_S,
                 request_interval: float = CANDLE_REQUEST_INTERVAL_S):
        self.session = session
        self.store = store
        self.account_id = session.config.account_id
        self._max_candles = max_candles
        self.sync_min_interval = sync_min_interval
        self.request_interval = request_interval
        self._last_sync: dict[tuple[str, str], float] = {}
        self._lock = threading.Lock()
        self._pace_lock = threading.Lock()
        self._last_request_at = 0.0

    def default_bars(self, timeframe: str) -> int:
        return DEFAULT_BACKFILL_BARS.get(timeframe, DEFAULT_OTHER_BARS)

    def _get_json_paced(self, path_with_query: str) -> dict:
        """Serialize candle requests and keep them within the per-second API limit."""
        with self._pace_lock:
            if self.request_interval > 0 and self._last_request_at:
                wait = self.request_interval - (time.monotonic() - self._last_request_at)
                if wait > 0:
                    time.sleep(wait)
            try:
                return self.session.get_json(path_with_query)
            finally:
                self._last_request_at = time.monotonic()

    def max_candles(self) -> int:
        if self._max_candles:
            return self._max_candles
        try:
            limits = self.session.get_json(f"/v1/configuration/accounts/{self.account_id}/limits")
            value = find_max_candles(limits)
        except Exception:  # noqa: BLE001 - fall back to the documented default
            value = None
        self._max_candles = value or FALLBACK_MAX_CANDLES
        return self._max_candles

    def fetch(self, instrument: str, timeframe: str, bars: int | None = None, *,
              refresh: bool = True) -> list[dict]:
        """Sync if requested and return the most recent `bars` candles in ascending order."""
        if bars is None:
            bars = self.default_bars(timeframe)
        if refresh:
            self.sync(instrument, timeframe, bars=bars)
        return self.store.get_candles(instrument, timeframe, limit=bars)

    def sync(self, instrument: str, timeframe: str, bars: int | None = None,
             now: float | None = None) -> int:
        """Fetch missing or stale candles for [earliest_target, current_open] and upsert them.

        The range always ends after the in-progress candle, so the newest stored candle is
        refreshed on every sync. Returns the number of rows upserted (0 if throttled).
        """
        if timeframe not in TIMEFRAME_SECONDS:
            raise ConfigError(f"Unsupported timeframe: {timeframe!r}. Available: {' '.join(TIMEFRAME_SECONDS)}")
        step = TIMEFRAME_SECONDS[timeframe]
        if bars is None:
            bars = self.default_bars(timeframe)
        if bars < 1:
            raise ConfigError("bars must be >= 1")
        now_s = int(time.time() if now is None else now)
        current_open = now_s - (now_s % step)      # open time of the in-progress candle
        window_end = current_open + step           # [from, to) includes the in-progress candle
        earliest_target = current_open - (bars - 1) * step
        last_ts = self.store.last_candle_ts(instrument, timeframe)
        first_ts = self.store.first_candle_ts(instrument, timeframe)
        needs_deeper_history = last_ts is None or first_ts is None or earliest_target < first_ts
        start = earliest_target if needs_deeper_history else last_ts

        with self._lock:
            last_sync_at = self._last_sync.get((instrument, timeframe))
            if (last_sync_at is not None and time.time() - last_sync_at < self.sync_min_interval
                    and not needs_deeper_history):
                return 0

        chunk = self.max_candles()
        total = 0
        cursor = start
        while cursor < window_end:
            chunk_end = min(window_end, cursor + chunk * step)
            query = urllib.parse.urlencode({
                "instrument": instrument,
                "timeframe": timeframe,
                "price_type": "bid",
                "from": format_utc(cursor),
                "to": format_utc(chunk_end),
            })
            data = self._get_json_paced(f"/v1/market-data/accounts/{self.account_id}/candles?{query}")
            parsed = []
            for raw in data.get("candles") or []:
                ts = parse_candle_time(raw.get("time"))
                if not (cursor <= ts < chunk_end):
                    continue  # drop extra boundary candles the server may include
                parsed.append({
                    "ts": ts,
                    "open": float(raw["open"]),
                    "high": float(raw["high"]),
                    "low": float(raw["low"]),
                    "close": float(raw["close"]),
                    "volume": None if raw.get("volume") is None else float(raw["volume"]),
                })
            total += self.store.upsert_candles(instrument, timeframe, parsed)
            cursor = chunk_end
        with self._lock:
            self._last_sync[(instrument, timeframe)] = time.time()
        return total
