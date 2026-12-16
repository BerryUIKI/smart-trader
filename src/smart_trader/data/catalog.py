"""Instrument catalog and instrument-condition cache."""
from __future__ import annotations

import threading
import time
import urllib.parse

from ..exness.session import ExnessSession
from .store import Store

DEFAULT_CONDITIONS_TTL = 24 * 3600.0
DEFAULT_MIN_FETCH_INTERVAL = 0.3


class Catalog:
    def __init__(self, session: ExnessSession, store: Store, *,
                 conditions_ttl: float = DEFAULT_CONDITIONS_TTL,
                 min_fetch_interval: float = DEFAULT_MIN_FETCH_INTERVAL):
        self.session = session
        self.store = store
        self.conditions_ttl = conditions_ttl
        self.min_fetch_interval = min_fetch_interval
        self.account_id = session.config.account_id
        self._pace_lock = threading.Lock()
        self._last_fetch = 0.0

    def refresh_instruments(self) -> list[str]:
        data = self.session.get_json(
            f"/v1/configuration/accounts/{self.account_id}/instruments?tradable_only=true"
        )
        names = [name for name in (data.get("instruments") or []) if isinstance(name, str)]
        self.store.save_instruments(names)
        return names

    def instruments(self, refresh: bool = False) -> list[str]:
        names = self.store.list_instruments()
        if refresh or not names:
            names = self.refresh_instruments()
        return names

    def _pace(self) -> None:
        if self.min_fetch_interval <= 0:
            return
        with self._pace_lock:
            wait = self.min_fetch_interval - (time.monotonic() - self._last_fetch)
            if wait > 0:
                time.sleep(wait)
            self._last_fetch = time.monotonic()

    def conditions(self, instrument: str, refresh: bool = False) -> dict:
        cached = None if refresh else self.store.get_conditions(instrument, max_age_s=self.conditions_ttl)
        if cached is not None:
            return cached
        self._pace()
        quoted = urllib.parse.quote(instrument, safe="")
        data = self.session.get_json(
            f"/v1/configuration/accounts/{self.account_id}/instruments/{quoted}/conditions"
        )
        self.store.save_conditions(instrument, data)
        return data
