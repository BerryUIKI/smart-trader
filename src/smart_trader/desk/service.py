"""Desk service: wires the Exness session, data layer, quote feed and account summary."""
from __future__ import annotations

import re
import threading
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..data.candles import CandleService
from ..data.catalog import Catalog
from ..data.quotes import QuoteStore, TicksFeed
from ..data.store import Store
from ..exness.config import Config
from ..exness.discovery import AccessPointCache
from ..exness.errors import ApiError, ConfigError, TransportError
from ..exness.market_data import TIMEFRAME_SECONDS
from ..exness.session import ExnessSession
from ..exness.transport import ExnessClient
from .config import DeskSettings

INSTRUMENT_RE = re.compile(r"^[A-Z0-9._-]{1,11}$")


def _to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class DeskService:
    def __init__(self, config: Config, settings: DeskSettings, *, store: Store | None = None,
                 session: ExnessSession | None = None, client: ExnessClient | None = None,
                 cache: AccessPointCache | None = None):
        self.config = config
        self.settings = settings
        self.store = store or Store(settings.db_path)
        self.client = client or ExnessClient(config)
        self.cache = cache if cache is not None else AccessPointCache(
            Path(config.env_file).parent / ".cache" / "access_point.json"
        )
        self.session = session or ExnessSession(self.client, config, self.cache)
        self.catalog = Catalog(self.session, self.store, conditions_ttl=settings.conditions_ttl)
        self.candles = CandleService(self.session, self.store)
        self.quotes = QuoteStore()
        self.watchlist: list[str] = []
        self._feed: TicksFeed | None = None
        self._started = False
        self._account_lock = threading.Lock()
        self._account_cache: dict | None = None
        self._account_cached_at = 0.0
        self._account_details: dict | None = None

    # -- lifecycle --------------------------------------------------------
    def start(self) -> None:
        if self._started:
            return
        self.session.connect()
        available = set(self.catalog.instruments())
        self.watchlist = [s for s in self.settings.watchlist if not available or s in available]
        if self.watchlist:
            path = f"/v1/server-events/accounts/{self.config.account_id}/ws/ticks"
            self._feed = TicksFeed(
                self.session.access_point, path,
                api_key=self.config.api_key, private_key=self.config.private_key,
                instruments=self.watchlist, store=self.quotes,
            )
            self._feed.start()
        self._started = True

    def stop(self) -> None:
        if self._feed is not None:
            self._feed.stop()
            self._feed = None
        self._started = False

    # -- reads ------------------------------------------------------------
    def instruments_payload(self) -> dict:
        names = self.catalog.instruments()
        conditions: dict[str, dict] = {}
        for symbol in self.active_watchlist():
            try:
                data = self.catalog.conditions(symbol)
                conditions[symbol] = {
                    "point_digits": data.get("point_digits"),
                    "volume_min": data.get("volume_min"),
                    "volume_max": data.get("volume_max"),
                    "volume_step": data.get("volume_step"),
                    "trade_mode": data.get("trade_mode"),
                    "description": data.get("description"),
                    "category": data.get("category"),
                }
            except (ApiError, TransportError) as error:
                conditions[symbol] = {"error": str(error)}
        return {"instruments": names, "watchlist": self.active_watchlist(), "conditions": conditions}

    def active_watchlist(self) -> list[str]:
        return list(self.watchlist or self.settings.watchlist)

    def candles_payload(self, instrument: str, timeframe: str = "H1", bars: int | None = None) -> dict:
        instrument = (instrument or "").strip().upper()
        timeframe = (timeframe or "H1").strip().upper()
        if not INSTRUMENT_RE.fullmatch(instrument):
            raise ConfigError(f"Invalid instrument: {instrument!r}")
        if timeframe not in TIMEFRAME_SECONDS:
            raise ConfigError(f"Unsupported timeframe: {timeframe!r}. Available: {' '.join(TIMEFRAME_SECONDS)}")
        if bars is not None and not (1 <= bars <= 5000):
            raise ConfigError("bars must be between 1 and 5000")
        rows = self.candles.fetch(instrument, timeframe, bars)
        return {"instrument": instrument, "timeframe": timeframe, "candles": rows}

    def quotes_snapshot(self) -> dict:
        snap = self.quotes.snapshot()
        snap["watchlist"] = self.active_watchlist()
        return snap

    def _details(self) -> dict:
        with self._account_lock:
            if self._account_details is not None:
                return self._account_details
        data = self.session.get_json(f"/v1/configuration/accounts/{self.config.account_id}/account")
        with self._account_lock:
            self._account_details = data
        return data

    def account_summary(self) -> dict:
        ttl = self.settings.account_cache_ttl
        now = time.time()
        with self._account_lock:
            if self._account_cache is not None and (now - self._account_cached_at) <= ttl:
                return self._account_cache
        try:
            details = self._details()
            snapshot = self.session.get_json(f"/v1/trading/accounts/{self.config.account_id}/snapshot")
        except (ApiError, TransportError) as error:
            with self._account_lock:
                if self._account_cache is not None:
                    cached = dict(self._account_cache)
                    cached["stale"] = True
                    cached["error"] = str(error)
                    return cached
            raise

        state = snapshot.get("account_state") or {}
        equity = _to_decimal(state.get("equity"))
        used = _to_decimal(state.get("used_margin"))
        derived: dict[str, str | None] = {"free_margin": None, "margin_level": None}
        if equity is not None and used is not None:
            derived["free_margin"] = str(equity - used)
            if used > 0:
                derived["margin_level"] = str((equity / used * 100).quantize(Decimal("0.01")))
        acct_settings = details.get("settings") or {}
        summary = {
            "account": {
                "account_id": details.get("account_id", self.config.account_id),
                "account_type": details.get("account_type"),
                "is_demo": details.get("is_demo"),
                "currency": acct_settings.get("currency"),
                "leverage": acct_settings.get("leverage") or state.get("leverage"),
                "margin_call_level": acct_settings.get("margin_call_level"),
                "stopout_level": acct_settings.get("stopout_level"),
                "trade_mode": acct_settings.get("trade_mode"),
                "account_status": acct_settings.get("account_status"),
            },
            "account_state": state,
            "derived": derived,
            "orders": snapshot.get("orders") or [],
            "positions": snapshot.get("positions") or [],
            "fetched_at": now,
            "stale": False,
        }
        with self._account_lock:
            self._account_cache = summary
            self._account_cached_at = now
        return summary
