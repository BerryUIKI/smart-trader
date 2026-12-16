"""Real-time quotes: in-memory QuoteStore plus a reconnecting ticks WebSocket feed thread."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

from ..exness.signing import build_signed_headers
from ..exness.ticks import WS_SUBPROTOCOL, ws_url
from ..exness.transport import USER_AGENT


@dataclass(frozen=True)
class Quote:
    instrument: str
    bid: float
    ask: float
    timestamp: str | None
    received_at: float


class QuoteStore:
    """Thread-safe latest-quote table and feed status."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._quotes: dict[str, Quote] = {}
        self._feed: dict = {
            "connected": False,
            "last_error": None,
            "reconnects": 0,
            "instruments": [],
            "last_tick_at": None,
        }

    def update_tick(self, message: dict) -> bool:
        instrument = message.get("instrument")
        bid = message.get("bid")
        ask = message.get("ask")
        if not isinstance(instrument, str) or bid is None or ask is None:
            return False
        try:
            quote = Quote(instrument, float(bid), float(ask), message.get("timestamp"), time.time())
        except (TypeError, ValueError):
            return False
        with self._lock:
            self._quotes[instrument] = quote
            self._feed["last_tick_at"] = quote.received_at
        return True

    def set_feed(self, **fields) -> None:
        with self._lock:
            self._feed.update(fields)

    def bump_reconnects(self) -> None:
        with self._lock:
            self._feed["reconnects"] = int(self._feed.get("reconnects") or 0) + 1

    def snapshot(self) -> dict:
        with self._lock:
            quotes = {
                name: {
                    "instrument": q.instrument,
                    "bid": q.bid,
                    "ask": q.ask,
                    "spread": q.ask - q.bid,
                    "timestamp": q.timestamp,
                    "received_at": q.received_at,
                }
                for name, q in self._quotes.items()
            }
            feed = dict(self._feed)
        return {"quotes": quotes, "feed": feed}


def _default_connect():
    from websockets.sync.client import connect
    return connect


class TicksFeed(threading.Thread):
    """Background thread that keeps one ticks WebSocket subscribed and reconnects with backoff."""

    def __init__(self, access_point: str, path: str, *, api_key: str, private_key,
                 instruments: list[str], store: QuoteStore, user_agent: str = USER_AGENT,
                 reconnect_base: float = 1.0, reconnect_max: float = 30.0,
                 recv_timeout: float = 0.5, connect=None):
        super().__init__(name="ticks-feed", daemon=True)
        self.access_point = access_point
        self.path = path
        self.api_key = api_key
        self.private_key = private_key
        self.instruments = list(instruments)
        self.store = store
        self.user_agent = user_agent
        self.reconnect_base = reconnect_base
        self.reconnect_max = reconnect_max
        self.recv_timeout = recv_timeout
        self._connect = connect
        self._stop_event = threading.Event()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=timeout)

    def run(self) -> None:
        backoff = self.reconnect_base
        while not self._stop_event.is_set():
            connected_once = False
            try:
                connected_once = self._connect_once()
            except Exception as error:  # noqa: BLE001 - the feed must survive network errors
                self.store.set_feed(connected=False, last_error=f"{type(error).__name__}: {error}")
            finally:
                self.store.set_feed(connected=False)
            if self._stop_event.is_set():
                break
            self.store.bump_reconnects()
            delay = self.reconnect_base if connected_once else backoff
            if self._stop_event.wait(delay):
                break
            backoff = self.reconnect_base if connected_once else min(backoff * 2, self.reconnect_max)

    def _connect_once(self) -> bool:
        connect = self._connect or _default_connect()
        uri = ws_url(self.access_point, self.path)
        headers = build_signed_headers(self.api_key, self.private_key, "GET", self.path)
        with connect(uri, additional_headers=headers, subprotocols=[WS_SUBPROTOCOL],
                     user_agent_header=self.user_agent, open_timeout=10, close_timeout=3,
                     max_size=2 ** 20) as connection:
            self.store.set_feed(connected=True, last_error=None, instruments=list(self.instruments))
            subscription = {
                "id": f"smarttrader-desk-{int(time.time())}",
                "subscribe": {
                    "event": "ticks",
                    "instruments": self.instruments,
                    "send-last-ticks-on-subscribe": True,
                },
            }
            connection.send(json.dumps(subscription))
            while not self._stop_event.is_set():
                try:
                    raw = connection.recv(timeout=self.recv_timeout)
                except TimeoutError:
                    continue
                text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else raw
                try:
                    message = json.loads(text)
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                if self.store.update_tick(message):
                    continue
                if message.get("error_message"):
                    self.store.set_feed(last_error=str(message.get("error_message")))
                    break
        return True
